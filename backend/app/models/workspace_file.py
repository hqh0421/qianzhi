"""工作区文件数据模型。

提供工作区文件和文件夹的 ORM 定义，支持软删除和 MinIO 存储集成。
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class WorkspaceFile(TimestampMixin, Base):
    """工作区文件。"""

    __tablename__ = "workspace_files"
    __table_args__ = (
        Index("idx_workspace_files_workspace", "workspace_id"),
        Index("idx_workspace_files_folder", "folder_id"),
        Index("idx_workspace_files_ws_deleted", "workspace_id", "deleted_at"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: f"file_{uuid.uuid4().hex[:12]}",
    )
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(500))
    key: Mapped[str] = mapped_column(String(1000))
    mime_type: Mapped[str] = mapped_column(String(200), default="")
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    folder_id: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None)
    context: Mapped[str] = mapped_column(String(50), default="workspace")
    md5: Mapped[str | None] = mapped_column(String(32), nullable=True, default=None)
    meta: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resource_scope: Mapped[str] = mapped_column(String(16), default="team")
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    @hybrid_property
    def is_deleted(self) -> bool:
        """是否已软删除。"""
        return self.deleted_at is not None
