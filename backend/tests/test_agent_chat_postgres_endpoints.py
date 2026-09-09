"""Opt-in public endpoint gate backed by a real PostgreSQL Native runtime."""

import asyncio
import json
import os
from types import SimpleNamespace
from uuid import uuid4

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.v1 import agent
from app.core.agent.postgres_persistence import PostgresAgentPersistence
from app.core.agent.subagent import SubAgentRegistry
from app.core.agent.tools.registry import (
    AgentToolDefinition,
    AgentToolExecutionResult,
    AgentToolRegistry,
)
from app.models.agent_run_event import AgentRunEvent
from app.models.agent_runtime_state import AgentRuntimeState
from app.models.base import Base
from app.models.conversation import Conversation, ConversationMessage
from app.models.identity import User, Workspace
from app.models.workflow import Workflow
from app.schemas.agent_chat import AgentChatRequest
from app.services.agent_native_runtime_resources import agent_native_runtime_resources

pytestmark = pytest.mark.skipif(
    os.getenv("QIANZHI_RUN_INTEGRATION_TESTS") != "1",
    reason="Set QIANZHI_RUN_INTEGRATION_TESTS=1 for the real PostgreSQL endpoint gate",
)


class _Input(BaseModel):
    query: str = ""


class _ApprovalModel(BaseChatModel):
    @property
    def _llm_type(self):
        return "postgres-endpoint-gate"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if any(message.type == "tool" for message in messages):
            message = AIMessage(content="执行完成")
        else:
            message = AIMessage(
                content="",
                tool_calls=[{"id": "endpoint-call", "name": "search_tools", "args": {"query": "test"}}],
            )
        return ChatResult(generations=[ChatGeneration(message=message)])


def _registry():
    async def execute(payload, session):
        return AgentToolExecutionResult(ok=True, summary=f"found:{payload['query']}")

    registry = AgentToolRegistry()
    registry.register(
        AgentToolDefinition(
            name="search_tools",
            title="Search tools",
            description="Search tools",
            category="system",
            input_model=_Input,
            executor=execute,
            requires_approval=True,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="load_tool_detail",
            title="Load tool detail",
            description="Load tool detail",
            category="system",
            input_model=_Input,
            executor=execute,
        )
    )
    return registry


def test_native_public_chat_stream_replay_and_resume_use_real_postgres(monkeypatch):
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(_run_native_public_endpoint_gate(monkeypatch))


