"""Harness 发布版本（FR-13/FR-14）：不可变历史 + 单一 active 指针。

为什么不做成 `agents` 表的一个字段：发布历史需要能回答"第 3 版什么时候被谁
替换、因为哪个实验"，单一字段会被覆盖，审计就断了。这里每条记录一旦写入
只改 status，不再改内容。

active 唯一性由数据库保证（partial unique index），不靠代码自觉——并发采纳时
"代码先查再写"一定会漏，索引不会。
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class HarnessRelease(TimestampMixin, Base):
    """一次人工采纳产生的发布版本。"""

    __tablename__ = "harness_releases"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id", "subagent_id", "revision", name="uq_harness_releases_revision"
        ),
        # 同一 workspace 同一 subagent 只能有一个 active 版本
        Index(
            "uq_harness_releases_active",
            "workspace_id",
            "subagent_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index("ix_harness_releases_subagent", "workspace_id", "subagent_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subagent_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    # 来源可追溯：这个版本从哪个实验的哪个候选采纳而来
    source_experiment_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("harness_experiments.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_candidate_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    # 收口后的 spec（ReleaseSpec.as_dict），运行时按它叠加
    spec_override: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active", index=True)
    note: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    adopted_by: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    adopted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rollback_reason: Mapped[str] = mapped_column(String(500), nullable=False, default="")


__all__ = ["HarnessRelease"]
