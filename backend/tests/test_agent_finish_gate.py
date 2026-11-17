"""收尾否决门（19/FR-1）：内核级 premature-completion nudge，对齐 Claude Code 类 harness。

机制口径：
* 循环在模型收尾（无 tool_calls）时调 ``Middleware.finish_gate``——任一中间件返回
  状态更新即否决收尾、注入修正并续跑；内核不知道业务语义（计划是否完成），只提供机制。
* 计划契约实现 gate：第一次提前收尾注入修正（继续完成既有计划），第二次直接 raise
  ——fail-closed 不松动，次数由契约层经 state 计数自管。
* 修正消息是 **HumanMessage**：历史尾部为 AI 文本时，ToolMessage 无前置 tool_call
  会被 OpenAI 兼容 API 拒；user 角色合法且语义等价（harness 侧修正指令）。
"""

from __future__ import annotations

import asyncio

import pytest
from pydantic import BaseModel

from app.core.agent.engine import InMemoryCheckpointStore
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.framework.required_plan import RequiredPlanMiddleware
from app.core.agent.harness import create_native_agent
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult


class Empty(BaseModel):
    pass


def _runtime(model, *, executions, max_steps=14):
    async def execute(_payload, _session):
        executions.append("work")
        return AgentToolExecutionResult(ok=True, summary="work completed")

    return create_native_agent(
        AgentDefinition(name="planner", tools=("write_todos", "do_work"), max_steps=max_steps,
                        execution_mode="plan_and_execute"),
        model=model,
        tools=[AgentToolDefinition(name="do_work", title="W", description="w", category="test",
                                   input_model=Empty, executor=execute)],
        middleware=(RequiredPlanMiddleware(),),
        checkpointer=InMemoryCheckpointStore(),
        revision="finish-gate-v1",
    )


def _context():
    return AgentExecutionContext(workspace_id="w", conversation_id="c", actor_user_id="u")


class MessageDrivenModel:
    """消息驱动确定性桩：修正注解到达后按契约完成，否则第一次收尾、第二次继续收尾。"""

    def __init__(self, *, nudge_complies: bool):
        self.nudge_complies = nudge_complies
        self.bound_names = ()
        self.model_calls = 0

    def bind_tools(self, tools, **kwargs):
        self.bound_names = tuple(t.name for t in tools)
        return self

    async def ainvoke(self, messages, **kwargs):
        self.model_calls += 1
        from app.core.agent.engine import AIMessage

        nudged = any("PLAN-GATE" in str(getattr(m, "content", "")) for m in messages)
        if self.bound_names == ("write_todos",):
            return AIMessage(content="", tool_calls=[{
                "id": "p1", "name": "write_todos",
                "args": {"todos": [{"content": "写文件", "status": "in_progress"}]},
            }])
        if self.bound_names == ("do_work", "write_todos"):
            if not nudged:
                if self.model_calls == 2:
                    return AIMessage(content="", tool_calls=[{"id": "w1", "name": "do_work", "args": {}}])
                return AIMessage(content="提前收尾")
            if not self.nudge_complies:
                return AIMessage(content="再次提前收尾")
            # 修正后：计划尚未完成时更新为 completed；已 completed 则收尾
            # （桩无记忆，用消息里的计划更新结果判定）。
            plan_completed = any(
                '"status": "completed"' in str(getattr(m, "content", ""))
                or "'status': 'completed'" in str(getattr(m, "content", ""))
                for m in messages
                if getattr(m, "type", "") == "tool"
            )
            if plan_completed:
                return AIMessage(content="verified result")
            return AIMessage(content="", tool_calls=[{
                "id": "p2", "name": "write_todos",
                "args": {"todos": [{"content": "写文件", "status": "completed"}]},
            }])
        return AIMessage(content="verified result")


def test_premature_finish_is_nudged_once_then_completes():
    """第一次提前收尾被否决并修正；修正后模型按契约完成 → succeeded。"""
    executions: list = []
    model = MessageDrivenModel(nudge_complies=True)
    runtime = _runtime(model, executions=executions)
    result = asyncio.run(
        runtime.run([{"role": "user", "content": "复杂任务"}], context=_context())
    )
    assert result.status == "succeeded"
    assert result.content == "verified result"
    assert executions == ["work"], "do_work 必须真实执行过"
    # 修正注解确实注入过（模型收到了 PLAN-GATE 标记）
    assert model.model_calls >= 4, "修正后模型应至少再被调用一次"


def test_second_premature_finish_fails_closed():
    """两次提前收尾：第一次修正、第二次 fail-closed 拒绝——契约不松动。"""
    model = MessageDrivenModel(nudge_complies=False)
    runtime = _runtime(model, executions=[])
    with pytest.raises(RuntimeError, match="incomplete todos"):
        asyncio.run(runtime.run([{"role": "user", "content": "复杂任务"}], context=_context()))


