from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.model_config import EncryptedString


class IntegrationConnection(UUIDMixin, TimestampMixin, Base):
    """A user or workspace authorization record without token material."""

    __tablename__ = "integration_connections"
    __table_args__ = (
        Index("ix_integration_connections_workspace_provider_owner", "workspace_id", "provider", "owner_user_id"),
    )

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    installation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("integration_installations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    auth_mode: Mapped[str] = mapped_column(String(32), default="user_oauth", nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), default="Gmail", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    granted_scopes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IntegrationCredential(UUIDMixin, TimestampMixin, Base):
    """Encrypted provider token bundle, kept separate from connection metadata."""

    __tablename__ = "integration_credentials"
    __table_args__ = (UniqueConstraint("connection_id", name="uq_integration_credentials_connection"),)

    connection_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    secret_payload: Mapped[str] = mapped_column(EncryptedString(8192), nullable=False)
    refresh_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
