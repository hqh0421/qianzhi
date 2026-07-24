"""Workspace-scoped user data tables."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class DataTable(TimestampMixin, Base):
    """User-defined table definition and schema metadata."""

    __tablename__ = "data_tables"
    __table_args__ = (
        Index("ix_data_tables_workspace_archived", "workspace_id", "archived_at"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: f"tbl_{uuid.uuid4().hex[:12]}",
    )
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    schema: Mapped[dict] = mapped_column(JSONB, default=lambda: {"columns": []})
    meta: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    max_rows: Mapped[int] = mapped_column(Integer, default=100000)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resource_scope: Mapped[str] = mapped_column(String(16), default="team")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)

    rows: Mapped[list["DataTableRow"]] = relationship(
        back_populates="table",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class DataTableRow(TimestampMixin, Base):
    """One row in a user-defined table."""

    __tablename__ = "data_table_rows"
    __table_args__ = (
        Index("ix_data_table_rows_table_position", "table_id", "position"),
        Index("ix_data_table_rows_workspace_table", "workspace_id", "table_id"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: f"row_{uuid.uuid4().hex[:12]}",
    )
    table_id: Mapped[str] = mapped_column(String(64), ForeignKey("data_tables.id", ondelete="CASCADE"), index=True)
    workspace_id: Mapped[str] = mapped_column(String(36), index=True)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    position: Mapped[int] = mapped_column(Integer, default=0)
    order_key: Mapped[str] = mapped_column(String(64), default="")
    # 空白新行在用户补齐必填字段前以草稿形式存在。
    is_draft: Mapped[bool] = mapped_column(Boolean, default=False)

    table: Mapped[DataTable] = relationship(back_populates="rows")
