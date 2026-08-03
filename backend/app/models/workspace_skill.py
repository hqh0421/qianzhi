from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class WorkspaceSkill(TimestampMixin, Base):
    __tablename__ = "workspace_skills"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_workspace_skills_workspace_name"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    description: Mapped[str] = mapped_column(String(500), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    source_type: Mapped[str] = mapped_column(String(32), default="manual")
    source_url: Mapped[str] = mapped_column(String(2000), default="")
    source_ref: Mapped[str] = mapped_column(String(255), default="")
    source_path: Mapped[str] = mapped_column(String(1000), default="")
    version: Mapped[str] = mapped_column(String(64), default="")
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    package_manifest: Mapped[dict] = mapped_column(JSONB, default=dict)
    package_files: Mapped[dict] = mapped_column(JSONB, default=dict)
    package_object_key: Mapped[str] = mapped_column(String(1200), default="")
    package_filename: Mapped[str] = mapped_column(String(255), default="")
    package_size: Mapped[int] = mapped_column(BigInteger, default=0)
    package_mime_type: Mapped[str] = mapped_column(String(100), default="application/zip")
    trust_status: Mapped[str] = mapped_column(String(32), default="unverified")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
