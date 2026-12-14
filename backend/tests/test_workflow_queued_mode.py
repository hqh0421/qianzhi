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

03-5（durable approval：审批等待落库释放，真实引擎 + 计数处理器）：
* AC1 到达审批节点：队列活动租约数 0、无该 run 的执行协程、同工作流并发槽可被其他 run 使用；
* AC2 批准 → 重新入队 → 任一 worker 经 checkpoint 续跑入口续跑至终态，审批前已完成步骤不重跑
  （含「worker/API 重启」演练：进程内状态清零 + 新实例标识重新认领；真·多进程见真 PG 门禁）；
* AC4 到期：tick 到期扫描与认领兜底均收口 expired + 审计；过期审批调用批准端点 410 + 审计；
* 认领兜底：释放窗口内 worker 崩溃、等待中暂停后恢复——不重入引擎；inprocess 审批语义不变。

真 PG 语义（行锁 CAS、NOTIFY commit 后送达、worker 全链路、多进程重启演练）见
evals/upstream_alignment/test_workflow_queue_pg.py；监听器见
tests/test_workflow_queue_notify.py。
"""

from __future__ import annotations

import asyncio
import copy
import json
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import ClassVar
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.api.v1 import identity, workflow_external
from app.api.v1 import workflow as workflow_api
from app.config import settings
from app.core.agent.tools.registry import AgentToolRegistry
from app.core.agent.tools.workflow import register_workflow_tools
from app.core.nodes.base import NodeExecutionResult
from app.core.nodes.handlers._api import ApiNodeHandler
from app.core.nodes.registry import create_default_node_registry
from app.models.workflow_run_queue import (
    QUEUE_STATUS_CANCELLED,
    QUEUE_STATUS_COMPLETED,
    QUEUE_STATUS_EXPIRED,
    QUEUE_STATUS_LEASED,
    QUEUE_STATUS_OUTCOME_UNKNOWN,
    QUEUE_STATUS_PAUSED,
    QUEUE_STATUS_QUEUED,
    WorkflowRunQueue,
)
from app.models.workflow_schedule import WorkflowSchedule
from app.repositories.workflow_run_queue_repository import (
    NOTIFY_CHANNEL,
    OUTCOME_GUARD_KEY,
    OUTCOME_UNKNOWN_OUTPUT,
    QueueRecordMissingError,
    QueueStatusError,
    WorkflowRunQueueRepository,
)
from app.services import workflow_schedule_service as schedules
from app.services import workflow_service, workflow_tool_service
from app.services.model_service import ModelConfigService
from tests.fixtures.workflow_approval_worker import (
    APPROVAL_SNAPSHOT,
    STEPS_AFTER_APPROVAL,
    STEPS_BEFORE_APPROVAL,
    approval_payload,
    recording_registry,
)

_TABLE_MODELS = {
    "workflow_runs": "WorkflowRun",
    "workflow_step_runs": "WorkflowStepRun",
    "workflow_run_queue": "WorkflowRunQueue",
}
#: select 绑定参数中按等值过滤的列（wake_at 的区间条件见 execute 内的专门分支）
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

    #: 本类假会话执行过的 pg_notify 载荷（跨会话汇总：worker 内部会话由测试外创建）
    NOTIFY_LOG: ClassVar[list[dict]] = []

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
        text = str(stmt).lower()
        if "max(" in text:
            return _FakeResult(scalar=max((int(r.fencing_token or 0) for r in rows), default=0))
        if "pg_notify" in text:
            assert params["channel"] == NOTIFY_CHANNEL, "通知必须发到 worker LISTEN 的通道"
            _FakeSession.NOTIFY_LOG.append(json.loads(params["payload"]))
            return _FakeResult([])
        wake_at = next((v for k, v in params.items() if str(k).startswith("wake_at")), None)
        if model == "WorkflowRunQueue" and wake_at is not None:
            # durable wait（03-5）：claim 候选的 wake_at 条件（未到期不认领）与到期巡检候选
            if "wake_at is not null" in text:
                rows = [r for r in rows if r.wake_at is not None and r.wake_at < wake_at]
            elif "wake_at <=" in text:
                rows = [r for r in rows if r.wake_at is None or r.wake_at <= wake_at]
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
    _FakeSession.NOTIFY_LOG.clear()
    return store


@pytest.fixture()
def audit_log(monkeypatch) -> list[dict]:
    """记录审计写入（``append_audit_log`` 的调用面；假会话无 audit_logs 表）。"""
    from app.services import identity_service

    entries: list[dict] = []

    async def _record(session, *, workspace_id, actor_id, action, resource_type, resource_id=None, metadata=None):
        entries.append(
            {
                "workspaceId": workspace_id, "actorId": actor_id, "action": action,
                "resourceType": resource_type, "resourceId": resource_id, "metadata": metadata or {},
            }
        )

    monkeypatch.setattr(identity_service, "append_audit_log", _record)
    return entries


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


# ── 03-5 durable approval：审批等待落库释放（真实引擎 + 计数处理器）──────────────────

_PLAIN_SNAPSHOT = {
    "id": "wf-plain",
    "name": "PlainRun",
    "nodes": [
        {"id": "p_start", "type": "start", "title": "开始", "config": {}, "enabled": True},
        {"id": "p_a", "type": "template", "title": "A", "config": {"template": "plain-done"}, "enabled": True},
        {"id": "p_end", "type": "end", "title": "结束", "config": {"outputs": []}, "enabled": True},
    ],
    "edges": [
        {"id": "pe1", "source": "p_start", "target": "p_a"},
        {"id": "pe2", "source": "p_a", "target": "p_end"},
    ],
    "settings": {},
}


def _snapshot_with_second_approval() -> dict:
    """在审批快照的 step_c 与 end 之间再加一个审批节点（同一 run 两次审批）。"""
    snapshot = json.loads(json.dumps(APPROVAL_SNAPSHOT))
    second = json.loads(json.dumps(APPROVAL_SNAPSHOT["nodes"][2]))
    second["id"] = "review2"
    second["title"] = "二次确认"
    second["config"] = {"title": "确认归档", "message": "确认后归档结果。"}
    snapshot["nodes"].insert(4, second)
    snapshot["edges"] = [edge for edge in snapshot["edges"] if edge["id"] != "e4"] + [
        {"id": "e5", "source": "step_c", "target": "review2"},
        {"id": "e6", "source": "review2", "target": "end"},
    ]
    return snapshot


def _queued_row(run_id: str, *, payload: dict, workflow_id: str = "wf-approval") -> WorkflowRunQueue:
    """尚未认领的排队行（入队后的形态）。"""
    return WorkflowRunQueue(
        id=f"q-{run_id}", run_id=run_id, workspace_id="ws-1", workflow_id=workflow_id,
        status=QUEUE_STATUS_QUEUED, lease_owner=None, lease_expires_at=None,
        fencing_token=0, attempt=0, wake_at=None, cancel_requested=False, pause_requested=False,
        payload=payload, last_error="", created_at=datetime.now(UTC),
    )


def _notifies() -> list[dict]:
    return list(_FakeSession.NOTIFY_LOG)


async def _park_at_approval(
    monkeypatch, store, run_id, *, log: dict, instance: str = "wfworker-A", snapshot: dict | None = None
):
    """实例 ``instance`` 认领并执行到审批节点（落库释放）；返回（队列行, run 行）。"""
    payload = approval_payload()
    if snapshot is not None:
        payload["workflowSnapshot"] = snapshot
    monkeypatch.setattr(workflow_service, "create_default_node_registry", lambda: recording_registry(log))
    queue_row = _queue_row(run_id, owner=instance, payload=payload)
    run_row = _run_row(run_id)
    _seed(store, queue_row, run_row)
    worker = _worker(monkeypatch, store, instance=instance)
    await worker._execute_claimed(run_id, "ws-1", dict(queue_row.payload), workflow_id="wf-approval")
    return queue_row, run_row


async def _approve(store, run_id, approval_id, *, decision: str = "approve") -> dict:
    """API 进程语义：独立会话受理审批（HTTP 与审计在端点外层）。"""
    async with _FakeFactory(store).create_session() as api_session:
        result = await workflow_service.resume_workflow_run(
            session=api_session, run_id=run_id, workspace_id="ws-1", actor_user_id="u-1",
            approval_id=approval_id, decision=decision,
        )
        await api_session.commit()
    return result


async def _claim_as(store, run_id: str, instance: str):
    async with _FakeFactory(store).create_session() as session:
        claimed = await WorkflowRunQueueRepository(session).claim(lease_owner=instance, now=datetime.now(UTC))
    return [row for row in claimed if row.run_id == run_id]


def _rewind_deadline(run_row, queue_row) -> None:
    """模拟时间越过审批截止：run 行截止时间与队列唤醒点（同源）一起拨到过去。"""
    deadline = datetime.now(UTC) - timedelta(seconds=1)
    run_row.approval_expires_at = deadline
    queue_row.wake_at = deadline


def _simulate_restart() -> None:
    """模拟 worker / API 进程重启：进程内状态清零（队列行与 run 行 = 共享的 DB，不受影响）。"""
    workflow_service._ACTIVE_RUN_SNAPSHOTS.clear()
    workflow_service._ACTIVE_RUN_TASKS.clear()
    workflow_service._workflow_active_run_counts.clear()


def _step_shape(steps) -> list[tuple[str, str]]:
    return [(step["nodeId"], step["status"]) for step in steps]


class TestDurableApprovalRelease:
    """03-5 AC1★：执行到审批节点即落库释放——队列活动租约数 0、无该 run 的执行协程、并发槽可被其他 run 使用。"""

    async def test_run_parks_at_approval_node_and_releases_worker(self, env, monkeypatch):
        store = env
        log: dict = {}
        queue_row, run_row = await _park_at_approval(monkeypatch, store, "wfr-ap-1", log=log)

        assert log["started"] == STEPS_BEFORE_APPROVAL, "审批节点之前执行到 step_a；未获批准的审批节点不执行"
        assert queue_row.status == QUEUE_STATUS_QUEUED, "不记 completed：运行尚未终态，批准后由 worker 续跑"
        assert queue_row.lease_owner is None and queue_row.lease_expires_at is None
        assert _active_leases(store) == 0, "到达审批节点后队列活动租约数为 0"
        # 唤醒点 = 审批截止时间（run 行 approval_expires_at，同源）
        assert queue_row.wake_at == run_row.approval_expires_at
        assert queue_row.wake_at > datetime.now(UTC) + timedelta(minutes=14), "截止时间沿用引擎缺省 15 分钟"
        baseline = queue_row.payload["resume"]
        assert baseline["approvalId"] == run_row.approval_id
        assert baseline["nextIndex"] == 2, "续跑基准指向审批节点（下一步状态）"
        assert [step["nodeId"] for step in baseline["steps"]] == STEPS_BEFORE_APPROVAL
        assert baseline["workflow"]["id"] == "wf-approval", "流程定义随基准保存"
        assert "approvedApprovalId" not in queue_row.payload
        assert run_row.status == "waiting_approval" and run_row.approval_status == "pending"
        assert [step["nodeId"] for step in run_row.steps] == STEPS_BEFORE_APPROVAL
        # 无该 run 的执行协程：引擎的活动运行登记清空、同工作流并发槽释放
        assert workflow_service._ACTIVE_RUN_TASKS == {} and workflow_service._ACTIVE_RUN_SNAPSHOTS == {}
        assert workflow_service._workflow_active_run_counts == {}
        assert [(n["event"], n["status"]) for n in _notifies()] == [("waiting_approval", QUEUE_STATUS_QUEUED)]

    async def test_parked_run_frees_worker_slot_for_other_runs(self, env, monkeypatch):
        """并发槽可被其他 run 使用：worker 并发上限 1 时，停在审批节点的 run 释放后，同批认领的
        另一 run 立即接棒执行至终态（等待若占用槽位，本 tick 永不结束）。"""
        store = env
        log: dict = {}
        monkeypatch.setattr(workflow_service, "create_default_node_registry", lambda: recording_registry(log))
        parked = _queued_row("wfr-slot-a", payload=approval_payload())
        _seed(store, parked, _run_row("wfr-slot-a"))
        plain_payload = {"inputText": "hi", "workflowId": "wf-plain", "workflowSnapshot": _PLAIN_SNAPSHOT}
        plain = _queued_row("wfr-slot-b", payload=plain_payload, workflow_id="wf-plain")
        _seed(store, plain, _run_row("wfr-slot-b"))
        worker = _worker(monkeypatch, store, instance="wfworker-A")
        monkeypatch.setattr(worker, "_CONCURRENCY", 1)

        claimed = await asyncio.wait_for(worker.run_worker_tick(), timeout=5)
        assert claimed == 2
        assert parked.status == QUEUE_STATUS_QUEUED and parked.wake_at is not None, "停在审批节点：落库等待"
        assert plain.status == QUEUE_STATUS_COMPLETED and plain.lease_owner is None
        assert store[("WorkflowRun", "wfr-slot-b")].status == "succeeded", "另一个 run 用释放出的槽位跑至终态"
        assert log["started"][: len(STEPS_BEFORE_APPROVAL)] == STEPS_BEFORE_APPROVAL
        assert log["started"][len(STEPS_BEFORE_APPROVAL):] == ["p_start", "p_a", "p_end"]
        assert _active_leases(store) == 0 and workflow_service._workflow_active_run_counts == {}


class TestDurableApprovalResume:
    """03-5 AC2★：批准 → 重新入队 → 任一 worker 经 checkpoint 续跑入口续跑至终态；审批前已完成步骤不重跑。"""

    async def test_approval_requeues_and_worker_resumes_to_terminal_without_rerun(self, env, monkeypatch, audit_log):
        store = env
        log: dict = {}
        queue_row, run_row = await _park_at_approval(monkeypatch, store, "wfr-ap-2", log=log)
        approval_id = run_row.approval_id

        result = await _approve(store, "wfr-ap-2", approval_id)
        assert result["status"] == QUEUE_STATUS_QUEUED and result["approvalStatus"] == "approved"
        assert queue_row.status == QUEUE_STATUS_QUEUED and queue_row.wake_at is None, "批准：清唤醒点，立即可认领"
        assert queue_row.payload["approvedApprovalId"] == approval_id and queue_row.attempt == 2
        assert run_row.status == QUEUE_STATUS_QUEUED and run_row.approval_status == "approved"
        assert _notifies()[-1]["event"] == "approval_approved", "批准即通知（唤醒空闲 worker 立即认领）"

        claimed = await _claim_as(store, "wfr-ap-2", "wfworker-A")
        assert len(claimed) == 1 and claimed[0].fencing_token == 2, "续跑是一次新的认领（令牌单调）"
        worker = _worker(monkeypatch, store, instance="wfworker-A")
        await worker._execute_claimed("wfr-ap-2", "ws-1", dict(claimed[0].payload), workflow_id="wf-approval")

        # 审批前已完成步骤不重跑，审批节点获批后继续
        assert log["started"] == STEPS_BEFORE_APPROVAL + STEPS_AFTER_APPROVAL
        assert queue_row.status == QUEUE_STATUS_COMPLETED and queue_row.lease_owner is None
        assert run_row.status == "succeeded" and run_row.approval_status == "approved"
        expected = [(node, "succeeded") for node in STEPS_BEFORE_APPROVAL + STEPS_AFTER_APPROVAL]
        assert _step_shape(run_row.steps) == expected
        assert audit_log == [], "批准受理的审计在 API 层；worker 续跑不产生审计事件"

        # 等价性：durable 续跑的最终输出与步骤序列 = inprocess 审批续跑（既有语义）
        monkeypatch.setattr(ModelConfigService, "get_config", _no_model_config)
        direct_session = _FakeFactory(store).create_session()
        direct = await workflow_service.run_workflow(
            "wf-approval", "hello", workspace_id="ws-1", session=direct_session,
            workflow_snapshot=APPROVAL_SNAPSHOT, run_id="wfr-direct",
        )
        assert direct["status"] == "waiting_approval"
        direct_resumed = await workflow_service.resume_workflow_run(
            session=direct_session, run_id="wfr-direct", workspace_id="ws-1", actor_user_id="u-1",
            approval_id=direct["approvalId"], decision="approve",
        )
        assert run_row.output == direct_resumed["output"]
        assert _step_shape(run_row.steps) == _step_shape(direct_resumed["steps"])

    async def test_approval_survives_worker_and_api_restart(self, env, monkeypatch):
        """AC2★〔演练·离线〕：worker 在落库释放后退出、API 进程重启——批准与续跑只依赖 DB 状态。
        模拟重启 = 进程内状态清零 + worker 以新实例标识重新认领；真·多进程见真 PG 门禁。"""
        store = env
        log: dict = {}
        queue_row, run_row = await _park_at_approval(
            monkeypatch, store, "wfr-restart", log=log, instance="wfworker-A"
        )
        approval_id = run_row.approval_id
        _simulate_restart()

        # API 进程重启后受理批准：全新会话，本进程没有该 run 的任何内存状态
        result = await _approve(store, "wfr-restart", approval_id)
        assert result["status"] == QUEUE_STATUS_QUEUED
        _simulate_restart()

        # worker 重启：新实例标识认领续跑
        claimed = await _claim_as(store, "wfr-restart", "wfworker-B")
        assert len(claimed) == 1 and claimed[0].lease_owner == "wfworker-B" and claimed[0].fencing_token == 2
        worker_b = _worker(monkeypatch, store, instance="wfworker-B")
        await worker_b._execute_claimed("wfr-restart", "ws-1", dict(claimed[0].payload), workflow_id="wf-approval")

        assert log["started"] == STEPS_BEFORE_APPROVAL + STEPS_AFTER_APPROVAL, "重启后续跑至终态，审批前步骤不重跑"
        assert queue_row.status == QUEUE_STATUS_COMPLETED and run_row.status == "succeeded"
        assert run_row.output, "续跑结果经引擎尾部持久化回落 run 行"

    async def test_second_approval_node_parks_again_with_fresh_approval(self, env, monkeypatch):
        """同一 run 的第二个审批节点：再次落库释放，上一轮批准凭证出队，新审批需再次批准。"""
        store = env
        log: dict = {}
        snapshot = _snapshot_with_second_approval()
        queue_row, run_row = await _park_at_approval(monkeypatch, store, "wfr-twice", log=log, snapshot=snapshot)
        first_approval = run_row.approval_id

        await _approve(store, "wfr-twice", first_approval)
        claimed = await _claim_as(store, "wfr-twice", "wfworker-A")
        worker = _worker(monkeypatch, store, instance="wfworker-A")
        await worker._execute_claimed("wfr-twice", "ws-1", dict(claimed[0].payload), workflow_id="wf-approval")

        assert log["started"] == ["start", "step_a", "review", "step_c"], "第一个审批获批后继续到第二个审批节点"
        assert queue_row.status == QUEUE_STATUS_QUEUED and queue_row.wake_at is not None
        assert run_row.status == "waiting_approval" and run_row.approval_id != first_approval
        assert "approvedApprovalId" not in queue_row.payload, "上一轮批准凭证出队：新等待尚未被批准"
        assert queue_row.payload["resume"]["approvalId"] == run_row.approval_id

        with pytest.raises(ValueError, match="不匹配"):
            await _approve(store, "wfr-twice", first_approval)
        await _approve(store, "wfr-twice", run_row.approval_id)
        claimed = await _claim_as(store, "wfr-twice", "wfworker-A")
        await worker._execute_claimed("wfr-twice", "ws-1", dict(claimed[0].payload), workflow_id="wf-approval")
        assert log["started"] == ["start", "step_a", "review", "step_c", "review2", "end"]
        assert queue_row.status == QUEUE_STATUS_COMPLETED and run_row.status == "succeeded"


class TestDurableApprovalExpiryAndRecovery:
    """03-5 AC4 与认领兜底：到期过期（tick 扫描 / 认领先于扫描）、释放窗口内 worker 崩溃、
    等待中暂停后恢复——都不重入引擎；取消与 fencing 语义对齐 03-4。"""

    async def test_worker_tick_sweeps_expired_wait_to_expired_terminal(self, env, monkeypatch, audit_log):
        store = env
        log: dict = {}
        due_row, due_run = await _park_at_approval(monkeypatch, store, "wfr-due", log=log)
        _rewind_deadline(due_run, due_row)
        future_row, future_run = await _park_at_approval(monkeypatch, store, "wfr-future", log=log)
        log.clear()  # 只观察 tick 之后的引擎执行
        _FakeSession.NOTIFY_LOG.clear()
        worker = _worker(monkeypatch, store, instance="wfworker-B")

        assert await worker.run_worker_tick() == 0, "到期行被扫描收口，无可认领行"
        assert due_row.status == QUEUE_STATUS_EXPIRED and due_row.wake_at is None and due_row.lease_owner is None
        assert "approval timed out" in due_row.last_error
        assert due_run.status == "expired" and due_run.approval_status == "expired", "过期审批的 run 为 expired"
        assert future_row.status == QUEUE_STATUS_QUEUED and future_row.wake_at is not None, "未到期的等待行不动"
        assert future_run.status == "waiting_approval"
        assert not log.get("started"), "到期收口不重入引擎"
        assert [entry["action"] for entry in audit_log] == ["workflow.run_approval_expired"]
        assert audit_log[0]["metadata"]["approvalId"] == due_run.approval_id
        assert audit_log[0]["resourceId"] == "wfr-due"
        assert _notifies()[-1]["event"] == "approval_expired"
        assert _active_leases(store) == 0

    async def test_expired_wait_claimed_before_sweep_expires_without_reexecution(self, env, monkeypatch, audit_log):
        """认领兜底：到期行在扫描之前因 wake_at 已到被认领——本次认领直接收口 expired，不重入引擎。"""
        store = env
        log: dict = {}
        queue_row, run_row = await _park_at_approval(monkeypatch, store, "wfr-late", log=log)
        _rewind_deadline(run_row, queue_row)
        log.clear()

        claimed = await _claim_as(store, "wfr-late", "wfworker-B")
        assert len(claimed) == 1 and claimed[0].fencing_token == 2
        worker_b = _worker(monkeypatch, store, instance="wfworker-B")
        await worker_b._execute_claimed("wfr-late", "ws-1", dict(claimed[0].payload), workflow_id="wf-approval")

        assert not log.get("started"), "过期等待行不得重入引擎（否则会生成新审批、无限续期）"
        assert queue_row.status == QUEUE_STATUS_EXPIRED and queue_row.lease_owner is None
        assert run_row.status == "expired" and run_row.approval_status == "expired"
        assert [entry["action"] for entry in audit_log] == ["workflow.run_approval_expired"]

    async def test_claim_rebuilds_release_when_worker_died_before_releasing(self, env, monkeypatch):
        """释放窗口内 worker 崩溃（引擎已提交 waiting_approval，释放未落库）：租约回收后被重新认领，
        按 run 行重建释放，不重跑审批前步骤。"""
        store = env
        log: dict = {}
        queue_row, run_row = await _park_at_approval(monkeypatch, store, "wfr-crash", log=log)
        # 回放崩溃窗口：队列行仍是已失联 worker 的租约，等待未落库
        queue_row.status = QUEUE_STATUS_LEASED
        queue_row.lease_owner = "wfworker-dead"
        queue_row.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        queue_row.wake_at = None
        queue_row.payload.pop("resume")
        log.clear()
        async with _FakeFactory(store).create_session() as session_b:
            repo_b = WorkflowRunQueueRepository(session_b)
            await repo_b.requeue_on_lease_expiry("wfr-crash", workspace_id="ws-1", reason="lease expired")
            claimed = [
                row for row in await repo_b.claim(lease_owner="wfworker-B", now=datetime.now(UTC))
                if row.run_id == "wfr-crash"
            ]
        assert len(claimed) == 1 and "resume" not in claimed[0].payload
        worker_b = _worker(monkeypatch, store, instance="wfworker-B")
        await worker_b._execute_claimed("wfr-crash", "ws-1", dict(claimed[0].payload), workflow_id="wf-approval")

        assert not log.get("started")
        assert queue_row.status == QUEUE_STATUS_QUEUED and queue_row.lease_owner is None
        assert queue_row.wake_at == run_row.approval_expires_at
        assert queue_row.payload["resume"]["approvalId"] == run_row.approval_id
        assert run_row.status == "waiting_approval"

    async def test_wait_is_restored_after_pause_and_resume(self, env, monkeypatch):
        """等待中被暂停再恢复：恢复后的认领不重入引擎，等待按原截止时间重建。"""
        store = env
        log: dict = {}
        queue_row, run_row = await _park_at_approval(monkeypatch, store, "wfr-pause-wait", log=log)
        async with _FakeFactory(store).create_session() as api_session:
            await workflow_service.request_workflow_run_pause(
                session=api_session, run_id="wfr-pause-wait", workspace_id="ws-1"
            )
            await api_session.commit()
        assert queue_row.status == QUEUE_STATUS_PAUSED and run_row.status == "paused"
        async with _FakeFactory(store).create_session() as api_session:
            await workflow_service.request_workflow_run_resume(
                session=api_session, run_id="wfr-pause-wait", workspace_id="ws-1"
            )
            await api_session.commit()
        assert queue_row.status == QUEUE_STATUS_QUEUED and queue_row.wake_at is None
        log.clear()

        claimed = await _claim_as(store, "wfr-pause-wait", "wfworker-B")
        worker_b = _worker(monkeypatch, store, instance="wfworker-B")
        await worker_b._execute_claimed(
            "wfr-pause-wait", "ws-1", dict(claimed[0].payload), workflow_id="wf-approval"
        )

        assert not log.get("started")
        assert queue_row.status == QUEUE_STATUS_QUEUED and queue_row.wake_at == run_row.approval_expires_at
        assert run_row.status == "waiting_approval", "等待重新落定：审批可照常受理"

    async def test_reject_closes_queue_wait_and_fails_run(self, env, monkeypatch):
        store = env
        log: dict = {}
        queue_row, run_row = await _park_at_approval(monkeypatch, store, "wfr-reject", log=log)
        _FakeSession.NOTIFY_LOG.clear()

        result = await _approve(store, "wfr-reject", run_row.approval_id, decision="reject")
        assert result["status"] == "failed" and result["approvalStatus"] == "rejected", "拒绝语义与 inprocess 一致"
        assert queue_row.status == QUEUE_STATUS_CANCELLED and queue_row.wake_at is None
        assert run_row.status == "failed" and run_row.approval_status == "rejected"
        assert await _claim_as(store, "wfr-reject", "wfworker-B") == [], "拒绝后不再有 worker 认领续跑"
        assert _notifies()[-1]["event"] == "approval_rejected"

    async def test_stale_worker_release_rejected_by_fencing(self, env, monkeypatch):
        """令牌被抢占的旧 worker 释放审批等待被拒——不释放新持有者的租约、不写续跑基准。"""
        store = env
        log: dict = {}
        monkeypatch.setattr(workflow_service, "create_default_node_registry", lambda: recording_registry(log))
        queue_row = _queue_row("wfr-fence", owner="wfworker-A", token=1, payload=approval_payload())
        _seed(store, queue_row, _run_row("wfr-fence"))
        worker = _worker(monkeypatch, store, instance="wfworker-A")
        rejections: list[str] = []
        original_set_wake_at = WorkflowRunQueueRepository.set_wake_at

        async def _recording_set_wake_at(self, *args, **kwargs):
            try:
                return await original_set_wake_at(self, *args, **kwargs)
            except QueueStatusError as exc:
                rejections.append(str(exc))
                raise

        monkeypatch.setattr(WorkflowRunQueueRepository, "set_wake_at", _recording_set_wake_at)
        original_finalize = worker._finalize

        async def _preempt_then_finalize(session, repo, claim, outcome, **kwargs):
            queue_row.fencing_token = 2  # 租约过期后 w-B 重新认领：令牌 1 → 2，持有者易主
            queue_row.lease_owner = "wfworker-B"
            await original_finalize(session, repo, claim, outcome, **kwargs)

        monkeypatch.setattr(worker, "_finalize", _preempt_then_finalize)
        await worker._execute_claimed("wfr-fence", "ws-1", dict(queue_row.payload), workflow_id="wf-approval")

        assert len(rejections) == 1 and "fencing" in rejections[0]
        assert queue_row.status == QUEUE_STATUS_LEASED and queue_row.lease_owner == "wfworker-B"
        assert queue_row.fencing_token == 2 and queue_row.wake_at is None
        assert "resume" not in queue_row.payload

    async def test_cancel_in_wait_window_supersedes(self, env, monkeypatch):
        """收口窗口内到达的取消：终态盖过审批等待（与暂停收口同款判定序）。"""
        store = env
        log: dict = {}
        monkeypatch.setattr(workflow_service, "create_default_node_registry", lambda: recording_registry(log))
        queue_row = _queue_row("wfr-cancel-wait", owner="wfworker-A", payload=approval_payload())
        run_row = _run_row("wfr-cancel-wait")
        _seed(store, queue_row, run_row)
        worker = _worker(monkeypatch, store, instance="wfworker-A")
        original_finalize = worker._finalize

        async def _cancel_then_finalize(session, repo, claim, outcome, **kwargs):
            queue_row.cancel_requested = True  # 取消在「引擎落库之后、收口之前」到达
            await original_finalize(session, repo, claim, outcome, **kwargs)

        monkeypatch.setattr(worker, "_finalize", _cancel_then_finalize)
        await worker._execute_claimed("wfr-cancel-wait", "ws-1", dict(queue_row.payload), workflow_id="wf-approval")
        assert queue_row.status == QUEUE_STATUS_CANCELLED and queue_row.wake_at is None
        assert run_row.status == "cancelled"


class TestApprovalRoutes:
    """03-5 API：POST /runs/{id}/approval——队列持有的运行只改调度态（不在 API 进程执行）；
    过期 → 410 + 审计（leased 释放窗口 → 409 可重试）；inprocess 运行（无队列行）保持既有进程内续跑语义。"""

    @pytest.fixture()
    def app(self, monkeypatch, env):
        app = FastAPI()
        app.include_router(workflow_api.router, prefix="/api/v1/workflows")
        context = identity.WorkspaceContext("ws-1", SimpleNamespace(id="u-1"), "owner")
        app.dependency_overrides[identity.current_workspace_context] = lambda: context
        app.dependency_overrides[identity.require_csrf_token] = lambda: None
        monkeypatch.setattr(workflow_api, "current_workspace_id", lambda: "ws-1")
        monkeypatch.setattr(workflow_api, "session_factory", _FakeFactory(env))
        return app

    def _resolve(self, app, run_id, approval_id, decision="approve"):
        with TestClient(app) as client:
            return client.post(
                f"/api/v1/workflows/runs/{run_id}/approval", json={"approvalId": approval_id, "decision": decision}
            )

    def test_approve_on_parked_run_requeues_for_worker_and_audits(self, app, env, monkeypatch, audit_log):
        log: dict = {}
        queue_row, run_row = asyncio.run(_park_at_approval(monkeypatch, env, "wfr-api-ap", log=log))

        response = self._resolve(app, "wfr-api-ap", run_row.approval_id)
        assert response.status_code == 200, response.text
        run = response.json()["run"]
        assert run["status"] == QUEUE_STATUS_QUEUED and run["approvalStatus"] == "approved"
        assert run["approvalId"] == run_row.approval_id
        assert queue_row.wake_at is None and queue_row.payload["approvedApprovalId"] == run_row.approval_id
        assert log["started"] == STEPS_BEFORE_APPROVAL, "API 进程不执行工作流：续跑由 worker 认领完成"
        assert [(entry["action"], entry["metadata"]["decision"]) for entry in audit_log] == [
            ("workflow.run_approval_resolved", "approve")
        ]

    def test_reject_on_parked_run_fails_run_and_closes_queue(self, app, env, monkeypatch, audit_log):
        log: dict = {}
        queue_row, run_row = asyncio.run(_park_at_approval(monkeypatch, env, "wfr-api-rj", log=log))

        response = self._resolve(app, "wfr-api-rj", run_row.approval_id, decision="reject")
        assert response.status_code == 200, response.text
        assert response.json()["run"]["status"] == "failed"
        assert run_row.status == "failed" and run_row.approval_status == "rejected"
        assert queue_row.status == QUEUE_STATUS_CANCELLED
        assert [(entry["action"], entry["metadata"]["decision"]) for entry in audit_log] == [
            ("workflow.run_approval_resolved", "reject")
        ]

    def test_approve_on_expired_run_is_410_and_audited(self, app, env, monkeypatch, audit_log):
        """AC4〔集成〕：到期扫描后 run 为 expired；再调用批准端点被拒（410，不可重试）并留审计。"""
        log: dict = {}
        queue_row, run_row = asyncio.run(_park_at_approval(monkeypatch, env, "wfr-api-exp", log=log))
        _rewind_deadline(run_row, queue_row)
        worker = _worker(monkeypatch, env, instance="wfworker-B")
        assert asyncio.run(worker.run_worker_tick()) == 0
        assert queue_row.status == QUEUE_STATUS_EXPIRED and run_row.status == "expired"

        response = self._resolve(app, "wfr-api-exp", run_row.approval_id)
        assert response.status_code == 410, response.text
        assert "过期" in response.json()["detail"]
        assert queue_row.status == QUEUE_STATUS_EXPIRED, "被拒的批准不重新入队"
        denied = [entry for entry in audit_log if entry["action"] == "workflow.run_approval_denied"]
        assert len(denied) == 1 and denied[0]["metadata"]["reason"] == "approval_expired"
        assert denied[0]["metadata"]["approvalId"] == run_row.approval_id
        assert denied[0]["resourceId"] == "wfr-api-exp"

    def test_approve_after_deadline_before_sweep_expires_lazily_and_is_denied(self, app, env, monkeypatch, audit_log):
        """到期未及扫描的窗口内来批：先按队列口径过期收口（队列行 + run 行 + 过期审计），再 410 + 拒绝审计。"""
        log: dict = {}
        queue_row, run_row = asyncio.run(_park_at_approval(monkeypatch, env, "wfr-api-lazy", log=log))
        _rewind_deadline(run_row, queue_row)

        response = self._resolve(app, "wfr-api-lazy", run_row.approval_id)
        assert response.status_code == 410, response.text
        assert queue_row.status == QUEUE_STATUS_EXPIRED and queue_row.wake_at is None
        assert run_row.status == "expired" and run_row.approval_status == "expired"
        assert [entry["action"] for entry in audit_log] == [
            "workflow.run_approval_expired", "workflow.run_approval_denied"
        ]
        assert audit_log[0]["metadata"]["channel"] == "api"

    def test_approve_while_worker_holds_lease_is_409_not_executed_in_api(self, app, env, monkeypatch, audit_log):
        """释放窗口（引擎已落 waiting_approval、worker 尚未收口）：运行归队列所有——409 稍后重试，
        绝不在 API 进程内续跑。"""
        run_row = _run_row("wfr-api-win", status="waiting_approval")
        run_row.approval_id, run_row.approval_status, run_row.approval_key = "wa-win", "pending", "k" * 64
        run_row.approval_expires_at = datetime.now(UTC) + timedelta(minutes=15)
        _seed(env, _queue_row("wfr-api-win", owner="wfworker-A"), run_row)
        executed: list[str] = []

        async def _must_not_run(*args, **kwargs):
            executed.append("ran")

        monkeypatch.setattr(workflow_service, "run_workflow", _must_not_run)

        response = self._resolve(app, "wfr-api-win", "wa-win")
        assert response.status_code == 409, response.text
        assert "稍后重试" in response.json()["detail"]
        assert executed == [] and audit_log == []
        assert run_row.status == "waiting_approval" and run_row.approval_status == "pending"

    def test_inprocess_run_without_queue_row_resumes_in_api_process(self, app, env, monkeypatch, audit_log):
        """inprocess 模式零改动：无队列行的运行，批准后在 API 进程内续跑并同步返回终态。"""
        run_row = _run_row("wfr-inproc", status="waiting_approval")
        run_row.approval_id, run_row.approval_status, run_row.approval_key = "wa-in", "pending", "k" * 64
        run_row.approval_expires_at = datetime.now(UTC) + timedelta(minutes=15)
        run_row.checkpoint = {"runId": "wfr-inproc", "approvalId": "wa-in", "approvalKey": "k" * 64, "nextIndex": 1}
        env[("WorkflowRun", "wfr-inproc")] = run_row
        captured: dict = {}

        async def _inprocess_run(workflow_id, input_text, **kwargs):
            captured.update(kwargs)
            return {"id": "wfr-inproc", "status": "succeeded", "approvalStatus": "approved"}

        monkeypatch.setattr(workflow_service, "run_workflow", _inprocess_run)
        monkeypatch.setattr(ModelConfigService, "get_config", _no_model_config)

        response = self._resolve(app, "wfr-inproc", "wa-in")
        assert response.status_code == 200, response.text
        assert response.json()["run"]["status"] == "succeeded"
        assert captured["resume_checkpoint"]["approvalId"] == "wa-in" and captured["approved_approval_id"] == "wa-in"
        assert [entry["action"] for entry in audit_log] == ["workflow.run_approval_resolved"]


def _due_schedule(now, schedule_id="report"):
    return WorkflowSchedule(
        id=schedule_id, workflow_id="wf-plain", workspace_id="ws-1", created_by="u-1",
        enabled=True, schedule_type="interval", interval_minutes=15, timezone="UTC",
        next_run_at=now, inputs={"region": "east"}, recent_runs=[],
    )


def _scheduler_sessions(monkeypatch, store, *rows):
    scan = _FakeSession(store)
    scan.execute = AsyncMock(return_value=SimpleNamespace(scalars=lambda: [r.id for r in rows]))
    transactions = []
    for row in rows:
        session = _FakeSession(store)
        session.scalar = AsyncMock(return_value=row)
        transactions.append(session)
    factory = SimpleNamespace(create_session=Mock(side_effect=[scan, *transactions]))
    monkeypatch.setattr(schedules, "session_factory", factory)
    return transactions


class TestQueuedTriggerSurfaces:
    @pytest.mark.parametrize("surface", ["schedule", "workflow_tool"])
    async def test_admission_to_worker_terminal(self, env, monkeypatch, surface):
        """03-6: actual scheduler/tool, repos, worker and engine; only the database is simulated."""
        monkeypatch.setattr(settings, "workflow_execution_mode", "queued")
        lookup = AsyncMock(return_value=_PLAIN_SNAPSHOT)
        monkeypatch.setattr(workflow_service, "get_workflow_db", lookup)
        now = datetime.now(UTC)
        if surface == "schedule":
            row = _due_schedule(now)
            (txn,) = _scheduler_sessions(monkeypatch, env, row)
            assert await schedules.run_due_schedules_once(now) == 1
            assert txn.committed == 1 and txn.rollbacks == 0
            assert lookup.await_args.args[0] is txn
            assert row.next_run_at == now + timedelta(minutes=15)
            assert row.last_status == "queued"
            run_id = row.last_run_id
        else:
            registry = AgentToolRegistry()
            register_workflow_tools(registry)
            result = await registry.execute(
                "run_workflow",
                {"workflow_id": "wf-plain", "inputText": "a" * 5000},
                runtime_context={"workspace_id": "ws-1", "actor_user_id": "u-1"},
            )
            assert result.ok and result.data["status"] == "queued"
            assert not result.data["completed"] and "output" not in result.data
            run_id = result.data["runId"]
        assert lookup.await_args.kwargs == {"tenant_id": "ws-1"}
        run = env[("WorkflowRun", run_id)]
        assert run.status == "queued" and not run.steps
        assert run.actor_user_id == "u-1" and run.invocation_source == surface
        (queue,) = [v for k, v in env.items() if k[0] == "WorkflowRunQueue"]
        assert queue.run_id == run_id and queue.status == QUEUE_STATUS_QUEUED
        assert queue.payload["actorUserId"] == "u-1" and queue.payload["invocationSource"] == surface
        if surface == "schedule":
            assert queue.payload["inputVariables"] == {"region": "east"}
        else:
            assert queue.payload["inputText"] == "a" * 5000
        # The fake flush does not materialize the ORM's database defaults.
        queue.attempt = queue.fencing_token = 0
        queue.cancel_requested = queue.pause_requested = False
        worker = _worker(monkeypatch, env)
        assert await _claim_as(env, run_id, worker.INSTANCE_ID) == [queue]
        await worker._execute_claimed(run_id, "ws-1", dict(queue.payload), workflow_id="wf-plain")
        assert queue.status == QUEUE_STATUS_COMPLETED and _active_leases(env) == 0
        assert run.status == "succeeded" and [s["nodeId"] for s in run.steps] == ["p_start", "p_a", "p_end"]

    async def test_lock_recheck_and_failed_admission_do_not_skip_other_schedules(self, env, monkeypatch):
        monkeypatch.setattr(settings, "workflow_execution_mode", "queued")
        now = datetime.now(UTC)
        first, second, third = [_due_schedule(now, name) for name in ("locked", "failed", "ok")]
        locked, failed, ok = _scheduler_sessions(monkeypatch, env, first, second, third)
        locked.scalar.return_value = None
        submit = AsyncMock(side_effect=[RuntimeError("admission unavailable"), {"id": "new", "status": "queued"}])
        monkeypatch.setattr(workflow_service, "enqueue_workflow_run", submit)
        assert await schedules.run_due_schedules_once(now) == 1
        sql = str(locked.scalar.await_args.args[0].compile(dialect=postgresql.dialect()))
        assert "FOR UPDATE SKIP LOCKED" in sql and "next_run_at <=" in sql and "enabled IS true" in sql
        assert locked.committed == failed.committed == 0 and failed.rollbacks == 1
        assert ok.committed == 1 and third.last_run_id == "new"
        assert [call.kwargs["transaction"] for call in submit.await_args_list] == [failed, ok]
        # After a rollback, a new scheduler tick sees the original due time.
        retry = _due_schedule(now, "failed")
        _scheduler_sessions(monkeypatch, env, retry)
        submit.side_effect = None
        submit.return_value = {"id": "retry", "status": "queued"}
        assert await schedules.run_due_schedules_once(now + timedelta(seconds=10)) == 1
        assert submit.await_args.kwargs["run_id"] == submit.await_args_list[0].kwargs["run_id"]
        assert submit.await_args.kwargs["run_id"] != submit.await_args_list[1].kwargs["run_id"]

    async def test_schedule_view_uses_scoped_worker_status_not_submission_status(self, env, monkeypatch):
        from app.api.v1 import workflow_schedule as api

        row = _due_schedule(datetime.now(UTC))
        row.last_run_id, row.last_status = "new", "queued"
        row.recent_runs = [{"runId": "new", "status": "queued"}, {"runId": "old", "status": "queued"}]
        session = _FakeSession(env)
        session.execute = AsyncMock(side_effect=[
            SimpleNamespace(scalars=lambda: [row]),
            SimpleNamespace(all=lambda: [("new", "failed"), ("old", "succeeded")]),
        ])
        monkeypatch.setattr(api, "session_factory", SimpleNamespace(create_session=lambda: session))
        monkeypatch.setattr(api, "current_workspace_id", lambda: "ws-1")
        (summary,) = (await api.list_schedules("wf-plain"))["schedules"]
        assert summary["lastStatus"] == "failed"
        assert [item["status"] for item in summary["recentRuns"]] == ["failed", "succeeded"]
        assert row.recent_runs[0]["status"] == "queued"  # No write on GET.
        query = session.execute.await_args.args[0]
        assert {"ws-1", "wf-plain", "schedule"} <= {v for v in query.compile().params.values() if isinstance(v, str)}

    async def test_agent_admission_rejects_missing_workflow_and_does_not_fall_back(self, env, monkeypatch):
        monkeypatch.setattr(settings, "workflow_execution_mode", "queued")
        monkeypatch.setattr(workflow_service, "get_workflow_db", AsyncMock(return_value=None))
        inline = AsyncMock()
        monkeypatch.setattr(workflow_service, "run_workflow", inline)
        registry = AgentToolRegistry()
        register_workflow_tools(registry)
        result = await registry.execute("run_workflow", {"workflow_id": "wf-plain", "workspaceId": "ws-1"})
        assert not result.ok and not env
        inline.assert_not_awaited()

    async def test_agent_inprocess_still_returns_actual_output(self, env, monkeypatch):
        monkeypatch.setattr(settings, "workflow_execution_mode", "inprocess")
        inline = AsyncMock(return_value={"status": "succeeded", "output": "done"})
        monkeypatch.setattr(workflow_service, "run_workflow", inline)
        registry = AgentToolRegistry()
        register_workflow_tools(registry)
        result = await registry.execute("run_workflow", {"workflow_id": "wf-plain", "workspaceId": "ws-1"})
        assert result.ok and result.data["output"] == "done" and not env
        inline.assert_awaited_once()

    async def test_agent_rejects_oversize_before_enqueue_instead_of_truncating(self, env, monkeypatch):
        monkeypatch.setattr(settings, "workflow_execution_mode", "queued")
        registry = AgentToolRegistry()
        register_workflow_tools(registry)
        result = await registry.execute(
            "run_workflow", {"workflow_id": "wf-plain", "workspaceId": "ws-1", "inputText": "a" * 5001}
        )
        assert not result.ok and "5000" in result.summary and not env

    async def test_inprocess_schedule_still_runs_inline(self, env, monkeypatch):
        monkeypatch.setattr(settings, "workflow_execution_mode", "inprocess")
        now = datetime.now(UTC)
        row = _due_schedule(now)
        scan, txn = _FakeSession(env), _FakeSession(env)
        scan.execute = AsyncMock(return_value=SimpleNamespace(scalars=lambda: [row]))
        txn.get = AsyncMock(return_value=row)
        factory = SimpleNamespace(create_session=Mock(side_effect=[scan, txn]))
        monkeypatch.setattr(schedules, "session_factory", factory)
        monkeypatch.setattr(ModelConfigService, "get_config", AsyncMock(return_value=None))
        inline = AsyncMock(return_value={"id": "inline", "status": "succeeded"})
        monkeypatch.setattr(workflow_service, "run_workflow", inline)
        assert await schedules.run_due_schedules_once(now) == 1
        inline.assert_awaited_once()
        assert row.last_run_id == "inline" and row.last_status == "succeeded" and not env


def _publication(snapshot=None):
    snapshot = snapshot or {
        "id": "wf-pub",
        "name": "Published",
        "nodes": [
            {"id": "start", "type": "start", "title": "start", "enabled": True,
             "config": {"variables": [{"id": "topic", "type": "paragraph", "required": True}]}},
            {"id": "hook", "type": "webhook", "title": "hook", "enabled": True, "config": {}},
            {"id": "end", "type": "end", "title": "end", "enabled": True,
             "config": {"outputs": [{"variable": "answer", "value": "{{start.topic}}"}]}},
        ],
        "edges": [{"id": "e1", "source": "start", "target": "end"},
                  {"id": "e2", "source": "hook", "target": "end"}],
        "settings": {},
    }
    revision = SimpleNamespace(
        id="rev-pub", workflow_snapshot=snapshot,
        source_workflow_hash=workflow_service.workflow_definition_hash(snapshot),
        input_schema=workflow_tool_service.compile_workflow_tool_contract(snapshot)["inputSchema"],
    )
    return SimpleNamespace(
        id="app-pub", active_revision_id=revision.id, workspace_id="ws-1", revisions=[revision],
        tool_key="pub", source_workflow_id=snapshot["id"], display_name="Demo", description="test",
    )


def _published_setup(monkeypatch, env, tool):
    monkeypatch.setattr(settings, "workflow_execution_mode", "queued")
    monkeypatch.setattr(settings, "workflow_published_wait_seconds", 3)
    monkeypatch.setattr(workflow_tool_service, "session_factory", _FakeFactory(env))
    session = _FakeSession(env)
    session.scalar = AsyncMock(return_value=tool)
    monkeypatch.setattr(workflow_external, "session_factory", SimpleNamespace(create_session=lambda: session))
    monkeypatch.setattr(
        workflow_external.WorkflowToolApiKeyService, "resolve",
        AsyncMock(return_value=(SimpleNamespace(id="key-id"), tool)),
    )
    monkeypatch.setattr(workflow_external, "append_audit_log", AsyncMock())
    monkeypatch.setattr(ModelConfigService, "get_default_config", AsyncMock(return_value=None))
    return session


async def _post_webhook(query):
    app = FastAPI()
    app.include_router(workflow_external.router, prefix="/api/v1/external")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        return await client.post(
            "/api/v1/external/workflow-apps/app-pub/webhook",
            json={"topic": query, "__invocation_source": "ignored", "actor_user_id": "ignored"},
            headers={"x-api-key": "test-only"},
        )


async def _finish_publication(monkeypatch, env, queue):
    queue.attempt = queue.fencing_token = 0
    queue.cancel_requested = queue.pause_requested = False
    worker = _worker(monkeypatch, env)
    assert await _claim_as(env, queue.run_id, worker.INSTANCE_ID) == [queue]
    await worker._execute_claimed(queue.run_id, "ws-1", dict(queue.payload), workflow_id=queue.workflow_id)


class TestPublishedQueue:
    @pytest.mark.parametrize("surface", ["workflow_tool", "webhook"])
    async def test_published_entry_waits_for_selected_revision_output(self, env, monkeypatch, surface):
        tool = _publication()
        session = _published_setup(monkeypatch, env, tool)
        query = "a" * 5001
        if surface == "webhook":
            call = asyncio.create_task(_post_webhook(query))
        else:
            tool.active_revision_id = "newer-revision"
            definition = workflow_tool_service.WorkflowToolService(session).build_tool_definition(
                tool, revision_id="rev-pub"
            )
            registry = AgentToolRegistry()
            registry.register(definition)
            call = asyncio.create_task(registry.execute(definition.name, {"topic": query}, session))
        await _wait_until(lambda: call.done() or any(k[0] == "WorkflowRunQueue" for k in env))
        if call.done():
            pytest.fail(f"Returned before worker execution: {call.result()}")
        (queue,) = [v for k, v in env.items() if k[0] == "WorkflowRunQueue"]
        assert queue.payload["publishedRevisionId"] == "rev-pub"
        assert queue.payload["invocationSource"] == surface and queue.payload["actorUserId"] is None
        assert queue.payload["inputVariables"] == {"topic": query}
        assert session.committed == (1 if surface == "webhook" else 0)
        run = env[("WorkflowRun", queue.run_id)]
        assert run.workflow_hash == tool.revisions[0].source_workflow_hash
        tool.revisions[0].workflow_snapshot["nodes"].clear()
        assert queue.payload["workflowSnapshot"]["nodes"]
        real_run = workflow_service.run_workflow

        async def invoke(*args, **kwargs):
            assert args[1] == json.dumps({"topic": query})
            assert workflow_tool_service._workflow_call_chain.get() == ("wf-pub",)
            return await real_run(*args, **kwargs)

        monkeypatch.setattr(workflow_service, "run_workflow", invoke)
        await _finish_publication(monkeypatch, env, queue)
        result = await call
        assert run.status == "succeeded", run.output
        if surface == "webhook":
            assert result.status_code == 200, result.text
            data = result.json()
            audits = workflow_external.append_audit_log.await_args_list
            assert [a.kwargs["action"] for a in audits] == [
                "workflow.app_webhook_queued", "workflow.app_webhook_called"
            ]
            assert all(a.kwargs["metadata"]["runId"] == queue.run_id for a in audits)
        else:
            assert result.ok and session.committed == 0
            data = result.data
        assert data["revisionId"] == "rev-pub" and data["runId"] == queue.run_id
        assert data["outputs"]["answer"] == query
        assert _active_leases(env) == 0 and queue.status == QUEUE_STATUS_COMPLETED
        ModelConfigService.get_default_config.assert_awaited_once_with("llm", "ws-1")

    async def test_webhook_timeout_returns_202_without_replay_or_output(self, env, monkeypatch):
        _published_setup(monkeypatch, env, _publication())
        monkeypatch.setattr(settings, "workflow_published_wait_seconds", 0.02)
        inline = AsyncMock()
        monkeypatch.setattr(workflow_service, "run_workflow", inline)
        response = await _post_webhook("request")
        assert response.status_code == 202
        data = response.json()
        assert data["pending"] and data["waitTimedOut"] and "outputs" not in data
        (queue,) = [v for k, v in env.items() if k[0] == "WorkflowRunQueue"]
        assert data["runId"] == queue.run_id and queue.status == QUEUE_STATUS_QUEUED
        inline.assert_not_awaited()

    async def test_approval_returns_pending_not_output_or_failure(self, env, monkeypatch):
        tool = _publication(APPROVAL_SNAPSHOT)
        session = _published_setup(monkeypatch, env, tool)
        definition = workflow_tool_service.WorkflowToolService(session).build_tool_definition(tool)
        call = asyncio.create_task(definition.executor({}, session))
        await _wait_until(lambda: call.done() or any(k[0] == "WorkflowRunQueue" for k in env))
        (queue,) = [v for k, v in env.items() if k[0] == "WorkflowRunQueue"]
        await _finish_publication(monkeypatch, env, queue)
        result = await call
        assert not result.ok and result.data["pending"] and not result.data["waitTimedOut"]
        assert result.data["status"] == "waiting_approval" and "outputs" not in result.data
        assert queue.wake_at is not None and _active_leases(env) == 0
        run = env[("WorkflowRun", queue.run_id)]
        await _approve(env, queue.run_id, run.approval_id, decision="reject")
        outcome = await workflow_tool_service._await_published_run(
            run_id=queue.run_id, workspace_id="ws-1", workflow_id=queue.workflow_id
        )
        assert outcome["status"] == "failed" and not outcome.get("pending")
        assert queue.status == QUEUE_STATUS_CANCELLED

    async def test_model_failure_never_downgrades_to_inline_or_mock(self, env, monkeypatch):
        tool = _publication()
        session = _published_setup(monkeypatch, env, tool)
        ModelConfigService.get_default_config.side_effect = RuntimeError("config unavailable")
        monkeypatch.setattr(workflow_service, "run_workflow", AsyncMock())
        definition = workflow_tool_service.WorkflowToolService(session).build_tool_definition(tool)
        call = asyncio.create_task(definition.executor({"topic": "test"}, session))
        await _wait_until(lambda: call.done() or any(k[0] == "WorkflowRunQueue" for k in env))
        (queue,) = [v for k, v in env.items() if k[0] == "WorkflowRunQueue"]
        await _finish_publication(monkeypatch, env, queue)
        result = await call
        assert not result.ok and result.data["status"] == "failed"
        workflow_service.run_workflow.assert_not_awaited()

    async def test_nested_tool_does_not_reserve_second_worker_and_cycles_stop(self, env, monkeypatch):
        tool = _publication()
        session = _published_setup(monkeypatch, env, tool)
        definition = workflow_tool_service.WorkflowToolService(session).build_tool_definition(tool)
        chain = workflow_tool_service._workflow_call_chain

        async def run_nested(*args, **kwargs):
            assert chain.get() == ("parent", "wf-pub")
            cycle = await definition.executor({}, session)
            assert not cycle.ok and cycle.errors == ["parent", "wf-pub", "wf-pub"]
            return {"id": "nested", "status": "succeeded", "output": "ok"}

        monkeypatch.setattr(workflow_service, "run_workflow", run_nested)
        token = chain.set(("parent",))
        try:
            result = await definition.executor({"topic": "value"}, session)
            assert result.ok and chain.get() == ("parent",) and not env
        finally:
            chain.reset(token)

    async def test_post_admission_audit_failure_does_not_invite_resubmission(self, env, monkeypatch):
        session = _published_setup(monkeypatch, env, _publication())
        monkeypatch.setattr(settings, "workflow_published_wait_seconds", 0.02)
        workflow_external.append_audit_log.side_effect = [None, RuntimeError("audit unavailable")]
        response = await _post_webhook("already admitted")
        assert response.status_code == 202 and session.committed == 1
        admission = workflow_external.append_audit_log.await_args_list[0]
        assert response.json()["runId"] == admission.kwargs["metadata"]["runId"]
        assert session.rollbacks == 1

    async def test_invalid_snapshot_does_not_run_the_current_draft(self, env, monkeypatch):
        tool = _publication()
        session = _published_setup(monkeypatch, env, tool)
        tool.revisions[0].workflow_snapshot["name"] = "altered"
        definition = workflow_tool_service.WorkflowToolService(session).build_tool_definition(tool)
        with pytest.raises(ValueError, match="snapshot"):
            await definition.executor({"topic": "test"}, session)
        assert not env


def _synthetic_http_run(store: dict, *, method: str = "POST"):
    snapshot = copy.deepcopy(_SNAPSHOT)
    node = next(node for node in snapshot["nodes"] if node["id"] == "step_a")
    node["type"] = "api"
    node["config"] = {
        "method": method, "url": "https://fixture.invalid/write",
        "retryCount": 3, "retries": 3, "retryNonIdempotent": True, "retryDelayMs": 0,
    }
    payload = {"inputText": "fixture", "workflowId": "wf-resume", "workflowSnapshot": snapshot}
    row = _queue_row("wfr-http-fixture", owner="wfworker-A", payload=payload)
    run = _run_row(row.run_id)
    _seed(store, row, run)
    return row, run


class TestQueuedHttpOutcomeUnknown:
    async def test_expiry_quarantines_inflight_write_and_discards_late_result(self, env, monkeypatch):
        row, run = _synthetic_http_run(env)
        worker = _worker(monkeypatch, env, instance="wfworker-A")
        monkeypatch.setattr(workflow_service, "_workflow_action_approval", AsyncMock(return_value=None))
        calls = []
        entered = asyncio.Event()
        unblock = asyncio.Event()

        async def fixture(*args):
            # Only the existing handler is exercised, not its real transport.
            assert row.payload.get(OUTCOME_GUARD_KEY) is True
            assert args[-1].disallow_http_replay
            calls.append("synthetic write applied")
            entered.set()
            await unblock.wait()
            return NodeExecutionResult(status="succeeded", output="late receipt")

        monkeypatch.setattr(ApiNodeHandler, "_do_request", fixture)
        work = asyncio.create_task(worker._execute_claimed(
            row.run_id, "ws-1", dict(row.payload), workflow_id="wf-resume", expected_fence=1
        ))
        try:
            await asyncio.wait_for(entered.wait(), timeout=2)
            row.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            session = _FakeFactory(env).create_session()
            repo = WorkflowRunQueueRepository(session)
            assert await repo.requeue_on_lease_expiry(row.run_id, workspace_id="another") is None
            assert await repo.requeue_on_lease_expiry(row.run_id, workspace_id="ws-1") is row
            assert await repo.claim(lease_owner="wfworker-B") == []
            assert row.status == run.status == QUEUE_STATUS_OUTCOME_UNKNOWN
            assert row.lease_owner is None and row.lease_expires_at is None
            assert run.output == OUTCOME_UNKNOWN_OUTPUT
            with pytest.raises(QueueStatusError):
                await repo.resume(row.run_id, workspace_id="ws-1")
            with pytest.raises(ValueError, match="结果未知"):
                await workflow_service.retry_workflow_run(
                    session=session, run_id=row.run_id, workspace_id="ws-1", actor_user_id="u-1"
                )
        finally:
            unblock.set()
            await asyncio.wait_for(work, timeout=4)
        assert calls == ["synthetic write applied"]
        assert run.status == QUEUE_STATUS_OUTCOME_UNKNOWN
        assert "late receipt" not in run.output and "fixture.invalid" not in run.output
        monkeypatch.setattr(workflow_tool_service, "session_factory", _FakeFactory(env))
        view = await workflow_tool_service._await_published_run(
            run_id=row.run_id, workspace_id="ws-1", workflow_id=run.workflow_id
        )
        assert view == {"id": row.run_id, "status": QUEUE_STATUS_OUTCOME_UNKNOWN, "pending": True}

    async def test_uncertain_http_error_is_not_retried_by_handler_or_engine(self, env, monkeypatch):
        row, run = _synthetic_http_run(env, method="PUT")
        worker = _worker(monkeypatch, env, instance="wfworker-A")
        monkeypatch.setattr(workflow_service, "_workflow_action_approval", AsyncMock(return_value=None))
        calls = []

        async def fixture(*args):
            calls.append("sent")
            raise httpx.ReadTimeout("synthetic receipt was lost")

        monkeypatch.setattr(ApiNodeHandler, "_do_request", fixture)
        await worker._execute_claimed(
            row.run_id, "ws-1", dict(row.payload), workflow_id="wf-resume", expected_fence=1
        )
        assert calls == ["sent"]
        assert row.status == run.status == QUEUE_STATUS_OUTCOME_UNKNOWN
        assert run.output == OUTCOME_UNKNOWN_OUTPUT

    async def test_stale_fence_and_wrong_tenant_cannot_mark_dispatch(self, env, monkeypatch):
        row, _ = _synthetic_http_run(env)
        worker = _worker(monkeypatch, env, instance="wfworker-A")
        transport = AsyncMock()
        monkeypatch.setattr(ApiNodeHandler, "_do_request", transport)
        repo = WorkflowRunQueueRepository(_FakeFactory(env).create_session())
        with pytest.raises(QueueRecordMissingError):
            await repo.mark_http_write_dispatch(
                row.run_id, workspace_id="another", lease_owner="wfworker-A", fencing_token=1
            )
        row.fencing_token = 2
        with pytest.raises(QueueStatusError):
            await repo.mark_http_write_dispatch(
                row.run_id, workspace_id="ws-1", lease_owner="wfworker-A", fencing_token=1
            )
        await worker._execute_claimed(
            row.run_id, "ws-1", dict(row.payload), workflow_id="wf-resume", expected_fence=1
        )
        row.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        with pytest.raises(QueueStatusError):
            await repo.mark_http_write_dispatch(
                row.run_id, workspace_id="ws-1", lease_owner="wfworker-A", fencing_token=2
            )
        assert OUTCOME_GUARD_KEY not in row.payload
        transport.assert_not_called()

    async def test_successful_http_write_completes_but_get_does_not_set_guard(self, env, monkeypatch):
        worker = _worker(monkeypatch, env, instance="wfworker-A")
        monkeypatch.setattr(workflow_service, "_workflow_action_approval", AsyncMock(return_value=None))
        seen = []

        async def fixture(*args):
            seen.append(args[-1].disallow_http_replay)
            return NodeExecutionResult(status="succeeded", output="synthetic success", outputs={"result": "ok"})

        monkeypatch.setattr(ApiNodeHandler, "_do_request", fixture)
        for method, expected in (("POST", True), ("GET", False)):
            row, run = _synthetic_http_run(env, method=method)
            await worker._execute_claimed(
                row.run_id, "ws-1", dict(row.payload), workflow_id="wf-resume", expected_fence=1
            )
            assert row.status == QUEUE_STATUS_COMPLETED and run.status == "succeeded"
            assert bool(row.payload.get(OUTCOME_GUARD_KEY)) is expected
        assert seen == [True, False]

    async def test_guarded_redirect_is_not_followed(self, env, monkeypatch):
        row, run = _synthetic_http_run(env)
        worker = _worker(monkeypatch, env, instance="wfworker-A")
        monkeypatch.setattr(workflow_service, "_workflow_action_approval", AsyncMock(return_value=None))
        requests = []
        http_client = httpx.AsyncClient

        def transport(request):
            requests.append(request.url.path)
            return httpx.Response(307, headers={"location": "/would-duplicate"})

        def with_fixture_transport(**options):
            return http_client(transport=httpx.MockTransport(transport), **options)

        monkeypatch.setattr(httpx, "AsyncClient", with_fixture_transport)
        await worker._execute_claimed(
            row.run_id, "ws-1", dict(row.payload), workflow_id="wf-resume", expected_fence=1
        )
        assert requests == ["/write"]
        assert row.status == run.status == QUEUE_STATUS_OUTCOME_UNKNOWN
