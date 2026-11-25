"""模型市场目录表：由 models.dev 开源快照定时同步的全局可选清单。

这三张表只承载"市场可选模型"的展示数据，供前端添加模型时的预设选择器读取；
工作区已保存的供应商实例（model_provider_configs）和模型配置（model_configs）
永远不被同步流程写入或修改。
"""

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class ModelMarketplaceProvider(UUIDMixin, TimestampMixin, Base):
    """models.dev 供应商条目（provider_id 为 models.dev 原始 ID）。"""

    __tablename__ = "model_marketplace_providers"

    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    doc_url: Mapped[str] = mapped_column(String(500), default="")
    api_base_url: Mapped[str] = mapped_column(String(500), default="")
    env_keys: Mapped[list] = mapped_column(JSON, default=list)
    # 主映射的千智供应商 ID（仅信息展示；实际查询走别名表 QIANZHI_TO_MODELSDV）
    qianzhi_provider_id: Mapped[str] = mapped_column(String(64), default="")
    source: Mapped[str] = mapped_column(String(32), default="models.dev")
    source_version: Mapped[str] = mapped_column(String(64), default="")
    model_count: Mapped[int] = mapped_column(Integer, default=0)


class ModelMarketplaceModel(UUIDMixin, TimestampMixin, Base):
    """models.dev 模型条目（provider-scoped，类型已映射到千智分类）。"""

    __tablename__ = "model_marketplace_models"
    __table_args__ = (
        UniqueConstraint(
            "provider_id",
            "model_id",
            name="uq_model_marketplace_models_provider_model",
        ),
        Index("ix_model_marketplace_models_model_type", "model_type"),
    )

    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_id: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    # 千智分类：llm / text-embedding / rerank / image-generation / video-generation / tts / other
    model_type: Mapped[str] = mapped_column(String(32), nullable=False)
    context_window: Mapped[int] = mapped_column(Integer, default=0)
    max_output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    reasoning: Mapped[bool] = mapped_column(Boolean, default=False)
    tool_call: Mapped[bool] = mapped_column(Boolean, default=False)
    structured_output: Mapped[bool] = mapped_column(Boolean, default=False)
    attachment: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_image_input: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_audio_input: Mapped[bool] = mapped_column(Boolean, default=False)
    knowledge_cutoff: Mapped[str] = mapped_column(String(16), default="")
    release_date: Mapped[str] = mapped_column(String(16), default="")
    last_updated: Mapped[str] = mapped_column(String(16), default="")
    # 定价单位：USD / 百万 token；无公开定价时为 NULL
    price_input: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_output: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_cache_read: Mapped[float | None] = mapped_column(Float, nullable=True)
    open_weights: Mapped[bool] = mapped_column(Boolean, default=False)
    # alpha / beta / deprecated；NULL 表示正式可用
    status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    canonical_model_id: Mapped[str] = mapped_column(String(255), default="")


class ModelMarketplaceSync(UUIDMixin, TimestampMixin, Base):
    """同步日志：最近一次拉取的结果与统计（成功行兼作"上次同步时间"状态）。"""

    __tablename__ = "model_marketplace_syncs"

    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    channel: Mapped[str] = mapped_column(String(32), default="")
    source_version: Mapped[str] = mapped_column(String(64), default="")
    provider_count: Mapped[int] = mapped_column(Integer, default=0)
    model_count: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
