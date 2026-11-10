"""RSI 候选会话绑定的请求/响应 schema（契约：设计文档附录 B）。"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import Field, field_validator, model_validator

from app.schemas.model import BaseSchema

MAX_BINDINGS_PER_REQUEST = 200


class CandidateBindingCreateRequest(BaseSchema):
    candidate_id: str = Field(min_length=1, max_length=64)
    experiment_id: str = Field(min_length=1, max_length=64)
    subagent_id: str = Field(min_length=1, max_length=64)
    spec_override: dict[str, Any] = Field(min_length=1)
    conversation_ids: list[str] = Field(min_length=1, max_length=MAX_BINDINGS_PER_REQUEST)
    expires_at: datetime

    @field_validator("conversation_ids")
    @classmethod
    def normalize_conversation_ids(cls, value: list[str]) -> list[str]:
        # 去空白、去重、保序：重复项视为同一会话，不应让调用方靠"凑不重复"才能成功。
        seen: set[str] = set()
        result: list[str] = []
        for raw in value:
            item = (raw or "").strip()
            if not item:
                raise ValueError("conversationIds 不能包含空值")
            if len(item) > 80:
                raise ValueError(f"conversationId 超长：{item[:16]}…")
            if item in seen:
                continue
            seen.add(item)
            result.append(item)
        return result

    @model_validator(mode="after")
    def reject_expired_ttl(self):
        expires_at = self.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= datetime.now(timezone.utc):
            raise ValueError("expiresAt 必须晚于当前时间：过期绑定不允许创建")
        return self


class CandidateBindingSchema(BaseSchema):
    id: str
    candidate_id: str
    experiment_id: str
    subagent_id: str
    conversation_id: str
    status: str
    expires_at: datetime
    created_at: datetime

    model_config = BaseSchema.model_config | {"from_attributes": True}


class CandidateBindingCreateResponse(BaseSchema):
    bindings: list[CandidateBindingSchema]


class CandidateBindingInvalidateRequest(BaseSchema):
    """按候选或实验批量失效；reason 必填，写进审计。"""

    candidate_id: str | None = Field(default=None, max_length=64)
    experiment_id: str | None = Field(default=None, max_length=64)
    reason: str = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def require_selector(self):
        if not self.candidate_id and not self.experiment_id:
            raise ValueError("candidateId 与 experimentId 至少提供一个")
        return self


class CandidateBindingInvalidateResponse(BaseSchema):
    invalidated: int
