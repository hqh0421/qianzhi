from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.model_config import EncryptedString


class IntegrationProviderConfig(UUIDMixin, TimestampMixin, Base):
    """Workspace-owned app credentials for a first-party integration provider."""

    __tablename__ = "integration_provider_configs"
    __table_args__ = (
        UniqueConstraint("workspace_id", "provider", name="uq_integration_provider_configs_workspace_provider"),
    )

    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    client_id: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    client_secret: Mapped[str] = mapped_column(EncryptedString(2048), default="", nullable=False)
    authorization_mode: Mapped[str] = mapped_column(String(32), default="workspace_app", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
