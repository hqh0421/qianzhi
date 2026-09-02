from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.libs.encryption import decrypt_secret, encrypt_secret
from app.models.base import Base, TimestampMixin, UUIDMixin


class EncryptedString(TypeDecorator):
    """Store encrypted values while exposing plaintext to trusted backend code."""

    impl = String
    cache_ok = True

    def __init__(self, length: int = 500, **kwargs):
        super().__init__(length=length, **kwargs)

    def process_bind_param(self, value, dialect):
        return encrypt_secret(value)

    def process_result_value(self, value, dialect):
        return decrypt_secret(value)


class ModelConfig(UUIDMixin, TimestampMixin, Base):
    """模型配置表：存储供应商、模型类型、运行参数等。"""

    __tablename__ = "model_configs"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "provider_id",
            "model_type",
            "model",
            name="uq_model_configs_workspace_provider_type_model",
            deferrable=True,
            initially="DEFERRED",
        ),
        Index(
            "uq_model_configs_workspace_default_type",
            "workspace_id",
            "model_type",
            unique=True,
            postgresql_where=text("is_default = true AND enabled = true"),
        ),
    )

    provider_id: Mapped[str] = mapped_column(String(64), default="mock")
    model_type: Mapped[str] = mapped_column(String(50), default="llm")
    name: Mapped[str] = mapped_column(String(200), default="")
    base_url: Mapped[str] = mapped_column(String(500), default="local://mock")
    is_full_url: Mapped[bool] = mapped_column(Boolean, default=False)
    model: Mapped[str] = mapped_column(String(255), default="mock-deepseek-chat")
    api_key: Mapped[str] = mapped_column(EncryptedString(2048), default="")
    temperature: Mapped[float] = mapped_column(Float, default=0.7)
    max_tokens: Mapped[int] = mapped_column(Integer, default=12000)
    context_window: Mapped[int] = mapped_column(Integer, default=128000)
    thinking_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    multimodal_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


class ModelProviderConfig(UUIDMixin, TimestampMixin, Base):
    """工作区模型供应商实例。

    供应商级凭据和展示信息独立于具体模型持久化，因此允许先配置模型网关，
    再逐步添加模型；模型级地址和密钥仍可在 ``ModelConfig`` 中覆盖它们。
    """

    __tablename__ = "model_provider_configs"
    __table_args__ = (
        UniqueConstraint("workspace_id", "provider_id", name="uq_model_provider_configs_workspace_provider"),
    )

    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="")
    short_label: Mapped[str] = mapped_column(String(12), default="AI")
    vendor: Mapped[str] = mapped_column(String(100), default="openai-compatible")
    supported_types: Mapped[list[str]] = mapped_column(
        JSON,
        default=lambda: ["llm", "text-embedding", "rerank"],
    )
    credential_base_url: Mapped[str] = mapped_column(String(500), default="")
    credential_full_url: Mapped[bool] = mapped_column(Boolean, default=False)
    credential_api_key: Mapped[str] = mapped_column(EncryptedString(2048), default="")
    docs_url: Mapped[str] = mapped_column(String(500), default="")
