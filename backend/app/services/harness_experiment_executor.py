"""实验执行器：把一条 (variant, case) 真正跑出来（FR-5）。

默认实现直连 **Native** 子代理运行时，不创建会话、不写 messages 表——这是
FR-7「实验不产生用户可见会话」的落点。执行器只上报事实（ok/token/输出片段），
是否算失败、预算是否超限由实验状态机判定，执行器不做业务判断。

为什么必须是 Native
-------------------
生产对话链路走 Native（`graph_runtime` + `framework/native_subagents`），而这里
原先走的是 Legacy `run_subagent`。两条链路的循环、预算护栏、子代理降级语义都
不同，于是「实验测出来的提升」未必在线上成立——这是 RSI 结论能否迁移的前提。
改用 Native 之后，实验与生产共用同一份执行内核，唯一差别只剩「不落库」。

不落库的实现方式是用进程内快照（`InMemoryCheckpointStore`）而不是生产用的
PostgreSQL 快照：实验不该在库里留下半程状态，也不该让两次实验互相干扰。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Protocol

from app.config import settings
from app.core.agent.rsi.experiment import RunOutcome
from app.core.agent.subagent import SubAgentDefinition
from app.libs.logging import get_logger

logger = get_logger("services.harness_experiment_executor")

MAX_EXCERPT_CHARS = 4000

#: 实验没有真实登录用户时使用的执行身份。工具拿到的 trusted_actor_id 就是它，
#: 因此不会误用某个真实用户的权限范围——比随便挑一个用户安全。
EXPERIMENT_ACTOR = "harness:rsi"


@dataclass(frozen=True)
class CaseRequest:
    workspace_id: str
    subagent_id: str
    case_id: str
    user_message: str
    spec: dict
    # 实验发起人。工具执行需要可信身份，缺省时退化为 EXPERIMENT_ACTOR 而不是
    # 复用某个真实用户。
    actor_user_id: str | None = None


class CaseExecutor(Protocol):
    """可注入的执行器协议：测试用假执行器，生产用 `SubagentCaseExecutor`。"""

    async def execute(self, request: CaseRequest) -> RunOutcome: ...


def apply_spec_override(definition: SubAgentDefinition, spec: dict) -> SubAgentDefinition:
    """把候选 spec 覆盖到子代理定义上。

    工具只允许在原有集合内收窄：越权工具在这里被丢弃而不是报错，
    因为候选在提案阶段已经过冻结边界校验，此处只做防御性收口。
    """
    changes: dict[str, Any] = {}
    instructions = spec.get("instructions")
    if isinstance(instructions, str) and instructions.strip():
        changes["system_prompt"] = instructions
    tool_names = spec.get("toolNames")
    if isinstance(tool_names, list):
        allowed = set(definition.tools)
        changes["tools"] = [name for name in tool_names if name in allowed]
    max_steps = spec.get("maxSteps")
    if isinstance(max_steps, int) and not isinstance(max_steps, bool) and max_steps > 0:
        changes["max_steps"] = max_steps
    strategy = spec.get("executionStrategy")
    if strategy in {"auto", "react", "plan_and_execute"}:
        changes["execution_strategy"] = strategy
    return replace(definition, **changes) if changes else definition


class SubagentCaseExecutor:
    """生产执行器（Native）。需要工作区已配置可用的默认语言模型。

    说明：本类在单测中不被真实调用（测试注入假执行器）；与真实模型/工具的联调
    必须在有模型的开发环境跑一次，未跑通前不得声称 FR-5 已端到端验证。
    """

    def __init__(self, session) -> None:
        self._session = session

    async def execute(self, request: CaseRequest) -> RunOutcome:
        if not request.user_message.strip():
            return RunOutcome(ok=False, error_code="case_message_missing", error_message="case 缺少 userMessage")

        from app.core.agent.agents import create_default_subagent_registry
        from app.core.agent.dynamic_tools.registry_provider import load_agent_tool_registry
        from app.core.agent.engine import InMemoryCheckpointStore
        from app.core.agent.framework.contracts import AgentExecutionContext
        from app.core.agent.framework.native_subagents import build_native_subagent_specs
        from app.core.agent.framework.required_plan import RequiredPlanMiddleware
        from app.core.agent.harness import create_native_agent
        from app.core.agent.harness.middleware import (
            ContextMiddleware,
            PatchToolCallsMiddleware,
            SummarizationMiddleware,
        )
        from app.core.agent.harness.stack import build_harness_stack
        from app.core.agent.harness.tokens import input_token_budget
        from app.core.agent.subagent_strategy import resolve_subagent_execution_strategy
        from app.core.agent.usage import sum_usage
        from app.services.model_service import ModelConfigService

        definition = create_default_subagent_registry().get(request.subagent_id)
        if definition is None:
            return RunOutcome(
                ok=False,
                error_code="unknown_subagent",
                error_message=f"未知子代理：{request.subagent_id}",
            )

        model_config = await ModelConfigService(self._session).get_default_config(
            "llm", request.workspace_id
        )
        if model_config is None or model_config.provider_id == "mock" or not model_config.api_key.strip():
            return RunOutcome(
                ok=False,
                error_code="model_unavailable",
                error_message="工作区未配置可用的默认语言模型",
            )

        effective = apply_spec_override(definition, request.spec)
        registry = await load_agent_tool_registry(
            session=self._session, workspace_id=request.workspace_id
        )
        # 与生产同口径地解析执行策略：候选里的 executionStrategy 只有在这里被真正
        # 采纳，实验结论才对得上「如果上线会怎样」。
        strategy = resolve_subagent_execution_strategy(
            request.user_message, effective.execution_strategy
        ).selected
        try:
            spec = build_native_subagent_specs([effective], registry)[0]
            extra_middleware: tuple[Any, ...] = ()
            if strategy == "plan_and_execute":
                # Native 的计划模式要求 write_todos 在工具清单里，且必须挂一个
                # required-plan 中间件；两者都是 fail-closed 契约的一部分。
                # 注意 AgentDefinition 是 Pydantic 冻结模型，只能 model_copy，
                # 用 dataclasses.replace 会直接抛 TypeError。
                spec = replace(
                    spec,
                    definition=spec.definition.model_copy(
                        update={
                            "execution_mode": "plan_and_execute",
                            "tools": (*spec.definition.tools, "write_todos"),
                        }
                    ),
                )
                extra_middleware = (RequiredPlanMiddleware(),)
            # 与生产同一个装配点：实验跑的就是线上那套栈，顺序不可能分叉。
            stack = build_harness_stack(
                hooks=(
                    PatchToolCallsMiddleware(),
                    ContextMiddleware(max_tool_chars=settings.agent_harness_tool_result_max_chars),
                    SummarizationMiddleware(
                        max_input_tokens=input_token_budget(
                            context_window=int(getattr(model_config, "context_window", 0) or 0),
                            max_output_tokens=int(getattr(model_config, "max_tokens", 0) or 0),
                            ratio=settings.agent_harness_compaction_ratio,
                        )
                    ),
                ),
                middleware=extra_middleware,
            )
            runtime = create_native_agent(
                spec.definition,
                model_config=model_config,
                tools=spec.tools,
                middleware=stack.middleware,
                hooks=stack.hooks,
                checkpointer=InMemoryCheckpointStore(),
                revision=f"harness-rsi-executor-v2:{strategy}",
            )
            context = AgentExecutionContext(
                workspace_id=request.workspace_id,
                # 合成会话 ID：只用于派生线程名，不写 messages 表，也不进会话列表。
                conversation_id=f"harness-rsi:{request.case_id}",
                actor_user_id=request.actor_user_id or EXPERIMENT_ACTOR,
                session=self._session,
                model_config=model_config,
            )
            result = await runtime.run(
                [{"role": "user", "content": request.user_message}], context=context
            )
        except Exception as exc:  # noqa: BLE001 - 单条 run 失败不能拖垮整个实验
            logger.warning(
                "harness_rsi.run_execution_failed case=%s variant=%s error=%s",
                request.case_id,
                request.subagent_id,
                str(exc)[:200],
            )
            return RunOutcome(ok=False, error_code="executor_error", error_message=str(exc)[:500])

        totals = sum_usage(result.state.get("messages") or ())
        excerpt = str(result.content or "")[:MAX_EXCERPT_CHARS]
        if result.status == "waiting_approval":
            # 实验里没有人可以点审批。如实上报而不是悄悄放行——否则测出来的
            # 是「假设里已经批准」的行为，与线上不一致。
            return RunOutcome(
                ok=False,
                input_tokens=totals["prompt"],
                output_tokens=totals["completion"],
                output_excerpt=excerpt,
                error_code="approval_required",
                error_message="该用例触发了工具审批，实验环境无法人工批准",
            )
        if result.status != "succeeded":
            return RunOutcome(
                ok=False,
                input_tokens=totals["prompt"],
                output_tokens=totals["completion"],
                output_excerpt=excerpt,
                error_code=f"subagent_{result.status}",
                error_message=f"子代理未正常结束：{result.status}",
            )
        if result.stop_reason == "budget_exhausted":
            # 预算耗尽不是崩溃，但也不是完成：已产出的内容保留，结论交状态机判定。
            return RunOutcome(
                ok=False,
                input_tokens=totals["prompt"],
                output_tokens=totals["completion"],
                output_excerpt=excerpt,
                error_code="budget_exhausted",
                error_message="子代理步数预算耗尽，尚未产出结论",
            )
        return RunOutcome(
            ok=True,
            input_tokens=totals["prompt"],
            output_tokens=totals["completion"],
            output_excerpt=excerpt,
        )


__all__ = [
    "CaseExecutor",
    "CaseRequest",
    "SubagentCaseExecutor",
    "apply_spec_override",
]
