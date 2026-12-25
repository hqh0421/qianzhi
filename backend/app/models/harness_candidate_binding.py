"""RSI 候选会话绑定：conversationId → 候选 specOverride 的服务端映射。

产品依据：docs/prd/modules/16-agent-harness-self-improvement.md FR-1/FR-3/FR-7/FR-20；
契约草案：明鉴 QIANZHI_HARNESS_RSI_DESIGN_V1.md 附录 B。

为什么落表而不是进请求体：`specOverride` 若由请求携带，等于给生产开了一条
"自带配置"的旁路；绑定落库后，委派路径只做一次查表，候选配置的授权、TTL、
审计都在创建时一次性完成。
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

BINDING_STATUS_ACTIVE = "active"
BINDING_STATUS_INVALIDATED = "invalidated"


class HarnessCandidateBinding(TimestampMixin, Base):
    """一条绑定只在所属工作区内生效，且同一会话同时最多一条有效绑定。"""

    __tablename__ = "harness_candidate_bindings"
    __table_args__ = (
        UniqueConstraint("workspace_id", "conversation_id", name="uq_harness_candidate_bindings_conversation"),
        Index("ix_harness_candidate_bindings_lookup", "workspace_id", "conversation_id", "status"),
        Index("ix_harness_candidate_bindings_candidate", "workspace_id", "candidate_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    conversation_id: Mapped[str] = mapped_column(String(80), nullable=False)
    candidate_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    experiment_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    subagent_id: Mapped[str] = mapped_column(String(64), nullable=False)
    spec_override: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # 候选内容指纹：同一 candidateId 复用到不同内容时，能一眼看出被替换过。
    spec_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=BINDING_STATUS_ACTIVE, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    invalidated_reason: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    created_by: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
