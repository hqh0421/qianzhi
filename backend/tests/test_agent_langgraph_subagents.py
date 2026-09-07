import asyncio
import json

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel

from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.framework.langchain_subagents import build_native_subagent_specs
from app.core.agent.harness import create_langgraph_agent
from app.core.agent.subagent import SubAgentDefinition
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry


class Query(BaseModel):
    query: str


class SupervisorModel(BaseChatModel):
    bound_names: tuple[str, ...] = ()

    @property
    def _llm_type(self):
        return "native-supervisor-test"

    def bind_tools(self, tools, **kwargs):
        return self.model_copy(update={"bound_names": tuple(tool.name for tool in tools)})

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        has_tool_result = any(message.type == "tool" for message in messages)
        if self.bound_names == ("research",):
            answer = (
                AIMessage(content="supervisor done")
                if has_tool_result
                else AIMessage(
                    content="",
                    tool_calls=[{"id": "delegate-1", "name": "research", "args": {"task": "查证版本"}}],
                )
            )
        elif self.bound_names == ("web_search",):
            answer = (
                AIMessage(content="research finding")
                if has_tool_result
                else AIMessage(
                    content="",
                    tool_calls=[{"id": "search-1", "name": "web_search", "args": {"query": "version"}}],
                )
            )
        else:
            raise AssertionError(f"unexpected tool scope: {self.bound_names}")
        return ChatResult(generations=[ChatGeneration(message=answer)])


def _registry(executions):
    registry = AgentToolRegistry()

    async def search(payload, session):
        executions.append((payload["query"], session))
        return AgentToolExecutionResult(ok=True, summary="source")

    registry.register(
        AgentToolDefinition(
            name="web_search",
            title="Search",
            description="Search the web",
            category="research",
            input_model=Query,
            executor=search,
        )
    )
    return registry


def test_native_supervisor_delegates_to_isolated_first_level_subagent() -> None:
    executions = []
    stored_events = []

    class Store:
        async def append(self, event, *, context, thread_id):
            stored_events.append((context.conversation_id, thread_id, event.name))

    registry = _registry(executions)
    specs = build_native_subagent_specs(
        [SubAgentDefinition("research", "Research facts", "Be precise", ["web_search"], concurrency_mode="read_only")],
        registry,
    )
    agent = create_langgraph_agent(
        AgentDefinition(name="supervisor", tools=("research",), max_steps=5),
        model=SupervisorModel(),
        tools=[],
        subagents=specs,
        checkpointer=InMemorySaver(),
        revision="supervisor-v1",
    )
    sentinel_session = object()
    result = asyncio.run(
        agent.run(
            [{"role": "user", "content": "核验版本"}],
            context=AgentExecutionContext(
                workspace_id="w1",
                conversation_id="c1",
                actor_user_id="u1",
                session=sentinel_session,
                event_store=Store(),
            ),
        )
    )

    assert result.status == "succeeded"
    assert result.content == "supervisor done"
    assert executions == [("version", sentinel_session)]
    delegated = [message for message in result.state["messages"] if message.type == "tool"]
    payload = json.loads(delegated[-1].content)
    assert payload == {"ok": True, "summary": "research finding", "subagent": "research"}
    assert {conversation_id for conversation_id, _, _ in stored_events} == {"c1"}
    assert len({thread_id for _, thread_id, _ in stored_events}) == 2


def test_native_subagent_compiler_rejects_side_effecting_or_missing_scope() -> None:
    registry = _registry([])
    with pytest.raises(ValueError, match="side-effecting"):
        build_native_subagent_specs(
            [SubAgentDefinition("workflow", "", "", ["web_search"], concurrency_mode="serial")],
            registry,
        )
    with pytest.raises(ValueError, match="not registered"):
        build_native_subagent_specs(
            [SubAgentDefinition("research", "", "", ["missing"], concurrency_mode="read_only")],
            registry,
        )
