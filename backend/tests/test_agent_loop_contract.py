"""自研执行循环的契约。

这个文件锁定的是「换了循环实现之后必须仍然成立」的性质，而不是某个具体场景：

* 模型可见的工具 schema 里**不许**出现内核注入的调用 ID；
* 调用 ID 由内核注入，结果按 ID 与调用配对（并发派发也要配得对）；
* system 提示词不落状态、只随请求发出，钩子看不到它；
* 中间件链首元素是最外层；
* 未声明的工具必须报错，不能静默丢弃。

前四条都属于「错了不会报错、只会慢慢变贵或变错」的类型，所以必须有测试钉住。
"""

from __future__ import annotations

import asyncio
import json

import pytest
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import BaseModel

from app.core.agent.engine import (
    HostTool,
    InMemoryCheckpointStore,
    LoopRequest,
    Middleware,
    StateUpdate,
    ToolMessage,
    ToolScope,
    build_model_chain,
    to_openai_tool,
)
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.framework.host_tools import adapt_tool
from app.core.agent.harness import create_native_agent
from app.core.agent.tools.registry import (
    AgentToolDefinition,
    AgentToolExecutionResult,
    AgentToolRegistry,
)


class _FakeChatModel:
    """自研协议的桩模型：循环调 ainvoke；脚本化逻辑保留在 _generate。

    类属性里的 list/dict/set 默认值会按实例深拷贝，避免多个用例共享同一个
    可变默认（对齐原 pydantic 字段的行为）。
    """

    def __init__(self, **kwargs):
        import copy

        for name, default in vars(type(self)).items():
            if name.startswith("_"):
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
        result = self._generate(messages)
        return result.generations[0].message
class Query(BaseModel):
    query: str


def _context() -> AgentExecutionContext:
    return AgentExecutionContext(workspace_id="w", conversation_id="c", actor_user_id="u")


# --------------------------------------------------------------------- 工具 schema


def test_tool_schema_never_exposes_the_injected_call_id():
    """调用 ID 是内核记账信息，不是模型参数。

    它曾经以 ``InjectedToolCallId`` 的形状混进 ``args_schema``，于是线上报文里多出
    一个必填的 ``qianzhi_call_id``：模型会看到、会试图编造，而真实值由内核覆写。
    白占前缀 token，还把模型的注意力引到一个它改不了的字段上。
    """

    async def execute(payload, session=None):
        return AgentToolExecutionResult(ok=True, summary="ok")

    registry = AgentToolRegistry()
    definition = AgentToolDefinition(
        name="action",
        title="Action",
        description="Act",
        category="test",
        input_model=Query,
        executor=execute,
    )
    registry.register(definition)

    parameters = to_openai_tool(adapt_tool(definition, registry))["function"]["parameters"]
    assert parameters["properties"] == {"query": {"type": "string"}}
    assert parameters["required"] == ["query"]
    assert "qianzhi_call_id" not in json.dumps(parameters)


def test_call_id_reaches_the_tool_through_scope_not_through_arguments():
    seen: list[tuple[str, dict]] = []

    async def execute(arguments, scope: ToolScope):
        seen.append((scope.tool_call_id, arguments))
        return "done"

    tool = HostTool(name="probe", description="probe", args_schema=Query, coroutine=execute)

    class Model(_FakeChatModel):
        @property
        def _llm_type(self):
            return "loop-contract"

        def bind_tools(self, tools, **kwargs):
            return self

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            if not any(message.type == "tool" for message in messages):
                return ChatResult(
                    generations=[
                        ChatGeneration(
                            message=AIMessage(
                                content="",
                                tool_calls=[{"id": "call-9", "name": "probe", "args": {"query": "x"}}],
                            )
                        )
                    ]
                )
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="done"))])

    # 直接构造循环：这里要验的是「调用约定」，不需要完整的宿主定义校验。
    from app.core.agent.engine import build_agent_loop

    loop = build_agent_loop(
        model=Model(),
        tools=[tool],
        system_prompt=None,
        middleware=(),
        checkpointer=InMemoryCheckpointStore(),
    )
    result = asyncio.run(
        loop.ainvoke({"messages": [{"role": "user", "content": "go"}]}, {"configurable": {"thread_id": "t1"}})
    )

    assert seen == [("call-9", {"query": "x"})], "调用 ID 必须由内核注入，且不进模型入参"
    tool_messages = [m for m in result["messages"] if getattr(m, "type", "") == "tool"]
    assert [m.tool_call_id for m in tool_messages] == ["call-9"]


