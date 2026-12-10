"""V30-WP-03-2 入队解耦与独立 worker——queued 模式离线验收。

AC1：入队返回后 API 进程内无该 run 的执行协程（入队路径不触碰执行器）；
响应形状同构（id/status 在，status="queued"）；幂等入队。
worker：claim→执行→fencing 收口、heartbeat 续租、取消检查。
"""

from __future__ import annotations

import asyncio

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.models.workflow_run_queue import QUEUE_STATUS_COMPLETED
from app.services import workflow_service


class _FakeResult:
    def __init__(self, rows=None, scalar=None):
        self._rows = rows or []
        self._scalar = scalar

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)

    def scalar_one(self):
        if self._scalar is not None:
            return self._scalar
        return self._rows[0] if self._rows else None

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None

    def first(self):
        return self._rows[0] if self._rows else None


class _FakeSession:
    def __init__(self, store: dict):
        self._store = store
        self.added: list = []
        self.committed = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        for obj in self.added:
            self._store[(type(obj).__name__, getattr(obj, "id", "?"))] = obj
        self.added.clear()
        self.committed += 1

    async def rollback(self):
        return None

    async def flush(self):
        return None

    async def refresh(self, obj):
        return None

    async def get(self, model, pk):
        return self._store.get((model.__name__, pk))

    async def execute(self, stmt):
        try:
            params = stmt.compile().params or {}
        except Exception:
            params = {}
        rows = [v for k, v in self._store.items() if k[0] in ("WorkflowRun", "WorkflowRunQueue")]
        status_param = next((v for k, v in params.items() if "status" in str(k)), None)
        run_param = next((v for k, v in params.items() if "run_id" in str(k)), None)
        ws_param = next((v for k, v in params.items() if "workspace" in str(k)), None)
        if status_param == "queued":
            rows = [r for r in rows if getattr(r, "status", "") == "queued"]
        if run_param:
            # run_id 精确匹配（队列行）；WorkflowRun 行的 id 不得误入（无 cancel 标志语义）
            rows = [r for r in rows if getattr(r, "run_id", None) == run_param]
        if ws_param:
            rows = [
                r
                for r in rows
                if getattr(r, "workspace_id", None) == ws_param
                or getattr(r, "tenant_id", None) == ws_param
            ]
        return _FakeResult(rows)


class _FakeFactory:
    def __init__(self, store: dict):
        self._store = store

    def create_session(self):
        return _FakeSession(self._store)


@pytest.fixture()
def env(monkeypatch):
    store: dict = {}
    monkeypatch.setattr(workflow_service, "session_factory", _FakeFactory(store))
    monkeypatch.setattr(
        workflow_service, "get_workflow_db", _fake_get_workflow_db, raising=False
    )
    return store


async def _fake_get_workflow_db(session, workflow_id, tenant_id=None):
    return {"id": workflow_id, "name": "演示流程"}


class TestEnqueueWorkflowRun:
    async def test_enqueue_writes_run_row_and_queue_row_without_executing(self, env, monkeypatch):
        """AC1：入队写两行（run queued + queue 行）、不触碰执行器、响应同构。"""
        store = env
        executor_calls: list[str] = []

        async def _must_not_execute(*args, **kwargs):
            executor_calls.append("ran")
            raise AssertionError("入队路径不得调用执行器（AC1：API 进程零执行协程）")

        monkeypatch.setattr(workflow_service, "_run_workflow_uncached", _must_not_execute)
        result = await workflow_service.enqueue_workflow_run(
            "wf-1",
            "跑日报",
            workspace_id="ws-1",
            actor_user_id="u-1",
            input_variables={"query": "今日"},
            run_id="wfr-test-1",
        )
        assert result["id"] == "wfr-test-1"
        assert result["status"] == "queued"
        assert executor_calls == [], "入队路径零执行（AC1）"
        # 两行：workflow_runs（queued）+ workflow_run_queue
        run_row = store[("WorkflowRun", "wfr-test-1")]
        assert run_row.status == "queued"
        queue_rows = [v for k, v in store.items() if k[0] == "WorkflowRunQueue"]
        assert len(queue_rows) == 1 and queue_rows[0].run_id == "wfr-test-1"
        assert queue_rows[0].payload.get("inputVariables") == {"query": "今日"}

    async def test_enqueue_idempotent_on_same_run_id(self, env):
        result1 = await workflow_service.enqueue_workflow_run(
            "wf-1", "a", workspace_id="ws-1", run_id="wfr-dup"
        )
        result2 = await workflow_service.enqueue_workflow_run(
            "wf-1", "b", workspace_id="ws-1", run_id="wfr-dup"
        )
        assert result2["id"] == result1["id"]
        queue_rows = [v for k, v in env.items() if k[0] == "WorkflowRunQueue"]
        assert len(queue_rows) == 1


