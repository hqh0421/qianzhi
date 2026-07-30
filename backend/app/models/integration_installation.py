from sqlalchemy import Boolean, ForeignKey, Index, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class IntegrationInstallation(UUIDMixin, TimestampMixin, Base):
    """A workspace-owned record of an official connector installation.

    Connection credentials deliberately do not live here. M1 only records the
    install lifecycle; M2 will add encrypted Connection and Credential records.
    """

    __tablename__ = "integration_installations"
    __table_args__ = (
        UniqueConstraint("workspace_id", "plugin_id", name="uq_integration_installations_workspace_plugin"),
        Index("ix_integration_installations_workspace_status", "workspace_id", "status"),
    )

    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    plugin_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(32), default="1.0.0", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="configuration_required", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    installed_by: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