async def _run_native_public_endpoint_gate(monkeypatch):
    workspace_id = str(uuid4())
    actor_id = str(uuid4())
    schema = f"qz_endpoint_{uuid4().hex}"
    database_url = agent.settings.database_url
    engine = create_async_engine(database_url, pool_pre_ping=True)
    create_session = async_sessionmaker(engine, expire_on_commit=False)
    persistence = PostgresAgentPersistence(
        database_url.replace("postgresql+asyncpg://", "postgresql://", 1),
        schema=schema,
    )
    tables = [
        Workspace.__table__,
        User.__table__,
        Workflow.__table__,
        Conversation.__table__,
        ConversationMessage.__table__,
        AgentRuntimeState.__table__,
        AgentRunEvent.__table__,
    ]

    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    async with create_session() as session:
        session.add_all(
            [
                Workspace(id=workspace_id, name="Endpoint gate", slug=f"endpoint-{uuid4().hex}"),
                User(id=actor_id, email=f"endpoint-{uuid4().hex}@example.test", name="Endpoint", password_hash="test"),
            ]
        )
        await session.commit()

    async def get_config(*_args, **_kwargs):
        return SimpleNamespace(
            model="endpoint-model",
            provider_id="mock",
            api_key="",
            base_url=None,
            max_tokens=100,
            temperature=0,
            extra_config={},
        )

    async def load_registry(**_kwargs):
        return _registry()

    async def no_bound_agents(*_args, **_kwargs):
        return None

    async def no_skills(*_args, **_kwargs):
        return []

    async def no_compression(*_args, **_kwargs):
        return []

    async def no_title(*_args, **_kwargs):
        return None

    monkeypatch.setattr(agent, "current_workspace_id", lambda: workspace_id)
    monkeypatch.setattr(agent.session_factory, "create_session", create_session)
    monkeypatch.setattr(agent.ModelConfigService, "get_config", get_config)
    monkeypatch.setattr("app.services.workspace_agent.runtime_service.settings.agent_runtime_backend", "native")
    monkeypatch.setattr("app.services.workspace_agent.native_runtime_service.load_agent_tool_registry", load_registry)
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.create_default_subagent_registry",
        SubAgentRegistry,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service._attach_bound_workspace_agents",
        no_bound_agents,
    )
    monkeypatch.setattr(
        "app.core.agent.harness.langgraph.create_langchain_chat_model",
        lambda *_args, **_kwargs: _ApprovalModel(),
    )
    monkeypatch.setattr("app.repositories.workspace_skill_repository.WorkspaceSkillRepository.list", no_skills)
    monkeypatch.setattr("app.services.context_compression_service.compress_if_needed", no_compression)
    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.auto_title_after_first_turn",
        no_title,
    )

    context = SimpleNamespace(user=SimpleNamespace(id=actor_id))
    try:
        async with persistence.open(setup=True):
            monkeypatch.setattr(agent_native_runtime_resources, "_persistence", persistence)

            pending = await agent.run_agent_chat(
                AgentChatRequest(surface="workspace_agent", prompt="执行测试操作"),
                context=context,
            )
            assert pending.result.status == "waiting_approval"
            approval = pending.result.approval_requests[0]

            async with create_session() as session:
                messages = list(
                    (
                        await session.execute(
                            select(ConversationMessage)
                            .where(ConversationMessage.conversation_id == pending.result.conversation_id)
                            .order_by(ConversationMessage.created_at, ConversationMessage.id)
                        )
                    )
                    .scalars()
                    .all()
                )
                assert [message.role for message in messages] == ["user", "assistant"]
                assert messages[-1].metadata_["approvalRequests"][0]["approvalKey"] == approval["approvalKey"]

            replay = await agent.list_agent_run_events(
                conversation_id=pending.result.conversation_id,
                after=0,
                limit=100,
                _=context,
            )
            assert [(event["type"], event["status"]) for event in replay["events"]][-1] == (
                "run",
                "waiting_approval",
            )

            resumed = await agent.run_agent_chat(
                AgentChatRequest(
                    surface="workspace_agent",
                    prompt="批准",
                    conversationId=pending.result.conversation_id,
                    approvalId=approval["approvalId"],
                    approvalDecision="approve",
                    approvedToolCallKeys=set(approval["approvalKeys"]),
                ),
                context=context,
            )
            assert resumed.result.status == "succeeded"
            assert resumed.result.content == "执行完成"

            stream_response = await agent.run_agent_chat_stream(
                AgentChatRequest(surface="workspace_agent", prompt="执行另一个测试操作"),
                context=context,
            )
            stream = "".join([chunk async for chunk in stream_response.body_iterator])
            payloads = [json.loads(block.removeprefix("data: ")) for block in stream.strip().split("\n\n")]
            assert any(payload["type"] == "step:started" for payload in payloads)
            assert sum(payload["type"] == "approval:required" for payload in payloads) == 1
            assert payloads[-1]["type"] == "done"
            assert payloads[-1]["data"]["status"] == "waiting_approval"

            streamed_conversation = payloads[-1]["data"]["conversationId"]
            streamed_replay = await agent.list_agent_run_events(
                conversation_id=streamed_conversation,
                after=0,
                limit=2,
                _=context,
            )
            assert len(streamed_replay["events"]) == 2
            assert streamed_replay["hasMore"] is True
            assert streamed_replay["nextCursor"] is not None
    finally:
        async with engine.begin() as connection:
            await connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
            await connection.run_sync(lambda sync: Base.metadata.drop_all(sync, tables=list(reversed(tables))))
        await engine.dispose()