class TestWorkerExecuteClaimed:
    """worker 侧：认领的 run 调既有执行器（run 行复用 update-or-create）。"""

    async def test_claimed_run_calls_executor_and_completes(self, env, monkeypatch):
        store = env
        run_row = SimpleNamespace(
            id="wfr-w-1", workflow_id="wf-1", workflow_name="", workflow_hash=None,
            target_node_id=None, invocation_source="platform", input="x", output="",
            status="queued", steps=[], trace_spans=[], trace_summary={}, model="",
            tokens=0, duration_ms=0, tenant_id="ws-1", actor_user_id="u-1",
            approval_id=None, approval_status=None, approval_key=None,
            approval_expires_at=None, checkpoint={}, created_at=datetime.now(UTC),
        )
        store[("WorkflowRun", "wfr-w-1")] = run_row
        from app.models.workflow_run_queue import can_transition

        queue_row = SimpleNamespace(
            id="q-1", run_id="wfr-w-1", workspace_id="ws-1", workflow_id="wf-1",
            status="leased", lease_owner="wfworker-x",
            lease_expires_at=datetime.now(UTC) + timedelta(seconds=90),
            fencing_token=1, attempt=1, wake_at=None, cancel_requested=False,
            pause_requested=False,
            payload={"inputText": "x", "workflowId": "wf-1"},
            last_error="", created_at=datetime.now(UTC),
        )
        # repo._assert_transition 走模型 can_transition——SimpleNamespace 挂同款方法
        queue_row.can_transition_to = lambda target: can_transition(queue_row.status, target)
        store[("WorkflowRunQueue", "q-1")] = queue_row
        store.setdefault("by_run", {})["wfr-w-1"] = queue_row

        async def _fake_run(*args, **kwargs):
            assert kwargs.get("run_id") == "wfr-w-1", "worker 复用入队建的 run 行"
            return {"id": "wfr-w-1", "status": "succeeded"}

        monkeypatch.setattr(workflow_service, "run_workflow", _fake_run)
        from app.workers import workflow_worker as worker

        monkeypatch.setattr(worker, "session_factory", _FakeFactory(store))
        await worker._execute_claimed("wfr-w-1", "ws-1", dict(queue_row.payload))
        assert queue_row.status == QUEUE_STATUS_COMPLETED, "fencing 收口：队列调度态 completed"

    async def test_cancel_flag_skips_execution(self, env, monkeypatch):
        """取消检查（执行前）：cancel_requested 置位不入执行。"""
        run_row = SimpleNamespace(
            id="wfr-w-2", workflow_id="wf-1", workflow_name="", workflow_hash=None,
            target_node_id=None, invocation_source="platform", input="", output="",
            status="leased", steps=[], trace_spans=[], trace_summary={}, model="",
            tokens=0, duration_ms=0, tenant_id="ws-1", actor_user_id=None,
            approval_id=None, approval_status=None, approval_key=None,
            approval_expires_at=None, checkpoint={}, created_at=datetime.now(UTC),
        )
        queue_row = SimpleNamespace(
            id="q-2", run_id="wfr-w-2", workspace_id="ws-1", workflow_id="wf-1",
            status="leased", lease_owner="wfworker-x",
            lease_expires_at=datetime.now(UTC) + timedelta(seconds=90),
            fencing_token=1, attempt=1, wake_at=None, cancel_requested=True,
            pause_requested=False, payload={}, last_error="",
            created_at=datetime.now(UTC),
        )
        store = {
            ("WorkflowRun", "wfr-w-2"): run_row,
            ("WorkflowRunQueue", "q-2"): queue_row,
            "by_run": {"wfr-w-2": queue_row},
        }
        monkeypatch.setattr(workflow_service, "session_factory", _FakeFactory(store))
        from app.workers import workflow_worker as worker

        monkeypatch.setattr(worker, "session_factory", _FakeFactory(store))
        executed: list[str] = []

        async def _must_not_run(*args, **kwargs):
            executed.append("ran")

        monkeypatch.setattr(workflow_service, "run_workflow", _must_not_run)
        await worker._execute_claimed("wfr-w-2", "ws-1", {})
        assert executed == [], "取消置位的 run 不得进入执行"


