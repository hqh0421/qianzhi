from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class IntegrationReleaseOperation(UUIDMixin, TimestampMixin, Base):
    """Durable upgrade/rollback attempt without secrets or raw error text."""

    __tablename__ = "integration_release_operations"
    __table_args__ = (
        CheckConstraint(
            "operation_type IN ('upgrade', 'rollback')",
            name="ck_integration_release_operations_type",
        ),
        CheckConstraint(
            "status IN ('in_progress', 'succeeded', 'failed')",
            name="ck_integration_release_operations_status",
        ),
        Index(
            "ix_integration_release_ops_workspace_installation_created",
            "workspace_id",
            "installation_id",
            "created_at",
        ),
        Index(
            "ix_integration_release_ops_workspace_status",
            "workspace_id",
            "status",
        ),
    )

    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    installation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("integration_installations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    plugin_id: Mapped[str] = mapped_column(String(64), nullable=False)
    operation_type: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="in_progress")
    from_version: Mapped[str] = mapped_column(String(32), nullable=False)
    target_version: Mapped[str] = mapped_column(String(32), nullable=False)
    impact_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    recovery_action: Mapped[str] = mapped_column(String(32), nullable=False, default="wait")
