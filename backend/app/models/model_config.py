from sqlalchemy import String, Float, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDMixin, TimestampMixin


class ModelConfig(UUIDMixin, TimestampMixin, Base):
    """模型配置表：存储 Provider 选择、API Key、模型参数等。"""

    __tablename__ = "model_configs"

    provider_id: Mapped[str] = mapped_column(String(50), default="mock")
    base_url: Mapped[str] = mapped_column(String(500), default="local://mock")
    model: Mapped[str] = mapped_column(String(100), default="mock-deepseek-chat")
    api_key: Mapped[str] = mapped_column(String(500), default="")
    temperature: Mapped[float] = mapped_column(Float, default=0.7)
    max_tokens: Mapped[int] = mapped_column(Integer, default=80000)
    tenant_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
