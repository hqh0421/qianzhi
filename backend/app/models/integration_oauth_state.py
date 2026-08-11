from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.model_config import EncryptedString


class IntegrationOAuthState(UUIDMixin, TimestampMixin, Base):
    """One-time hashed OAuth state. The raw state is never persisted."""

    __tablename__ = "integration_oauth_states"
    __table_args__ = (
        UniqueConstraint("state_hash"),
        Index("ix_integration_oauth_states_provider_expires", "provider", "expires_at"),
    )

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    state_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    code_verifier: Mapped[str] = mapped_column(EncryptedString(256), nullable=False)
    oauth_metadata: Mapped[str] = mapped_column(EncryptedString(4096), default="", nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), default="Gmail", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
