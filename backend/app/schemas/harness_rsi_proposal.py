"""Harness RSI 提案（Propose）的请求/响应 schema（FR-2）。"""

from __future__ import annotations

from typing import Any

from pydantic import Field

from app.core.agent.rsi.proposal import MAX_CANDIDATES_HARD_LIMIT
from app.schemas.model import BaseSchema

MAX_TRACE_CASES = 200
MAX_HISTORY_ITEMS = 20


class ProposalTraceCaseSchema(BaseSchema):
    """基线轨迹摘要：只收归因需要的字段，不收完整会话正文。"""

    case_id: str = Field(min_length=1, max_length=120)
    outcome: str = Field(default="fail", pattern="^(pass|fail|error)$")
    reason_codes: list[str] = Field(default_factory=list, max_length=20)
    findings: list[str] = Field(default_factory=list, max_length=20)


class HarnessProposalRequest(BaseSchema):
    subagent_id: str = Field(min_length=1, max_length=64)
    experiment_id: str = Field(min_length=1, max_length=64)
    trace_summary: list[ProposalTraceCaseSchema] = Field(min_length=1, max_length=MAX_TRACE_CASES)
    focus: str = Field(default="", max_length=1000)
    history: list[str] = Field(default_factory=list, max_length=MAX_HISTORY_ITEMS)
    max_candidates: int = Field(default=3, ge=1, le=MAX_CANDIDATES_HARD_LIMIT)
    allowed_tool_names: list[str] | None = None
    known_rubric_ids: list[str] | None = None


class ProposalFieldDeltaSchema(BaseSchema):
    field: str
    before: Any = None
    after: Any = None
    before_chars: int = 0
    after_chars: int = 0
    unified_diff: str = ""


class ProposalRationaleSchema(BaseSchema):
    field: str
    reason: str


class ProposedCandidateSchema(BaseSchema):
    candidate_id: str
    title: str
    spec_override: dict[str, Any]
    changed_fields: list[str]
    diff: list[ProposalFieldDeltaSchema]
    rationale: list[ProposalRationaleSchema]
    attribution: dict[str, Any]
    expected_impact: dict[str, Any]
    fingerprint: str
    requires_manual_review: bool


class ProposalRejectionSchema(BaseSchema):
    title: str
    codes: list[str]
    message: str
    spec_override: dict[str, Any] = Field(default_factory=dict)


class HarnessProposalResponse(BaseSchema):
    experiment_id: str
    subagent_id: str
    model: str
    candidates: list[ProposedCandidateSchema]
    rejections: list[ProposalRejectionSchema]
    accepted_count: int
    rejected_count: int
