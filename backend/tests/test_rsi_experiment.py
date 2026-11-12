"""RSI 实验内核单测（FR-5~7/FR-11）：切分、状态机、预算、取消。

全部离线：用 SimpleNamespace 模拟 ORM 行，验证的是规则本身。
真实数据库与执行器联调不靠这个文件证明。
"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.core.agent.rsi.experiment import (
    EXPERIMENT_CANCELLED,
    EXPERIMENT_FAILED,
    EXPERIMENT_PENDING,
    EXPERIMENT_RUNNING,
    EXPERIMENT_SUCCEEDED,
    RUN_CANCELLED,
    RUN_FAILED,
    RUN_QUEUED,
    RUN_RUNNING,
    RUN_SKIPPED,
    RUN_SUCCEEDED,
    CaseSpec,
    ExperimentPlanError,
    ExperimentStateError,
    RunOutcome,
    apply_cancel,
    apply_run_result,
    build_plan,
    can_transition,
    summarize_progress,
)
from app.services.harness_experiment_executor import apply_spec_override

NOW = datetime.now(timezone.utc)

CASES = [
    CaseSpec(case_id="c1", split="train", user_message="问题一"),
    CaseSpec(case_id="c2", split="validation", user_message="问题二"),
    CaseSpec(case_id="h1", split="holdout", user_message="留出问题"),
]


def _experiment(**overrides):
    data = {
        "status": EXPERIMENT_PENDING,
        "budget_tokens": 1000,
        "used_tokens": 0,
        "cancel_requested_at": None,
        "cancel_reason": "",
        "started_at": None,
        "finished_at": None,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def _run(case_id: str, variant: str = "baseline", status: str = RUN_QUEUED):
    return SimpleNamespace(
        case_id=case_id,
        variant=variant,
        status=status,
        input_tokens=0,
        output_tokens=0,
        total_tokens=0,
        output_excerpt="",
        error_code="",
        error_message="",
        finished_at=None,
    )


# ── 计划与切分 ──────────────────────────────────────────────


def test_plan_drops_holdout_by_default():
    plan = build_plan(cases=CASES, candidate_ids=["cand-1"], budget_tokens=500)

    assert [case.case_id for case in plan.cases] == ["c1", "c2"]
    assert plan.dropped_holdout == ("h1",)
    assert plan.variants == ("baseline", "cand-1")
    assert plan.total_runs == 4


def test_plan_can_include_holdout_only_explicitly():
    plan = build_plan(cases=CASES, candidate_ids=["cand-1"], budget_tokens=500, include_holdout=True)

    assert "h1" in [case.case_id for case in plan.cases]
    assert plan.dropped_holdout == ()


def test_plan_rejects_empty_candidates():
    with pytest.raises(ExperimentPlanError, match="至少需要 1 个候选"):
        build_plan(cases=CASES, candidate_ids=[], budget_tokens=500)


def test_plan_allows_baseline_only_for_orchestration_measurement_phase():
    """FR-18 一键编排的基线测量阶段：语义是跑基线轨迹，不是对比实验（灰度 2026-11-12）。"""
    plan = build_plan(cases=CASES, candidate_ids=[], budget_tokens=500, allow_baseline_only=True)

    assert plan.variants == ("baseline",)
    # holdout 默认剔除：total_runs = 保留 case 数（c1、c2，h1 被剔除）
    assert plan.total_runs == 2 == len(plan.cases)


def test_plan_rejects_reserved_baseline_name():
    with pytest.raises(ExperimentPlanError, match="baseline"):
        build_plan(cases=CASES, candidate_ids=["baseline"], budget_tokens=500)


def test_plan_rejects_non_positive_budget():
    with pytest.raises(ExperimentPlanError, match="budgetTokens"):
        build_plan(cases=CASES, candidate_ids=["cand-1"], budget_tokens=0)


def test_plan_rejects_duplicate_case():
    duplicated = [CaseSpec("c1"), CaseSpec("c1")]
    with pytest.raises(ExperimentPlanError, match="重复"):
        build_plan(cases=duplicated, candidate_ids=["cand-1"], budget_tokens=500)


def test_plan_rejects_unknown_split():
    with pytest.raises(ExperimentPlanError, match="未知分集"):
        build_plan(cases=[CaseSpec("c1", split="dev")], candidate_ids=["cand-1"], budget_tokens=500)


def test_plan_rejects_empty_task_set_after_holdout_filter():
    with pytest.raises(ExperimentPlanError, match="任务集为空"):
        build_plan(cases=[CaseSpec("h1", split="holdout")], candidate_ids=["cand-1"], budget_tokens=500)


# ── 状态迁移 ────────────────────────────────────────────────


def test_terminal_experiment_cannot_transition():
    assert can_transition(EXPERIMENT_SUCCEEDED, EXPERIMENT_RUNNING) is False
    assert can_transition(EXPERIMENT_PENDING, EXPERIMENT_RUNNING) is True


def test_run_result_requires_running_status():
    experiment = _experiment()
    run = _run("c1", status=RUN_QUEUED)

    with pytest.raises(ExperimentStateError, match="running"):
        apply_run_result(experiment, run, RunOutcome(ok=True), now=NOW)


# ── 结果回写与预算 ──────────────────────────────────────────


def test_success_finalizes_experiment_when_last_run_done():
    experiment = _experiment(status=EXPERIMENT_RUNNING, budget_tokens=10_000)
    run = _run("c1", status=RUN_RUNNING)

    status = apply_run_result(
        experiment,
        run,
        RunOutcome(ok=True, input_tokens=100, output_tokens=50),
        now=NOW,
        all_runs=[run],
    )

    assert status == EXPERIMENT_SUCCEEDED
    assert experiment.used_tokens == 150
    assert run.status == RUN_SUCCEEDED
    assert run.total_tokens == 150


def test_failure_marks_experiment_failed():
    experiment = _experiment(status=EXPERIMENT_RUNNING, budget_tokens=10_000)
    run = _run("c1", status=RUN_RUNNING)

    status = apply_run_result(
        experiment, run, RunOutcome(ok=False, error_code="subagent_failed"), now=NOW, all_runs=[run]
    )

    assert status == EXPERIMENT_FAILED
    assert run.status == RUN_FAILED
    assert run.error_code == "subagent_failed"


def test_budget_exhaustion_skips_remaining_runs():
    experiment = _experiment(status=EXPERIMENT_RUNNING, budget_tokens=100)
    running = _run("c1", status=RUN_RUNNING)
    queued = [_run("c2"), _run("c3")]

    status = apply_run_result(
        experiment,
        running,
        RunOutcome(ok=True, input_tokens=80, output_tokens=40),
        now=NOW,
        all_runs=[running, *queued],
    )

    assert experiment.used_tokens == 120
    assert all(run.status == RUN_SKIPPED for run in queued)
    assert queued[0].error_code == "budget_exhausted"
    assert status == EXPERIMENT_SUCCEEDED


def test_pending_runs_keep_experiment_running():
    experiment = _experiment(status=EXPERIMENT_PENDING, budget_tokens=10_000)
    running = _run("c1", status=RUN_RUNNING)
    queued = _run("c2")

    status = apply_run_result(
        experiment, running, RunOutcome(ok=True), now=NOW, all_runs=[running, queued]
    )

    assert status == EXPERIMENT_RUNNING
    assert experiment.started_at == NOW
    assert queued.status == RUN_QUEUED


# ── 取消语义 ────────────────────────────────────────────────


def test_cancel_marks_queued_runs_and_finishes_when_nothing_running():
    experiment = _experiment(status=EXPERIMENT_RUNNING)
    queued = [_run("c2"), _run("c3")]

    cancelled = apply_cancel(experiment, now=NOW, reason="预算问题", queued_runs=queued)

    assert cancelled == 2
    assert all(run.status == RUN_CANCELLED for run in queued)
    assert experiment.status == EXPERIMENT_CANCELLED
    assert experiment.finished_at == NOW


def test_cancel_while_running_waits_for_current_run():
    experiment = _experiment(status=EXPERIMENT_RUNNING)
    running = _run("c1", status=RUN_RUNNING)
    queued = _run("c2")

    apply_cancel(experiment, now=NOW, queued_runs=[queued], running_runs=[running])

    assert experiment.status == EXPERIMENT_RUNNING
    assert experiment.cancel_requested_at == NOW
    assert queued.status == RUN_CANCELLED
    assert running.status == RUN_RUNNING  # 不打断已在跑的 run

    status = apply_run_result(experiment, running, RunOutcome(ok=True), now=NOW, all_runs=[running, queued])

    assert status == EXPERIMENT_CANCELLED
    assert experiment.status == EXPERIMENT_CANCELLED


def test_cancel_rejects_terminal_experiment():
    experiment = _experiment(status=EXPERIMENT_SUCCEEDED)

    with pytest.raises(ExperimentStateError, match="已结束"):
        apply_cancel(experiment, now=NOW)


# ── 进度汇总 ────────────────────────────────────────────────


def test_progress_counts_terminal_runs():
    summary = summarize_progress(
        counts={RUN_QUEUED: 2, RUN_RUNNING: 1, RUN_SUCCEEDED: 5, RUN_FAILED: 1, RUN_SKIPPED: 1},
        used_tokens=400,
        budget_tokens=1000,
    )

    assert summary["total"] == 10
    assert summary["finished"] == 7
    assert summary["queued"] == 2
    assert summary["usedTokens"] == 400


# ── 候选 spec 覆盖 ──────────────────────────────────────────


def test_spec_override_cannot_escape_authorized_tools():
    from app.core.agent.subagent import SubAgentDefinition

    definition = SubAgentDefinition(
        name="research",
        description="d",
        system_prompt="old",
        tools=["web_search", "web_fetch"],
        max_steps=15,
    )

    updated = apply_spec_override(
        definition,
        {"instructions": "new prompt", "toolNames": ["web_search", "python_exec"], "maxSteps": 20},
    )

    assert updated.system_prompt == "new prompt"
    assert updated.tools == ["web_search"]
    assert updated.max_steps == 20


def test_spec_override_ignores_invalid_values():
    from app.core.agent.subagent import SubAgentDefinition

    definition = SubAgentDefinition(
        name="research", description="d", system_prompt="old", tools=["web_search"], max_steps=15
    )

    updated = apply_spec_override(
        definition,
        {"instructions": "   ", "maxSteps": True, "executionStrategy": "chaos"},
    )

    assert updated.system_prompt == "old"
    assert updated.max_steps == 15
    assert updated.execution_strategy == "react"
