from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql

from app.api.v1 import agent as agent_api
from app.core.agent.framework import AgentExecutionContext, NativeAgentEvent
from app.services.agent_event_store import (
    PostgresAgentEventStore,
    prune_expired_agent_events,
    replay_agent_events,
)


class WriteSession:
    def __init__(self):
        self.statements = []
        self.commits = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False

    async def execute(self, statement):
        self.statements.append(statement)
        return SimpleNamespace(rowcount=0)

    async def commit(self):
        self.commits += 1


@pytest.mark.asyncio
async def test_postgres_store_binds_workspace_conversation_actor_and_sequence():
    session = WriteSession()
    store = PostgresAgentEventStore(lambda: session)
    event = NativeAgentEvent(
        type="run",
        phase="started",
        status="running",
        run_id="run1",
        sequence=1,
        detail={"prompt": {"content_hash": "abc", "chars": 3}},
    )
    await store.append(
        event,
        context=AgentExecutionContext(workspace_id="w1", conversation_id="c1", actor_user_id="u1"),
        thread_id="thread-hash",
    )
    params = session.statements[0].compile().params
    assert (params["workspace_id"], params["conversation_id"], params["actor_user_id"]) == ("w1", "c1", "u1")
    assert (params["run_id"], params["sequence"], params["thread_id"]) == ("run1", 1, "thread-hash")
    assert "ON CONFLICT (run_id, sequence) DO NOTHING" in str(session.statements[0])
    assert session.commits == 1


@pytest.mark.asyncio
async def test_postgres_store_drops_raw_or_secret_event_detail():
    session = WriteSession()
    store = PostgresAgentEventStore(lambda: session)
    event = NativeAgentEvent(
        type="tool",
        phase="completed",
        status="succeeded",
        run_id="run1",
        sequence=2,
        detail={"call_id": "call1", "ok": True, "content": "private", "approval_key": "secret"},
    )
    await store.append(
        event,
        context=AgentExecutionContext(workspace_id="w1", conversation_id="c1", actor_user_id="u1"),
        thread_id="thread-hash",
    )
    assert session.statements[0].compile().params["detail"] == {"call_id": "call1", "ok": True}


@pytest.mark.asyncio
async def test_postgres_store_keeps_safe_deadline_terminal_metadata() -> None:
    session = WriteSession()
    store = PostgresAgentEventStore(lambda: session)
    event = NativeAgentEvent(
        type="run",
        phase="completed",
        status="aborted",
        run_id="run-deadline",
        sequence=4,
        detail={"deadline_ms": 600000, "reason": "deadline_exceeded", "secret": "drop-me"},
    )

    await store.append(
        event,
        context=AgentExecutionContext(workspace_id="w1", conversation_id="c1", actor_user_id="u1"),
        thread_id="thread-hash",
    )

    assert session.statements[0].compile().params["detail"] == {
        "deadline_ms": 600000,
        "reason": "deadline_exceeded",
    }


@pytest.mark.asyncio
async def test_postgres_store_keeps_cache_metrics_with_unknown_rate() -> None:
    """缓存三元组必须原样落库，包括 ``cache_hit_rate=None``。

    这些字段曾在白名单外被静默丢弃，导致「供应商没上报」与「白名单漏字段」
    在库里表现一致（都是空 detail），灰度 2026-11-12 因此误判。
    """
    session = WriteSession()
    store = PostgresAgentEventStore(lambda: session)
    event = NativeAgentEvent(
        type="run",
        phase="completed",
        status="succeeded",
        run_id="run-cache",
        sequence=5,
        detail={
            "cache_read_tokens": 0,
            "cache_hit_rate": None,
            "cache_usage_reported": False,
            "environment": {"tokens": 1},
        },
    )

    await store.append(
        event,
        context=AgentExecutionContext(workspace_id="w1", conversation_id="c1", actor_user_id="u1"),
        thread_id="thread-hash",
    )

    detail = session.statements[0].compile().params["detail"]
    assert detail["cache_read_tokens"] == 0
    assert detail["cache_hit_rate"] is None
    assert detail["cache_usage_reported"] is False
    assert detail["environment"] == {"tokens": 1}


@pytest.mark.asyncio
async def test_postgres_store_rejects_unbound_context():
    store = PostgresAgentEventStore(lambda: WriteSession())
    event = NativeAgentEvent(type="run", phase="started", status="running", run_id="r", sequence=1)
    with pytest.raises(PermissionError, match="workspace"):
        await store.append(event, context=AgentExecutionContext(workspace_id="w"), thread_id="t")


