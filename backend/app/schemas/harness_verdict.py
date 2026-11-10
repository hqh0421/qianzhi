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


__all__ = [
    "CandidateVerdictSchema",
    "ExperimentReportResponse",
    "JudgeRequest",
    "JudgementSchema",
]
