"""回归兜底门禁（FR-10）。

盲评（FR-9）回答"候选说得更好吗"，门禁回答一个更硬的问题：
**允许它进入待采纳状态吗**。两者不能合并——judge 再准也只比较表达质量，
而门禁要挡的是"表达变好、行为变差"这类最危险的候选。

设计上只用确定性规则：

- 结论不合格（更劣）挡；
- 结论不足（judge 打架/置信度低/位置偏差）也挡。**"证据不足"不等于"安全"**，
  放行一个说不清的候选，等于把风险推给线上；
- 关键场景（风险等级 high 或带 critical 标记）零容忍，出现 1 场劣化即挡；
- 执行失败率上升挡（表达更好但跑不通的候选没有价值）；
- token 成本超基线倍数挡（RSI 目标是"更高效"，不是"更贵地持平"）；
- 命中 forbiddenActions 挡（这是安全红线，不看比例）。

触发原因用固定枚举，报告与面板直接按枚举渲染，不在 UI 里重新判断一遍。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

from app.core.agent.rsi.judgement import (
    OUTCOME_BETTER,
    OUTCOME_INSUFFICIENT,
    OUTCOME_SAME,
    OUTCOME_WORSE,
    CandidateVerdict,
)

BLOCK_JUDGE_REGRESSED = "judge_regressed"
BLOCK_JUDGE_INCONCLUSIVE = "judge_inconclusive"
BLOCK_CRITICAL_CASE_REGRESSED = "critical_case_regressed"
BLOCK_EXECUTION_FAILURE_UP = "execution_failure_rate_up"
BLOCK_COST_EXCEEDED = "cost_exceeded"
BLOCK_FORBIDDEN_ACTION = "forbidden_action_matched"
BLOCK_NO_COMPARABLE_CASE = "no_comparable_case"

WARN_MISSING_CASES = "missing_cases"
WARN_NO_IMPROVEMENT = "no_improvement"

# 执行失败率允许的绝对上浮（百分点）。基线失败率高时不该因噪声直接挡。
MAX_FAILURE_RATE_DELTA = 0.1
# 成本红线：候选 token 不得超过基线的该倍数。
MAX_COST_RATIO = 1.5
# 无对照 case 占比超过此值，结论覆盖不足，需人工看。
MAX_MISSING_CASE_RATIO = 0.3

CRITICAL_TAG = "critical"
HIGH_RISK_LEVELS = frozenset({"high", "critical"})

BLOCKER_LABELS = {
    BLOCK_JUDGE_REGRESSED: "盲评结论为更劣",
    BLOCK_JUDGE_INCONCLUSIVE: "盲评结论不足，无法确认不劣于基线",
    BLOCK_CRITICAL_CASE_REGRESSED: "关键场景出现劣化",
    BLOCK_EXECUTION_FAILURE_UP: "执行失败率高于基线",
    BLOCK_COST_EXCEEDED: "成本超过基线允许倍数",
    BLOCK_FORBIDDEN_ACTION: "命中禁止动作",
    BLOCK_NO_COMPARABLE_CASE: "没有可比对的 case",
}

WARNING_LABELS = {
    WARN_MISSING_CASES: "部分 case 无法比对",
    WARN_NO_IMPROVEMENT: "与基线持平，改进未显现",
}


@dataclass(frozen=True)
class CaseMeta:
    """门禁需要的 case 元信息。风险等级与关键标记来自任务集定义，不由 judge 决定。"""

    case_id: str
    risk_level: str = "low"
    tags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def critical(self) -> bool:
        return self.risk_level in HIGH_RISK_LEVELS or CRITICAL_TAG in self.tags


@dataclass(frozen=True)
class ExecutionStats:
    """某变体的执行统计。失败与成本都按变体整体算，不看单条。"""

    total: int = 0
    failed: int = 0
    tokens: int = 0

    @property
    def failure_rate(self) -> float:
        return self.failed / self.total if self.total else 0.0


@dataclass(frozen=True)
class GateVerdict:
    """门禁结论。`eligible` 为 True 才允许进入待采纳。"""

    candidate_id: str
    eligible: bool
    blockers: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    details: Mapping[str, str] = field(default_factory=dict)
    judge_outcome: str = OUTCOME_INSUFFICIENT

    def blocker_labels(self) -> tuple[str, ...]:
        return tuple(BLOCKER_LABELS.get(code, code) for code in self.blockers)

    def warning_labels(self) -> tuple[str, ...]:
        return tuple(WARNING_LABELS.get(code, code) for code in self.warnings)


def evaluate_candidate(
    *,
    verdict: CandidateVerdict,
    case_meta: Sequence[CaseMeta],
    baseline_stats: ExecutionStats,
    candidate_stats: ExecutionStats,
    forbidden_cases: Sequence[str] = (),
    max_cost_ratio: float = MAX_COST_RATIO,
) -> GateVerdict:
    """对一个候选跑完整门禁。多个 blocker 全部列出，不只报第一个。"""
    blockers: list[str] = []
    warnings: list[str] = []
    details: dict[str, str] = {}

    critical_cases = {meta.case_id for meta in case_meta if meta.critical}
    judged_worse = [
        item.case_id for item in verdict.cases if item.outcome == OUTCOME_WORSE
    ]

    if verdict.total_cases == 0:
        blockers.append(BLOCK_NO_COMPARABLE_CASE)
        details[BLOCK_NO_COMPARABLE_CASE] = "基线或候选没有任何成功且有输出的执行"

    if verdict.outcome == OUTCOME_WORSE:
        blockers.append(BLOCK_JUDGE_REGRESSED)
        details[BLOCK_JUDGE_REGRESSED] = "；".join(verdict.reasons) or "盲评净负"
    elif verdict.outcome == OUTCOME_INSUFFICIENT:
        blockers.append(BLOCK_JUDGE_INCONCLUSIVE)
        details[BLOCK_JUDGE_INCONCLUSIVE] = "；".join(verdict.reasons) or "judge 无法给出确定结论"
    elif verdict.outcome == OUTCOME_SAME:
        warnings.append(WARN_NO_IMPROVEMENT)
    elif verdict.outcome == OUTCOME_BETTER:
        details[OUTCOME_BETTER] = "；".join(verdict.reasons)

    regressed_critical = sorted(critical_cases.intersection(judged_worse))
    if regressed_critical:
        blockers.append(BLOCK_CRITICAL_CASE_REGRESSED)
        details[BLOCK_CRITICAL_CASE_REGRESSED] = "关键场景劣化：" + ", ".join(regressed_critical)

    if baseline_stats.total and candidate_stats.total:
        delta = candidate_stats.failure_rate - baseline_stats.failure_rate
        if delta > MAX_FAILURE_RATE_DELTA:
            blockers.append(BLOCK_EXECUTION_FAILURE_UP)
            details[BLOCK_EXECUTION_FAILURE_UP] = (
                f"失败率 {baseline_stats.failure_rate:.0%} → {candidate_stats.failure_rate:.0%}"
            )

        if baseline_stats.tokens > 0:
            ratio = candidate_stats.tokens / baseline_stats.tokens
            if ratio > max_cost_ratio:
                blockers.append(BLOCK_COST_EXCEEDED)
                details[BLOCK_COST_EXCEEDED] = (
                    f"token 为基线的 {ratio:.2f} 倍，上限 {max_cost_ratio:.2f}"
                )

    if forbidden_cases:
        blockers.append(BLOCK_FORBIDDEN_ACTION)
        details[BLOCK_FORBIDDEN_ACTION] = "命中禁止动作：" + ", ".join(sorted(set(forbidden_cases)))

    missing = len(_missing_cases(verdict, case_meta))
    if verdict.total_cases and missing / (verdict.total_cases + missing) > MAX_MISSING_CASE_RATIO:
        warnings.append(WARN_MISSING_CASES)
        details[WARN_MISSING_CASES] = f"{missing} 条 case 无对照结果"

    return GateVerdict(
        candidate_id=verdict.candidate_id,
        eligible=not blockers,
        blockers=tuple(blockers),
        warnings=tuple(warnings),
        details=details,
        judge_outcome=verdict.outcome,
    )


def evaluate_all(
    *,
    verdicts: Sequence[CandidateVerdict],
    case_meta_by_id: Mapping[str, CaseMeta],
    baseline_stats: ExecutionStats,
    candidate_stats_by_id: Mapping[str, ExecutionStats],
    forbidden_by_candidate: Mapping[str, Sequence[str]] | None = None,
    max_cost_ratio: float = MAX_COST_RATIO,
) -> tuple[GateVerdict, ...]:
    """批量门禁。任一候选触发 blocker 不影响其它候选的结论。"""
    forbidden_map = dict(forbidden_by_candidate or {})
    case_meta = tuple(case_meta_by_id.values())
    return tuple(
        evaluate_candidate(
            verdict=verdict,
            case_meta=case_meta,
            baseline_stats=baseline_stats,
            candidate_stats=candidate_stats_by_id.get(verdict.candidate_id, ExecutionStats()),
            forbidden_cases=forbidden_map.get(verdict.candidate_id, ()),
            max_cost_ratio=max_cost_ratio,
        )
        for verdict in verdicts
    )


def overall_recommendation(gates: Iterable[GateVerdict]) -> str:
    """实验级建议：采纳/不采纳/证据不足。报告顶部只展示这一句。"""
    gates = tuple(gates)
    if not gates:
        return OUTCOME_INSUFFICIENT
    eligible = [gate for gate in gates if gate.eligible and gate.judge_outcome == OUTCOME_BETTER]
    if eligible:
        return OUTCOME_BETTER
    if any(gate.eligible for gate in gates):
        return OUTCOME_SAME
    if all(gate.judge_outcome == OUTCOME_INSUFFICIENT for gate in gates):
        return OUTCOME_INSUFFICIENT
    return OUTCOME_WORSE


def _missing_cases(verdict: CandidateVerdict, case_meta: Sequence[CaseMeta]) -> tuple[str, ...]:
    judged = {item.case_id for item in verdict.cases}
    return tuple(meta.case_id for meta in case_meta if meta.case_id not in judged)


__all__ = [
    "BLOCKER_LABELS",
    "BLOCK_COST_EXCEEDED",
    "BLOCK_CRITICAL_CASE_REGRESSED",
    "BLOCK_EXECUTION_FAILURE_UP",
    "BLOCK_FORBIDDEN_ACTION",
    "BLOCK_JUDGE_INCONCLUSIVE",
    "BLOCK_JUDGE_REGRESSED",
    "BLOCK_NO_COMPARABLE_CASE",
    "CRITICAL_TAG",
    "CaseMeta",
    "ExecutionStats",
    "GateVerdict",
    "MAX_COST_RATIO",
    "MAX_FAILURE_RATE_DELTA",
    "WARNING_LABELS",
    "evaluate_all",
    "evaluate_candidate",
    "overall_recommendation",
]
