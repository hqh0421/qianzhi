import asyncio

import pytest
from pydantic import BaseModel, ConfigDict

from app.core.agent.engine import AIMessage, InMemoryCheckpointStore
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.framework.host_tools import adapt_tool
from app.core.agent.harness import create_native_agent
from app.core.agent.native_response import map_native_run_response
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry


class _FakeChatModel:
    """自研协议的桩模型：循环调 ainvoke；脚本化逻辑保留在 _generate。

    类属性里的 list/dict/set 默认值会按实例深拷贝，避免多个用例共享同一个
    可变默认（对齐原 pydantic 字段的行为）。
    """

    def __init__(self, **kwargs):
        import copy
        import typing

        # ClassVar 注解的类属性是跨用例共享的记录面（如 bind_tools 的 observed），
        # 不按实例深拷贝——对齐 pydantic 时代 ClassVar 不进实例字段的语义。
        class_vars = {
            name
            for klass in type(self).__mro__
            for name, hint in (getattr(klass, "__annotations__", None) or {}).items()
            if (isinstance(hint, str) and "ClassVar" in hint) or typing.get_origin(hint) is typing.ClassVar
        }
        for name, default in vars(type(self)).items():
            if name.startswith("_") or name in class_vars:
                continue
            if isinstance(default, (list, dict, set)) and not callable(default):
                setattr(self, name, copy.deepcopy(default))
        for key, value in kwargs.items():
            setattr(self, key, value)

    def model_copy(self, *, update=None, deep=False):
        clone = object.__new__(type(self))
        clone.__dict__.update(self.__dict__)
        if update:
            for key, value in update.items():
                setattr(clone, key, value)
        return clone

    async def ainvoke(self, messages, **kwargs):
        return self._generate(messages)


class DynamicInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str


async def _execute(payload, session):
    return AgentToolExecutionResult(ok=True, summary=payload["query"])


def _definition(schema):
    return AgentToolDefinition(
        name="dynamic_search",
        title="Dynamic search",
        description="Search a dynamic source",
        category="dynamic",
        input_model=DynamicInput,
        input_schema_override=schema,
        executor=_execute,
    )


def test_native_adapter_preserves_dynamic_json_schema_for_model() -> None:
    schema = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search phrase", "minLength": 1},
        },
        "required": ["query"],
        "additionalProperties": False,
    }

    tool = adapt_tool(_definition(schema), AgentToolRegistry())

    assert tool.tool_call_schema["properties"] == schema["properties"]
    assert tool.tool_call_schema is not schema
    assert "qianzhi_call_id" not in tool.tool_call_schema["properties"]


@pytest.mark.parametrize(
    "schema, message",
    [
        ({"type": "array", "items": {"type": "string"}}, "must describe an object"),
        (
            {"type": "object", "properties": {"workspaceId": {"type": "string"}}},
            "host-reserved fields",
        ),
        (
            {"type": "object", "properties": {}, "additionalProperties": True},
            "must not allow arbitrary extra fields",
        ),
    ],
)
def test_native_adapter_rejects_unsafe_dynamic_schema(schema, message) -> None:
    with pytest.raises(ValueError, match=message):
        adapt_tool(_definition(schema), AgentToolRegistry())


def test_native_graph_executes_tool_with_dynamic_schema_and_injected_call_id() -> None:
    executions = []

    class Model(_FakeChatModel):
        @property
        def _llm_type(self):
            return "dynamic-schema-offline-model"

        def bind_tools(self, tools, **kwargs):
            assert tools[0].tool_call_schema["properties"]["query"]["description"] == "Search phrase"
            return self

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            if messages[-1].type == "tool":
                answer = AIMessage(content="done")
            else:
                answer = AIMessage(
                    content="",
                    tool_calls=[{"id": "call-dynamic", "name": "dynamic_search", "args": {"query": "qianzhi"}}],
                )
            return answer

    async def execute(payload, session):
        executions.append(payload)
        return AgentToolExecutionResult(ok=True, summary="found")

    schema = {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "Search phrase"}},
        "required": ["query"],
        "additionalProperties": False,
    }
    definition = _definition(schema)
    definition.executor = execute
    agent = create_native_agent(
        AgentDefinition(name="dynamic-agent", tools=("dynamic_search",), max_steps=3),
        model=Model(),
        tools=[definition],
        checkpointer=InMemoryCheckpointStore(),
        revision="dynamic-schema-v1",
    )
    result = asyncio.run(
        agent.run(
            [{"role": "user", "content": "search"}],
            context=AgentExecutionContext(workspace_id="w1", conversation_id="c1", actor_user_id="u1"),
        )
    )

    assert result.status == "succeeded"
    projected = map_native_run_response(result, model="dynamic-model")
    assert projected.status == "succeeded"
    assert projected.content == "done"
    assert projected.tool_calls[0].name == "dynamic_search"
    assert len(executions) == 1
    assert executions[0]["query"] == "qianzhi"
    assert executions[0]["workspace_id"] == "w1"
    assert executions[0]["conversation_id"] == "c1"
    assert executions[0]["trusted_actor_id"] == "u1"


def test_dynamic_schema_change_updates_checkpoint_binding() -> None:
    class Model(_FakeChatModel):
        @property
        def _llm_type(self):
            return "binding-model"

        def bind_tools(self, tools, **kwargs):
            return self

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            return AIMessage(content="done")

    base = {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
        "additionalProperties": False,
    }
    changed = {
        **base,
        "properties": {"query": {"type": "string", "minLength": 3}},
    }

    def build(schema):
        return create_native_agent(
            AgentDefinition(name="dynamic-agent", tools=("dynamic_search",), max_steps=3),
            model=Model(),
            tools=[_definition(schema)],
            checkpointer=InMemoryCheckpointStore(),
            revision="dynamic-schema-v1",
        )

    assert build(base).binding != build(changed).binding
