"""RSI 实验的请求/响应 schema（FR-5~7）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field

from app.core.agent.rsi.experiment import (
    MAX_BUDGET_TOKENS,
    MAX_CANDIDATES_PER_EXPERIMENT,
    MAX_CASES_PER_EXPERIMENT,
)
from app.schemas.model import BaseSchema


class ExperimentCaseSchema(BaseSchema):
    case_id: str = Field(min_length=1, max_length=120)
    split: str = Field(default="train", pattern="^(train|validation|holdout)$")
    user_message: str = Field(default="", max_length=8000)


class ExperimentCandidateSchema(BaseSchema):
    candidate_id: str = Field(min_length=1, max_length=64)
    spec_override: dict[str, Any] = Field(min_length=1)


class ExperimentCreateRequest(BaseSchema):
    subagent_id: str = Field(min_length=1, max_length=64)
    cases: list[ExperimentCaseSchema] = Field(min_length=1, max_length=MAX_CASES_PER_EXPERIMENT)
    candidates: list[ExperimentCandidateSchema] = Field(
        min_length=1, max_length=MAX_CANDIDATES_PER_EXPERIMENT
    )
    budget_tokens: int = Field(gt=0, le=MAX_BUDGET_TOKENS)
    include_holdout: bool = False


class ExperimentRunSchema(BaseSchema):
    id: str
    variant: str
    case_id: str
    status: str
    total_tokens: int = 0
    error_code: str = ""
    error_message: str = ""

    model_config = BaseSchema.model_config | {"from_attributes": True}


class ExperimentSchema(BaseSchema):
    id: str
    subagent_id: str
    status: str
    budget_tokens: int
    used_tokens: int
    cancel_requested_at: datetime | None = None
    cancel_reason: str = ""
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime

    model_config = BaseSchema.model_config | {"from_attributes": True}


class ExperimentDetailResponse(BaseSchema):
    experiment: ExperimentSchema
    progress: dict[str, Any]
    runs: list[ExperimentRunSchema]
    # 派发失败不是"实验在跑"：前端据此提示人工重试，而不是显示进度条
    dispatched: bool = True
