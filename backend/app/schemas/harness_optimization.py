"""一键优化的发起与状态契约（FR-18）。

设计口径：请求只保留「对哪个子代理、关注什么」，任务集、模型、判定、候选数、
预算全部由引擎决定；响应只暴露客户需要知道的阶段、进度、结论与可采纳候选。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field

from app.core.agent.rsi.experiment import (
    DEFAULT_BUDGET_TOKENS,
    MAX_BUDGET_TOKENS,
    MAX_CANDIDATES_PER_EXPERIMENT,
)
from app.schemas.model import BaseSchema


class OptimizationStartRequest(BaseSchema):
    """全部字段可省略：默认对 research 子代理跑一次完整闭环。"""

    subagent_id: str = Field(default="research", min_length=1, max_length=64)
    focus: str = Field(default="", max_length=500)
    budget_tokens: int = Field(default=DEFAULT_BUDGET_TOKENS, gt=0, le=MAX_BUDGET_TOKENS)
    max_candidates: int = Field(default=3, ge=1, le=MAX_CANDIDATES_PER_EXPERIMENT)
    # 留空 = 用工作区默认 LLM；显式指定时必须真实可用，不接受 mock
    model_config_id: str = Field(default="", max_length=64)


class OptimizationStartResponse(BaseSchema):
    id: str
    subagent_id: str
    status: str
    phase: str
    dispatched: bool
    message: str = ""


class OptimizationDetailResponse(BaseSchema):
    id: str
    subagent_id: str
    status: str
    phase: str
    focus: str = ""
    budget_tokens: int = 0
    baseline_experiment_id: str | None = None
    candidate_experiment_id: str | None = None
    progress: dict[str, Any] = Field(default_factory=dict)
    recommendation: str = ""
    recommendation_label: str = ""
    eligible_candidate_ids: list[str] = Field(default_factory=list)
    error_code: str = ""
    error_message: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = BaseSchema.model_config | {"from_attributes": True}


__all__ = [
    "OptimizationDetailResponse",
    "OptimizationStartRequest",
    "OptimizationStartResponse",
]
