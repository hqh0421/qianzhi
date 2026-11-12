"""Funnel acceptance gates for delegated sub-agent results."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from app.core.agent.subagent import SubAgentResult
from app.core.model.single_call import call_model_once

_ERROR_MARKERS = re.compile(
    r"(?:NullPointer|Traceback \(most recent call last\)|未处理的异常|internal server error)", re.I
)


@dataclass
class HardGateResult:
    passed: bool
    errors: list[str] = field(default_factory=list)


@dataclass
class CognitiveReview:
    decision: Literal["passed", "rejected", "needs_information"]
    reason: str
    confidence: float
    tokens: dict[str, int] = field(default_factory=dict)


def validate_subagent_result(result: SubAgentResult) -> HardGateResult:
    """Validate the framework JSON envelope before the main agent sees it."""
    errors: list[str] = []
    report = result.execution_report
    if not isinstance(report, dict):
        errors.append("executionReport 必须是 JSON 对象")
    else:
        for field_name in ("agentName", "ok", "successCount", "failureCount", "errors"):
            if field_name not in report:
                errors.append(f"executionReport 缺少字段 {field_name}")
        if report.get("ok") is not result.ok:
            errors.append("结果状态与 executionReport.ok 不一致")
    if result.ok and not str(result.content or "").strip() and not report.get("successCount", 0):
        errors.append("成功结果缺少摘要和成功证据")
    if _ERROR_MARKERS.search(str(result.content or "")):
        errors.append("结果包含明显的未处理错误信息")
    if result.errors and result.ok and not result.needs_continuation:
        errors.append("成功结果仍包含未解释错误")
    return HardGateResult(not errors, errors)


def compact_acceptance_payload(task: str, result: SubAgentResult) -> dict[str, Any]:
    report = result.execution_report or {}
    return {
        "userGoal": task[:2000],
        "executionSummary": str(result.content or "")[:2000],
        "evidence": (report.get("successes") or [])[:8],
        "failures": (report.get("failures") or [])[:5],
        "status": report.get("status") or ("succeeded" if result.ok else "failed"),
    }


async def cognitive_review(
    *, task: str, result: SubAgentResult, model_config: Any
) -> CognitiveReview:
    if getattr(model_config, "provider_id", "mock") == "mock":
        return CognitiveReview("passed", "本地模拟验收通过", 1.0, {})
    payload = compact_acceptance_payload(task, result)
    messages = [
        {
            "role": "system",
            "content": (
                "你是主智能体的轻量验收步骤。只判断结果是否满足目标，不重新执行任务。"
                "只输出 JSON：{\"decision\":\"passed|rejected|needs_information\","
                "\"reason\":\"简短理由\",\"confidence\":0到1}。"
            ),
        },
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=str)},
    ]
    content, tokens, _, _ = await call_model_once(
        messages,
        getattr(model_config, "model", "mock-agent"),
        model_config,
        tools=None,
    )
    try:
        parsed = json.loads(content)
        decision = parsed.get("decision")
        if decision not in {"passed", "rejected", "needs_information"}:
            raise ValueError("invalid decision")
        confidence = max(0.0, min(1.0, float(parsed.get("confidence", 0))))
        return CognitiveReview(decision, str(parsed.get("reason") or ""), confidence, tokens)
    except (TypeError, ValueError, json.JSONDecodeError):
        return CognitiveReview("needs_information", "验收模型未返回有效的结构化判断", 0.0, tokens)
