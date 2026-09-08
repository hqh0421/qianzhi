import asyncio
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage
from pydantic import BaseModel

from app.core.agent.langgraph_runtime import GraphRunResult
from app.core.agent.subagent import SubAgentDefinition, SubAgentRegistry
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunResponse
from app.services.workspace_agent.native_runtime_service import run_native_workspace_agent
from app.services.workspace_agent.runtime_service import run_workspace_agent_runtime


class Input(BaseModel):
    value: str = ""


def _tool(name: str, *, category: str = "system", deferred: bool = False) -> AgentToolDefinition:
    async def execute(payload, session):
        return AgentToolExecutionResult(ok=True, summary=name)

    return AgentToolDefinition(
        name=name,
        title=name,
        description=name,
        category=category,
        input_model=Input,
        executor=execute,
        defer_loading=deferred,
    )


def test_workspace_runtime_uses_explicit_native_backend(monkeypatch) -> None:
    captured = {}

    async def run_native(**kwargs):
        captured.update(kwargs)
        return AgentRuntimeRunResponse(
            content="native result",
            status="succeeded",
            model="test-model",
            tokens={},
            structured={"native": True},
        )

    class LegacyMustNotRun:
        async def run(self, *args, **kwargs):
            raise AssertionError("legacy runtime should not run")

    monkeypatch.setattr("app.services.workspace_agent.runtime_service.settings.agent_runtime_backend", "native")
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.run_native_workspace_agent",
        run_native,
    )
    monkeypatch.setattr("app.services.workspace_agent.runtime_service.AgentRuntime", LegacyMustNotRun)

    result = asyncio.run(
        run_workspace_agent_runtime(
            workspace_id="w1",
            conversation_id="c1",
            trusted_actor_id="u1",
            system_prompt="system",
            history_messages=[],
            user_message="请分析这个问题",
            max_steps=5,
            model_config=SimpleNamespace(model="test-model"),
        )
    )

    assert result.content == "native result"
    assert result.structured["native"] is True
    assert result.structured["routeDecision"]["executionMode"] == "supervisor"
    assert captured["actor_user_id"] == "u1"


def test_native_workspace_backend_builds_fixed_profile_and_public_response(monkeypatch) -> None:
    registry = AgentToolRegistry()
    for tool in (_tool("search_tools"), _tool("load_tool_detail"), _tool("web_search", category="research")):
        registry.register(tool)
    subagents = SubAgentRegistry()
    subagents.register(
        SubAgentDefinition("research", "Research", "Use sources", ["web_search"], concurrency_mode="read_only")
    )
    captured = {}

    async def load_registry(**kwargs):
        return registry

    class FakeRuntime:
        async def run(self, messages, *, context):
            captured["messages"] = messages
            captured["context"] = context
            return GraphRunResult(
                "succeeded",
                {"messages": [AIMessage(content="native complete")]},
                (),
                thread_id="thread-1",
            )

    def create_agent(definition, **kwargs):
        captured["definition"] = definition
        captured["subagents"] = kwargs["subagents"]
        captured["persistence"] = kwargs["persistence"]
        return FakeRuntime()

    async def release(_session):
        captured["released"] = True

    persistence = SimpleNamespace(checkpointer=object())
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.load_agent_tool_registry",
        load_registry,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.create_default_subagent_registry",
        lambda: subagents,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.create_langgraph_agent",
        create_agent,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.release_transaction_before_external_wait",
        release,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.agent_native_runtime_resources",
        SimpleNamespace(persistence=persistence),
    )

    response = asyncio.run(
        run_native_workspace_agent(
            workspace_id="w1",
            conversation_id="c1",
            actor_user_id="u1",
            system_prompt="fixed profile",
            history_messages=[AgentRuntimeMessage(role="assistant", content="prior")],
            user_message="new task",
            max_steps=5,
            model_config=SimpleNamespace(model="test-model"),
            session=None,
            progress_callback=None,
            abort_signal=None,
            approval_mode="risk_only",
            approval_id=None,
            approval_decision=None,
            approved_tool_call_keys=set(),
            approval_feedback=None,
        )
    )

    assert response.content == "native complete"
    assert response.structured["native"] is True
    assert captured["definition"].system_prompt == "fixed profile"
    assert captured["definition"].tools == ("research", "search_tools", "load_tool_detail")
    assert captured["subagents"][0].definition.tools == ("web_search",)
    assert captured["messages"][-1] == {"role": "user", "content": "new task"}
    assert captured["context"].session is None
    assert captured["context"].session_factory is not None
    assert captured["released"] is True


def test_native_workspace_backend_fails_closed_for_deferred_main_tool(monkeypatch) -> None:
    registry = AgentToolRegistry()
    for tool in (_tool("search_tools"), _tool("load_tool_detail"), _tool("external_action", deferred=True)):
        registry.register(tool)

    async def load_registry(**kwargs):
        return registry

    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.load_agent_tool_registry",
        load_registry,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.create_default_subagent_registry",
        SubAgentRegistry,
    )

    with pytest.raises(ValueError, match="deferred main tools: external_action"):
        asyncio.run(
            run_native_workspace_agent(
                workspace_id="w1",
                conversation_id="c1",
                actor_user_id="u1",
                system_prompt="fixed profile",
                history_messages=[],
                user_message="task",
                max_steps=5,
                model_config=SimpleNamespace(model="test-model"),
                session=None,
                progress_callback=None,
                abort_signal=None,
                approval_mode="risk_only",
                approval_id=None,
                approval_decision=None,
                approved_tool_call_keys=set(),
                approval_feedback=None,
            )
        )
