"""Real PostgreSQL gate for durable Agent events; opt in explicitly."""

import asyncio
import os
import subprocess
import sys
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings
from app.core.agent.framework import AgentExecutionContext, NativeAgentEvent
from app.core.agent.runtime import AgentRuntime
from app.core.agent.tools.registry import AgentToolRegistry
from app.models.agent_run_event import AgentRunEvent
from app.models.conversation import Conversation
from app.models.identity import User, Workspace
from app.schemas.agent_runtime import AgentRuntimeRunRequest
from app.services.agent_event_store import (
    PostgresAgentEventStore,
    prune_expired_agent_events,
    replay_agent_events,
)

WORKER = Path(__file__).parent / "fixtures" / "agent_event_postgres_worker.py"


@unittest.skipUnless(
    os.getenv("QIANZHI_RUN_INTEGRATION_TESTS") == "1",
    "requires the local integration PostgreSQL database",
)
class AgentEventStorePostgresTests(unittest.TestCase):
    def test_cross_connection_replay_idempotency_tenant_fk_and_retention(self) -> None:
        asyncio.run(self._run_gate())

    async def _run_gate(self) -> None:
        suffix = uuid.uuid4().hex
        workspace_id = str(uuid.uuid4())
        foreign_workspace_id = str(uuid.uuid4())
        actor_id = str(uuid.uuid4())
        conversation_id = f"event-gate-{suffix}"
        run_id = uuid.uuid4().hex
        engine = create_async_engine(settings.database_url, pool_pre_ping=True)
        create_session = async_sessionmaker(engine, expire_on_commit=False)
        context = AgentExecutionContext(
            workspace_id=workspace_id,
            conversation_id=conversation_id,
            actor_user_id=actor_id,
        )
        store = PostgresAgentEventStore(create_session)
        try:
            async with create_session() as session:
                session.add_all(
                    [
                        Workspace(id=workspace_id, name="Event gate", slug=f"event-gate-{suffix}"),
                        Workspace(
                            id=foreign_workspace_id,
                            name="Foreign event gate",
                            slug=f"event-foreign-{suffix}",
                        ),
                        User(
                            id=actor_id,
                            email=f"event-gate-{suffix}@example.test",
                            name="Event gate",
                            password_hash="test",
                        ),
                    ]
                )
                await session.commit()
                session.add(
                    Conversation(
                        id=conversation_id,
                        workspace_id=workspace_id,
                        surface="workspace_agent",
                        scope_type="workspace",
                        scope_id=workspace_id,
                        key="event-gate",
                    )
                )
                await session.commit()

            worker_command = [
                sys.executable,
                str(WORKER),
                workspace_id,
                conversation_id,
                actor_id,
                run_id,
            ]
            for _ in range(2):
                completed = subprocess.run(
                    worker_command,
                    cwd=Path(__file__).parents[1],
                    env=dict(os.environ, PYTHONPATH=str(Path(__file__).parents[1])),
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr[-2000:])
            await store.append(
                NativeAgentEvent(
                    type="run",
                    phase="completed",
                    status="succeeded",
                    run_id=run_id,
                    sequence=2,
                ),
                context=context,
                thread_id="event-gate-thread",
            )

            async with create_session() as session:
                first_page, cursor, has_more = await replay_agent_events(
                    session,
                    workspace_id=workspace_id,
                    conversation_id=conversation_id,
                    limit=1,
                )
                self.assertEqual(len(first_page), 1)
                self.assertIsNotNone(cursor)
                self.assertTrue(has_more)
                self.assertEqual(first_page[0].detail, {"prompt": {"content_hash": "hash", "chars": 10}})
                second_page, next_cursor, has_more = await replay_agent_events(
                    session,
                    workspace_id=workspace_id,
                    conversation_id=conversation_id,
                    after_id=cursor,
                    limit=1,
                )
                self.assertEqual([row.sequence for row in second_page], [2])
                self.assertEqual(next_cursor, second_page[0].id)
                self.assertFalse(has_more)
                self.assertIsNone(
                    await replay_agent_events(
                        session,
                        workspace_id=foreign_workspace_id,
                        conversation_id=conversation_id,
                    )
                )
                # 按本用例的会话计数。断言全表行数在复用的集成库上必然失败
                # （历史运行留下的行还在），会让门禁变成"只能在全新库上跑"。
                self.assertEqual(
                    await session.scalar(
                        select(func.count())
                        .select_from(AgentRunEvent)
                        .where(AgentRunEvent.conversation_id == conversation_id)
                    ),
                    2,
                )

            async with create_session() as session:
                session.add(
                    AgentRunEvent(
                        workspace_id=foreign_workspace_id,
                        conversation_id=conversation_id,
                        actor_user_id=actor_id,
                        thread_id="wrong-tenant",
                        run_id=uuid.uuid4().hex,
                        sequence=1,
                        event_type="run",
                        phase="started",
                        status="running",
                    )
                )
                with self.assertRaises(IntegrityError):
                    await session.commit()
                await session.rollback()

            async with create_session() as session:
                session.add(
                    AgentRunEvent(
                        workspace_id=workspace_id,
                        conversation_id=conversation_id,
                        actor_user_id=actor_id,
                        thread_id="expired-event",
                        run_id=uuid.uuid4().hex,
                        sequence=1,
                        event_type="run",
                        phase="completed",
                        status="succeeded",
                        created_at=datetime.now(UTC) - timedelta(days=31),
                    )
                )
                await session.commit()
            self.assertEqual(
                await prune_expired_agent_events(
                    create_session,
                    retention_days=30,
                    batch_size=100,
                ),
                1,
            )
        finally:
            async with create_session() as session:
                await session.execute(delete(Workspace).where(Workspace.id.in_([workspace_id, foreign_workspace_id])))
                await session.execute(delete(User).where(User.id == actor_id))
                await session.commit()
            await engine.dispose()


