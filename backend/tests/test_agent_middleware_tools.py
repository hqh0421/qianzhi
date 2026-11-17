"""中间件自带工具的契约：必须在定义里声明、必须能持久化状态、指纹变化必须失效。

以前这个文件用的是上游 ``TodoListMiddleware``，顺带证明了「任意上游 middleware 都能
挂进 Native 链路」。Phase 3 把循环收回自研之后，那条能力**有意**取消了：循环只认
自家的 ``Middleware`` 协议。所以这里换成同一个文件里的最小中间件，断言的仍然是原
来的三件事——声明、持久化、指纹失效——只是不再依赖上游基类。
"""

import asyncio

import pytest
from pydantic import BaseModel

from app.core.agent.engine import AIMessage, HostTool, InMemoryCheckpointStore, Middleware, StateUpdate, ToolMessage
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.harness import create_native_agent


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


class Todos(BaseModel):
    todos: list[dict]


class PlanToolMiddleware(Middleware):
    """一个最小的「中间件自带工具」：写 ``todos`` 通道并回一条工具结果。"""

    name = "plan_tool"
    harness_layer = "structure"

    def __init__(self, tool_description: str = "plan contract v1") -> None:
        self.binding_fingerprint = {"plan_tool": tool_description}
        self.tools = (
            HostTool(
                name="write_todos",
                description=tool_description,
                args_schema=Todos,
                coroutine=self._write,
            ),
        )

    async def _write(self, payload, scope):
        return StateUpdate(
            messages=(
                ToolMessage(content="ok", tool_call_id=scope.tool_call_id, name="write_todos"),
            ),
            state={"todos": payload["todos"]},
        )


class TodoModel(_FakeChatModel):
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
        return message


def _context() -> AgentExecutionContext:
    return AgentExecutionContext(workspace_id="w1", conversation_id="c1", actor_user_id="u1")


def test_native_middleware_tool_must_be_declared_and_persists_state() -> None:
    middleware = PlanToolMiddleware()
    agent = create_native_agent(
        AgentDefinition(name="planner", tools=("write_todos",), max_steps=3),
        model=TodoModel(),
        tools=[],
        middleware=(middleware,),
        checkpointer=InMemoryCheckpointStore(),
        revision="planner-v1",
    )

    result = asyncio.run(agent.run([{"role": "user", "content": "完成复杂任务"}], context=_context()))

    assert result.status == "succeeded"
    assert result.content == "planned"
    assert result.state["todos"] == [{"content": "完成任务", "status": "in_progress"}]


def test_native_middleware_tool_rejects_undeclared_or_conflicting_scope() -> None:
    middleware = PlanToolMiddleware()
    with pytest.raises(ValueError, match="must exactly match"):
        create_native_agent(
            AgentDefinition(name="planner", tools=(), max_steps=3),
            model=TodoModel(),
            tools=[],
            middleware=(middleware,),
            checkpointer=InMemoryCheckpointStore(),
            revision="planner-v1",
        )
    with pytest.raises(ValueError, match="must be unique"):
        create_native_agent(
            AgentDefinition(name="planner", tools=("write_todos",), max_steps=3),
            model=TodoModel(),
            tools=[middleware.tools[0]],
            middleware=(middleware,),
            checkpointer=InMemoryCheckpointStore(),
            revision="planner-v1",
        )


def test_native_middleware_tool_contract_change_invalidates_checkpoint() -> None:
    saver = InMemoryCheckpointStore()
    definition = AgentDefinition(name="planner", tools=("write_todos",), max_steps=3)
    first = create_native_agent(
        definition,
        model=TodoModel(),
        tools=[],
        middleware=(PlanToolMiddleware("plan contract v1"),),
        checkpointer=saver,
        revision="planner-stable",
    )
    asyncio.run(first.run([{"role": "user", "content": "plan"}], context=_context()))
    changed = create_native_agent(
        definition,
        model=TodoModel(),
        tools=[],
        middleware=(PlanToolMiddleware("plan contract v2"),),
        checkpointer=saver,
        revision="planner-stable",
    )

    with pytest.raises(PermissionError, match="definition or host revision has changed"):
        asyncio.run(changed.run([{"role": "user", "content": "continue"}], context=_context()))
