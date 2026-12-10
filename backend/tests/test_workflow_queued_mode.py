"""V30-WP-03-2 入队解耦与独立 worker + 03-4 跨实例 lifecycle——离线验收。

03-2 AC1：入队返回后 API 进程内无该 run 的执行协程（入队路径不触碰执行器）；
响应形状同构（id/status 在，status="queued"）；幂等入队。
worker：claim→执行→fencing 收口、heartbeat 续租、取消检查。

03-4（取消/暂停请求落库，任一实例消费）：
* AC1 取消：实例 A 持有租约执行、实例 B（独立会话）落库取消 → A 在下一个检查点
  （生产轮询间隔下 ≤5s）停止，队列与 run 行 cancelled，终态只写一次；
* AC3 暂停：B 落库暂停 → A 中止执行 → 队列 paused、租约释放（活动租约数 0）、
  续跑基准入 payload、run 行 paused；恢复后 worker 经 resume_checkpoint 走引擎
  既有续跑入口，已完成步骤不重跑（真实引擎 + 计数处理器）；
* AC4 fencing：令牌被抢占的旧 worker 收口被拒，行原样不动；
* API：pause/resume/cancel 路由（CSRF + 能力依赖、404/409 口径）。

真 PG 语义（行锁 CAS、NOTIFY commit 后送达、worker 全链路）见
evals/upstream_alignment/test_workflow_queue_pg.py；监听器见
tests/test_workflow_queue_notify.py。
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import identity
from app.api.v1 import workflow as workflow_api
from app.core.nodes.registry import create_default_node_registry
from app.models.workflow_run_queue import (
    QUEUE_STATUS_CANCELLED,
    QUEUE_STATUS_COMPLETED,
    QUEUE_STATUS_LEASED,
    QUEUE_STATUS_PAUSED,
    QUEUE_STATUS_QUEUED,
    WorkflowRunQueue,
)
from app.repositories.workflow_run_queue_repository import QueueStatusError, WorkflowRunQueueRepository
from app.services import workflow_service

_TABLE_MODELS = {
    "workflow_runs": "WorkflowRun",
    "workflow_step_runs": "WorkflowStepRun",
    "workflow_run_queue": "WorkflowRunQueue",
}
#: select 绑定参数中按等值过滤的列（其余如 wake_at 的 OR 条件不模拟）
_FILTERABLE = {
    "run_id", "workspace_id", "tenant_id", "id", "status",
    "cancel_requested", "pause_requested", "fencing_token", "workflow_id",
}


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
    """按「被查表 + 绑定参数等值」路由的最小假会话（WorkflowRun 与队列行互不串扰）。"""

    def __init__(self, store: dict):
        self._store = store
        self.added: list = []
        self.committed = 0
        self.rollbacks = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def close(self):
        return None

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        await self.flush()
        self.committed += 1

    async def rollback(self):
        self.rollbacks += 1

    async def flush(self):
        for obj in self.added:
            self._store[(type(obj).__name__, getattr(obj, "id", "?"))] = obj
        self.added.clear()

    async def refresh(self, obj):
        return None

    async def get(self, model, pk):
        return self._store.get((model.__name__, pk))

    async def execute(self, stmt):
        try:
            params = dict(stmt.compile().params or {})
        except Exception:
            params = {}
        table = None
        if hasattr(stmt, "get_final_froms"):
            froms = stmt.get_final_froms()
            table = froms[0].name if froms else None
        model = _TABLE_MODELS.get(table)
        rows = [v for k, v in self._store.items() if model and k[0] == model]
        for key, value in params.items():
            suffix = key.rsplit("_", 1)[-1]
            field = key.rsplit("_", 1)[0] if suffix.isdigit() else key
            if field in _FILTERABLE:
                rows = [r for r in rows if getattr(r, field, object()) == value]
        if "max(" in str(stmt).lower():
            return _FakeResult(scalar=max((int(r.fencing_token or 0) for r in rows), default=0))
        return _FakeResult(rows)


class _FakeFactory:
    """一个「实例」的会话工厂：两个工厂共享同一 store = 两实例共享同一张表。"""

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
    workflow_service._ACTIVE_RUN_SNAPSHOTS.clear()
    return store


async def _fake_get_workflow_db(session, workflow_id, tenant_id=None):
    return {"id": workflow_id, "name": "演示流程"}


async def _no_model_config(session, workspace_id):
    return None


async def _hang(*args, **kwargs):
    await asyncio.Event().wait()  # 永挂——靠 watcher cancel


async def _wait_until(predicate, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "条件在限定时间内未满足"
        await asyncio.sleep(0.01)


def _queue_row(
    run_id: str,
    *,
    owner: str = "wfworker-x",
    token: int = 1,
    attempt: int = 1,
    payload: dict | None = None,
    cancel: bool = False,
    pause: bool = False,
) -> WorkflowRunQueue:
    return WorkflowRunQueue(
        id=f"q-{run_id}", run_id=run_id, workspace_id="ws-1", workflow_id="wf-1",
        status=QUEUE_STATUS_LEASED, lease_owner=owner,
        lease_expires_at=datetime.now(UTC) + timedelta(seconds=90),
        fencing_token=token, attempt=attempt, wake_at=None, cancel_requested=cancel,
        pause_requested=pause,
        payload=payload if payload is not None else {"inputText": "x", "workflowId": "wf-1"},
        last_error="", created_at=datetime.now(UTC),
    )


def _run_row(run_id: str, *, status: str = "queued") -> SimpleNamespace:
    return SimpleNamespace(
        id=run_id, workflow_id="wf-1", workflow_name="", workflow_hash=None,
        target_node_id=None, invocation_source="queued", input="x", output="",
        status=status, steps=[], trace_spans=[], trace_summary={}, model="",
        tokens=0, duration_ms=0, tenant_id="ws-1", actor_user_id="u-1",
        approval_id=None, approval_status=None, approval_key=None,
        approval_expires_at=None, checkpoint={}, created_at=datetime.now(UTC),
    )


def _seed(store: dict, queue_row: WorkflowRunQueue, run_row=None) -> None:
    store[("WorkflowRunQueue", queue_row.id)] = queue_row
    if run_row is not None:
        store[("WorkflowRun", run_row.id)] = run_row


def _active_leases(store: dict) -> int:
    return sum(
        1 for key, row in store.items()
        if key[0] == "WorkflowRunQueue" and row.status == QUEUE_STATUS_LEASED and row.lease_owner
    )


def _worker(monkeypatch, store: dict, instance: str = "wfworker-A"):
    from app.workers import workflow_worker as worker

    factory = _FakeFactory(store)
    monkeypatch.setattr(worker, "session_factory", factory)
    monkeypatch.setattr(worker, "INSTANCE_ID", instance)
    monkeypatch.setattr(worker, "_load_model_config", _no_model_config)
    return worker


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
        assert queue_rows[0].payload.get("workflowId") == "wf-1", "worker 侧执行器按 payload 取 workflow_id"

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
    """worker 侧：认领的 run 调既有执行器（DB 会话 + 模型配置接线；run 行复用 update-or-create）。"""

    async def test_claimed_run_calls_executor_and_completes(self, env, monkeypatch):
        store = env
        run_row = _run_row("wfr-w-1")
        queue_row = _queue_row("wfr-w-1", owner="wfworker-x")
        _seed(store, queue_row, run_row)

        async def _fake_run(*args, **kwargs):
            assert kwargs.get("run_id") == "wfr-w-1", "worker 复用入队建的 run 行"
            assert kwargs.get("session") is not None, "与 API inprocess 路径同款：引擎拿到 DB 会话才能落尾部持久化"
            assert "model_config" in kwargs, "模型配置随会话加载（缺省 mock 模式）"
            return {"id": "wfr-w-1", "status": "succeeded"}

        monkeypatch.setattr(workflow_service, "run_workflow", _fake_run)
        worker = _worker(monkeypatch, store, instance="wfworker-x")

        await worker._execute_claimed("wfr-w-1", "ws-1", dict(queue_row.payload), workflow_id="wf-1")
        assert queue_row.status == QUEUE_STATUS_COMPLETED, "fencing 收口：队列调度态 completed"
        assert queue_row.lease_owner is None

    async def test_cancel_flag_skips_execution_and_lands_cancelled(self, env, monkeypatch):
        """取消检查（执行前）：cancel_requested 置位不入执行，且收口 cancelled
        （不留 leased 等租约过期——否则回 queued 后因标志位永不被认领）。"""
        store = env
        run_row = _run_row("wfr-w-2")
        queue_row = _queue_row("wfr-w-2", cancel=True)
        _seed(store, queue_row, run_row)
        worker = _worker(monkeypatch, store)
        executed: list[str] = []

        async def _must_not_run(*args, **kwargs):
            executed.append("ran")

        monkeypatch.setattr(workflow_service, "run_workflow", _must_not_run)
        await worker._execute_claimed("wfr-w-2", "ws-1", dict(queue_row.payload), workflow_id="wf-1")
        assert executed == [], "取消置位的 run 不得进入执行"
        assert queue_row.status == QUEUE_STATUS_CANCELLED
        assert run_row.status == "cancelled"

    async def test_executor_exception_lands_run_failed_and_queue_completed(self, env, monkeypatch):
        """执行器在引擎尾部持久化之前抛异常：队列按「本轮认领已收口」记 completed，
        run 行落 failed（否则 GET 永久停在 queued）。"""
        store = env
        run_row = _run_row("wfr-w-3")
        queue_row = _queue_row("wfr-w-3", owner="wfworker-x")
        _seed(store, queue_row, run_row)
        worker = _worker(monkeypatch, store, instance="wfworker-x")

        async def _boom(*args, **kwargs):
            raise ValueError("工作流 wf-1 不存在")

        monkeypatch.setattr(workflow_service, "run_workflow", _boom)
        await worker._execute_claimed("wfr-w-3", "ws-1", dict(queue_row.payload), workflow_id="wf-1")
        assert queue_row.status == QUEUE_STATUS_COMPLETED
        assert run_row.status == "failed" and "工作流 wf-1 不存在" in run_row.output


class TestExecutionPeriodCancel:
    """03-4 AC1：执行期取消检查点——watcher 轮询标志 → task.cancel → 队列与 run 行 cancelled。"""

    async def test_watcher_cancels_task_on_flag(self, env, monkeypatch):
        worker = _worker(monkeypatch, env)
        row = SimpleNamespace(
            id="wfr-c-1", run_id="wfr-c-1", workspace_id="ws-1", status="leased",
            cancel_requested=False, lease_owner="wfworker-A",
        )
        env[("WorkflowRunQueue", "q-c")] = row
        monkeypatch.setattr(worker, "CANCEL_WATCH_SECONDS", 0.01)

        task = asyncio.create_task(asyncio.sleep(30))
        stop = asyncio.Event()
        watcher = asyncio.create_task(worker._cancel_watcher("wfr-c-1", "ws-1", task, stop))

        await asyncio.sleep(0.05)
        # 模拟另一实例置标志（DB 共享面）
        row.cancel_requested = True
        await asyncio.sleep(0.1)
        assert task.cancelled() or task.done(), "watcher 观察到标志即中止执行任务"
        stop.set()
        watcher.cancel()
        try:
            await watcher
        except asyncio.CancelledError:
            pass

    async def test_watcher_exits_when_task_completes_normally(self, env, monkeypatch):
        worker = _worker(monkeypatch, env)
        row = SimpleNamespace(
            id="wfr-c-2", run_id="wfr-c-2", workspace_id="ws-1", status="leased",
            cancel_requested=False, lease_owner="wfworker-x",
        )
        env[("WorkflowRunQueue", "q-d")] = row
        monkeypatch.setattr(worker, "CANCEL_WATCH_SECONDS", 0.01)

        async def _quick():
            await asyncio.sleep(0.05)

        task = asyncio.create_task(_quick())
        stop = asyncio.Event()
        watcher = asyncio.create_task(worker._cancel_watcher("wfr-c-2", "ws-1", task, stop))
        await asyncio.wait_for(task, timeout=2)
        await asyncio.wait_for(watcher, timeout=2)
        stop.set()
        assert not task.cancelled(), "正常完成不被误取消"

    async def test_worker_cancel_path_lands_queue_cancelled(self, env, monkeypatch):
        """取消全链：watcher 中止 → repo.cancel(fencing) → 队列 cancelled 终态 + run 行 cancelled。"""
        store = env
        queue_row = _queue_row("wfr-c-3", owner="wfworker-x")
        run_row = _run_row("wfr-c-3")
        _seed(store, queue_row, run_row)
        monkeypatch.setattr(workflow_service, "run_workflow", _hang)
        worker = _worker(monkeypatch, store, instance="wfworker-x")
        monkeypatch.setattr(worker, "CANCEL_WATCH_SECONDS", 0.02)

        execute = asyncio.create_task(
            worker._execute_claimed("wfr-c-3", "ws-1", dict(queue_row.payload), workflow_id="wf-1")
        )
        await asyncio.sleep(0.1)
        queue_row.cancel_requested = True
        await asyncio.wait_for(execute, timeout=5)
        assert queue_row.status == QUEUE_STATUS_CANCELLED, "取消终态经 repo.cancel(fencing) 落库（只写一次）"
        assert run_row.status == "cancelled", "run 行同步终态（GET 即见 cancelled）"

    async def test_cancel_from_another_instance_stops_within_5s_and_terminal_written_once(self, env, monkeypatch):
        """AC1〔两实例轮询传导〕：A 持有运行，B（独立会话）落库取消 → A 在下一个检查点
        停止（生产轮询间隔 2s，判据 ≤5s），队列与 run 行 cancelled，终态只写一次。"""
        store = env
        queue_row = _queue_row("wfr-x-1", owner="wfworker-A")
        run_row = _run_row("wfr-x-1")
        _seed(store, queue_row, run_row)
        worker = _worker(monkeypatch, store, instance="wfworker-A")  # CANCEL_WATCH_SECONDS 保持生产值 2.0
        monkeypatch.setattr(workflow_service, "run_workflow", _hang)
        cancel_calls: list[int] = []
        real_cancel = WorkflowRunQueueRepository.cancel

        async def _counting_cancel(self, *args, **kwargs):
            cancel_calls.append(1)
            return await real_cancel(self, *args, **kwargs)

        monkeypatch.setattr(WorkflowRunQueueRepository, "cancel", _counting_cancel)

        execute = asyncio.create_task(
            worker._execute_claimed("wfr-x-1", "ws-1", dict(queue_row.payload), workflow_id="wf-1")
        )
        await asyncio.sleep(0.1)  # A 已在执行
        requested_at = time.monotonic()
        async with _FakeFactory(store).create_session() as session_b:
            repo_b = WorkflowRunQueueRepository(session_b)
            seen = await repo_b.request_cancel("wfr-x-1", workspace_id="ws-1")
            await session_b.commit()
        assert seen.status == QUEUE_STATUS_LEASED and seen.cancel_requested is True, (
            "leased 行只置标志，执行不被请求方打断"
        )
        await asyncio.wait_for(execute, timeout=10)
        elapsed = time.monotonic() - requested_at
        assert elapsed <= 5.0, f"取消到停机 {elapsed:.2f}s，须 ≤5s"
        assert elapsed >= 1.5, "走的是 2s 轮询检查点（非请求方直接打断执行）"
        assert queue_row.status == QUEUE_STATUS_CANCELLED
        assert run_row.status == "cancelled"
        assert cancel_calls == [1], "终态只写一次"


class TestExecutionPeriodPause:
    """03-4 AC3/AC4：执行期暂停检查点——落库暂停、释放租约、续跑基准随行。"""

    async def test_pause_watcher_cancels_task_on_flag(self, env, monkeypatch):
        worker = _worker(monkeypatch, env)
        row = SimpleNamespace(
            id="wfr-pw-1", run_id="wfr-pw-1", workspace_id="ws-1", status="leased",
            cancel_requested=False, pause_requested=False, lease_owner="wfworker-A",
        )
        env[("WorkflowRunQueue", "q-pw")] = row
        monkeypatch.setattr(worker, "PAUSE_WATCH_SECONDS", 0.01)

        task = asyncio.create_task(asyncio.sleep(30))
        signal = worker.AbortSignal()
        stop = asyncio.Event()
        watcher = asyncio.create_task(worker._pause_watcher("wfr-pw-1", "ws-1", task, stop, signal))

        await asyncio.sleep(0.05)
        row.pause_requested = True  # 另一实例落库
        await asyncio.sleep(0.1)
        assert task.cancelled() or task.done(), "watcher 观察到暂停标志即协作中止"
        assert signal.pause is True and signal.cancel is False, "原因标志 = 暂停"
        stop.set()
        watcher.cancel()

    async def test_pause_watcher_yields_when_cancel_already_requested(self, env, monkeypatch):
        """取消已触发时暂停 watcher 让位——终态优先，不改写原因标志。"""
        worker = _worker(monkeypatch, env)
        row = SimpleNamespace(
            id="wfr-pw-2", run_id="wfr-pw-2", workspace_id="ws-1", status="leased",
            cancel_requested=True, pause_requested=True, lease_owner="wfworker-A",
        )
        env[("WorkflowRunQueue", "q-pw2")] = row
        monkeypatch.setattr(worker, "PAUSE_WATCH_SECONDS", 0.01)
        signal = worker.AbortSignal(cancel=True)

        task = asyncio.create_task(asyncio.sleep(30))
        stop = asyncio.Event()
        watcher = asyncio.create_task(worker._pause_watcher("wfr-pw-2", "ws-1", task, stop, signal))
        await asyncio.wait_for(watcher, timeout=2)
        assert not task.done(), "已登记取消的 run 不再由暂停 watcher 重复 cancel"
        assert signal.pause is False
        task.cancel()

    async def test_pause_from_another_instance_lands_paused_and_releases_lease(self, env, monkeypatch):
        """AC3：B 落库暂停 → A 中止 → 队列 paused、租约释放（活动租约数 0）、
        续跑基准入 payload（已完成步骤 + 输出 + nextIndex）、run 行 paused；不落 cancelled/completed。"""
        store = env
        started = datetime.now(UTC).timestamp()
        # 引擎在步骤边界刷新的既有快照：start/a 已完成，b 进行中
        workflow_service._store_active_run_snapshot(
            "wfr-p-1",
            steps=[
                {"nodeId": "start", "title": "开始", "type": "start", "status": "succeeded", "output": "in"},
                {"nodeId": "a", "title": "A", "type": "template", "status": "succeeded", "output": "out-a"},
                {"nodeId": "b", "title": "B", "type": "template", "status": "running", "output": ""},
            ],
            total_tokens=7,
            resume_state={
                "stepOutputs": {"start": "in", "a": "out-a"},
                "variables": {"query": "in"},
                "activeEdgeIds": {"e_a_b"},
                "errorBranchTaken": [],
                "nextIndex": 2,
                "startedAt": started,
                "workflowId": "wf-1",
                "workflowHash": "hash-1",
                "targetNodeId": "",
                "workflow": {"id": "wf-1", "name": "演示流程", "nodes": [], "edges": []},
            },
        )
        queue_row = _queue_row("wfr-p-1", owner="wfworker-A")
        run_row = _run_row("wfr-p-1")
        _seed(store, queue_row, run_row)
        monkeypatch.setattr(workflow_service, "run_workflow", _hang)
        worker = _worker(monkeypatch, store, instance="wfworker-A")
        monkeypatch.setattr(worker, "PAUSE_WATCH_SECONDS", 0.02)

        execute = asyncio.create_task(
            worker._execute_claimed("wfr-p-1", "ws-1", dict(queue_row.payload), workflow_id="wf-1")
        )
        await asyncio.sleep(0.1)
        async with _FakeFactory(store).create_session() as session_b:
            repo_b = WorkflowRunQueueRepository(session_b)
            seen = await repo_b.request_pause("wfr-p-1", workspace_id="ws-1")
            await session_b.commit()
        assert seen.status == QUEUE_STATUS_LEASED and seen.pause_requested is True
        await asyncio.wait_for(execute, timeout=5)

        assert queue_row.status == QUEUE_STATUS_PAUSED, "暂停走 pause 收口，不落 cancelled/completed"
        assert queue_row.lease_owner is None and queue_row.lease_expires_at is None
        assert _active_leases(store) == 0, "暂停后队列活动租约数为 0"
        hint = queue_row.payload["resume"]
        assert [step["nodeId"] for step in hint["steps"]] == ["start", "a"], "进行中的一步不进基准（恢复后重跑）"
        assert hint["nextIndex"] == 2
        assert hint["stepOutputs"] == {"start": "in", "a": "out-a"}
        assert hint["variables"] == {"query": "in"} and hint["activeEdgeIds"] == ["e_a_b"]
        assert hint["workflow"]["id"] == "wf-1" and hint["pauseReason"] == "user_paused"
        assert hint["startedAt"] == started
        json.dumps(hint)  # 基准已 JSON 规范化，可直接落 JSONB
        assert run_row.status == "paused", "run 行置 paused（GET 即见 paused）"
        assert [step["nodeId"] for step in run_row.steps] == ["start", "a"]
        assert run_row.checkpoint["pauseReason"] == "user_paused"
        assert workflow_service._ACTIVE_RUN_SNAPSHOTS == {}, "快照取走后不留进程内残留"

    async def test_cancel_supersedes_pause(self, env, monkeypatch):
        """取消与暂停同时到达：终态优先，队列与 run 行 cancelled。"""
        store = env
        queue_row = _queue_row("wfr-p-2", owner="wfworker-A")
        run_row = _run_row("wfr-p-2")
        _seed(store, queue_row, run_row)
        monkeypatch.setattr(workflow_service, "run_workflow", _hang)
        worker = _worker(monkeypatch, store)
        monkeypatch.setattr(worker, "CANCEL_WATCH_SECONDS", 0.02)
        monkeypatch.setattr(worker, "PAUSE_WATCH_SECONDS", 0.02)

        execute = asyncio.create_task(
            worker._execute_claimed("wfr-p-2", "ws-1", dict(queue_row.payload), workflow_id="wf-1")
        )
        await asyncio.sleep(0.1)
        queue_row.pause_requested = True
        queue_row.cancel_requested = True
        await asyncio.wait_for(execute, timeout=5)
        assert queue_row.status == QUEUE_STATUS_CANCELLED
        assert run_row.status == "cancelled"
        assert "resume" not in queue_row.payload

    async def test_cancel_arriving_in_pause_window_supersedes(self, env, monkeypatch):
        """暂停请求先到、取消在收口前补到：收口时按行锁读判定，取消终态盖过暂停。"""
        store = env
        queue_row = _queue_row("wfr-p-3", owner="wfworker-A")
        run_row = _run_row("wfr-p-3")
        _seed(store, queue_row, run_row)
        monkeypatch.setattr(workflow_service, "run_workflow", _hang)
        worker = _worker(monkeypatch, store)
        monkeypatch.setattr(worker, "PAUSE_WATCH_SECONDS", 0.02)
        original_finalize = worker._finalize

        async def _cancel_then_finalize(session, repo, claim, outcome, **kwargs):
            queue_row.cancel_requested = True  # 取消在「中止之后、收口之前」到达
            await original_finalize(session, repo, claim, outcome, **kwargs)

        monkeypatch.setattr(worker, "_finalize", _cancel_then_finalize)
        execute = asyncio.create_task(
            worker._execute_claimed("wfr-p-3", "ws-1", dict(queue_row.payload), workflow_id="wf-1")
        )
        await asyncio.sleep(0.1)
        queue_row.pause_requested = True
        await asyncio.wait_for(execute, timeout=5)
        assert queue_row.status == QUEUE_STATUS_CANCELLED
        assert run_row.status == "cancelled"

    async def test_stale_worker_pause_rejected_by_fencing(self, env, monkeypatch):
        """AC4：令牌被抢占（租约过期后他人重新认领）的旧 worker 暂停收口被拒——
        队列行与 run 行原样不动（新持有者的租约不被旧 worker 释放）。"""
        store = env
        queue_row = _queue_row("wfr-p-4", owner="wfworker-A", token=1)
        run_row = _run_row("wfr-p-4")
        _seed(store, queue_row, run_row)
        monkeypatch.setattr(workflow_service, "run_workflow", _hang)
        worker = _worker(monkeypatch, store, instance="wfworker-A")
        monkeypatch.setattr(worker, "PAUSE_WATCH_SECONDS", 0.02)
        original_pause = WorkflowRunQueueRepository.pause
        rejections: list[str] = []

        async def _recording_pause(self, *args, **kwargs):
            try:
                return await original_pause(self, *args, **kwargs)
            except QueueStatusError as exc:
                rejections.append(str(exc))
                raise

        monkeypatch.setattr(WorkflowRunQueueRepository, "pause", _recording_pause)

        execute = asyncio.create_task(
            worker._execute_claimed("wfr-p-4", "ws-1", dict(queue_row.payload), workflow_id="wf-1")
        )
        await asyncio.sleep(0.1)
        # 租约过期回收 + 新 worker 重新认领：令牌 1 → 2，持有者易主
        queue_row.fencing_token = 2
        queue_row.lease_owner = "wfworker-B"
        queue_row.pause_requested = True
        await asyncio.wait_for(execute, timeout=5)
        assert len(rejections) == 1 and "fencing" in rejections[0]
        assert queue_row.status == QUEUE_STATUS_LEASED and queue_row.lease_owner == "wfworker-B"
        assert queue_row.fencing_token == 2 and "resume" not in queue_row.payload
        assert run_row.status == "queued", "被拒的收口整体回滚，run 行不写 paused"

    async def test_pause_requested_before_execution_pauses_without_running(self, env, monkeypatch):
        """执行前已有暂停标志（上次暂停收口未成、租约回收后被重新认领）：不入执行，
        空基准直暂停——不丢暂停意图，也不会先跑一段。"""
        store = env
        queue_row = _queue_row("wfr-p-5", owner="wfworker-A", attempt=3, pause=True)
        run_row = _run_row("wfr-p-5")
        _seed(store, queue_row, run_row)
        worker = _worker(monkeypatch, store)
        executed: list[str] = []

        async def _must_not_run(*args, **kwargs):
            executed.append("ran")

        monkeypatch.setattr(workflow_service, "run_workflow", _must_not_run)
        await worker._execute_claimed("wfr-p-5", "ws-1", dict(queue_row.payload), workflow_id="wf-1")
        assert executed == []
        assert queue_row.status == QUEUE_STATUS_PAUSED and queue_row.lease_owner is None
        assert queue_row.payload["resume"]["nextIndex"] == 0 and queue_row.payload["resume"]["steps"] == []
        assert run_row.status == "paused"

    async def test_resumed_run_enters_checkpoint_resume_path(self, env, monkeypatch):
        """恢复：worker 用队列 payload 的 resume 基准调续跑入口（resume_checkpoint）。"""
        store = env
        baseline = {
            "runId": "wfr-r-1", "nextIndex": 2, "steps": [{"nodeId": "start"}, {"nodeId": "a"}],
            "stepOutputs": {"a": "x"}, "workflow": {"id": "wf-1", "name": "演示流程", "nodes": [], "edges": []},
        }
        queue_row = _queue_row("wfr-r-1", owner="wfworker-A", attempt=2, payload={"inputText": "x", "resume": baseline})
        run_row = _run_row("wfr-r-1", status="paused")
        _seed(store, queue_row, run_row)
        worker = _worker(monkeypatch, store)
        captured: dict = {}

        async def _fake_run(workflow_id, input_text, **kwargs):
            captured.update(kwargs)
            captured["workflow_id"] = workflow_id
            return {"id": "wfr-r-1", "status": "succeeded"}

        monkeypatch.setattr(workflow_service, "run_workflow", _fake_run)
        await worker._execute_claimed("wfr-r-1", "ws-1", dict(queue_row.payload), workflow_id="wf-1")
        assert captured["resume_checkpoint"] == baseline, "续跑基准经 resume_checkpoint 进入既有续跑路径"
        assert captured["workflow_id"] == "wf-1" and captured["run_id"] == "wfr-r-1"
        assert captured["session"] is not None
        assert queue_row.status == QUEUE_STATUS_COMPLETED


_SNAPSHOT = {
    "id": "wf-resume",
    "name": "ResumeDrill",
    "nodes": [
        {"id": "start", "type": "start", "title": "开始", "config": {}, "enabled": True},
        {"id": "step_a", "type": "template", "title": "A", "config": {"template": "A-done"}, "enabled": True},
        {"id": "step_b", "type": "template", "title": "B",
         "config": {"template": "B:{{step_a.result}}"}, "enabled": True},
        {"id": "step_c", "type": "template", "title": "C",
         "config": {"template": "C:{{step_b.result}}"}, "enabled": True},
        {"id": "end", "type": "end", "title": "结束", "config": {"outputs": []}, "enabled": True},
    ],
    "edges": [
        {"id": "e1", "source": "start", "target": "step_a"},
        {"id": "e2", "source": "step_a", "target": "step_b"},
        {"id": "e3", "source": "step_b", "target": "step_c"},
        {"id": "e4", "source": "step_c", "target": "end"},
    ],
    "settings": {},
}


class _CountingHandler:
    """真实处理器外包一层计数：按节点记录 started/finished；首个 step_c 调用挂起（模拟长步骤）。"""

    def __init__(self, node_type: str, inner, log: dict):
        self.node_type = node_type
        self._inner = inner
        self._log = log

    def __getattr__(self, name):
        return getattr(self._inner, name)

    async def execute(self, context):
        node_id = context.node["id"]
        self._log.setdefault("started", []).append(node_id)
        if node_id == "step_c" and self._log["started"].count("step_c") == 1:
            await asyncio.Event().wait()  # 首次执行挂起，直到被暂停 watcher 中止
        result = await self._inner.execute(context)
        self._log.setdefault("finished", []).append(node_id)
        return result


def _counting_registry(log: dict):
    registry = create_default_node_registry()
    for node_type in ("start", "template", "end"):
        registry.register(_CountingHandler(node_type, registry.get(node_type), log))
    return registry


class TestResumeDoesNotRerunCompletedSteps:
    """03-4 AC3★：暂停前已完成 2 步 → 恢复后这两步不重跑、第三步继续（真实引擎 + 真实 worker 收口）。"""

    async def test_pause_after_two_steps_then_resume_continues_without_rerun(self, env, monkeypatch):
        store = env
        log: dict = {}
        monkeypatch.setattr(workflow_service, "create_default_node_registry", lambda: _counting_registry(log))
        payload = {"inputText": "hello", "workflowId": "wf-resume", "workflowSnapshot": _SNAPSHOT}
        queue_row = _queue_row("wfr-resume", owner="wfworker-A", payload=payload)
        run_row = _run_row("wfr-resume")
        _seed(store, queue_row, run_row)
        worker = _worker(monkeypatch, store, instance="wfworker-A")
        monkeypatch.setattr(worker, "PAUSE_WATCH_SECONDS", 0.02)
        instance_b = WorkflowRunQueueRepository(_FakeFactory(store).create_session())

        # 第一段：start / step_a / step_b 完成，step_c 执行中被暂停
        execute = asyncio.create_task(
            worker._execute_claimed("wfr-resume", "ws-1", dict(queue_row.payload), workflow_id="wf-resume")
        )
        await _wait_until(lambda: "step_c" in log.get("started", []))
        assert log["finished"] == ["start", "step_a", "step_b"]
        await instance_b.request_pause("wfr-resume", workspace_id="ws-1")
        await asyncio.wait_for(execute, timeout=5)

        assert queue_row.status == QUEUE_STATUS_PAUSED and _active_leases(store) == 0
        assert run_row.status == "paused"
        hint = queue_row.payload["resume"]
        assert [step["nodeId"] for step in hint["steps"]] == ["start", "step_a", "step_b"]
        assert hint["nextIndex"] == 3, "基准指向下一个待执行节点"
        assert set(hint["stepOutputs"]) == {"start", "step_a", "step_b"}
        assert "B:A-done" in hint["stepOutputs"]["step_b"], "已完成步骤的输出随基准保存（恢复后下游节点直接引用）"
        assert isinstance(hint["variables"], dict), "变量随基准保存（恢复不必重放已完成节点）"

        # 恢复：paused → queued（attempt+1）→ 重新认领 → worker 经 resume_checkpoint 续跑
        resumed = await instance_b.resume("wfr-resume", workspace_id="ws-1")
        assert resumed.status == QUEUE_STATUS_QUEUED and resumed.attempt == 2
        claimed = await instance_b.claim(lease_owner="wfworker-A", now=datetime.now(UTC))
        assert [row.run_id for row in claimed] == ["wfr-resume"] and claimed[0].fencing_token == 2

        await worker._execute_claimed("wfr-resume", "ws-1", dict(queue_row.payload), workflow_id="wf-resume")
        assert log["finished"] == ["start", "step_a", "step_b", "step_c", "end"], (
            "已完成步骤（start/step_a/step_b）不重跑，第三步 step_c 继续至结束"
        )
        assert log["started"].count("step_c") == 2, "被打断的进行中步骤在恢复后重跑一次"
        assert queue_row.status == QUEUE_STATUS_COMPLETED
        assert run_row.status == "succeeded", "续跑结果经引擎尾部持久化回落 run 行"
        assert [step["nodeId"] for step in run_row.steps] == ["start", "step_a", "step_b", "step_c", "end"]

        # 等价性：暂停-恢复后的最终输出与步骤序列 = 同一流程不经暂停直跑
        direct = await workflow_service.run_workflow(
            "wf-resume", "hello", workspace_id="ws-1", workflow_snapshot=_SNAPSHOT, run_id="wfr-direct"
        )
        assert run_row.output == direct["output"]

        def shape(steps):
            return [(step["nodeId"], step["status"]) for step in steps]

        assert shape(run_row.steps) == shape(direct["steps"])


class TestLifecycleRoutes:
    """03-4 API：POST /runs/{id}/pause|resume（仿 cancel：workflow.run 能力 + CSRF）；cancel 跨实例回退。"""

    @pytest.fixture()
    def app(self, monkeypatch):
        app = FastAPI()
        app.include_router(workflow_api.router, prefix="/api/v1/workflows")
        context = identity.WorkspaceContext("ws-1", SimpleNamespace(id="u-1"), "owner")
        app.dependency_overrides[identity.current_workspace_context] = lambda: context
        app.dependency_overrides[identity.require_csrf_token] = lambda: None
        monkeypatch.setattr(workflow_api, "current_workspace_id", lambda: "ws-1")
        return app

    def _post(self, app, monkeypatch, store, path):
        monkeypatch.setattr(workflow_api, "session_factory", _FakeFactory(store))
        with TestClient(app) as client:
            return client.post(f"/api/v1/workflows/runs{path}")

    def test_routes_declared_alongside_cancel_with_csrf_dependency(self):
        routes = {(route.path, method) for route in workflow_api.router.routes for method in route.methods}
        assert {("/runs/{run_id}/pause", "POST"), ("/runs/{run_id}/resume", "POST")} <= routes
        for route in workflow_api.router.routes:
            if route.path in ("/runs/{run_id}/pause", "/runs/{run_id}/resume"):
                names = {dep.call.__qualname__ for dep in route.dependant.dependencies}
                assert any("require_csrf_token" in name for name in names), route.path
                assert any("require_workspace_capability" in name for name in names), route.path

    def test_pause_queued_run_is_paused_immediately(self, app, env, monkeypatch):
        """未认领的 run：请求即 paused（队列与 run 行同步），响应 status=paused。"""
        row = WorkflowRunQueue(
            id="q-api-1", run_id="wfr-api-1", workspace_id="ws-1", workflow_id="wf-1",
            status=QUEUE_STATUS_QUEUED, fencing_token=0, attempt=0, wake_at=None,
            cancel_requested=False, pause_requested=False, payload={}, last_error="",
            created_at=datetime.now(UTC),
        )
        run_row = _run_row("wfr-api-1")
        _seed(env, row, run_row)
        response = self._post(app, monkeypatch, env, "/wfr-api-1/pause")
        assert response.status_code == 200, response.text
        assert response.json() == {"ok": True, "runId": "wfr-api-1", "status": "paused"}
        assert row.status == QUEUE_STATUS_PAUSED and run_row.status == "paused"

    def test_pause_leased_run_only_flags_and_reports_pausing(self, app, env, monkeypatch):
        row = _queue_row("wfr-api-2", owner="wfworker-A")
        run_row = _run_row("wfr-api-2")
        _seed(env, row, run_row)
        response = self._post(app, monkeypatch, env, "/wfr-api-2/pause")
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "pausing"
        assert row.status == QUEUE_STATUS_LEASED and row.pause_requested is True
        assert run_row.status == "queued", "执行中的 run 由 worker 在安全点收口后才置 paused"

    @pytest.mark.parametrize("status", [QUEUE_STATUS_PAUSED, QUEUE_STATUS_COMPLETED, QUEUE_STATUS_CANCELLED])
    def test_pause_rejects_illegal_states_with_409(self, app, env, monkeypatch, status):
        row = _queue_row("wfr-api-3")
        row.status = status
        _seed(env, row, _run_row("wfr-api-3", status=status))
        response = self._post(app, monkeypatch, env, "/wfr-api-3/pause")
        assert response.status_code == 409, response.text
        assert row.status == status

    def test_resume_requeues_paused_run(self, app, env, monkeypatch):
        """仅 paused 可恢复：回 queued（attempt+1）、清暂停标志，run 行同步 queued。"""
        row = _queue_row("wfr-api-4", owner=None, attempt=1, pause=True)
        row.status = QUEUE_STATUS_PAUSED
        row.lease_expires_at = None
        run_row = _run_row("wfr-api-4", status="paused")
        _seed(env, row, run_row)
        response = self._post(app, monkeypatch, env, "/wfr-api-4/resume")
        assert response.status_code == 200, response.text
        assert response.json() == {"ok": True, "runId": "wfr-api-4", "status": "queued"}
        assert row.status == QUEUE_STATUS_QUEUED and row.attempt == 2 and row.pause_requested is False
        assert run_row.status == "queued"

    @pytest.mark.parametrize("status", [QUEUE_STATUS_QUEUED, QUEUE_STATUS_LEASED, QUEUE_STATUS_COMPLETED])
    def test_resume_rejects_non_paused_with_409(self, app, env, monkeypatch, status):
        row = _queue_row("wfr-api-5", attempt=1)
        row.status = status
        _seed(env, row, _run_row("wfr-api-5", status=status))
        response = self._post(app, monkeypatch, env, "/wfr-api-5/resume")
        assert response.status_code == 409, response.text
        assert row.status == status and row.attempt == 1

    @pytest.mark.parametrize("path", ["/wfr-missing/pause", "/wfr-missing/resume"])
    def test_unknown_run_is_404(self, app, env, monkeypatch, path):
        response = self._post(app, monkeypatch, env, path)
        assert response.status_code == 404, response.text
        assert response.json()["detail"] == "Workflow run not found", "404 口径对齐运行详情端点"

    def test_other_workspace_run_is_404(self, app, env, monkeypatch):
        row = _queue_row("wfr-other")
        row.workspace_id = "ws-B"
        _seed(env, row)
        response = self._post(app, monkeypatch, env, "/wfr-other/pause")
        assert response.status_code == 404, "跨工作区统一 404（不泄露存在性）"
        assert row.status == QUEUE_STATUS_LEASED

    def test_cancel_falls_back_to_queue_for_runs_owned_by_worker(self, app, env, monkeypatch):
        """跨实例取消：本进程无活动执行时落库——leased 只置标志（cancelling），
        queued 直接终态（cancelled，run 行同步）。"""
        leased = _queue_row("wfr-api-6", owner="wfworker-A")
        leased_run = _run_row("wfr-api-6")
        _seed(env, leased, leased_run)
        response = self._post(app, monkeypatch, env, "/wfr-api-6/cancel")
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "cancelling"
        assert leased.status == QUEUE_STATUS_LEASED and leased.cancel_requested is True

        queued = WorkflowRunQueue(
            id="q-api-7", run_id="wfr-api-7", workspace_id="ws-1", workflow_id="wf-1",
            status=QUEUE_STATUS_QUEUED, fencing_token=0, attempt=0, wake_at=None,
            cancel_requested=False, pause_requested=False, payload={}, last_error="",
            created_at=datetime.now(UTC),
        )
        queued_run = _run_row("wfr-api-7")
        _seed(env, queued, queued_run)
        response = self._post(app, monkeypatch, env, "/wfr-api-7/cancel")
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "cancelled"
        assert queued.status == QUEUE_STATUS_CANCELLED and queued_run.status == "cancelled"

    def test_cancel_without_queue_row_keeps_legacy_409(self, app, env, monkeypatch):
        """无队列记录（inprocess 模式已结束/未知 run）：保持既有 409 口径与文案。"""
        response = self._post(app, monkeypatch, env, "/wfr-unknown/cancel")
        assert response.status_code == 409
        assert response.json()["detail"] == "运行不存在、已结束或不在当前服务进程"

    def test_cancel_rejects_terminal_queue_row_with_409(self, app, env, monkeypatch):
        row = _queue_row("wfr-api-8")
        row.status = QUEUE_STATUS_COMPLETED
        _seed(env, row)
        response = self._post(app, monkeypatch, env, "/wfr-api-8/cancel")
        assert response.status_code == 409

    @pytest.mark.parametrize("path", ["/wfr-any/pause", "/wfr-any/resume", "/wfr-any/cancel"])
    def test_lifecycle_routes_enforce_csrf(self, env, monkeypatch, path):
        """CSRF 与 cancel 路由同款：认证开启且缺 CSRF 头 → 403（不触达会话工厂）。"""
        from app.config import settings

        app = FastAPI()
        app.include_router(workflow_api.router, prefix="/api/v1/workflows")
        app.dependency_overrides[identity.current_workspace_context] = lambda: identity.WorkspaceContext(
            "ws-1", SimpleNamespace(id="u-1"), "owner"
        )
        monkeypatch.setattr(settings, "auth_enabled", True)
        monkeypatch.setattr(workflow_api, "current_workspace_id", lambda: "ws-1")

        def _must_not_open_session():
            raise AssertionError("CSRF 校验先于任何数据库访问")

        monkeypatch.setattr(workflow_api, "session_factory", SimpleNamespace(create_session=_must_not_open_session))
        with TestClient(app) as client:
            response = client.post(f"/api/v1/workflows/runs{path}")
        assert response.status_code == 403, response.text