@pytest.mark.asyncio
async def test_retention_is_bounded_and_uses_skip_locked():
    session = WriteSession()
    session.execute = _capturing_execute(session, rowcount=17)
    deleted = await prune_expired_agent_events(
        lambda: session,
        retention_days=30,
        batch_size=5000,
        now=datetime(2026, 9, 6, tzinfo=timezone.utc),
    )
    statement = session.statements[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    rendered = str(compiled)
    params = compiled.params
    assert deleted == 17
    assert session.commits == 1
    assert "DELETE FROM agent_run_events" in rendered
    assert "FOR UPDATE" in rendered and "SKIP LOCKED" in rendered
    assert 5000 in params.values()
    assert datetime(2026, 8, 7, tzinfo=timezone.utc) in params.values()


def _capturing_execute(session, *, rowcount):
    async def execute(statement):
        session.statements.append(statement)
        return SimpleNamespace(rowcount=rowcount)

    return execute


class ScalarRows:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class ReadSession:
    def __init__(self, conversation, rows):
        self.conversation = conversation
        self.rows = rows
        self.statement = None

    async def scalar(self, statement):
        self.lookup = statement
        return self.conversation

    async def execute(self, statement):
        self.statement = statement
        return ScalarRows(self.rows)


@pytest.mark.asyncio
async def test_replay_is_workspace_scoped_ordered_and_cursor_paginated():
    rows = [SimpleNamespace(id=value) for value in (11, 12, 13)]
    session = ReadSession("c1", rows)
    page, cursor, has_more = await replay_agent_events(
        session,
        workspace_id="w1",
        conversation_id="c1",
        after_id=7,
        limit=2,
    )
    assert [row.id for row in page] == [11, 12]
    assert cursor == 12
    assert has_more is True
    lookup_params = session.lookup.compile().params
    event_params = session.statement.compile().params
    assert "w1" in lookup_params.values() and "c1" in lookup_params.values()
    assert "w1" in event_params.values() and "c1" in event_params.values() and 7 in event_params.values()
    assert "ORDER BY agent_run_events.id ASC" in str(session.statement)


@pytest.mark.asyncio
async def test_replay_hides_conversations_outside_workspace():
    session = ReadSession(None, [])
    assert await replay_agent_events(session, workspace_id="other", conversation_id="c1") is None
    assert session.statement is None


def test_migration_enforces_composite_tenant_foreign_key():
    from pathlib import Path

    migration = Path("migrations/versions/20260906_0059_add_agent_run_events.py").read_text(encoding="utf-8")
    assert '"fk_agent_run_events_conversation_workspace"' in migration
    assert '["conversation_id", "workspace_id"]' in migration
    assert '["conversations.id", "conversations.workspace_id"]' in migration


class ApiSession:
    def __init__(self):
        self.closed = False

    async def close(self):
        self.closed = True


@pytest.mark.asyncio
async def test_event_replay_api_uses_authenticated_workspace_and_serializes_cursor(monkeypatch):
    session = ApiSession()
    captured = {}
    row = SimpleNamespace(
        id=9,
        run_id="run1",
        sequence=2,
        event_type="tool",
        phase="completed",
        status="succeeded",
        name="action",
        detail={"ok": True},
        created_at=datetime(2026, 9, 6, tzinfo=timezone.utc),
    )

    async def replay(active_session, **kwargs):
        captured.update(kwargs)
        assert active_session is session
        return [row], 9, False

    monkeypatch.setattr(agent_api.session_factory, "create_session", lambda: session)
    monkeypatch.setattr(agent_api, "current_workspace_id", lambda: "workspace-authenticated")
    monkeypatch.setattr(agent_api, "replay_agent_events", replay)
    result = await agent_api.list_agent_run_events(conversation_id="c1", after=4, limit=10, _=SimpleNamespace())
    assert captured == {
        "workspace_id": "workspace-authenticated",
        "conversation_id": "c1",
        "after_id": 4,
        "limit": 10,
    }
    assert result["events"][0]["runId"] == "run1"
    assert result["nextCursor"] == 9
    assert result["hasMore"] is False
    assert session.closed is True


@pytest.mark.asyncio
async def test_event_replay_api_returns_not_found_for_out_of_scope_conversation(monkeypatch):
    session = ApiSession()

    async def replay(*args, **kwargs):
        return None

    monkeypatch.setattr(agent_api.session_factory, "create_session", lambda: session)
    monkeypatch.setattr(agent_api, "current_workspace_id", lambda: "workspace-authenticated")
    monkeypatch.setattr(agent_api, "replay_agent_events", replay)
    with pytest.raises(HTTPException) as error:
        await agent_api.list_agent_run_events(conversation_id="foreign", after=0, limit=100, _=SimpleNamespace())
    assert error.value.status_code == 404
    assert session.closed is True
