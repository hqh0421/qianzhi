"""token 级流式通道（19/FR-6）验收。

口径：内核中性 stream sink（contextvar）+ 模型可选 astream 协议 + 循环
「无工具绑定才流式」的启用判定 + runtime 把 progress_callback 接成 sink。
provider 流式只回文本 delta（不回 tool_calls）是约束来源。
"""

from __future__ import annotations

import asyncio

from pydantic import BaseModel

from app.core.agent.engine import (
    AIMessage,
    HumanMessage,
    InMemoryCheckpointStore,
    reset_stream_sink,
    set_stream_sink,
)
from app.core.agent.engine.loop import build_agent_loop
from app.core.agent.engine.streaming import current_stream_sink, emit_delta


class ProbeArgs(BaseModel):
    pass


def test_sink_contextvar_scoping():
    """sink 按 contextvar 作用域：set/reset 间可见，reset 后归零。"""
    assert current_stream_sink() is None
    seen: list[str] = []

    def sink(text: str) -> None:
        seen.append(text)

    token = set_stream_sink(sink)
    try:
        assert current_stream_sink() is sink
        asyncio.run(emit_delta("你"))
        asyncio.run(emit_delta("好"))
        asyncio.run(emit_delta(""))  # 空片段不触 sink
    finally:
        reset_stream_sink(token)
    assert seen == ["你", "好"]
    assert current_stream_sink() is None


def test_reasoning_sink_scoping_and_isolation():
    """思考 sink 独立于正文 sink：各自透传，互不串道。"""
    from app.core.agent.engine.streaming import (
        current_reasoning_sink,
        emit_reasoning_delta,
        reset_reasoning_sink,
        set_reasoning_sink,
    )

    assert current_reasoning_sink() is None
    body: list[str] = []
    thinking: list[str] = []
    body_token = set_stream_sink(lambda text: body.append(text))
    reasoning_token = set_reasoning_sink(lambda text: thinking.append(text))
    try:
        asyncio.run(emit_reasoning_delta("先确认日期"))
        asyncio.run(emit_delta("今天是周五"))
        asyncio.run(emit_reasoning_delta(""))  # 空片段不触 sink
    finally:
        reset_stream_sink(body_token)
        reset_reasoning_sink(reasoning_token)
    assert thinking == ["先确认日期"]
    assert body == ["今天是周五"]
    assert current_reasoning_sink() is None


def test_provider_events_split_reasoning_from_content():
    """provider 层拆分：reasoning_content 走 reasoning_delta，content 走 text_delta。

    合并进同一 text_delta 会让模型思考原话流进回复正文（历史缺陷）。
    """
    from types import SimpleNamespace

    from app.core.model.provider_events import chat_completion_stream_events

    def _chunk(content=None, reasoning=None, finish=None):
        delta = SimpleNamespace(content=content, reasoning_content=reasoning, tool_calls=None)
        return SimpleNamespace(usage=None, choices=[SimpleNamespace(delta=delta, finish_reason=finish)])

    class FakeCompletions:
        @staticmethod
        async def create(**_payload):
            async def _stream():
                yield _chunk(reasoning="先确认日期，")
                yield _chunk(reasoning="再确定交易日。")
                yield _chunk(content="## 概览")
                yield _chunk(finish="stop")
            return _stream()

    class FakeProvider:
        class client:  # noqa: N801 - 桩命名对齐 provider 属性链
            class chat:  # noqa: N801
                class completions:  # noqa: N801
                    create = FakeCompletions.create

    async def _collect():
        return [
            event
            async for event in chat_completion_stream_events(
                provider=FakeProvider(),
                model="probe",
                messages=[],
                temperature=None,
                max_tokens=None,
                tools=None,
                thinking_level=None,
            )
        ]

    events = asyncio.run(_collect())
    assert [e["type"] for e in events] == ["reasoning_delta", "reasoning_delta", "text_delta", "finish"]
    assert events[0]["text"] == "先确认日期，"
    assert events[2]["text"] == "## 概览"


