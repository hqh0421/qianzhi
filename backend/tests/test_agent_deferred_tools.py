import asyncio
from typing import ClassVar

from pydantic import BaseModel

from app.core.agent.engine import AIMessage, InMemoryCheckpointStore
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.framework.deferred_tools import DeferredToolMiddleware
from app.core.agent.harness import create_native_agent
from app.core.agent.native_response import map_native_run_response
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult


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


class EmptyInput(BaseModel):
    pass


class DeferredToolModel(_FakeChatModel):
    bound_names: tuple[str, ...] = ()
    observed: ClassVar[list[tuple[str, ...]]] = []

    @property
    def _llm_type(self):
        return "native-deferred-tool-test"

    def bind_tools(self, tools, **kwargs):
        names = tuple(tool.name for tool in tools)
        self.observed.append(names)
        return self.model_copy(update={"bound_names": names})

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        tool_results = sum(message.type == "tool" for message in messages)
        if tool_results == 0:
            assert self.bound_names == ("load_tool_detail",)
            message = AIMessage(
                content="",
                tool_calls=[{"id": "load-1", "name": "load_tool_detail", "args": {}}],
            )
        elif tool_results == 1:
            assert self.bound_names == ("load_tool_detail", "external_action")
            message = AIMessage(
                content="",
                tool_calls=[{"id": "external-1", "name": "external_action", "args": {}}],
            )
        else:
            assert self.bound_names == ("load_tool_detail", "external_action")
            message = AIMessage(content="done")
        return message


def test_native_deferred_tool_is_hidden_until_checkpointed_load_result() -> None:
    executions = []

    async def load(_payload, _session):
        return AgentToolExecutionResult(
            ok=True,
            summary="loaded",
            data={"loadedNames": ["external_action", "outside_scope"]},
        )

    async def execute(_payload, _session):
        executions.append("external_action")
        return AgentToolExecutionResult(ok=True, summary="executed")

    tools = [
        AgentToolDefinition(
            name="load_tool_detail",
            title="Load",
            description="Load exact tool schema",
            category="system",
            input_model=EmptyInput,
            executor=load,
        ),
        AgentToolDefinition(
            name="external_action",
            title="External",
            description="Deferred external action",
            category="integration",
            input_model=EmptyInput,
            executor=execute,
            requires_approval=True,
        ),
    ]
    DeferredToolModel.observed.clear()
    saver = InMemoryCheckpointStore()

    def build_agent():
        return create_native_agent(
            AgentDefinition(name="supervisor", tools=("load_tool_detail", "external_action"), max_steps=5),
            model=DeferredToolModel(),
            tools=tools,
            checkpointer=saver,
            revision="deferred-v1",
            middleware=(
                DeferredToolMiddleware(
                    upfront_names=("load_tool_detail",),
                    deferred_names=("external_action",),
                ),
            ),
        )

    agent = build_agent()
    context = AgentExecutionContext(workspace_id="w1", conversation_id="c1", actor_user_id="u1")
    waiting = asyncio.run(
        agent.run(
            [{"role": "user", "content": "use the external action"}],
            context=context,
        )
    )
    public = map_native_run_response(waiting, model="test-model")
    assert waiting.status == "waiting_approval"
    assert executions == []
    # Rebuild the runtime to prove loaded visibility comes from checkpoint messages.
    resumed_agent = build_agent()
    result = asyncio.run(
        resumed_agent.resume_public(
            approval_id=public.structured["approvalId"],
            decision="approve",
            approval_keys=set(public.structured["approvalRequests"][0]["approvalKeys"]),
            context=context,
        )
    )

    assert result.status == "succeeded"
    assert result.content == "done"
    assert executions == ["external_action"]
    assert DeferredToolModel.observed == [
        ("load_tool_detail",),
        ("load_tool_detail", "external_action"),
        ("load_tool_detail", "external_action"),
    ]
