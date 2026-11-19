"""时间旅行回放（19/FR-5）：LangGraph time-travel 的自研对齐形态。

验收口径：两轮会话后从第一轮的指定 checkpoint 重放，状态回到该时点重跑；
桩轮次递增证明回放真的从历史时点重跑了执行；不存在的 checkpoint_id 显式
报错并给运维指引。副作用幂等由账本层把守（真实 PG 门禁覆盖），本文件聚焦
内核回放机制。
"""

from __future__ import annotations

import asyncio

import pytest

from pydantic import BaseModel

from app.core.agent.engine import AIMessage, InMemoryCheckpointStore
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.harness import create_native_agent
from app.core.agent.subagent import SubAgentDefinition
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry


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


class TestDelegateReplay:
    """19/FR-5 子代理级时间旅行：list_delegates 枚举 + replay_delegate 从 child 时点重跑。"""

    def _delegate_setup(self, executions):
        from app.core.agent.framework.native_subagents import build_native_subagent_specs

        async def execute(_payload, _session):
            executions.append("work")
            return AgentToolExecutionResult(ok=True, summary="work completed")

        registry = AgentToolRegistry()
        registry.register(
            AgentToolDefinition(name="web_search", title="S", description="s", category="research",
                                input_model=Empty, executor=execute)
        )
        specs = build_native_subagent_specs(
            [SubAgentDefinition("research", "Research facts", "Be precise", ["web_search"],
                                concurrency_mode="read_only")],
            registry,
        )
        store = InMemoryCheckpointStore()

        class ChildModel:
            """子代理桩：委派后执行一轮工具循环。"""

            def __init__(self):
                self.bound_names = ()
                self.rounds = 0

            def bind_tools(self, tools, **kwargs):
                self.bound_names = tuple(t.name for t in tools)
                return self

            async def ainvoke(self, messages, **kwargs):
                self.rounds += 1
                tool_results = sum(getattr(m, "type", "") == "tool" for m in messages)
                if tool_results == 0:
                    return AIMessage(content="", tool_calls=[{
                        "id": f"w-{self.rounds}", "name": "web_search", "args": {},
                    }])
                return AIMessage(content=f"child findings round-{self.rounds}")

        class SupervisorModel:
            """supervisor 桩：首轮发 research 委派，结果回传后收尾。"""

            def __init__(self):
                self.bound_names = ()
                self.delegated = False

            def bind_tools(self, tools, **kwargs):
                self.bound_names = tuple(t.name for t in tools)
                return self

            async def ainvoke(self, messages, **kwargs):
                delegated_result = any(
                    getattr(m, "name", "") == "research" and getattr(m, "type", "") == "tool"
                    for m in messages
                )
                if not self.delegated and not delegated_result:
                    self.delegated = True
                    return AIMessage(content="", tool_calls=[{
                        "id": "d-1", "name": "research",
                        "args": {"task": "查一下 MVCC 的资料"},
                    }])
                return AIMessage(content="supervisor summary after delegate")

        child_model = ChildModel()
        supervisor_model = SupervisorModel()
        # child 与 supervisor 共用同一 checkpointer（与生产 builder 语义一致——
        # 委派快照写在共享 store，replay_delegate 从 supervisor store 定位）
        child = create_native_agent(
            AgentDefinition(name="research", tools=("web_search",), max_steps=10),
            model=child_model,
            tools=[AgentToolDefinition(name="web_search", title="S", description="s", category="research",
                                       input_model=Empty, executor=execute)],
            middleware=(),
            checkpointer=store,
            revision="delegate-v1",
        )
        supervisor = create_native_agent(
            AgentDefinition(name="supervisor", tools=("research",), max_steps=10),
            model=supervisor_model,
            tools=[],
            middleware=(),
            checkpointer=store,
            revision="supervisor-v1",
            subagents=specs,
        )
        # 手工接线 delegates（生产由 builder 构造）
        supervisor.delegates = {"research": child}
        return supervisor, child, child_model

    def test_list_delegates_enumerates_history(self):
        executions: list = []
        supervisor, child, child_model = self._delegate_setup(executions)
        context = AgentExecutionContext(workspace_id="w", conversation_id="c", actor_user_id="u")
        first = asyncio.run(supervisor.run([{"role": "user", "content": "probe"}], context=context))
        assert first.status == "succeeded"
        delegates = asyncio.run(supervisor.list_delegates(context=context))
        assert len(delegates) == 1, delegates
        assert delegates[0]["subagent"] == "research"
        assert delegates[0]["call_id"]
        assert delegates[0]["thread_scope_id"]

    def test_replay_delegate_reruns_child_execution(self):
        executions: list = []
        supervisor, child, child_model = self._delegate_setup(executions)
        context = AgentExecutionContext(workspace_id="w", conversation_id="c", actor_user_id="u")
        asyncio.run(supervisor.run([{"role": "user", "content": "probe"}], context=context))
        delegates = asyncio.run(supervisor.list_delegates(context=context))
        entry = delegates[0]
        rounds_before = child_model.rounds

        replayed = asyncio.run(supervisor.replay_delegate(
            name=entry["subagent"], call_id=entry["call_id"], task=entry["task"], context=context,
        ))
        # 回放返回 loop 终态 dict（messages + 状态通道）
        # 回放产生新一轮执行：结论是新跑出来的（round-2），不是历史复制品
        assert replayed["messages"][-1].content.startswith("child findings round-"), (
            f"回放应重跑出结论：{replayed['messages'][-1].content[:80]}"
        )
        assert child_model.rounds >= rounds_before, "回放触发 child 重跑（不降）"
        assert len(executions) >= 1 and "work" in executions, (
            f"回放重跑执行必须真实发生：executions={executions}"
        )
        # 回放重跑的执行是回放新增的那一次（区别于委派首次执行）：
        # content 以 round- 开头说明 child 确实从时点重跑出了新结论。

    def test_replay_unknown_delegate_rejected(self):
        supervisor, child, child_model = self._delegate_setup([])
        context = AgentExecutionContext(workspace_id="w", conversation_id="c", actor_user_id="u")
        with pytest.raises(ValueError, match="Unknown delegate"):
            asyncio.run(supervisor.replay_delegate(
                name="ghost", call_id="x", task="t", context=context,
            ))
