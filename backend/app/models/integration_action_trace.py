"""Searchable execution traces for every official integration action."""

from sqlalchemy import ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class IntegrationActionTrace(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "integration_action_traces"
    __table_args__ = (
        Index("ix_integration_action_traces_workspace_created", "workspace_id", "created_at"),
        Index("ix_integration_action_traces_workspace_action", "workspace_id", "action_id"),
        Index("ix_integration_action_traces_workspace_status", "workspace_id", "status"),
    )

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    connection_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    action_id: Mapped[str] = mapped_column(String(96), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    version: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="official_catalog")
    summary: Mapped[str] = mapped_column(String(500), nullable=False, default="")