class TestExecutionPeriodCancel:
    """03-4 前置：执行期取消检查点——watcher 轮询标志 → task.cancel → 队列 cancelled。"""

    async def test_watcher_cancels_task_on_flag(self, env, monkeypatch):
        from app.workers import workflow_worker as worker

        run_row = SimpleNamespace(
            id="wfr-c-1", run_id="wfr-c-1", workspace_id="ws-1", status="leased",
            cancel_requested=False, lease_owner="wfworker-x",
        )
        store = {
            ("WorkflowRunQueue", "q-c"): run_row,
            "by_run": {"wfr-c-1": run_row},
        }
        monkeypatch.setattr(worker, "session_factory", _FakeFactory(store))
        monkeypatch.setattr(worker, "CANCEL_WATCH_SECONDS", 0.01)

        task = asyncio.create_task(asyncio.sleep(30))
        stop = asyncio.Event()
        watcher = asyncio.create_task(worker._cancel_watcher("wfr-c-1", "ws-1", task, stop))

        await asyncio.sleep(0.05)
        # 模拟另一实例置标志（DB 共享面）
        run_row.cancel_requested = True
        await asyncio.sleep(0.1)
        assert task.cancelled() or task.done(), "watcher 观察到标志即中止执行任务"
        stop.set()
        watcher.cancel()
        try:
            await watcher
        except asyncio.CancelledError:
            pass

    async def test_watcher_exits_when_task_completes_normally(self, env, monkeypatch):
        from app.workers import workflow_worker as worker

        run_row = SimpleNamespace(
            id="wfr-c-2", run_id="wfr-c-2", workspace_id="ws-1", status="leased",
            cancel_requested=False, lease_owner="wfworker-x",
        )
        store = {
            ("WorkflowRunQueue", "q-d"): run_row,
            "by_run": {"wfr-c-2": run_row},
        }
        monkeypatch.setattr(worker, "session_factory", _FakeFactory(store))
        monkeypatch.setattr(worker, "CANCEL_WATCH_SECONDS", 0.01)

        async def _quick():
            await asyncio.sleep(0.05)

        task = asyncio.create_task(_quick())
        stop = asyncio.Event()
        watcher = asyncio.create_task(worker._cancel_watcher("wfr-c-2", "ws-1", task, stop))
        await asyncio.wait_for(task, timeout=2)
        await asyncio.sleep(0.05)
        stop.set()
        try:
            await asyncio.wait_for(watcher, timeout=2)
        except asyncio.CancelledError:
            pass
        assert not task.cancelled(), "正常完成不被误取消"

    async def test_worker_cancel_path_lands_queue_cancelled(self, env, monkeypatch):
        """取消全链：watcher 中止 → repo.cancel(fencing) → 队列 cancelled 终态。"""
        store = env
        from app.models.workflow_run_queue import WorkflowRunQueue

        run_row = WorkflowRunQueue(
            id="q-c3", run_id="wfr-c-3", workspace_id="ws-1", workflow_id="wf-1",
            status="leased", lease_owner="wfworker-x", fencing_token=1, attempt=1,
            wake_at=None, cancel_requested=False, pause_requested=False,
            payload={"inputText": "x"}, last_error="", created_at=datetime.now(UTC),
        )
        run_wf_row = SimpleNamespace(
            id="wfr-c-3", workflow_id="wf-1", workflow_name="", workflow_hash=None,
            target_node_id=None, invocation_source="queued", input="x", output="",
            status="queued", steps=[], trace_spans=[], trace_summary={}, model="",
            tokens=0, duration_ms=0, tenant_id="ws-1", actor_user_id=None,
            approval_id=None, approval_status=None, approval_key=None,
            approval_expires_at=None, checkpoint={}, created_at=datetime.now(UTC),
        )
        store[("WorkflowRunQueue", "q-c3")] = run_row
        store[("WorkflowRun", "wfr-c-3")] = run_wf_row
        store.setdefault("by_run", {})["wfr-c-3"] = run_row

        async def _hang(*args, **kwargs):
            await asyncio.Event().wait()  # 永挂——靠 watcher cancel

        async def _fake_config(self, workspace_id):
            return None

        monkeypatch.setattr(workflow_service, "run_workflow", _hang)
        monkeypatch.setattr(
            "app.services.model_service.ModelConfigService.get_config", _fake_config
        )
        from app.workers import workflow_worker as worker

        monkeypatch.setattr(worker, "session_factory", _FakeFactory(store))
        monkeypatch.setattr(worker, "CANCEL_WATCH_SECONDS", 0.02)

        execute = asyncio.create_task(worker._execute_claimed("wfr-c-3", "ws-1", dict(run_row.payload)))
        await asyncio.sleep(0.1)
        run_row.cancel_requested = True
        await asyncio.wait_for(execute, timeout=5)
        assert queue_row_status(store, "wfr-c-3") == _Q_CANCELLED, (
            "取消终态经 repo.cancel(fencing) 落库（只写一次）"
        )


def queue_row_status(store: dict, run_id: str) -> str:
    return store["by_run"][run_id].status


# 局部断言用的常量（从模型导入避免循环）
from app.models.workflow_run_queue import QUEUE_STATUS_CANCELLED as _Q_CANCELLED  # noqa: E402
