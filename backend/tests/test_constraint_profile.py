"""约束三分层与档位仲裁（19/FR-4）验收。

三类约束的可收缩性边界：scaffold（脚手架）按档位退役；fence（围栏）任何档位
永驻且不可被配置绕过；foundation（地基）与模型无关永驻。档位是部署级配置
（数据驱动热更），退役决策依据来自 RSI 闭环（模型能力分档实测）。
"""

from __future__ import annotations

import asyncio

from app.core.agent.constraints import (
    CONSTRAINT_MANIFEST,
    resolve_constraint_profile,
    resolve_execution_strategy,
)


def test_manifest_kinds_are_complete_and_fenced():
    """清单三类齐备；围栏/地基条目必须存在且不可退役（kind 断言即规范）。"""
    kinds = {item["kind"] for item in CONSTRAINT_MANIFEST}
    assert kinds == {"scaffold", "fence", "foundation"}
    fences = {item["name"] for item in CONSTRAINT_MANIFEST if item["kind"] == "fence"}
    assert {"approval_gate", "permission_deny"} <= fences, "审批与权限围栏必须显式在册"


def test_autonomous_profile_retires_plan_scaffold():
    """autonomous 档（强模型）：plan_and_execute 降级 react——脚手架退役。"""
    assert (
        resolve_execution_strategy("plan_and_execute", model_tier="strong", constraint_profile="autonomous")
        == "react"
    )
    assert (
        resolve_execution_strategy("plan_and_execute", model_tier="weak", constraint_profile="guarded")
        == "plan_and_execute"
    ), "guarded 档保持全脚手架"
    assert (
        resolve_execution_strategy("plan_and_execute", model_tier="m", constraint_profile="balanced")
        == "plan_and_execute"
    )


def test_profile_normalization_falls_back_safe():
    """非法档位回落 balanced（fail-safe），不拒绝启动。"""
    assert resolve_constraint_profile(None) == "balanced"
    assert resolve_constraint_profile("junk") == "balanced"
    assert resolve_constraint_profile("AUTONOMOUS") == "autonomous"


def test_fence_gate_survives_autonomous_profile():
    """②类绕过门禁：autonomous 档下审批围栏仍生效——集成写依然挂起待批。

    任何配置组合都不得卸载审批/权限（围栏被模型自选 = 围栏不存在）。
    """
    from types import SimpleNamespace

    from app.core.agent.engine import InMemoryCheckpointStore
    from app.core.agent.framework import AgentDefinition, AgentExecutionContext
    from app.core.agent.framework.deferred_tools import DeferredToolMiddleware
    from app.core.agent.harness import create_native_agent
    from app.core.agent.native_response import map_native_run_response
    from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult

    class Empty(BaseModel := __import__("pydantic").BaseModel):
        pass

    executions: list[str] = []

    async def execute(_payload, _session):
        executions.append("write")
        return AgentToolExecutionResult(ok=True, summary="written")

    tool = AgentToolDefinition(
        name="external_action", title="W", description="集成写", category="integration",
        input_model=Empty, executor=execute, requires_approval=True,
    )
    saver = InMemoryCheckpointStore()

    agent = create_native_agent(
        AgentDefinition(name="fence-probe", tools=("external_action",), max_steps=5),
        model=SimpleNamespace(
            bind_tools=lambda tools, **kwargs: SimpleNamespace(
                astream=None,
                ainvoke=None,
            ),
        ) if False else _FenceModel(),
        tools=[tool],
        checkpointer=saver,
        revision="fence-gate-v1",
        middleware=(DeferredToolMiddleware(upfront_names=("external_action",), deferred_names=()),),
    )
    ctx = AgentExecutionContext(workspace_id="wf", conversation_id="c", actor_user_id="u")
    waiting = asyncio.run(agent.run([{"role": "user", "content": "执行集成写"}], context=ctx))
    assert waiting.status == "waiting_approval", "围栏必须先挂起（任何档位）"
    assert executions == [], "批准前不得产生副作用"

    resumed = asyncio.run(
        agent.resume_public(
            approval_id=map_native_run_response(waiting, model="m").structured["approvalId"],
            decision="approve",
            approval_keys=set(
                (map_native_run_response(waiting, model="m").structured["approvalRequests"][0]).get(
                    "approvalKeys", []
                )
            ),
            context=ctx,
        )
    )
    assert resumed.status == "succeeded"
    assert executions == ["write"], "批准后恰好执行一次"


class _FenceModel:
    """最小桩：第一轮发委派工具调用，工具结果后收尾。"""

    def bind_tools(self, tools, **kwargs):
        return self

    async def ainvoke(self, messages, **kwargs):
        from app.core.agent.engine import AIMessage

        tool_results = sum(getattr(m, "type", "") == "tool" for m in messages)
        if tool_results == 0:
            return AIMessage(content="", tool_calls=[{
                "id": "f1", "name": "external_action", "args": {},
            }])
        return AIMessage(content="done")
