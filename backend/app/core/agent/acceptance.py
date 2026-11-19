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


def validate_native_delegate_result(name: str, result_text: str) -> HardGateResult:
    """Native 子代理委派结果的硬门禁（19/FR-6 验证型护栏第一批）。

    与 ``validate_subagent_result``（legacy SubAgentResult 形态）同一意图，适配
    native 委派的 JSON 文本形态（``{"ok":bool,"summary":str,...}``）。校验：
    JSON 可解析、成功必有摘要、成功不得内嵌未处理错误标记。失败时把结果
    转成 ok=false 的结构化回执（附 reason），supervisor 可重试委派或换路径
    ——"验证自信的错误"是强模型时代的主要护栏种类。
    """
    errors: list[str] = []
    payload: dict[str, Any] = {}
    try:
        parsed = json.loads(result_text)
        if isinstance(parsed, dict):
            payload = parsed
        else:
            errors.append("委派结果不是 JSON 对象")
    except (TypeError, ValueError):
        errors.append("委派结果不是合法 JSON")

    if not errors:
        ok = payload.get("ok")
        summary = str(payload.get("summary") or "")
        if ok is not True and "reason" not in payload:
            errors.append("失败结果缺少 reason（supervisor 无法判断是否可重试）")
        if ok is True and not summary.strip():
            errors.append("成功委派缺少 summary（supervisor 无从归拢）")
        if ok is True and _ERROR_MARKERS.search(summary):
            errors.append("成功结果内嵌未处理错误标记")

    if not errors:
        return HardGateResult(passed=True)
    return HardGateResult(
        passed=False,
        errors=errors,
    )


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
