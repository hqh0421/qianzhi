from sqlalchemy import Boolean, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDMixin, TimestampMixin


class ModelConfig(UUIDMixin, TimestampMixin, Base):
    """模型配置表：存储供应商、模型类型、运行参数等。"""

    __tablename__ = "model_configs"

    provider_id: Mapped[str] = mapped_column(String(50), default="mock")
    model_type: Mapped[str] = mapped_column(String(50), default="llm")
    name: Mapped[str] = mapped_column(String(200), default="")
    base_url: Mapped[str] = mapped_column(String(500), default="local://mock")
    is_full_url: Mapped[bool] = mapped_column(Boolean, default=False)
    model: Mapped[str] = mapped_column(String(100), default="mock-deepseek-chat")
    api_key: Mapped[str] = mapped_column(String(500), default="")
    temperature: Mapped[float] = mapped_column(Float, default=0.7)
    max_tokens: Mapped[int] = mapped_column(Integer, default=80000)
    context_window: Mapped[int] = mapped_column(Integer, default=128000)
    dimension: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)  # 嵌入模型向量维度
    thinking_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    tenant_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