class StreamingTextModel:
    """实现可选 astream 协议的文本桩：逐片段透传并聚合。"""

    def __init__(self):
        self.bound_names = ()
        self.streamed = False

    def bind_tools(self, tools, **kwargs):
        self.bound_names = tuple(t.name for t in tools)
        return self

    async def astream(self, messages):
        self.streamed = True
        for chunk in ("收敛", "完成"):
            await emit_delta(chunk)
        return AIMessage(content="收敛完成")

    async def ainvoke(self, messages):
        raise AssertionError("无工具轮且有 sink 时必须走 astream，不应降级 ainvoke")


def test_loop_uses_streaming_on_toolless_round_with_sink():
    """无工具轮 + sink 存在 → 走 astream，片段按序透传，聚合消息进状态。"""
    seen: list[str] = []
    token = set_stream_sink(lambda text: seen.append(text))
    try:
        loop = build_agent_loop(
            model=StreamingTextModel(),
            tools=[],  # 无工具绑定 → 流式启用
            system_prompt=None,
            middleware=(),
            checkpointer=InMemoryCheckpointStore(),
        )
        result = asyncio.run(
            loop.ainvoke({"messages": [HumanMessage(content="总结一下")]}, {"configurable": {"thread_id": "s1"}})
        )
    finally:
        reset_stream_sink(token)
    assert seen == ["收敛", "完成"], "片段必须按序透传"
    assert result["messages"][-1].content == "收敛完成"


def test_toolbound_round_streams_with_tool_call_aggregation():
    """工具轮全轮流式（19/FR-6）：astream 聚合 provider 分片 tool_calls，语义完整。

    provider events 协议：text_delta 逐片段透传 + finish 回传聚合后的
    tool_calls——循环收到完整工具调用照常派发，文本增量同步透传 UI。
    """
    from app.core.agent.engine import HostTool, ToolScope

    class EventsModel:
        def __init__(self):
            self.bound_names = ()
            self.streamed = False

        def bind_tools(self, tools, **kwargs):
            self.bound_names = tuple(t.name for t in tools)
            return self

        async def astream(self, messages):
            from app.core.agent.engine.streaming import emit_delta

            self.streamed = True
            tool_results = sum(getattr(m, "type", "") == "tool" for m in messages)
            if tool_results == 0:
                await emit_delta("查一下")
                return AIMessage(content="", tool_calls=[{"id": "c1", "name": "probe", "args": {}}],
                                 response_metadata={"finish_reason": "tool_calls", "streamed": True})
            await emit_delta("完成")
            return AIMessage(content="probe done",
                             response_metadata={"finish_reason": "stop", "streamed": True})

    async def probe(_args, _scope: ToolScope):
        return "probed"

    seen: list[str] = []
    token = set_stream_sink(lambda text: seen.append(text))
    try:
        loop = build_agent_loop(
            model=EventsModel(),
            tools=[HostTool(name="probe", description="p", args_schema=ProbeArgs, coroutine=probe)],
            system_prompt=None,
            middleware=(),
            checkpointer=InMemoryCheckpointStore(),
        )
        result = asyncio.run(
            loop.ainvoke({"messages": [HumanMessage(content="探查")]}, {"configurable": {"thread_id": "s2"}})
        )
    finally:
        reset_stream_sink(token)
    assert result["messages"][-1].content == "probe done"
    assert seen == ["查一下", "完成"], "工具轮文本增量也要透传（19/FR-6 全轮流式）"


def test_no_sink_falls_back_to_ainvoke():
    """无 sink（非流式上下文/生产默认关）→ astream 协议不启用，走 ainvoke。"""

    class Counting:
        def __init__(self):
            self.ainvoke_called = False
            self.astream_called = False

        def bind_tools(self, tools, **kwargs):
            return self

        async def astream(self, messages):
            self.astream_called = True
            await emit_delta("x")
            return AIMessage(content="x")

        async def ainvoke(self, messages):
            self.ainvoke_called = True
            return AIMessage(content="done")

    counting = Counting()
    assert current_stream_sink() is None
    loop = build_agent_loop(
        model=counting,
        tools=[],
        system_prompt=None,
        middleware=(),
        checkpointer=InMemoryCheckpointStore(),
    )
    result = asyncio.run(
        loop.ainvoke({"messages": [HumanMessage(content="hi")]}, {"configurable": {"thread_id": "s3"}})
    )
    assert result["messages"][-1].content == "done"
    assert counting.ainvoke_called and not counting.astream_called
