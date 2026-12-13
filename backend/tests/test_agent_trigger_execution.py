"""模块 17 FR-2a/6/7：到期扫描、频率守卫、执行结果回写与熔断——离线测试。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.models.agent_trigger import AgentTrigger, AgentTriggerRun
from app.models.identity import AuditLog
from app.services import agent_trigger_execution_service as trigger_exec
from app.services import workflow_service

VALID_BUDGET = {"max_steps": 3, "max_tokens": 1000, "max_duration_seconds": 60, "max_tool_calls": 5}
NOW = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)


def make_trigger(**over) -> AgentTrigger:
    trigger = AgentTrigger(
        id=over.get("id", "t-1"),
        workspace_id="ws-1",
        name="每日报表",
        trigger_type=over.get("trigger_type", "cron"),
        enabled=over.get("enabled", True),
        status=over.get("status", "active"),
        paused_reason="",
        schedule_type="daily",
        time_of_day="09:00",
        weekdays=[],
        timezone="Asia/Shanghai",
        last_error="",
        circuit_last_error="",
        event_filter=over.get("event_filter", {}),
        input_mapping=over.get("input_mapping", {"prompt": "出日报"}),
        target_type=over.get("target_type", "workflow"),
        target_id=over.get("target_id", "wf-1"),
        budget=over.get("budget", dict(VALID_BUDGET)),
        min_interval_seconds=over.get("min_interval_seconds", 0),
        max_concurrency=over.get("max_concurrency", 1),
        idempotency_window_seconds=3600,
        consecutive_failures=over.get("consecutive_failures", 0),
        next_run_at=over.get("next_run_at"),
        filtered_count=over.get("filtered_count", 0),
        created_by="user-a",
    )
    if "last_run_at" in over:
        trigger.last_run_at = over["last_run_at"]
    return trigger


class _FakeStore(dict):
    pass


class _FakeResult:
    def __init__(self, rows, count=None):
        self._rows = rows
        self._count = count

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)

    def scalar_one(self):
        if self._count is not None:
            return self._count
        return self._rows[0] if self._rows else None


class _FakeSession:
    def __init__(self, store: _FakeStore):
        self._store = store
        self.added: list = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        import uuid as _uuid

        for obj in self.added:
            key_id = getattr(obj, "id", None)
            if key_id is None:  # 依赖 DB 默认 id 的行（如审计）在假库里补配，防同键覆盖
                key_id = str(_uuid.uuid4())
                try:
                    obj.id = key_id
                except Exception:
                    pass
            self._store[(type(obj).__name__, key_id)] = obj
        self.added.clear()

    async def refresh(self, obj):
        return None

    async def get(self, model, pk, **kwargs):
        return self._store.get((model.__name__, pk))

    async def execute(self, stmt):
        # FR-6 并发守卫的 count 查询：按 count_seq 依序出队（触发级→工作区级）。
        # 注意用 "count(" 匹配——filtered_count 列名含 "count" 子串
        if "count(" in str(stmt).lower():
            seq = self._store.get("count_seq", [0])
            value = seq.pop(0) if seq else 0
            return _FakeResult([], count=value)
        return _FakeResult(self._store.get("due_rows", []))


class _FakeFactory:
    def __init__(self, store: _FakeStore):
        self._store = store

    def create_session(self):
        return _FakeSession(self._store)


@pytest.fixture()
def env(monkeypatch):
    store = _FakeStore()
    monkeypatch.setattr(trigger_exec, "session_factory", _FakeFactory(store))
    async def _fake_config(self, workspace_id):
        return None

    monkeypatch.setattr("app.services.model_service.ModelConfigService.get_config", _fake_config)
    return store


def test_fire_skips_inactive_trigger(env):
    store = env
    store[(AgentTrigger.__name__, "t-1")] = make_trigger(enabled=False)
    result = asyncio_run(trigger_exec.fire_trigger("t-1", source="cron"))
    assert result["status"] == "skipped"
    assert result["reason"] == "trigger_inactive"
    assert not any(key[0] == "AgentTriggerRun" for key in store)


def test_fire_rate_limited_by_min_interval(env):
    store = env
    store[(AgentTrigger.__name__, "t-1")] = make_trigger(
        min_interval_seconds=60, last_run_at=NOW - timedelta(seconds=10)
    )
    result = asyncio_run(trigger_exec.fire_trigger("t-1", source="cron", now=NOW))
    assert result == {"status": "skipped", "reason": "rate_limited"}


def asyncio_run(coro):
    import asyncio

    return asyncio.run(coro)


async def _drain_queue(store):
    """03 持久队列适配：投递后手动执行闭环（等同 executor 认领+执行 tick）。

    v3.0 起 fire_trigger 只投递 queued——终态/熔断/审计在认领执行后产生。
    """
    runs = [
        v for k, v in store.items()
        if k[0] == AgentTriggerRun.__name__ and v.status == "queued"
    ]
    for run in runs:
        run.status = "running"
        run.started_at = NOW
        await trigger_exec.execute_claimed_run(run)


def test_fire_workflow_success_resets_failure_counter(env, monkeypatch):
    store = env
    trigger = make_trigger(consecutive_failures=2)
    store[(AgentTrigger.__name__, "t-1")] = trigger

    async def fake_run_workflow(*args, **kwargs):
        return {"id": "wr-1", "status": "completed"}

    monkeypatch.setattr(workflow_service, "run_workflow", fake_run_workflow)
    result = asyncio_run(trigger_exec.fire_trigger("t-1", source="cron", now=NOW))
    asyncio_run(_drain_queue(store))

    assert result["status"] == "queued", "v3.0 队列语义：fire 投递即返回"
    run = store[(AgentTriggerRun.__name__, result["runId"])]
    assert run.status == "succeeded"
    assert run.run_ref_type == "workflow_run"
    assert trigger.consecutive_failures == 0
    assert trigger.last_status == "succeeded"
    assert trigger.recent_runs[0]["runId"] == run.id


def test_fire_exceptions_count_toward_circuit(env, monkeypatch):
    store = env
    store[(AgentTrigger.__name__, "t-1")] = make_trigger(consecutive_failures=2)

    async def fake_run_workflow(*args, **kwargs):
        raise RuntimeError("模型通道超时")

    monkeypatch.setattr(workflow_service, "run_workflow", fake_run_workflow)
    result = asyncio_run(trigger_exec.fire_trigger("t-1", source="cron", now=NOW))
    asyncio_run(_drain_queue(store))

    run = store[(AgentTriggerRun.__name__, result["runId"])]
    assert run.status == "failed"
    trigger = store[(AgentTrigger.__name__, "t-1")]
    assert trigger.status == "circuit_open"  # 2+1=3 达阈值
    assert trigger.enabled is False
    assert trigger.circuit_paused_at is not None
    assert "模型通道超时" in trigger.circuit_last_error
    assert "模型通道超时" in run.terminal_reason
    # FR-7：熔断开闸留审计（owner 通知的期一落点）
    audit_rows = [v for k, v in store.items() if k[0] == AuditLog.__name__]
    assert any(getattr(a, "action", "") == "trigger.circuit_opened" for a in audit_rows)


def test_consecutive_failures_below_threshold_keeps_active(env, monkeypatch):
    store = env
    store[(AgentTrigger.__name__, "t-1")] = make_trigger(consecutive_failures=0)

    async def fake_run_workflow(*args, **kwargs):
        return {"id": "wr-x", "status": "failed"}

    monkeypatch.setattr(workflow_service, "run_workflow", fake_run_workflow)
    result = asyncio_run(trigger_exec.fire_trigger("t-1", source="cron", now=NOW))
    asyncio_run(_drain_queue(store))
    run = store[(AgentTriggerRun.__name__, result["runId"])]
    trigger = store[(AgentTrigger.__name__, "t-1")]
    assert run.status == "failed"
    assert trigger.status == "active"
    assert trigger.enabled is True
    assert trigger.consecutive_failures == 1


def test_run_due_claims_advances_next_run_and_fires_once(env, monkeypatch):
    """cron claim 与投递同事务（03 持久队列）：到期即 queued 落库，不丢触发。"""
    store = env
    trigger = make_trigger(next_run_at=NOW - timedelta(minutes=1))
    store[(AgentTrigger.__name__, "t-1")] = trigger
    store["due_rows"] = [trigger]
    executed: list[str] = []

    async def fake_target(_trigger, _payload):
        executed.append(_trigger.id)
        return {"status": "succeeded", "ref_type": "workflow_run", "ref_id": "wr-1", "error": ""}

    monkeypatch.setattr(trigger_exec, "_execute_target", fake_target)
    count = asyncio_run(trigger_exec.run_due_agent_triggers_once(now=NOW))

    assert count == 1, "到期触发已投递 queued（同事务）"
    runs = [v for k, v in store.items() if k[0] == AgentTriggerRun.__name__]
    assert len(runs) == 1 and runs[0].status == "queued"
    assert executed == [], "投递与执行解耦（执行器认领后才跑）"
    # claim 已推进 next_run_at——同一 tick 内不会重复到期
    assert trigger.next_run_at > NOW


# ── FR-3 先过滤后唤醒 ─────────────────────────────────────────────────


def test_filter_mismatch_discards_without_execution(env, monkeypatch):
    store = env
    store[(AgentTrigger.__name__, "t-1")] = make_trigger(
        trigger_type="event", event_filter={"priority": "high"}
    )

    async def _must_not_execute(*args, **kwargs):
        raise AssertionError("FR-3：过滤不满足时不得执行（0 模型调用）")

    monkeypatch.setattr(trigger_exec, "_execute_target", _must_not_execute)
    result = asyncio_run(
        trigger_exec.fire_trigger(
            "t-1",
            source="event",
            event_type="knowledge_base.updated",
            event_payload={"priority": "low"},
            now=NOW,
        )
    )
    trigger = store[(AgentTrigger.__name__, "t-1")]
    assert result["status"] == "filtered"
    assert result["reason"] == "filter_mismatch:priority"
    assert trigger.filtered_count == 1  # 仅留丢弃计数（验收场景 6）
    assert not [k for k in store if k[0] == AgentTriggerRun.__name__]


def test_filter_list_membership_passes(env, monkeypatch):
    store = env
    store[(AgentTrigger.__name__, "t-1")] = make_trigger(
        trigger_type="event", event_filter={"priority": ["high", "urgent"]}
    )

    async def fake_execute(trigger, event_payload):
        return {"status": "succeeded", "ref_type": "workflow_run", "ref_id": "wr-9", "error": ""}

    monkeypatch.setattr(trigger_exec, "_execute_target", fake_execute)
    result = asyncio_run(
        trigger_exec.fire_trigger(
            "t-1",
            source="event",
            event_type="knowledge_base.updated",
            event_payload={"priority": "urgent"},
            now=NOW,
        )
    )
    assert result["status"] == "queued"
    asyncio_run(_drain_queue(store))
    run = [v for k, v in store.items() if k[0] == AgentTriggerRun.__name__][0]
    assert run.status == "succeeded" and run.run_ref_id == "wr-9"


# ── FR-4 预算触顶（budget_exhausted 不计熔断） ────────────────────────


def test_budget_exhausted_records_reason_without_circuit(env, monkeypatch):
    store = env
    store[(AgentTrigger.__name__, "t-1")] = make_trigger()

    async def fake_execute(trigger, event_payload):
        return {
            "status": "budget_exhausted",
            "ref_type": None,
            "ref_id": None,
            "error": "时长预算耗尽（max_duration_seconds=60）",
        }

    monkeypatch.setattr(trigger_exec, "_execute_target", fake_execute)
    result = asyncio_run(trigger_exec.fire_trigger("t-1", source="cron", now=NOW))
    asyncio_run(_drain_queue(store))
    trigger = store[(AgentTrigger.__name__, "t-1")]
    run = store[(AgentTriggerRun.__name__, result["runId"])]
    assert run.status == "budget_exhausted"
    assert "时长预算耗尽" in run.terminal_reason
    assert trigger.consecutive_failures == 0  # 预算耗尽不是故障，不进熔断
    assert trigger.status == "active"


# ── FR-6 并发与工作区配额 ─────────────────────────────────────────────


def test_concurrency_limit_skips_when_running(env, monkeypatch):
    store = env
    store[(AgentTrigger.__name__, "t-1")] = make_trigger(max_concurrency=1)
    store["count_seq"] = [1]  # 已有 1 个 running → 达到 max_concurrency=1
    result = asyncio_run(trigger_exec.fire_trigger("t-1", source="cron", now=NOW))
    assert result == {"status": "skipped", "reason": "concurrency_limited"}


def test_workspace_quota_limit_skips(env, monkeypatch):
    store = env
    store[(AgentTrigger.__name__, "t-1")] = make_trigger(max_concurrency=5)
    store["count_seq"] = [1, 20]  # 触发级 1<5 通过；工作区级 20 达上限
    result = asyncio_run(trigger_exec.fire_trigger("t-1", source="cron", now=NOW))
    assert result == {"status": "skipped", "reason": "workspace_quota_limited"}


# ── FR-8 审批闸门（常驻不构成免审批） ─────────────────────────────────


def test_agent_path_sends_risk_only_and_clamps_steps(env, monkeypatch):
    store = env
    store[(AgentTrigger.__name__, "t-1")] = make_trigger(
        target_type="agent",
        target_id="agent-1",
        budget={"max_steps": 99, "max_tokens": 1000, "max_duration_seconds": 0, "max_tool_calls": 5},
    )
    captured: dict = {}

    class _FakeRequest:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)
            captured.update(kwargs)

    async def fake_chat(session, request, *, model_config=None, trusted_actor_id=None, **kw):
        return SimpleNamespace(
            status="succeeded", conversation_id="c-9", tool_calls=[1, 2], errors=[], approval_requests=[]
        )

    monkeypatch.setattr("app.schemas.agent_chat.AgentChatRequest", _FakeRequest)
    monkeypatch.setattr("app.services.agent_chat_service.execute_agent_chat", fake_chat)
    result = asyncio_run(trigger_exec.fire_trigger("t-1", source="cron", now=NOW))
    asyncio_run(_drain_queue(store))

    assert result["status"] == "queued"
    assert result["runId"]
    assert captured["max_steps"] == 20  # 99 钳到平台上限
    assert captured["approval_mode"] == "risk_only"  # FR-8：缺省即审批闸门
    run = store[(AgentTriggerRun.__name__, result["runId"])]
    assert run.status == "succeeded"
    assert run.cost.get("tool_calls") == 2


def test_approval_suspension_does_not_trip_circuit(env, monkeypatch):
    store = env
    store[(AgentTrigger.__name__, "t-1")] = make_trigger(target_type="agent", target_id="agent-1")

    class _FakeRequest:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    async def fake_chat(session, request, *, model_config=None, trusted_actor_id=None, **kw):
        return SimpleNamespace(
            status="aborted",
            conversation_id="c-8",
            tool_calls=[],
            errors=[],
            approval_requests=[{"tool": "file_write"}],  # 命中敏感动作挂起
        )

    monkeypatch.setattr("app.schemas.agent_chat.AgentChatRequest", _FakeRequest)
    monkeypatch.setattr("app.services.agent_chat_service.execute_agent_chat", fake_chat)
    result = asyncio_run(trigger_exec.fire_trigger("t-1", source="cron", now=NOW))
    asyncio_run(_drain_queue(store))

    trigger = store[(AgentTrigger.__name__, "t-1")]
    run = store[(AgentTriggerRun.__name__, result["runId"])]
    assert run.status == "waiting_approval"
    assert run.run_ref_id == "c-8", "审批等待释放 worker，接管入口=会话 ID（durable approval）"
    assert "等待人工审批" in run.terminal_reason
    assert trigger.consecutive_failures == 0  # 挂起不计熔断
    assert trigger.status == "active"


# ── FR-10 月度预算阈值审计（80% 预警 / 100% 超限） ─────────────────────


def test_monthly_budget_threshold_audits(env, monkeypatch):
    store = env
    store[(AgentTrigger.__name__, "t-1")] = make_trigger(
        budget={
            "max_steps": 5,
            "max_tokens": 1000,
            "max_duration_seconds": 0,
            "max_tool_calls": 5,
            "monthly_budget_runs": 2,
        },
    )
    # 每次 fire 消耗三个 count 出队：触发级 / 工作区级 / 月度聚合
    store["count_seq"] = [0, 0, 1, 0, 0, 2]

    async def fake_execute(trigger, event_payload):
        return {"status": "succeeded", "ref_type": "workflow_run", "ref_id": "wr", "error": ""}

    monkeypatch.setattr(trigger_exec, "_execute_target", fake_execute)
    asyncio_run(trigger_exec.fire_trigger("t-1", source="cron", now=NOW))
    asyncio_run(_drain_queue(store))
    asyncio_run(trigger_exec.fire_trigger("t-1", source="cron", now=NOW))
    asyncio_run(_drain_queue(store))

    audits = [v for k, v in store.items() if k[0] == AuditLog.__name__]
    levels = sorted(a.metadata_.get("level") for a in audits if a.action == "trigger.budget_threshold")
    assert levels == [80, 100]


# ── FR-11 取消运行 ────────────────────────────────────────────────────


def test_cancel_run_marks_cancelled(env):
    store = env
    run = AgentTriggerRun(
        id="r-live", trigger_id="t-1", workspace_id="ws-1", trigger_type="cron",
        event_summary="", input_snapshot={}, status="running", started_at=NOW,
    )
    store[(AgentTriggerRun.__name__, "r-live")] = run
    result = asyncio_run(trigger_exec.cancel_run("ws-1", "r-live"))
    assert result.status == "cancelled"
    assert result.terminal_reason == "user_cancelled"


def test_cancel_terminal_run_is_noop(env):
    store = env
    run = AgentTriggerRun(
        id="r-done", trigger_id="t-1", workspace_id="ws-1", trigger_type="cron",
        event_summary="", input_snapshot={}, status="succeeded", started_at=NOW,
    )
    store[(AgentTriggerRun.__name__, "r-done")] = run
    result = asyncio_run(trigger_exec.cancel_run("ws-1", "r-done"))
    assert result.status == "succeeded"
