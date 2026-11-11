"""实验执行器：把一条 (variant, case) 真正跑出来（FR-5）。

默认实现直连子代理运行时（`run_subagent`），不创建会话、不写 messages 表——
这是 FR-7"实验不产生用户可见会话"的落点。执行器只上报事实（ok/token/输出片段），
是否算失败、预算是否超限由实验状态机判定，执行器不做业务判断。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Protocol

from app.core.agent.rsi.experiment import RunOutcome
from app.core.agent.subagent import SubAgentDefinition
from app.libs.logging import get_logger

logger = get_logger("services.harness_experiment_executor")

MAX_EXCERPT_CHARS = 4000


@dataclass(frozen=True)
class CaseRequest:
    workspace_id: str
    subagent_id: str
    case_id: str
    user_message: str
    spec: dict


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
    """生产执行器。需要工作区已配置可用的默认语言模型。

    说明：本类在单测中不被真实调用（测试注入假执行器）；它与真实模型/工具的联调
    必须在有模型的开发环境跑一次，未跑通前不得声称 FR-5 已端到端验证。
    """

    def __init__(self, session) -> None:
        self._session = session

    async def execute(self, request: CaseRequest) -> RunOutcome:
        if not request.user_message.strip():
            return RunOutcome(ok=False, error_code="case_message_missing", error_message="case 缺少 userMessage")

        from app.core.agent.agents import create_default_subagent_registry
        from app.core.agent.dynamic_tools.registry_provider import load_agent_tool_registry
        from app.core.agent.subagent import run_subagent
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
        tool_registry = await load_agent_tool_registry(
            session=self._session, workspace_id=request.workspace_id
        )
        try:
            result = await run_subagent(
                effective,
                request.user_message,
                tool_registry=tool_registry,
                model_name=model_config.model,
                model_config=model_config,
                workspace_id=request.workspace_id,
                session=self._session,
            )
        except Exception as exc:  # noqa: BLE001 - 单条 run 失败不能拖垮整个实验
            logger.warning(
                "harness_rsi.run_execution_failed case=%s variant=%s error=%s",
                request.case_id,
                request.subagent_id,
                str(exc)[:200],
            )
            return RunOutcome(ok=False, error_code="executor_error", error_message=str(exc)[:500])

        tokens = result.tokens or {}
        return RunOutcome(
            ok=bool(result.ok),
            input_tokens=int(tokens.get("prompt", 0) or 0),
            output_tokens=int(tokens.get("completion", 0) or 0),
            output_excerpt=(result.content or "")[:MAX_EXCERPT_CHARS],
            error_code="" if result.ok else "subagent_failed",
            error_message="; ".join(result.errors or [])[:500],
        )


__all__ = [
    "CaseExecutor",
    "CaseRequest",
    "SubagentCaseExecutor",
    "apply_spec_override",
]
