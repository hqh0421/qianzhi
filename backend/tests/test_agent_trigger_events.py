"""模块 17 FR-2c/FR-3：站内事件派发与事件类型闭集——离线测试。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.models.agent_trigger import AgentTrigger
from app.services.agent_trigger_event_service import (
    PLATFORM_EVENT_TYPES,
    publish_platform_event,
    validate_event_type,
)
from app.services import agent_trigger_execution_service as trigger_exec


def make_event_trigger(trigger_id: str, workspace_id: str, event_type: str, **over) -> AgentTrigger:
    return AgentTrigger(
        id=trigger_id,
        workspace_id=workspace_id,
        name="事件触发",
        trigger_type="event",
        enabled=over.get("enabled", True),
        status=over.get("status", "active"),
        paused_reason="",
        schedule_type=None,
        interval_minutes=None,
        time_of_day=None,
        weekdays=[],
        timezone="Asia/Shanghai",
        last_error="",
        circuit_last_error="",
        recent_runs=[],
        event_type=event_type,
        event_filter=over.get("event_filter", {}),
        target_type="workflow",
        target_id="wf-1",
        budget={"max_steps": 5, "max_tokens": 1000, "max_duration_seconds": 60, "max_tool_calls": 5},
        min_interval_seconds=0,
        max_concurrency=1,
        idempotency_window_seconds=3600,
        consecutive_failures=0,
        created_by="user-a",
    )


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)


class _FakeSession:
    def __init__(self, store):
        self._store = store

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def execute(self, stmt):
        # 派发查询按语句里的 event_type/workspace 字面值过滤（literal_binds 可编译）
        from sqlalchemy.dialects import postgresql

        try:
            sql = str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
        except Exception:
            sql = str(stmt)
        rows = [v for k, v in self._store.items() if k[0] == AgentTrigger.__name__]
        if "event_type" in sql:
            rows = [r for r in rows if getattr(r, "event_type", None) and r.event_type in sql]
        if "workspace_id" in sql:
            rows = [r for r in rows if getattr(r, "workspace_id", None) and r.workspace_id in sql]
        if "enabled" in sql:
            rows = [r for r in rows if r.enabled is True]
        if "status" in sql:
            rows = [r for r in rows if getattr(r, "status", "") == "active"]
        return _FakeResult(rows)


class _FakeFactory:
    def __init__(self, store):
        self._store = store

    def create_session(self):
        return _FakeSession(self._store)


def test_event_type_closed_set():
    """期一闭集：未知/任意事件类型拒绝（不给任意事件开口子）。"""
    assert "knowledge_base.updated" in PLATFORM_EVENT_TYPES
    for bad in ("email.received", "im.message", "*", "custom.any"):
        with pytest.raises(ValueError, match="期一站内事件类型"):
            validate_event_type(bad)
    for good in PLATFORM_EVENT_TYPES:
        assert validate_event_type(good) == good


def test_publish_routes_to_matching_workspace_and_event_only(monkeypatch):
    store = {
        (AgentTrigger.__name__, "t1"): make_event_trigger("t1", "ws-1", "knowledge_base.updated"),
        (AgentTrigger.__name__, "t2"): make_event_trigger("t2", "ws-2", "knowledge_base.updated"),  # 别的工作区
        (AgentTrigger.__name__, "t3"): make_event_trigger("t3", "ws-1", "knowledge_document.created"),  # 别的事件
        (AgentTrigger.__name__, "t4"): make_event_trigger("t4", "ws-1", "knowledge_base.updated", enabled=False),
    }
    monkeypatch.setattr(trigger_exec, "session_factory", _FakeFactory(store))
    import sys

    monkeypatch.setattr(sys.modules["app.db.session_factory"], "session_factory", _FakeFactory(store))
    fired: list[str] = []

    async def fake_fire(trigger_id, **kwargs):
        fired.append(trigger_id)
        return {"status": "succeeded", "runId": "r"}

    monkeypatch.setattr(trigger_exec, "fire_trigger", fake_fire)

    import asyncio

    fired_count = asyncio.run(
        publish_platform_event("knowledge_base.updated", "ws-1", payload={"resourceId": "kb-1"})
    )
    assert fired_count == 1
    assert fired == ["t1"]


def test_publish_single_trigger_failure_does_not_block_others(monkeypatch):
    store = {
        (AgentTrigger.__name__, "t1"): make_event_trigger("t1", "ws-1", "workflow_run.completed"),
        (AgentTrigger.__name__, "t2"): make_event_trigger("t2", "ws-1", "workflow_run.completed"),
    }
    monkeypatch.setattr(trigger_exec, "session_factory", _FakeFactory(store))
    import sys

    monkeypatch.setattr(sys.modules["app.db.session_factory"], "session_factory", _FakeFactory(store))
    fired: list[str] = []

    async def fake_fire(trigger_id, **kwargs):
        fired.append(trigger_id)
        if trigger_id == "t1":
            raise RuntimeError("boom")
        return {"status": "succeeded", "runId": "r"}

    monkeypatch.setattr(trigger_exec, "fire_trigger", fake_fire)

    import asyncio

    fired_count = asyncio.run(publish_platform_event("workflow_run.completed", "ws-1"))
    assert fired_count == 1
    assert fired == ["t1", "t2"]