def test_finish_without_plan_still_raises_immediately():
    """无计划收尾不进否决门（fail-closed 原样）——收窄工具集下仍收尾的模型直接拒绝。"""
    from app.core.agent.engine import AIMessage

    class NoPlan:
        def __init__(self):
            self.bound_names = ()

        def bind_tools(self, tools, **kwargs):
            self.bound_names = tuple(t.name for t in tools)
            return self

        async def ainvoke(self, messages, **kwargs):
            assert self.bound_names == ("write_todos",), "未建计划前只应看到 write_todos"
            return AIMessage(content="直接收尾")

    runtime = _runtime(NoPlan(), executions=[])
    with pytest.raises(RuntimeError, match="before creating a plan"):
        asyncio.run(runtime.run([{"role": "user", "content": "复杂任务"}], context=_context()))


def test_completed_todos_without_evidence_fails_closed():
    """执行失败后仍勾完成：收尾时证据校验 fail-closed（证据伪造类不重试）。

    真实路径：in_progress 计划 → do_work 失败（ok=False）→ 模型改 completed →
    收尾 → 无成功执行消息 → 契约拒绝。
    """
    from app.core.agent.engine import AIMessage

    class RetryCompletedOnFailure:
        def __init__(self):
            self.bound_names = ()
            self.turn = 0

        def bind_tools(self, tools, **kwargs):
            self.bound_names = tuple(t.name for t in tools)
            return self

        async def ainvoke(self, messages, **kwargs):
            self.turn += 1
            if self.bound_names == ("write_todos",):
                return AIMessage(content="", tool_calls=[{
                    "id": "p1", "name": "write_todos",
                    "args": {"todos": [{"content": "写文件", "status": "in_progress"}]},
                }])
            if self.bound_names == ("do_work", "write_todos"):
                if self.turn == 2:
                    return AIMessage(content="", tool_calls=[{"id": "w1", "name": "do_work", "args": {}}])
                # do_work 已失败：仍把 todo 勾成 completed（伪造完成）
                return AIMessage(content="", tool_calls=[{
                    "id": "p2", "name": "write_todos",
                    "args": {"todos": [{"content": "写文件", "status": "completed"}]},
                }])
            return AIMessage(content="宣称完成")

    async def execute(_payload, _session):
        return AgentToolExecutionResult(ok=False, summary="work failed")

    runtime = create_native_agent(
        AgentDefinition(name="planner", tools=("write_todos", "do_work"), max_steps=14,
                        execution_mode="plan_and_execute"),
        model=RetryCompletedOnFailure(),
        tools=[AgentToolDefinition(name="do_work", title="W", description="w", category="test",
                                   input_model=Empty, executor=execute)],
        middleware=(RequiredPlanMiddleware(),),
        checkpointer=InMemoryCheckpointStore(),
        revision="finish-gate-fail-v1",
    )
    # 真实契约行为：伪造完成在 write_todos 证据校验层被拦（todo 停在 in_progress），
    # 收尾否决门第一次修正、模型仍宣称完成 → 第二次 fail-closed 拒绝
    # （incomplete todos 口径——evidence 分支为防御纵深，该场景不可达）。
    with pytest.raises(RuntimeError, match="incomplete todos"):
        asyncio.run(runtime.run([{"role": "user", "content": "复杂任务"}], context=_context()))


def test_gate_is_inert_for_straightforward_completion():
    """正常完成路径 gate 不介入（无修正注解、无额外模型调用）。"""
    from app.core.agent.engine import AIMessage

    class StraightModel:
        def __init__(self):
            self.bound_names = ()
            self.calls = 0

        def bind_tools(self, tools, **kwargs):
            self.bound_names = tuple(t.name for t in tools)
            return self

        async def ainvoke(self, messages, **kwargs):
            self.calls += 1
            assert not any("PLAN-GATE" in str(getattr(m, "content", "")) for m in messages), \
                "正常完成不应出现修正注解"
            if self.bound_names == ("write_todos",):
                return AIMessage(content="", tool_calls=[{
                    "id": "p1", "name": "write_todos",
                    "args": {"todos": [{"content": "写文件", "status": "in_progress"}]},
                }])
            if self.bound_names == ("do_work", "write_todos"):
                do_work_done = any(
                    '"summary": "work completed"' in str(getattr(m, "content", ""))
                    for m in messages
                    if getattr(m, "type", "") == "tool"
                )
                if not do_work_done:
                    return AIMessage(content="", tool_calls=[{"id": "w1", "name": "do_work", "args": {}}])
                return AIMessage(content="", tool_calls=[{
                    "id": "p2", "name": "write_todos",
                    "args": {"todos": [{"content": "写文件", "status": "completed"}]},
                }])
            return AIMessage(content="verified result")

    executions: list = []
    model = StraightModel()
    runtime = _runtime(model, executions=executions)
    result = asyncio.run(runtime.run([{"role": "user", "content": "复杂任务"}], context=_context()))
    assert result.status == "succeeded"
    assert "PLAN-GATE" not in result.content
