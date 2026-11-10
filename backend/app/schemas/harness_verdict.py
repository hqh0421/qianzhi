"""盲评与门禁的请求/响应 schema（FR-9/FR-10）。

字段与 `rsi.judgement` / `rsi.regression` 一一对应，不做二次解释：
面板与报告直接渲染这里的枚举，不在前端再翻译一遍结论。
"""

from __future__ import annotations

from typing import Any

from pydantic import Field

from app.schemas.model import BaseSchema


class JudgeRequest(BaseSchema):
    """触发盲评。judge 模型必须是真实可用的 LLM，不接受 mock。"""

    model_config_id: str = Field(min_length=1, max_length=64)
    max_cost_ratio: float = Field(default=1.5, gt=0, le=10)


class JudgementSchema(BaseSchema):
    case_id: str
    candidate_id: str
    outcome: str
    confidence: float = 0.0
    consistent: bool = False
    slot_order: str = ""
    round_winners: list[str] = Field(default_factory=list)
    slot_winners: list[str] = Field(default_factory=list)
    evidence_for: list[str] = Field(default_factory=list)
    evidence_against: list[str] = Field(default_factory=list)
    reason: str = ""
    invalid_reason: str = ""
    judge_tokens: int = 0

    model_config = BaseSchema.model_config | {"from_attributes": True}


class CandidateVerdictSchema(BaseSchema):
    candidate_id: str
    judge_outcome: str
    better_cases: int = 0
    same_cases: int = 0
    worse_cases: int = 0
    inconsistent_cases: int = 0
    position_bias: bool = False
    gate_eligible: bool = False
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)
    reasons: list[str] = Field(default_factory=list)
    judge_tokens: int = 0

    model_config = BaseSchema.model_config | {"from_attributes": True}


class ExperimentReportResponse(BaseSchema):
    """实验优化报告（FR-12 的数据面）。面板与报告共用同一份数据。"""

    experiment_id: str
    recommendation: str
    verdicts: list[CandidateVerdictSchema] = Field(default_factory=list)
    judgements: list[JudgementSchema] = Field(default_factory=list)
    judged_pairs: int = 0
    failed_pairs: int = 0
    judge_tokens: int = 0
    skipped: dict[str, list[str]] = Field(default_factory=dict)


class AdoptRequest(BaseSchema):
    """人工采纳（FR-13）。必须显式指定候选，且该候选已过门禁。"""

    candidate_id: str = Field(min_length=1, max_length=64)
    note: str = Field(default="", max_length=500)


class RollbackRequest(BaseSchema):
    """回滚（FR-13）。`targetReleaseId` 留空表示回到上一个版本。"""

    target_release_id: str = Field(default="", max_length=36)
    reason: str = Field(default="", max_length=500)


class ReleaseSchema(BaseSchema):
    id: str
    subagent_id: str
    revision: int
    source_experiment_id: str | None = None
    source_candidate_id: str = ""
    spec_override: dict[str, Any] = Field(default_factory=dict)
    status: str
    note: str = ""
    adopted_at: Any | None = None
    rolled_back_at: Any | None = None
    rollback_reason: str = ""

    model_config = BaseSchema.model_config | {"from_attributes": True}


class VariantMetricsSchema(BaseSchema):
    variant: str
    cases: int = 0
    succeeded: int = 0
    failed: int = 0
    tokens: int = 0
    success_rate: float = 0.0
    avg_tokens: int = 0


class FieldDiffSchema(BaseSchema):
    field: str
    before: Any = None
    after: Any = None
    unified_diff: str = ""
    changed: bool = False


class CandidateReportSchema(BaseSchema):
    candidate_id: str
    judge_outcome: str
    recommendation: str
    recommendation_label: str
    metrics: VariantMetricsSchema
    better_cases: int = 0
    same_cases: int = 0
    worse_cases: int = 0
    inconsistent_cases: int = 0
    position_bias: bool = False
    gate_eligible: bool = False
    blockers: list[str] = Field(default_factory=list)
    blocker_labels: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    warning_labels: list[str] = Field(default_factory=list)
    details: dict[str, str] = Field(default_factory=dict)
    reasons: list[str] = Field(default_factory=list)
    diffs: list[FieldDiffSchema] = Field(default_factory=list)
    evidence_for: list[str] = Field(default_factory=list)
    evidence_against: list[str] = Field(default_factory=list)
    cost_ratio: float = 0.0


class OptimizationReportResponse(BaseSchema):
    """优化对比报告（FR-12）：指标 + 结论 + diff + 成本 + 建议。"""

    experiment_id: str
    subagent_id: str
    status: str
    recommendation: str
    recommendation_label: str
    baseline: VariantMetricsSchema
    candidates: list[CandidateReportSchema] = Field(default_factory=list)
    total_runs: int = 0
    used_tokens: int = 0
    budget_tokens: int = 0
    skipped_cases: list[str] = Field(default_factory=list)
    summary: str = ""


__all__ = [
    "AdoptRequest",
    "CandidateVerdictSchema",
    "ExperimentReportResponse",
    "JudgeRequest",
    "CandidateReportSchema",
    "FieldDiffSchema",
    "JudgementSchema",
    "OptimizationReportResponse",
    "VariantMetricsSchema",
    "ReleaseSchema",
    "RollbackRequest",
]
