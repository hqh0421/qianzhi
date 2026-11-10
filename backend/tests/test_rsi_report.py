"""优化对比报告单测（FR-12）：指标、diff、建议、未判定状态。

报告只复述判定，不重新判定——所以这里不构造 judge，只验证"给定结论能否
如实呈现"，以及"没有结论时是否老实说没有"。
"""

from __future__ import annotations

from types import SimpleNamespace

from app.core.agent.rsi.judgement import OUTCOME_BETTER, OUTCOME_INSUFFICIENT, OUTCOME_WORSE
from app.core.agent.rsi.report import (
    RECOMMENDATION_LABELS,
    build_report,
    build_summary,
    build_variant_metrics,
    diff_specs,
)


def _run(variant: str, status: str = "succeeded", tokens: int = 100):
    return SimpleNamespace(variant=variant, status=status, total_tokens=tokens)


def _verdict(candidate_id="cand-a", outcome=OUTCOME_BETTER, eligible=True, blockers=()):
    return SimpleNamespace(
        candidate_id=candidate_id,
        judge_outcome=outcome,
        gate_eligible=eligible,
        blockers=list(blockers),
        warnings=[],
        details={},
        reasons=["净胜 4 场"],
        better_cases=4,
        same_cases=1,
        worse_cases=0,
        inconsistent_cases=0,
        position_bias=False,
    )


def _experiment():
    return SimpleNamespace(
        id="exp-1",
        subagent_id="research",
        status="succeeded",
        used_tokens=900,
        budget_tokens=10000,
        baseline_spec={"instructions": "第一行\n第二行\n第三行"},
        candidates=[
            {"candidateId": "cand-a", "specOverride": {"instructions": "第一行\n改过的第二行\n第三行"}}
        ],
        task_set=[{"caseId": "c1"}, {"caseId": "c2"}],
    )


class TestMetrics:
    def test_aggregates_by_variant(self):
        metrics = build_variant_metrics(
            [_run("baseline"), _run("baseline"), _run("cand-a", tokens=200)]
        )
        assert metrics["baseline"].cases == 2
        assert metrics["baseline"].tokens == 200
        assert metrics["cand-a"].avg_tokens == 200

    def test_unfinished_runs_excluded(self):
        metrics = build_variant_metrics([_run("baseline"), _run("baseline", status="running")])
        assert metrics["baseline"].cases == 1

    def test_failure_rate(self):
        metrics = build_variant_metrics([_run("baseline"), _run("baseline", status="failed")])
        assert metrics["baseline"].failed == 1
        assert metrics["baseline"].success_rate == 0.5


class TestDiff:
    def test_instructions_diff_has_unified_format(self):
        diffs = diff_specs({"instructions": "a\nb"}, {"instructions": "a\nc"})
        instructions = next(item for item in diffs if item.field == "instructions")
        assert instructions.changed is True
        assert "-b" in instructions.unified_diff
        assert "+c" in instructions.unified_diff

    def test_unchanged_instructions_no_diff(self):
        diffs = diff_specs({"instructions": "same"}, {"instructions": "same"})
        assert all(item.changed is False for item in diffs)

    def test_tool_list_compared_as_set(self):
        diffs = diff_specs({"toolNames": ["b", "a"]}, {"toolNames": ["a", "b"]})
        assert all(item.changed is False for item in diffs)

    def test_absent_field_skipped(self):
        diffs = diff_specs({"instructions": "x"}, {})
        assert diffs == ()


class TestReport:
    def test_full_report_has_all_sections(self):
        report = build_report(
            experiment=_experiment(),
            runs=[_run("baseline"), _run("baseline"), _run("cand-a", tokens=150)],
            verdict_rows=[_verdict()],
            judgement_rows=[
                SimpleNamespace(
                    candidate_id="cand-a", evidence_for=["改过的第二行"], evidence_against=[]
                )
            ],
        )
        assert report.recommendation == OUTCOME_BETTER
        assert report.recommendation_label == RECOMMENDATION_LABELS[OUTCOME_BETTER]
        assert report.baseline.cases == 2
        candidate = report.candidates[0]
        assert candidate.gate_eligible is True
        assert candidate.better_cases == 4
        assert candidate.cost_ratio == 0.75
        assert candidate.has_changes is True
        assert candidate.evidence_for == ("改过的第二行",)
        assert "建议采纳" in report.summary

    def test_worse_candidate_reports_blockers(self):
        report = build_report(
            experiment=_experiment(),
            runs=[_run("baseline"), _run("cand-a")],
            verdict_rows=[
                _verdict(outcome=OUTCOME_WORSE, eligible=False, blockers=["judge_regressed"])
            ],
        )
        candidate = report.candidates[0]
        assert candidate.gate_eligible is False
        assert candidate.blocker_labels == ("盲评结论为更劣",)
        assert "被拦下" in report.summary

    def test_unjduged_experiment_is_honest(self):
        """没有结论时说没有结论，不能编一个"建议采纳"。"""
        report = build_report(experiment=_experiment(), runs=[_run("baseline")], verdict_rows=[])
        assert report.recommendation == OUTCOME_INSUFFICIENT
        assert report.candidates == ()
        assert "尚未判定" in report.summary

    def test_summary_without_candidates(self):
        assert build_summary(OUTCOME_INSUFFICIENT, []) == "实验尚未判定，暂无可比较结论。"
