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
        {"comment": "工作区用户自定义数据表定义、字段结构与生命周期信息"},
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: f"tbl_{uuid.uuid4().hex[:12]}",
        comment="数据表唯一标识",
    )
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, comment="所属工作区标识")
    name: Mapped[str] = mapped_column(String(120), comment="数据表名称")
    description: Mapped[str] = mapped_column(Text, default="", comment="数据表描述")
    schema: Mapped[dict] = mapped_column(JSONB, default=lambda: {"columns": []}, comment="数据表字段定义与约束 JSON")
    meta: Mapped[dict] = mapped_column("metadata", JSONB, default=dict, comment="数据表扩展元数据 JSON")
    row_count: Mapped[int] = mapped_column(Integer, default=0, comment="当前数据行数量缓存")
    max_rows: Mapped[int] = mapped_column(Integer, default=100000, comment="允许的数据行数量上限")
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="创建者用户标识")
    resource_scope: Mapped[str] = mapped_column(String(16), default="team", comment="资源范围：team 或 private")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None, comment="归档时间；为空表示未归档")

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
        {"comment": "工作区用户自定义数据表中的数据行"},
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: f"row_{uuid.uuid4().hex[:12]}",
        comment="数据行唯一标识",
    )
    table_id: Mapped[str] = mapped_column(String(64), ForeignKey("data_tables.id", ondelete="CASCADE"), index=True, comment="所属数据表标识")
    workspace_id: Mapped[str] = mapped_column(String(36), index=True, comment="所属工作区标识")
    data: Mapped[dict] = mapped_column(JSONB, default=dict, comment="数据行单元格值 JSON")
    position: Mapped[int] = mapped_column(Integer, default=0, comment="兼容旧版的整数排序位置")
    order_key: Mapped[str] = mapped_column(String(64), default="", comment="数据行稳定排序键")
    # 空白新行在用户补齐必填字段前以草稿形式存在。
    is_draft: Mapped[bool] = mapped_column(Boolean, default=False, comment="是否为尚未完成必填字段校验的草稿行")

    table: Mapped[DataTable] = relationship(back_populates="rows")
