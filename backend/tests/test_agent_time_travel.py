"""时间旅行回放（19/FR-5）：LangGraph time-travel 的自研对齐形态。

验收口径：两轮会话后从第一轮的指定 checkpoint 重放，状态回到该时点重跑；
桩轮次递增证明回放真的从历史时点重跑了执行；不存在的 checkpoint_id 显式
报错并给运维指引。副作用幂等由账本层把守（真实 PG 门禁覆盖），本文件聚焦
内核回放机制。
"""

from __future__ import annotations

import asyncio

from pydantic import BaseModel

from app.core.agent.engine import AIMessage, InMemoryCheckpointStore
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.harness import create_native_agent
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult


class Empty(BaseModel):
    pass


class ReplayModel:
    """两轮脚本：每轮 执行→收尾（react 口径，聚焦回放机制本身）。"""

    def __init__(self):
        self.bound_names = ()
        self.rounds = 0
        self.model_calls = 0

    def bind_tools(self, tools, **kwargs):
        self.bound_names = tuple(t.name for t in tools)
        return self

    async def ainvoke(self, messages, **kwargs):
        self.model_calls += 1
        tool_results = sum(getattr(m, "type", "") == "tool" for m in messages)
        if tool_results == 0:
            self.rounds += 1
            return AIMessage(content="", tool_calls=[{
                "id": f"w-{self.rounds}", "name": "do_work", "args": {},
            }])
        return AIMessage(content=f"verified round-{self.rounds}")


def _runtime(store, executions):
    async def execute(_payload, _session):
        executions.append("work")
        return AgentToolExecutionResult(ok=True, summary="work completed")

    return create_native_agent(
        AgentDefinition(name="traveler", tools=("do_work",), max_steps=14),
        model=ReplayModel(),
        tools=[AgentToolDefinition(name="do_work", title="W", description="w", category="test",
                                   input_model=Empty, executor=execute)],
        middleware=(),  # 时间旅行聚焦纯内核循环的回放机制
        checkpointer=store,
        revision="time-travel-v1",
    )


def test_replay_from_checkpoint_reruns_from_that_point():
    """回放语义：从指定 checkpoint 重跑，执行真的从历史时点再来一轮。"""
    store = InMemoryCheckpointStore()
    executions: list = []
    runtime = _runtime(store, executions)
    context = AgentExecutionContext(workspace_id="w", conversation_id="c", actor_user_id="u")

    first = asyncio.run(runtime.run([{"role": "user", "content": "round one"}], context=context))
    assert first.status == "succeeded"
    assert executions == ["work"]
    history = asyncio.run(runtime.history(context=context))
    assert len(history) > 1, "一轮应产生多个快照"
    # 目标时点：首轮最早的快照（agent 步发出 do_work 调用、结果尚未执行）——
    # 回放应从该点重跑 tools 步 → 副作用再次执行（桩计数递增）。
    target = history[-1].checkpoint_id
    model_before = runtime._loop.model.model_calls

    second = asyncio.run(runtime.run(
        [{"role": "user", "content": "round two"}],
        context=AgentExecutionContext(workspace_id="w", conversation_id="c2", actor_user_id="u"),
    ))
    assert second.status == "succeeded"

    replayed = asyncio.run(runtime.replay_from(
        target, context=AgentExecutionContext(workspace_id="w", conversation_id="c", actor_user_id="u")))
    assert replayed.status == "succeeded", f"回放应收敛：{replayed.status} {replayed.content[:80]}"
    # 回放从历史时点重跑：do_work 再次执行（副作用重放），模型调用发生
    assert len(executions) == 3, f"首轮1+第二轮1+回放1：executions={executions}"
    assert runtime._loop.model.model_calls > model_before


def test_replay_unknown_checkpoint_fails_with_operator_guidance():
    store = InMemoryCheckpointStore()
    executions: list = []
    runtime = _runtime(store, executions)
    context = AgentExecutionContext(workspace_id="w", conversation_id="c", actor_user_id="u")
    asyncio.run(runtime.run([{"role": "user", "content": "round one"}], context=context))
    try:
        asyncio.run(runtime.replay_from("no-such-checkpoint", context=context))
    except ValueError as exc:
        assert "Replay snapshot not found" in str(exc)
        assert "GraphRuntime.history()" in str(exc), "报错必须给运维指引"
    else:
        raise AssertionError("未知 checkpoint 必须显式报错")