@unittest.skipUnless(
    os.getenv("QIANZHI_RUN_INTEGRATION_TESTS") == "1",
    "requires the local integration PostgreSQL database",
)
class DefaultAgentTransactionPostgresTests(unittest.TestCase):
    def test_model_wait_has_no_idle_database_transaction(self) -> None:
        asyncio.run(self._run_gate())

    async def _run_gate(self) -> None:
        suffix = uuid.uuid4().hex
        workspace_id = str(uuid.uuid4())
        engine = create_async_engine(settings.database_url, pool_pre_ping=True)
        create_session = async_sessionmaker(engine, expire_on_commit=False)
        config = SimpleNamespace(
            model="mock-agent",
            provider_id="mock",
            api_key="",
            max_tokens=100,
            temperature=0,
        )
        try:
            async with create_session() as setup_session:
                setup_session.add(
                    Workspace(
                        id=workspace_id,
                        name="Agent transaction gate",
                        slug=f"agent-transaction-{suffix}",
                    )
                )
                await setup_session.commit()

            async with create_session() as runtime_session:
                backend_pid = await runtime_session.scalar(text("SELECT pg_backend_pid()"))
                self.assertTrue(runtime_session.in_transaction())
                runtime = AgentRuntime()

                async def model(*args, **kwargs):
                    self.assertFalse(runtime_session.in_transaction())
                    async with create_session() as inspector:
                        state = await inspector.scalar(
                            text("SELECT state FROM pg_stat_activity WHERE pid = :pid"),
                            {"pid": backend_pid},
                        )
                    self.assertNotEqual(state, "idle in transaction")
                    return "done", {"prompt": 1, "completion": 1, "total": 2}, [], "stop"

                async def load_registry(**kwargs):
                    self.assertIs(kwargs["session"], runtime_session)
                    return AgentToolRegistry()

                runtime._call_model_streaming = model
                with patch("app.core.agent.runtime.load_agent_tool_registry", new=load_registry):
                    result = await runtime.run(
                        AgentRuntimeRunRequest(
                            workspaceId=workspace_id,
                            messages=[{"role": "user", "content": "hello"}],
                            maxSteps=1,
                        ),
                        model_config=config,
                        session=runtime_session,
                        save_state=False,
                    )
                self.assertEqual(result.status, "succeeded")
        finally:
            async with create_session() as cleanup_session:
                await cleanup_session.execute(delete(Workspace).where(Workspace.id == workspace_id))
                await cleanup_session.commit()
            await engine.dispose()
