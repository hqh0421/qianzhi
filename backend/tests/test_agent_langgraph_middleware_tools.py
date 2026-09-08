import asyncio

import pytest
from langchain.agents.middleware import TodoListMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.harness import create_langgraph_agent


class TodoModel(BaseChatModel):
    bound_names: tuple[str, ...] = ()

    @property
    def _llm_type(self):
        return "native-middleware-tool-test"

    def bind_tools(self, tools, **kwargs):
        return self.model_copy(update={"bound_names": tuple(tool.name for tool in tools)})

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if not any(message.type == "tool" for message in messages):
            assert self.bound_names == ("write_todos",)
            message = AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "plan-1",
                        "name": "write_todos",
                        "args": {"todos": [{"content": "完成任务", "status": "in_progress"}]},
                    }
                ],
            )
        else:
            message = AIMessage(content="planned")
        return ChatResult(generations=[ChatGeneration(message=message)])


def _context() -> AgentExecutionContext:
    return AgentExecutionContext(workspace_id="w1", conversation_id="c1", actor_user_id="u1")


def test_native_middleware_tool_must_be_declared_and_persists_state() -> None:
    middleware = TodoListMiddleware()
    agent = create_langgraph_agent(
        AgentDefinition(name="planner", tools=("write_todos",), max_steps=3),
        model=TodoModel(),
        tools=[],
        middleware=(middleware,),
        checkpointer=InMemorySaver(),
        revision="planner-v1",
    )

    result = asyncio.run(agent.run([{"role": "user", "content": "完成复杂任务"}], context=_context()))

    assert result.status == "succeeded"
    assert result.content == "planned"
    assert result.state["todos"] == [{"content": "完成任务", "status": "in_progress"}]


def test_native_middleware_tool_rejects_undeclared_or_conflicting_scope() -> None:
    middleware = TodoListMiddleware()
    with pytest.raises(ValueError, match="must exactly match"):
        create_langgraph_agent(
            AgentDefinition(name="planner", tools=(), max_steps=3),
            model=TodoModel(),
            tools=[],
            middleware=(middleware,),
            checkpointer=InMemorySaver(),
            revision="planner-v1",
        )
    with pytest.raises(ValueError, match="must be unique"):
        create_langgraph_agent(
            AgentDefinition(name="planner", tools=("write_todos",), max_steps=3),
            model=TodoModel(),
            tools=[middleware.tools[0]],
            middleware=(middleware,),
            checkpointer=InMemorySaver(),
            revision="planner-v1",
        )


def test_native_middleware_tool_contract_change_invalidates_checkpoint() -> None:
    saver = InMemorySaver()
    definition = AgentDefinition(name="planner", tools=("write_todos",), max_steps=3)
    first = create_langgraph_agent(
        definition,
        model=TodoModel(),
        tools=[],
        middleware=(TodoListMiddleware(tool_description="plan contract v1"),),
        checkpointer=saver,
        revision="planner-stable",
    )
    asyncio.run(first.run([{"role": "user", "content": "plan"}], context=_context()))
    changed = create_langgraph_agent(
        definition,
        model=TodoModel(),
        tools=[],
        middleware=(TodoListMiddleware(tool_description="plan contract v2"),),
        checkpointer=saver,
        revision="planner-stable",
    )

    with pytest.raises(PermissionError, match="definition or host revision has changed"):
        asyncio.run(changed.run([{"role": "user", "content": "continue"}], context=_context()))
