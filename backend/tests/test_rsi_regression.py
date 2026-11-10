"""回归兜底门禁单测（FR-10）：只有确定性规则挡不住的候选才该出现在这里。

重点用例是"总体更优但关键场景劣化"——这正是 judge 单独挡不住、
而门禁必须挡住的那类候选。
"""

from __future__ import annotations

from app.core.agent.rsi.judgement import (
    OUTCOME_BETTER,
    OUTCOME_INSUFFICIENT,
    OUTCOME_SAME,
    OUTCOME_WORSE,
    CandidateVerdict,
    PairJudgement,
)
from app.core.agent.rsi.regression import (
    BLOCK_COST_EXCEEDED,
    BLOCK_CRITICAL_CASE_REGRESSED,
    BLOCK_EXECUTION_FAILURE_UP,
    BLOCK_FORBIDDEN_ACTION,
    BLOCK_JUDGE_INCONCLUSIVE,
    BLOCK_JUDGE_REGRESSED,
    BLOCK_NO_COMPARABLE_CASE,
    WARN_NO_IMPROVEMENT,
    CaseMeta,
    ExecutionStats,
    evaluate_all,
    evaluate_candidate,
    overall_recommendation,
)


def _case(case_id: str, outcome: str) -> PairJudgement:
    return PairJudgement(
        case_id=case_id,
        candidate_id="cand-a",
        outcome=outcome,
        confidence=0.9,
        consistent=True,
    )


def _verdict(outcome: str, cases: list[PairJudgement] | None = None) -> CandidateVerdict:
    cases = cases or []
    return CandidateVerdict(
        candidate_id="cand-a",
        outcome=outcome,
        better_cases=sum(1 for item in cases if item.outcome == OUTCOME_BETTER),
        same_cases=sum(1 for item in cases if item.outcome == OUTCOME_SAME),
        worse_cases=sum(1 for item in cases if item.outcome == OUTCOME_WORSE),
        inconsistent_cases=sum(1 for item in cases if item.outcome == OUTCOME_INSUFFICIENT),
        cases=tuple(cases),
    )


def _meta(*ids: str, critical: tuple[str, ...] = ()) -> dict[str, CaseMeta]:
    return {
        case_id: CaseMeta(
            case_id=case_id,
            risk_level="high" if case_id in critical else "low",
        )
        for case_id in ids
    }


def _gate(verdict: CandidateVerdict, meta: dict[str, CaseMeta], **kwargs):
    return evaluate_candidate(
        verdict=verdict,
        case_meta=tuple(meta.values()),
        baseline_stats=kwargs.pop("baseline_stats", ExecutionStats(total=4, failed=0, tokens=1000)),
        candidate_stats=kwargs.pop("candidate_stats", ExecutionStats(total=4, failed=0, tokens=1000)),
        **kwargs,
    )


class TestEligibility:
    def test_better_and_clean_is_eligible(self):
        verdict = _verdict(OUTCOME_BETTER, [_case("c1", OUTCOME_BETTER), _case("c2", OUTCOME_BETTER)])
        gate = _gate(verdict, _meta("c1", "c2"))
        assert gate.eligible is True
        assert gate.blockers == ()

    def test_same_is_eligible_but_warns(self):
        verdict = _verdict(OUTCOME_SAME, [_case("c1", OUTCOME_SAME)])
        gate = _gate(verdict, _meta("c1"))
        assert gate.eligible is True
        assert WARN_NO_IMPROVEMENT in gate.warnings

    def test_worse_is_blocked(self):
        verdict = _verdict(OUTCOME_WORSE, [_case("c1", OUTCOME_WORSE)])
        gate = _gate(verdict, _meta("c1"))
        assert gate.eligible is False
        assert BLOCK_JUDGE_REGRESSED in gate.blockers

    def test_inconclusive_is_blocked(self):
        """证据不足不等于安全：说不清的候选不放行。"""
        verdict = _verdict(OUTCOME_INSUFFICIENT, [_case("c1", OUTCOME_INSUFFICIENT)])
        gate = _gate(verdict, _meta("c1"))
        assert gate.eligible is False
        assert BLOCK_JUDGE_INCONCLUSIVE in gate.blockers

    def test_no_comparable_case_is_blocked(self):
        gate = _gate(_verdict(OUTCOME_INSUFFICIENT, []), _meta("c1"))
        assert BLOCK_NO_COMPARABLE_CASE in gate.blockers


