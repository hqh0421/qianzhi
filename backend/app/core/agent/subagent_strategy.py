"""Deterministic execution strategy selection and plan contracts for subagents."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Literal

SubAgentExecutionStrategy = Literal["auto", "react", "plan_and_execute"]
ResolvedSubAgentExecutionStrategy = Literal["react", "plan_and_execute"]

_COMPLEX_KEYWORDS = (
    "从零",
    "完整",
    "端到端",
    "批量",
    "全部",
    "多个",
    "多份",
    "跨",
    "对比",
    "综合",
    "规划",
    "方案",
    "设计",
    "搭建",
    "迁移",
    "重构",
    "排查",
    "修复",
    "工作流",
    "依赖",
    "回滚",
    "验收",
    "from scratch",
    "end-to-end",
    "multiple",
    "batch",
    "compare",
    "design",
    "migrate",
    "refactor",
    "troubleshoot",
)

_SEQUENCE_PATTERNS = (
    r"先.+再",
    r"首先.+然后",
    r"分别",
    r"依次",
    r"分阶段",
    r"同时",
    r"并且",
    r"以及",
    r"然后",
    r"after that",
    r"and then",
    r"step by step",
)


@dataclass(frozen=True)
class SubAgentStrategyDecision:
    requested: SubAgentExecutionStrategy
    selected: ResolvedSubAgentExecutionStrategy
    score: int
    signals: tuple[str, ...]
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "requested": self.requested,
            "selected": self.selected,
            "score": self.score,
            "signals": list(self.signals),
            "reason": self.reason,
        }


def normalize_subagent_execution_strategy(value: Any, *, default: SubAgentExecutionStrategy = "auto") -> str:
    normalized = str(value or default).strip().lower().replace("-", "_")
    if normalized not in {"auto", "react", "plan_and_execute"}:
        raise ValueError("executionStrategy 仅支持 auto、react 或 plan_and_execute")
    return normalized


def resolve_subagent_execution_strategy(
    task: str,
    requested: str = "auto",
) -> SubAgentStrategyDecision:
    normalized = normalize_subagent_execution_strategy(requested)
    if normalized != "auto":
        return SubAgentStrategyDecision(
            requested=normalized,  # type: ignore[arg-type]
            selected=normalized,  # type: ignore[arg-type]
            score=0,
            signals=("explicit_override",),
            reason="主智能体或 Agent 定义显式指定执行策略",
        )

    text = (task or "").strip().lower()
    score = 0
    signals: list[str] = []

    if len(text) >= 180:
        score += 2
        signals.append("long_request")
    elif len(text) >= 80:
        score += 1
        signals.append("medium_request")

    delimiter_count = len(re.findall(r"[，,；;。\n]", text))
    if delimiter_count >= 3:
        score += 2
        signals.append("many_clauses")
    elif delimiter_count >= 1:
        score += 1
        signals.append("multiple_clauses")

    sequence_hits = sum(1 for pattern in _SEQUENCE_PATTERNS if re.search(pattern, text, re.DOTALL))
    if sequence_hits >= 2:
        score += 2
        signals.append("multi_stage_sequence")
    elif sequence_hits == 1:
        score += 1
        signals.append("sequence")

    keyword_hits = [keyword for keyword in _COMPLEX_KEYWORDS if keyword in text]
    if keyword_hits:
        score += min(3, len(keyword_hits))
        signals.append("complex_keywords:" + ",".join(keyword_hits[:4]))

    selected: ResolvedSubAgentExecutionStrategy = "plan_and_execute" if score >= 3 else "react"
    reason = (
        "任务包含多阶段、多个对象或复杂验收信号，先规划再执行"
        if selected == "plan_and_execute"
        else "任务目标集中且步骤较少，直接使用 ReAct 降低延迟"
    )
    return SubAgentStrategyDecision(
        requested="auto",
        selected=selected,
        score=score,
        signals=tuple(signals or ("simple_request",)),
        reason=reason,
    )


def build_subagent_planner_messages(
    *,
    system_prompt: str,
    task: str,
    previous_plan: dict[str, Any] | None = None,
    observations: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    revision_context = ""
    if previous_plan is not None:
        revision_context = (
            "\n\n这是一次有界重规划。保留已经完成且仍有效的步骤，只调整失败步骤及其后续依赖。"
            f"\n上一版计划：{json.dumps(previous_plan, ensure_ascii=False)}"
            f"\n最新 Observation：{json.dumps(observations or [], ensure_ascii=False, default=str)}"
        )
    planner_prompt = (
        f"{system_prompt}\n\n"
        "## 执行模式：Plan-and-Execute 规划阶段\n"
        "你现在只负责生成执行计划，不得调用工具、不得声称已经执行。"
        "若任务意图仍不明确，按意图确认协议返回 `[需要澄清]`，不要生成猜测性计划。"
        "任务明确时只返回 JSON 对象，不要 Markdown。格式："
        '{"objective":"目标","steps":[{"id":"P1","description":"动作",'
        '"successCriteria":"该步完成条件"}],"successCriteria":["整体验收条件"]}。'
        "计划最多 8 步；每步必须可执行、可验证，并只使用当前子智能体职责范围。"
        "步骤粒度要求：一步对应一个完整子目标，一次工具调用能完成的连续动作不要拆成多步；"
        "检查、确认、读取类任务通常 1-2 步即可完成；"
        "条件分支（如果…则…）合并为一步，由执行者根据观察结果选择分支，不要预先展开所有分支；"
        "不要预先展开可选或假设性的后续步骤。能用更少步骤完成时不要增加步骤。"
        f"{revision_context}"
    )
    return [
        {"role": "system", "content": planner_prompt},
        {"role": "user", "content": task},
    ]


def parse_subagent_plan(content: str, task: str) -> tuple[dict[str, Any], str]:
    raw = (content or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE)
    try:
        payload = json.loads(cleaned)
    except (json.JSONDecodeError, TypeError):
        payload = {}

    steps: list[dict[str, str]] = []
    for index, item in enumerate(payload.get("steps", []) if isinstance(payload, dict) else []):
        if isinstance(item, str):
            description = item.strip()
            success_criteria = "该步骤产生可核验结果"
            step_id = f"P{index + 1}"
        elif isinstance(item, dict):
            description = str(item.get("description") or item.get("action") or "").strip()
            success_criteria = str(item.get("successCriteria") or item.get("success_criteria") or "").strip()
            step_id = str(item.get("id") or f"P{index + 1}").strip()
        else:
            continue
        if not description:
            continue
        steps.append(
            {
                "id": step_id,
                "description": description[:500],
                "successCriteria": success_criteria[:300] or "该步骤产生可核验结果",
            }
        )
        if len(steps) >= 8:
            break

    if not steps:
        steps = [
            {
                "id": "P1",
                "description": f"完成任务：{task.strip()[:500]}",
                "successCriteria": "返回经过工具结果或明确证据验证的完整交付物",
            }
        ]
        source = "fallback"
    else:
        source = "model"

    success_criteria = []
    if isinstance(payload, dict):
        success_criteria = [
            str(item).strip()[:300]
            for item in payload.get("successCriteria", [])
            if str(item).strip()
        ][:5]
    plan = {
        "objective": str(payload.get("objective") or task).strip()[:500] if isinstance(payload, dict) else task[:500],
        "steps": steps,
        "successCriteria": success_criteria or ["完整覆盖用户目标并核验关键结果"],
    }
    return plan, source


def render_subagent_execution_plan(plan: dict[str, Any], *, revision: int = 0) -> str:
    title = "修订执行计划" if revision else "执行计划"
    return (
        f"\n\n## 执行模式：Plan-and-Execute {title}\n"
        "以下计划由独立规划阶段生成。按依赖顺序执行，但应根据 Observation 校正具体动作；"
        "不要向用户展示内部计划或思维过程。每完成一步即核验成功标准，信息足够时立即收敛。\n"
        f"{json.dumps(plan, ensure_ascii=False)}"
    )


def render_current_plan_step(plan: dict[str, Any], step_index: int) -> str:
    """Constrain an executor turn to one explicit plan step."""
    steps = list(plan.get("steps") or [])
    if step_index >= len(steps):
        return (
            "## Plan-and-Execute 状态\n"
            "所有计划步骤均已完成。不得继续调用工具；请核对整体验收条件并直接总结结果。"
        )
    current = steps[step_index]
    return (
        "## Plan-and-Execute 当前步骤\n"
        f"进度：{step_index + 1}/{len(steps)}。当前只允许执行这一项："
        f"{json.dumps(current, ensure_ascii=False)}。\n"
        "不得提前执行后续计划步骤。工具 Observation 明确满足 successCriteria 后，"
        "运行时才会推进计划游标；若未满足，只修正当前步骤。"
    )
