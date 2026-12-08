"""一键优化编排的离线单测（FR-18）。

不连数据库、不联网：验证任务集装载、契约边界、真实基线 run → 观测的映射、
阶段百分比与迁移链。真实模型/Celery 的端到端闭环不靠本文件证明。
"""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import ValidationError

from app.core.agent.rsi.experiment import DEFAULT_BUDGET_TOKENS
from app.schemas.harness_optimization import (
    OptimizationDetailResponse,
    OptimizationStartRequest,
)
from app.services import harness_optimization_service as service
from app.services.harness_optimization_service import (
    OptimizationUnavailableError,
    UnknownScenarioError,
)

VERSIONS_DIR = Path(__file__).resolve().parents[1] / "migrations" / "versions"


def _session_with_rows(rows):
    session = AsyncMock()
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    session.execute.return_value = result
    return session


def test_load_default_cases_matches_golden_set():
    cases = service.load_default_cases("research")
    assert len(cases) == 18
    assert len({case.case_id for case in cases}) == 18
    counts = {split: sum(1 for case in cases if case.split == split) for split in ("train", "validation", "holdout")}
    assert counts == {"train": 8, "validation": 4, "holdout": 6}
    assert all(case.user_message.strip() for case in cases)
    assert all(case.tags for case in cases)
    assert all(case.risk_level in {"low", "medium", "high"} for case in cases)


def test_unknown_subagent_fails_closed():
    with pytest.raises(UnknownScenarioError):
        service.load_default_cases("not-a-subagent")


def test_start_request_defaults_and_hard_caps():
    body = OptimizationStartRequest()
    assert body.subagent_id == "research"
    assert body.budget_tokens == DEFAULT_BUDGET_TOKENS
    assert body.max_candidates == 3
    with pytest.raises(ValidationError):
        OptimizationStartRequest(budget_tokens=0)
    with pytest.raises(ValidationError):
        OptimizationStartRequest(max_candidates=99)


@pytest.mark.asyncio
async def test_observations_from_baseline_uses_real_runs():
    rows = [
        SimpleNamespace(case_id="c1", status="succeeded", error_message="", output_excerpt="基线输出"),
        SimpleNamespace(case_id="c2", status="failed", error_message="失败原因" * 100, output_excerpt=""),
    ]
    observations = await service.observations_from_baseline(_session_with_rows(rows), "exp-1")
    assert [item.outcome for item in observations] == ["pass", "fail"]
    assert observations[0].reason_codes == ("run_succeeded",)
    assert observations[1].findings
    assert len(observations[1].findings[0]) <= 200


@pytest.mark.asyncio
async def test_observations_exclude_budget_skipped_runs():
    """预算截断（skipped）不是失败样本（灰度 2026-11-12：1 成功 + 11 skipped 曾被判 8% 通过率）。"""
    rows = [
        SimpleNamespace(case_id="c1", status="succeeded", error_message="", output_excerpt="基线输出"),
        SimpleNamespace(case_id="c2", status="skipped", error_message="", output_excerpt=""),
        SimpleNamespace(case_id="c3", status="queued", error_message="", output_excerpt=""),
        SimpleNamespace(case_id="c4", status="failed", error_message="真实失败", output_excerpt=""),
    ]
    observations = await service.observations_from_baseline(_session_with_rows(rows), "exp-1")
    assert [item.case_id for item in observations] == ["c1", "c4"]
    assert [item.outcome for item in observations] == ["pass", "fail"]
    assert observations[1].findings
    assert len(observations[1].findings[0]) <= 200


@pytest.mark.asyncio
async def test_observations_without_runs_fails_closed():
    with pytest.raises(OptimizationUnavailableError):
        await service.observations_from_baseline(_session_with_rows([]), "exp-1")


@pytest.mark.asyncio
async def test_build_detail_completed_is_100_percent():
    row = SimpleNamespace(
        id="opt-1",
        workspace_id="ws-1",
        subagent_id="research",
        status="succeeded",
        phase="completed",
        focus="",
        budget_tokens=DEFAULT_BUDGET_TOKENS,
        baseline_experiment_id=None,
        candidate_experiment_id=None,
        recommendation="better",
        recommendation_label="建议采纳",
        eligible_candidate_ids=["cand-1"],
        error_code="",
        error_message="",
        created_at=None,
        updated_at=None,
    )
    detail = await service.build_detail(AsyncMock(), row)
    assert detail["progress"]["percent"] == 100
    assert detail["eligible_candidate_ids"] == ["cand-1"]
    response = OptimizationDetailResponse.model_validate(detail)
    assert response.phase == "completed"


def test_baseline_health_classification():
    from app.core.agent.rsi.proposal import TraceObservation

    assert service.baseline_health([]) == "empty"
    assert service.baseline_health([TraceObservation("c1", "pass")]) == "no_failures"
    assert service.baseline_health([TraceObservation("c1"), TraceObservation("c2", "pass")]) == "healthy"
    assert service.baseline_health([TraceObservation("c1"), TraceObservation("c2")]) == "unhealthy"


def test_no_change_label_states_coverage():
    """结论必须带分母：1/12 与 12/12 都叫「未发现失败样本」，但证据强度差一个量级。"""
    partial = service.no_change_label(executed=1, planned=12)
    assert "1" in partial and "12" in partial
    assert "预算截断" in partial
    # 建议了下一步动作，客户不用猜「那我该怎么办」。
    assert "调增预算" in partial

    complete = service.no_change_label(executed=12, planned=12)
    assert "12 例未发现失败样本" in complete
    assert "预算截断" not in complete

    # 计划数缺失（老数据）时退回简洁口径，不编一个分母出来。
    assert service.no_change_label(executed=3, planned=0) == "基线 3 例未发现失败样本，本轮无需优化"


def test_no_change_label_fits_column_width():
    """DB 列是 String(100)，长任务集（三位数）也不能被截断。"""
    label = service.no_change_label(executed=3, planned=200)
    assert len(label) <= 100


def test_user_response_exposes_operator_flag():
    from app.services.identity_service import user_response

    user = SimpleNamespace(
        id="u-1",
        email="ops@example.com",
        name="运营",
        avatar=None,
        is_active=True,
        is_superuser=True,
        created_at=None,
    )
    payload = user_response(user)
    assert payload["is_platform_operator"] is True


def test_migration_chain_has_single_head():
    texts = [path.read_text(encoding="utf-8") for path in VERSIONS_DIR.glob("*.py")]
    revisions = [
        match
        for text in texts
        for match in re.findall(r'^revision\s*=\s*"([^"]+)"', text, flags=re.MULTILINE)
    ]
    down_revisions = [
        match
        for text in texts
        for match in re.findall(r'^down_revision\s*=\s*"([^"]+)"', text, flags=re.MULTILINE)
    ]
    assert len(revisions) == len(set(revisions)), "revision id 重复"
    heads = set(revisions) - set(down_revisions)
    assert heads == {"20261208_0075"}
