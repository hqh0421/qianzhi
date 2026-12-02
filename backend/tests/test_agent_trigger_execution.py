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
        event_filter={},
        input_mapping=over.get("input_mapping", {"prompt": "出日报"}),
        target_type=over.get("target_type", "workflow"),
        target_id=over.get("target_id", "wf-1"),
        budget=dict(VALID_BUDGET),
        min_interval_seconds=over.get("min_interval_seconds", 0),
        max_concurrency=1,
        idempotency_window_seconds=3600,
        consecutive_failures=over.get("consecutive_failures", 0),
        next_run_at=over.get("next_run_at"),
        created_by="user-a",
    )
    if "last_run_at" in over:
        trigger.last_run_at = over["last_run_at"]
    return trigger


class _FakeStore(dict):
    pass


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)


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
        for obj in self.added:
            self._store[(type(obj).__name__, getattr(obj, "id", "?"))] = obj
        self.added.clear()

    async def refresh(self, obj):
        return None

    async def get(self, model, pk):
        return self._store.get((model.__name__, pk))

    async def execute(self, _stmt):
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


def test_fire_workflow_success_resets_failure_counter(env, monkeypatch):
    store = env
    trigger = make_trigger(consecutive_failures=2)
    store[(AgentTrigger.__name__, "t-1")] = trigger

    async def fake_run_workflow(*args, **kwargs):
        return {"id": "wr-1", "status": "completed"}

    monkeypatch.setattr(workflow_service, "run_workflow", fake_run_workflow)
    result = asyncio_run(trigger_exec.fire_trigger("t-1", source="cron", now=NOW))

    assert result["status"] == "succeeded"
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

    assert result["status"] == "failed"
    trigger = store[(AgentTrigger.__name__, "t-1")]
    assert trigger.status == "circuit_open"  # 2+1=3 达阈值
    assert trigger.enabled is False
    assert trigger.circuit_paused_at is not None
    assert "模型通道超时" in trigger.circuit_last_error
    run = store[(AgentTriggerRun.__name__, result["runId"])]
    assert run.status == "failed"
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
    trigger = store[(AgentTrigger.__name__, "t-1")]
    assert result["status"] == "failed"
    assert trigger.status == "active"
    assert trigger.enabled is True
    assert trigger.consecutive_failures == 1


def test_run_due_claims_advances_next_run_and_fires_once(env, monkeypatch):
    store = env
    trigger = make_trigger(next_run_at=NOW - timedelta(minutes=1))
    store[(AgentTrigger.__name__, "t-1")] = trigger
    store["due_rows"] = [trigger]
    fired: list[str] = []

    async def fake_fire(trigger_id, *, source, event_type=None, event_summary="", event_payload=None, now=None):
        fired.append(trigger_id)
        return {"status": "succeeded", "runId": "r1"}

    monkeypatch.setattr(trigger_exec, "fire_trigger", fake_fire)
    count = asyncio_run(trigger_exec.run_due_agent_triggers_once(now=NOW))

    assert count == 1
    assert fired == ["t-1"]
    # claim 已推进 next_run_at——同一 tick 内不会重复到期
    assert trigger.next_run_at > NOW
