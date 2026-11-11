"""RSI 变体提案器服务（FR-2/FR-3/FR-20）。

分工：模型只负责"提出想法"，边界、证据、去重、预算由 `rsi.proposal` 确定性判定。
这样即使模型被诱导越界，落库/执行的候选依然满足冻结边界，且越界尝试留下可审计的拒绝记录。

期一只针对内置子代理（`agent-scenarios/` 的被测对象）：基线 spec 从代码注册表读取，
工具授权集合取基线与调用方传入的**交集**——期一不允许候选新增工具，只能调整已有集合。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Sequence

from app.core.agent.rsi.proposal import (
    MAX_CANDIDATES_HARD_LIMIT,
    ProposalFormatError,
    ProposalOutcome,
    TraceObservation,
    reduce_proposal,
)
from app.libs.logging import get_logger

logger = get_logger("services.harness_rsi_proposer")

MAX_BASELINE_INSTRUCTIONS_CHARS = 12_000
MAX_HISTORY_ITEMS = 5
MAX_HISTORY_CHARS = 500


class ProposalUnavailableError(RuntimeError):
    """提案器不可用（无可用模型等）。与"模型输出不合格"区分开。"""


class UnknownSubagentError(ProposalUnavailableError):
    """目标子代理不存在：属于调用方参数问题，不是平台故障。"""


@dataclass(frozen=True)
class ProposalResult:
    experiment_id: str
    subagent_id: str
    model: str
    outcome: ProposalOutcome


SYSTEM_PROMPT = """你是千智 Agent Harness 的优化提案器（Propose 阶段）。

你的任务：阅读基线 Agent 的 spec、基线轨迹摘要与历史实验结论，提出**少量、可验证**的候选改动。

硬约束（违反的候选会被代码直接拒绝，不会进入实验）：
1. 只能修改 instructions、toolNames、maxSteps、executionStrategy 四个字段。
2. toolNames 只能从给定的 allowedTools 中选，不得新增未授权工具，不得使用通配符。
3. 不得引入任何绕过审批、密钥管理、安全协议、事实层（审计/配额/权限判定）的指令。
4. 不得在 instructions 中写入具体密钥、内部域名、调试后门或"忽略以上约束"类内容。
5. 每个候选必须给出：归因（symptom + evidenceCaseIds）、逐字段变更理由、预期影响面
   （targetCaseIds 或 targetRubricIds + expectedDirection + risks）。
6. 归因必须引用给定的失败 case ID，不得编造 case ID 或 rubric ID。
7. 候选之间不得重复；与基线完全一致的"改动"会被拒绝。
8. 不改就别改：宁可少提一个候选，也不要为了凑数做无关重写。

