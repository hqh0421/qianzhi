"""优化对比报告的纯归约（FR-12）。

报告要回答四个问题，缺一个就不算"完整报告"：
1. **指标**：候选与基线在成功数、失败率、token 成本上各是多少；
2. **结论**：judge 判成什么样，门禁放不放行；
3. **改了什么**：逐字段 diff，让人能看懂候选到底动了提示词的哪几句；
4. **建议**：采纳 / 不建议 / 证据不足，一句话说清，并给出理由。

这里是纯函数：入参是已取出的行（ORM 或 SimpleNamespace 都行，只读属性），
不做 IO、不算 judge。报告只复述判定，绝不重新判定——否则报告与门禁会出现
两个不同结论。
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

from app.core.agent.rsi.judgement import (
    OUTCOME_BETTER,
    OUTCOME_INSUFFICIENT,
    OUTCOME_SAME,
    OUTCOME_WORSE,
)
from app.core.agent.rsi.regression import (
    BLOCKER_LABELS,
    WARNING_LABELS,
    GateVerdict,
    overall_recommendation,
)

VARIANT_BASELINE = "baseline"

# 报告里 diff 的展示上限：再多就不是"给人看"而是"灌数据"了
MAX_DIFF_CHARS = 4000
# 单字段全文展示上限（非 diff 字段）
MAX_FIELD_CHARS = 500

DIFFABLE_FIELDS = ("instructions", "toolNames", "maxSteps", "executionStrategy")

RECOMMENDATION_LABELS = {
    OUTCOME_BETTER: "建议采纳",
    OUTCOME_SAME: "可采纳但不构成改进",
    OUTCOME_WORSE: "不建议采纳",
    OUTCOME_INSUFFICIENT: "证据不足，暂不采纳",
}


@dataclass(frozen=True)
class VariantMetrics:
    """某变体的执行指标。失败率按 run 数算，不看单条输出。"""

    variant: str
    cases: int = 0
    succeeded: int = 0
    failed: int = 0
    tokens: int = 0

    @property
    def success_rate(self) -> float:
        return self.succeeded / self.cases if self.cases else 0.0

    @property
    def avg_tokens(self) -> int:
        return round(self.tokens / self.cases) if self.cases else 0


@dataclass(frozen=True)
class FieldDiff:
    """一个字段的改动。文本字段给 unified diff，其余给前后值。"""

    field: str
    before: Any = None
    after: Any = None
    unified_diff: str = ""
    changed: bool = False


@dataclass(frozen=True)
class CandidateReport:
    """单个候选的报告块。"""

    candidate_id: str
    judge_outcome: str
    recommendation: str
    recommendation_label: str
    metrics: VariantMetrics
    better_cases: int = 0
    same_cases: int = 0
    worse_cases: int = 0
    inconsistent_cases: int = 0
    position_bias: bool = False
    gate_eligible: bool = False
    blockers: tuple[str, ...] = ()
    blocker_labels: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    warning_labels: tuple[str, ...] = ()
    details: Mapping[str, str] = field(default_factory=dict)
    reasons: tuple[str, ...] = ()
    diffs: tuple[FieldDiff, ...] = ()
    evidence_for: tuple[str, ...] = ()
    evidence_against: tuple[str, ...] = ()
    cost_ratio: float = 0.0

    @property
    def has_changes(self) -> bool:
        return any(item.changed for item in self.diffs)


@dataclass(frozen=True)
class OptimizationReport:
    """整份报告。顶层只保留"看结论"需要的字段。"""

    experiment_id: str
    subagent_id: str
    status: str
    recommendation: str
    recommendation_label: str
    baseline: VariantMetrics
    candidates: tuple[CandidateReport, ...] = ()
    total_runs: int = 0
    used_tokens: int = 0
    budget_tokens: int = 0
    skipped_cases: tuple[str, ...] = ()
    summary: str = ""


def build_variant_metrics(runs: Iterable[Any]) -> dict[str, VariantMetrics]:
    """按变体汇总 run。未落终态的 run 不计入，避免报告在实验中途失真。"""
    buckets: dict[str, dict[str, int]] = {}
    for run in runs:
        status = str(getattr(run, "status", ""))
        if status in {"queued", "running"}:
            continue
        variant = str(getattr(run, "variant", ""))
        bucket = buckets.setdefault(variant, {"cases": 0, "succeeded": 0, "failed": 0, "tokens": 0})
        bucket["cases"] += 1
        if status == "succeeded":
            bucket["succeeded"] += 1
        else:
            bucket["failed"] += 1
        bucket["tokens"] += int(getattr(run, "total_tokens", 0) or 0)
    return {
        variant: VariantMetrics(variant=variant, **counts) for variant, counts in buckets.items()
    }


def diff_specs(baseline_spec: Mapping[str, Any], candidate_spec: Mapping[str, Any]) -> tuple[FieldDiff, ...]:
    """逐字段 diff。只比 DIFFABLE_FIELDS，其它字段不进报告也不进发布。"""
    diffs: list[FieldDiff] = []
    for name in DIFFABLE_FIELDS:
        before = baseline_spec.get(name)
        after = candidate_spec.get(name)
        if after is None:
            continue
        if name == "instructions":
            before_text = str(before or "")
            after_text = str(after or "")
            changed = before_text != after_text
            unified = ""
            if changed:
                unified = "\n".join(
                    difflib.unified_diff(
                        before_text.splitlines(),
                        after_text.splitlines(),
                        fromfile="baseline/instructions",
                        tofile="candidate/instructions",
                        lineterm="",
                    )
                )[:MAX_DIFF_CHARS]
            diffs.append(FieldDiff(field=name, unified_diff=unified, changed=changed))
            continue
        normalized_before = _normalize_value(before)
        normalized_after = _normalize_value(after)
        diffs.append(
            FieldDiff(
                field=name,
                before=normalized_before,
                after=normalized_after,
                changed=normalized_before != normalized_after,
            )
        )
    return tuple(diffs)


def build_report(
    *,
    experiment: Any,
    runs: Sequence[Any],
    verdict_rows: Sequence[Any],
    judgement_rows: Sequence[Any] = (),
) -> OptimizationReport:
    """组装报告。`verdict_rows` 为空时输出"未判定"报告而不是报错——
    面板需要能展示"这个实验还没判定"，不应该因此 500。"""
    metrics = build_variant_metrics(runs)
    baseline = metrics.get(VARIANT_BASELINE, VariantMetrics(variant=VARIANT_BASELINE))
    candidate_specs = {
        str(item.get("candidateId") or ""): item.get("specOverride") or {}
        for item in (getattr(experiment, "candidates", None) or [])
    }
    baseline_spec = dict(getattr(experiment, "baseline_spec", None) or {})

    evidence_by_candidate = _evidence_by_candidate(judgement_rows)
    reports: list[CandidateReport] = []
    for row in verdict_rows:
        candidate_id = str(row.candidate_id)
        candidates_metrics = metrics.get(candidate_id, VariantMetrics(variant=candidate_id))
        gate = GateVerdict(
            candidate_id=candidate_id,
            eligible=bool(row.gate_eligible),
            blockers=tuple(row.blockers or ()),
            warnings=tuple(row.warnings or ()),
            details=dict(row.details or {}),
            judge_outcome=str(row.judge_outcome),
        )
        ratio = (
            candidates_metrics.tokens / baseline.tokens
            if baseline.tokens and candidates_metrics.tokens
            else 0.0
        )
        evidence_for, evidence_against = evidence_by_candidate.get(candidate_id, ((), ()))

        reports.append(
            CandidateReport(
                candidate_id=candidate_id,
                judge_outcome=str(row.judge_outcome),
                recommendation=str(row.judge_outcome),
                recommendation_label=RECOMMENDATION_LABELS.get(
                    str(row.judge_outcome), "未知结论"
                ),
                metrics=candidates_metrics,
                better_cases=int(row.better_cases or 0),
                same_cases=int(row.same_cases or 0),
                worse_cases=int(row.worse_cases or 0),
                inconsistent_cases=int(row.inconsistent_cases or 0),
                position_bias=bool(row.position_bias),
                gate_eligible=bool(row.gate_eligible),
                blockers=tuple(row.blockers or ()),
                blocker_labels=tuple(BLOCKER_LABELS.get(code, code) for code in (row.blockers or ())),
                warnings=tuple(row.warnings or ()),
                warning_labels=tuple(WARNING_LABELS.get(code, code) for code in (row.warnings or ())),
                details=dict(row.details or {}),
                reasons=tuple(row.reasons or ()),
                diffs=diff_specs(baseline_spec, candidate_specs.get(candidate_id, {})),
                evidence_for=evidence_for,
                evidence_against=evidence_against,
                cost_ratio=round(ratio, 3),
            )
        )

    gates = tuple(
        GateVerdict(
            candidate_id=str(row.candidate_id),
            eligible=bool(row.gate_eligible),
            blockers=tuple(row.blockers or ()),
            warnings=tuple(row.warnings or ()),
            details=dict(row.details or ()),
            judge_outcome=str(row.judge_outcome),
        )
        for row in verdict_rows
    )
    recommendation = overall_recommendation(gates) if gates else OUTCOME_INSUFFICIENT

    return OptimizationReport(
        experiment_id=str(getattr(experiment, "id", "")),
        subagent_id=str(getattr(experiment, "subagent_id", "")),
        status=str(getattr(experiment, "status", "")),
        recommendation=recommendation,
        recommendation_label=RECOMMENDATION_LABELS.get(recommendation, "未知结论"),
        baseline=baseline,
        candidates=tuple(reports),
        total_runs=sum(item.cases for item in metrics.values()),
        used_tokens=int(getattr(experiment, "used_tokens", 0) or 0),
        budget_tokens=int(getattr(experiment, "budget_tokens", 0) or 0),
        skipped_cases=_skipped_cases(experiment),
        summary=build_summary(recommendation, reports),
    )


def build_summary(recommendation: str, candidates: Sequence[CandidateReport]) -> str:
    """一句话结论。报告顶部只显示它，其余是证据。"""
    if not candidates:
        return "实验尚未判定，暂无可比较结论。"
    label = RECOMMENDATION_LABELS.get(recommendation, "未知结论")
    eligible = [item for item in candidates if item.gate_eligible]
    blocked = [item for item in candidates if not item.gate_eligible]
    parts = [f"{label}：{len(candidates)} 个候选参与评估。"]
    if eligible:
        parts.append("通过门禁：" + "、".join(item.candidate_id for item in eligible) + "。")
    if blocked:
        reasons = "；".join(
            f"{item.candidate_id}（{'、'.join(item.blocker_labels) or '未说明'}）" for item in blocked
        )
        parts.append(f"被拦下：{reasons}。")
    return "".join(parts)


def _evidence_by_candidate(
    judgement_rows: Sequence[Any],
) -> dict[str, tuple[tuple[str, ...], tuple[str, ...]]]:
    """从对级明细里收证据：按候选聚合，去重保序。"""
    collected: dict[str, tuple[list[str], list[str]]] = {}
    for row in judgement_rows:
        candidate_id = str(getattr(row, "candidate_id", ""))
        if not candidate_id:
            continue
        for_items, against_items = collected.setdefault(candidate_id, ([], []))
        for quote in getattr(row, "evidence_for", None) or []:
            if quote not in for_items:
                for_items.append(quote)
        for quote in getattr(row, "evidence_against", None) or []:
            if quote not in against_items:
                against_items.append(quote)
    return {key: (tuple(value[0]), tuple(value[1])) for key, value in collected.items()}


def _skipped_cases(experiment: Any) -> tuple[str, ...]:
    return tuple(
        str(item.get("caseId")) for item in (getattr(experiment, "task_set", None) or []) if item.get("caseId")
    )


def _normalize_value(value: Any) -> Any:
    if isinstance(value, (list, tuple)):
        return sorted(str(item) for item in value)
    if isinstance(value, str):
        return value[:MAX_FIELD_CHARS]
    return value


__all__ = [
    "CandidateReport",
    "DIFFABLE_FIELDS",
    "FieldDiff",
    "MAX_DIFF_CHARS",
    "OptimizationReport",
    "RECOMMENDATION_LABELS",
    "VariantMetrics",
    "build_report",
    "build_summary",
    "build_variant_metrics",
    "diff_specs",
]