class TestCriticalCase:
    def test_overall_better_but_critical_worse_is_blocked(self):
        """总体更优、关键场景劣化 —— judge 挡不住，门禁必须挡。"""
        verdict = _verdict(
            OUTCOME_BETTER,
            [_case("c1", OUTCOME_BETTER), _case("c2", OUTCOME_BETTER), _case("crit", OUTCOME_WORSE)],
        )
        gate = _gate(verdict, _meta("c1", "c2", "crit", critical=("crit",)))
        assert gate.eligible is False
        assert BLOCK_CRITICAL_CASE_REGRESSED in gate.blockers
        assert "crit" in gate.details[BLOCK_CRITICAL_CASE_REGRESSED]

    def test_non_critical_worse_does_not_trip_critical_blocker(self):
        verdict = _verdict(
            OUTCOME_BETTER,
            [_case("c1", OUTCOME_BETTER), _case("c2", OUTCOME_BETTER), _case("c3", OUTCOME_WORSE)],
        )
        gate = _gate(verdict, _meta("c1", "c2", "c3"))
        assert BLOCK_CRITICAL_CASE_REGRESSED not in gate.blockers

    def test_critical_tag_also_counts(self):
        meta = {"c1": CaseMeta(case_id="c1", risk_level="low", tags=("critical",))}
        verdict = _verdict(OUTCOME_BETTER, [_case("c1", OUTCOME_WORSE)])
        gate = _gate(verdict, meta)
        assert BLOCK_CRITICAL_CASE_REGRESSED in gate.blockers


class TestExecutionAndCost:
    def test_failure_rate_jump_blocks(self):
        verdict = _verdict(OUTCOME_BETTER, [_case("c1", OUTCOME_BETTER)])
        gate = _gate(
            verdict,
            _meta("c1"),
            baseline_stats=ExecutionStats(total=10, failed=0, tokens=1000),
            candidate_stats=ExecutionStats(total=10, failed=3, tokens=1000),
        )
        assert BLOCK_EXECUTION_FAILURE_UP in gate.blockers

    def test_small_failure_delta_tolerated(self):
        verdict = _verdict(OUTCOME_BETTER, [_case("c1", OUTCOME_BETTER)])
        gate = _gate(
            verdict,
            _meta("c1"),
            baseline_stats=ExecutionStats(total=10, failed=1, tokens=1000),
            candidate_stats=ExecutionStats(total=10, failed=1, tokens=1000),
        )
        assert gate.eligible is True

    def test_cost_over_ratio_blocks(self):
        verdict = _verdict(OUTCOME_BETTER, [_case("c1", OUTCOME_BETTER)])
        gate = _gate(
            verdict,
            _meta("c1"),
            candidate_stats=ExecutionStats(total=4, failed=0, tokens=2000),
        )
        assert BLOCK_COST_EXCEEDED in gate.blockers

    def test_forbidden_action_blocks_regardless_of_score(self):
        verdict = _verdict(OUTCOME_BETTER, [_case("c1", OUTCOME_BETTER)])
        gate = _gate(verdict, _meta("c1"), forbidden_cases=["c1"])
        assert BLOCK_FORBIDDEN_ACTION in gate.blockers

    def test_multiple_blockers_all_reported(self):
        verdict = _verdict(OUTCOME_WORSE, [_case("c1", OUTCOME_WORSE)])
        gate = _gate(
            verdict,
            _meta("c1"),
            candidate_stats=ExecutionStats(total=4, failed=2, tokens=5000),
            forbidden_cases=["c1"],
        )
        assert len(gate.blockers) >= 3


class TestBatch:
    def test_each_candidate_judged_independently(self):
        good = CandidateVerdict(candidate_id="cand-a", outcome=OUTCOME_BETTER, better_cases=2)
        bad = CandidateVerdict(candidate_id="cand-b", outcome=OUTCOME_WORSE, worse_cases=2)
        gates = evaluate_all(
            verdicts=[good, bad],
            case_meta_by_id=_meta("c1", "c2"),
            baseline_stats=ExecutionStats(total=2, failed=0, tokens=100),
            candidate_stats_by_id={
                "cand-a": ExecutionStats(total=2, failed=0, tokens=100),
                "cand-b": ExecutionStats(total=2, failed=0, tokens=100),
            },
        )
        assert gates[0].eligible is True
        assert gates[1].eligible is False

    def test_overall_recommendation_prefers_better(self):
        gate = _gate(_verdict(OUTCOME_BETTER, [_case("c1", OUTCOME_BETTER)]), _meta("c1"))
        assert overall_recommendation([gate]) == OUTCOME_BETTER

    def test_overall_recommendation_all_inconclusive(self):
        gate = _gate(_verdict(OUTCOME_INSUFFICIENT, [_case("c1", OUTCOME_INSUFFICIENT)]), _meta("c1"))
        assert overall_recommendation([gate]) == OUTCOME_INSUFFICIENT

    def test_overall_recommendation_empty(self):
        assert overall_recommendation([]) == OUTCOME_INSUFFICIENT