# ------------------------------------------------------------------ 结果配对


def test_results_are_paired_by_call_id_even_when_completion_order_differs():
    """结果按调用 ID 配对，不按下标。

    按下标配对是这类循环最经典的错法：模型并行发两个调用、第二个先返回，工具结果
    就会贴到别人的 ``tool_call_id`` 上——报文看起来合法，语义已经错了，而且不会报错。
    """

    async def slow(arguments, scope):
        await asyncio.sleep(0.02)
        return f"slow:{arguments['query']}"

    async def fast(arguments, scope):
        return f"fast:{arguments['query']}"

    class Model(_FakeChatModel):
        @property
        def _llm_type(self):
            return "loop-pairing"

        def bind_tools(self, tools, **kwargs):
            return self

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            if not any(message.type == "tool" for message in messages):
                return ChatResult(
                    generations=[
                        ChatGeneration(
                            message=AIMessage(
                                content="",
                                tool_calls=[
                                    {"id": "a-slow", "name": "slow", "args": {"query": "1"}},
                                    {"id": "b-fast", "name": "fast", "args": {"query": "2"}},
                                ],
                            )
                        )
                    ]
                )
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="done"))])

    from app.core.agent.engine import build_agent_loop

    loop = build_agent_loop(
        model=Model(),
        tools=[
            HostTool(name="slow", description="s", args_schema=Query, coroutine=slow),
            HostTool(name="fast", description="f", args_schema=Query, coroutine=fast),
        ],
        system_prompt=None,
        middleware=(),
        checkpointer=InMemoryCheckpointStore(),
    )
    result = asyncio.run(
        loop.ainvoke({"messages": [{"role": "user", "content": "go"}]}, {"configurable": {"thread_id": "t2"}})
    )

    paired = {m.tool_call_id: m.content for m in result["messages"] if getattr(m, "type", "") == "tool"}
    assert paired == {"a-slow": "slow:1", "b-fast": "fast:2"}


# -------------------------------------------------------------------- 提示词与状态


class _Recorder(_FakeChatModel):
    seen: list = []

    @property
    def _llm_type(self):
        return "loop-recorder"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(list(messages))
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="ok"))])


def test_system_prompt_is_sent_once_and_never_stored_in_state():
    model = _Recorder(seen=[])
    agent = create_native_agent(
        AgentDefinition(name="sys", system_prompt="固定人设"),
        model=model,
        tools=[],
        checkpointer=InMemoryCheckpointStore(),
        revision="loop-sys-v1",
    )
    result = asyncio.run(agent.run([{"role": "user", "content": "go"}], context=_context()))

    assert model.seen[0][0].type == "system"
    assert model.seen[0][0].content == "固定人设"
    assert [m.type for m in model.seen[0]] == ["system", "human"]
    # 状态里不能有 system：它一旦进 checkpoint，历史每次重放都会多一层提示词。
    assert not [m for m in result.state["messages"] if getattr(m, "type", "") == "system"]


def test_hooks_never_see_the_loop_owned_system_prompt():
    """钩子定位的是「除 system 之外的报文」，否则压缩层下标会整体偏移。"""
    seen: list[list[str]] = []

    class Spy:
        name = "spy"
        harness_layer = "repair"

        def before_model(self, call):
            seen.append([message["role"] for message in call.messages])
            return None

    model = _Recorder(seen=[])
    agent = create_native_agent(
        AgentDefinition(name="spy", system_prompt="固定人设"),
        model=model,
        tools=[],
        hooks=(Spy(),),
        checkpointer=InMemoryCheckpointStore(),
        revision="loop-spy-v1",
    )
    asyncio.run(agent.run([{"role": "user", "content": "go"}], context=_context()))

    assert seen == [["user"]]
    assert model.seen[0][0].content == "固定人设", "钩子看不到，但模型必须收到"


