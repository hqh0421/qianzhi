"""Persistent idempotency records for side-effecting integration actions."""

from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class IntegrationActionExecution(UUIDMixin, TimestampMixin, Base):
    """Fail-closed execution record keyed by connection, action, and a hashed client key."""

    __tablename__ = "integration_action_executions"
    __table_args__ = (
        UniqueConstraint(
            "connection_id",
            "action_id",
            "idempotency_key_hash",
            name="uq_integration_action_executions_connection_action_key",
        ),
        Index("ix_integration_action_executions_workspace_status", "workspace_id", "status"),
    )

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    connection_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action_id: Mapped[str] = mapped_column(String(96), nullable=False)
    idempotency_key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="in_progress")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    result_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False, default="")