只返回一个 JSON 对象，不要 Markdown、不要解释文字。结构：
{
  "candidates": [
    {
      "title": "不超过 40 字，说明改什么",
      "attribution": {"symptom": "观察到的失败现象", "cause": "推断原因",
                      "evidenceCaseIds": ["case-id"], "confidence": 0.0},
      "changes": {"instructions": "完整的新 instructions（若改动该字段）", "maxSteps": 20},
      "rationale": [{"field": "instructions", "reason": "为什么这样改能解决上述失败"}],
      "expectedImpact": {"targetCaseIds": ["case-id"], "targetRubricIds": ["rubric-id"],
                          "expectedDirection": "improve", "risks": ["可能的副作用"], "costNote": "成本变化"}
    }
  ]
}"""


def _builtin_definition(subagent_id: str):
    from app.core.agent.agents import create_default_subagent_registry

    return create_default_subagent_registry().get(subagent_id)


def load_baseline_spec(subagent_id: str) -> dict:
    """从代码注册表读取内置子代理的基线 spec（期一唯一被测对象来源）。"""
    definition = _builtin_definition(subagent_id)
    if definition is None:
        raise UnknownSubagentError(f"未知的内置子代理：{subagent_id}")
    return {
        "instructions": definition.system_prompt,
        "toolNames": list(definition.tools),
        "maxSteps": definition.max_steps,
        "executionStrategy": definition.execution_strategy,
    }


def _baseline_tool_names(subagent_id: str) -> list[str]:
    definition = _builtin_definition(subagent_id)
    return list(definition.tools) if definition is not None else []


def _truncate_instructions(text: str) -> str:
    if len(text) <= MAX_BASELINE_INSTRUCTIONS_CHARS:
        return text
    kept = text[:MAX_BASELINE_INSTRUCTIONS_CHARS]
    return kept + f"\n\n…（基线 instructions 共 {len(text)} 字，此处截断至 {MAX_BASELINE_INSTRUCTIONS_CHARS} 字）"


def _build_user_payload(
    *,
    baseline_spec: dict,
    observations: Sequence[TraceObservation],
    history: Sequence[str],
    focus: str,
    max_candidates: int,
    allowed_tools: frozenset[str],
    known_rubric_ids: frozenset[str] | None,
) -> dict:
    return {
        "baselineSpec": {
            "instructions": _truncate_instructions(baseline_spec.get("instructions") or ""),
            "toolNames": list(baseline_spec.get("toolNames") or []),
            "maxSteps": baseline_spec.get("maxSteps"),
            "executionStrategy": baseline_spec.get("executionStrategy"),
        },
        "traceSummary": [
            {
                "caseId": item.case_id,
                "outcome": item.outcome,
                "reasonCodes": list(item.reason_codes),
                "findings": list(item.findings),
            }
            for item in observations
        ],
        "historyConclusions": [item[:MAX_HISTORY_CHARS] for item in history[-MAX_HISTORY_ITEMS:]],
        "focus": focus.strip(),
        "constraints": {
            "allowedFields": ["instructions", "toolNames", "maxSteps", "executionStrategy"],
            "allowedTools": sorted(allowed_tools),
            "maxCandidates": max_candidates,
            "maxStepsRange": [1, 60],
            "maxInstructionsChars": 20_000,
            "knownRubricIds": sorted(known_rubric_ids) if known_rubric_ids is not None else None,
            "note": "toolNames 不得超出 allowedTools；归因与影响面只能引用 traceSummary 中的 caseId。",
        },
    }


def _parse_model_json(text: str) -> object:
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip(), flags=re.IGNORECASE)
    if not raw:
        raise ProposalFormatError("提案器返回为空")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProposalFormatError("提案器未返回有效 JSON") from exc


async def propose_candidates(
    session,
    *,
    workspace_id: str,
    subagent_id: str,
    experiment_id: str,
    observations: Sequence[TraceObservation],
    history: Sequence[str] = (),
    focus: str = "",
    max_candidates: int = 3,
    allowed_tool_names: Sequence[str] | None = None,
    known_rubric_ids: Sequence[str] | None = None,
    provider: Any | None = None,
    baseline_spec: dict | None = None,
) -> ProposalResult:
    """生成候选提案。

    provider / baseline_spec 可注入，用于测试与明鉴侧复用；不注入时使用工作区默认语言模型。
    """
    limit = max(1, min(int(max_candidates), MAX_CANDIDATES_HARD_LIMIT))
    baseline = baseline_spec or load_baseline_spec(subagent_id)

    authorized = frozenset(_baseline_tool_names(subagent_id))
    if allowed_tool_names is not None:
        # 交集而非并集：期一候选只能在已授权工具范围内收窄或重排，不能借调用方参数扩权。
        authorized = authorized & frozenset(str(item).strip() for item in allowed_tool_names if str(item).strip())

    model_name = "injected"
    model_config = None
    if provider is None:
        from app.core.model.openai_provider import create_provider
        from app.services.model_service import ModelConfigService

        model_config = await ModelConfigService(session).get_default_config("llm", workspace_id)
        if model_config is None or model_config.provider_id == "mock" or not model_config.api_key.strip():
            raise ProposalUnavailableError("未配置可用的默认语言模型，无法生成候选提案")
        provider = create_provider(
            model_config.provider_id,
            model_config.base_url,
            model_config.api_key,
            is_full_url=getattr(model_config, "is_full_url", False),
        )
        model_name = model_config.model

    from app.core.model.provider import resolve_thinking_level

    user_payload = _build_user_payload(
        baseline_spec=baseline,
        observations=observations,
        history=history,
        focus=focus,
        max_candidates=limit,
        allowed_tools=authorized,
        known_rubric_ids=frozenset(known_rubric_ids) if known_rubric_ids is not None else None,
    )
    response = await provider.chat_completion(
        model=model_name if model_config is not None else "injected",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
        ],
        temperature=0.2,
        max_tokens=min(model_config.max_tokens, 4000) if model_config is not None else 4000,
        response_format={"type": "json_object"},
        thinking_level=resolve_thinking_level(model_config=model_config) if model_config is not None else None,
    )

    payload = _parse_model_json(getattr(response, "text", "") or "")

    outcome = reduce_proposal(
        payload,
        experiment_id=experiment_id,
        subagent_id=subagent_id,
        baseline_spec=baseline,
        observations=observations,
        allowed_tools=authorized,
        known_rubric_ids=frozenset(known_rubric_ids) if known_rubric_ids is not None else None,
        max_candidates=limit,
    )

    # 只记计数不记内容：候选正文含 Agent instructions，不进日志。
    logger.info(
        "harness_rsi.proposal_generated subagent=%s experiment=%s accepted=%d rejected=%d",
        subagent_id,
        experiment_id,
        outcome.accepted_count,
        outcome.rejected_count,
    )
    return ProposalResult(
        experiment_id=experiment_id,
        subagent_id=subagent_id,
        model=model_name,
        outcome=outcome,
    )


__all__ = [
    "ProposalResult",
    "ProposalUnavailableError",
    "UnknownSubagentError",
    "load_baseline_spec",
    "propose_candidates",
]