# ------------------------------------------------------------------ 中间件链顺序


class _Layer(Middleware):
    def __init__(self, name: str, log: list[str]) -> None:
        self.name = name
        self.harness_layer = "context"
        self._log = log

    async def awrap_model_call(self, request, handler):
        self._log.append(f"{self.name}:in")
        result = await handler(request)
        self._log.append(f"{self.name}:out")
        return result


def test_first_middleware_is_the_outermost_layer():
    log: list[str] = []

    async def terminal(request: LoopRequest):
        log.append("model")
        return AIMessage(content="done")

    chain = build_model_chain([_Layer("a", log), _Layer("b", log)], terminal)
    asyncio.run(chain(LoopRequest()))

    assert log == ["a:in", "b:in", "model", "b:out", "a:out"]


# ------------------------------------------------------------------ 未声明工具


def test_unknown_tool_is_rejected_instead_of_silently_dropped():
    """模型点名一个不存在的工具时必须失败。

    静默丢弃会造出一条「调用没有结果」的历史，下一轮请求直接被 provider 400 拒绝，
    而现场已经离开出错的那一步了。
    """

    class Loose(_FakeChatModel):
        @property
        def _llm_type(self):
            return "loop-loose"

        def bind_tools(self, tools, **kwargs):
            return self

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            return ChatResult(
                generations=[
                    ChatGeneration(
                        message=AIMessage(
                            content="",
                            tool_calls=[{"id": "x", "name": "ghost", "args": {}}],
                        )
                    )
                ]
            )

    from app.core.agent.engine import build_agent_loop

    loop = build_agent_loop(
        model=Loose(),
        tools=[],
        system_prompt=None,
        middleware=(),
        checkpointer=InMemoryCheckpointStore(),
    )
    with pytest.raises(ValueError, match="unknown tool"):
        asyncio.run(
            loop.ainvoke({"messages": [{"role": "user", "content": "go"}]}, {"configurable": {"thread_id": "t3"}})
        )


# ------------------------------------------------------------------ 状态回写


def test_tool_state_updates_land_before_the_next_model_call():
    """工具产生的状态必须在本步内可见，否则下一轮模型与状态会各说各话。"""

    async def write(arguments, scope):
        return StateUpdate(
            messages=(ToolMessage(content="noted", tool_call_id=scope.tool_call_id, name="note"),),
            state={"todos": [{"content": "记一笔", "status": "in_progress"}]},
        )

    class Model(_FakeChatModel):
        observed: list = []

        @property
        def _llm_type(self):
            return "loop-state"

        def bind_tools(self, tools, **kwargs):
            return self

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            if not any(message.type == "tool" for message in messages):
                return ChatResult(
                    generations=[
                        ChatGeneration(
                            message=AIMessage(
                                content="",
                                tool_calls=[{"id": "n1", "name": "note", "args": {}}],
                            )
                        )
                    ]
                )
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="done"))])

    model = Model()
    agent = create_native_agent(
        AgentDefinition(name="state", tools=("note",)),
        model=model,
        tools=[],
        middleware=(_NoteMiddleware(write),),
        checkpointer=InMemoryCheckpointStore(),
        revision="loop-state-v1",
    )
    result = asyncio.run(agent.run([{"role": "user", "content": "go"}], context=_context()))

    assert result.state["todos"] == [{"content": "记一笔", "status": "in_progress"}]
    assert result.state["qianzhi_model_calls"] == 2, "每次模型调用都要回写计数"


class _NoteMiddleware(Middleware):
    name = "note"
    harness_layer = "structure"

    def __init__(self, coroutine) -> None:
        self.tools = (HostTool(name="note", description="note", args_schema=Query, coroutine=coroutine),)
