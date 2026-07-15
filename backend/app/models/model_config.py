from sqlalchemy import Boolean, Float, ForeignKey, Integer, String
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

    provider_id: Mapped[str] = mapped_column(String(50), default="mock")
    model_type: Mapped[str] = mapped_column(String(50), default="llm")
    name: Mapped[str] = mapped_column(String(200), default="")
    base_url: Mapped[str] = mapped_column(String(500), default="local://mock")
    is_full_url: Mapped[bool] = mapped_column(Boolean, default=False)
    model: Mapped[str] = mapped_column(String(100), default="mock-deepseek-chat")
    api_key: Mapped[str] = mapped_column(EncryptedString(500), default="")
    temperature: Mapped[float] = mapped_column(Float, default=0.7)
    max_tokens: Mapped[int] = mapped_column(Integer, default=12000)
    context_window: Mapped[int] = mapped_column(Integer, default=128000)
    thinking_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
