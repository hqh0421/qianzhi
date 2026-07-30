from sqlalchemy import Boolean, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class IntegrationActionBinding(UUIDMixin, TimestampMixin, Base):
    """Explicitly exposes one provider action on a personal or workspace connection."""

    __tablename__ = "integration_action_bindings"
    __table_args__ = (
        UniqueConstraint("connection_id", "action_id", name="uq_integration_action_bindings_connection_action"),
        Index("ix_integration_action_bindings_workspace_owner", "workspace_id", "owner_user_id"),
    )

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    connection_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    action_id: Mapped[str] = mapped_column(String(96), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    exposed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approval_mode: Mapped[str] = mapped_column(String(32), default="not_required", nullable=False)
