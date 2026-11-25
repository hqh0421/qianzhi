"""模型市场目录表（models.dev 定时同步的全局可选清单）

新增三张全局表：供应商条目、模型条目、同步日志。
数据由 app.services.model_marketplace_sync_service 定时从 models.dev
（国内通道：npmmirror 的 @opencode-ai/models 官方 SDK 离线快照）同步；
只服务前端预设选择器，不触碰工作区已保存的模型配置。

Revision ID: 20261125_0071
Revises: 20261125_0070
"""

import sqlalchemy as sa
from alembic import op

revision = "20261125_0071"
down_revision = "20261125_0070"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "model_marketplace_providers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=True),
        sa.Column("doc_url", sa.String(length=500), nullable=True),
        sa.Column("api_base_url", sa.String(length=500), nullable=True),
        sa.Column("env_keys", sa.JSON(), nullable=True),
        sa.Column("qianzhi_provider_id", sa.String(length=64), nullable=True),
        sa.Column("source", sa.String(length=32), nullable=True),
        sa.Column("source_version", sa.String(length=64), nullable=True),
        sa.Column("model_count", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_id", name="uq_model_marketplace_providers_provider_id"),
    )
    op.create_table(
        "model_marketplace_models",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("model_id", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("model_type", sa.String(length=32), nullable=False),
        sa.Column("context_window", sa.Integer(), nullable=True),
        sa.Column("max_output_tokens", sa.Integer(), nullable=True),
        sa.Column("reasoning", sa.Boolean(), nullable=True),
        sa.Column("tool_call", sa.Boolean(), nullable=True),
        sa.Column("structured_output", sa.Boolean(), nullable=True),
        sa.Column("attachment", sa.Boolean(), nullable=True),
        sa.Column("supports_image_input", sa.Boolean(), nullable=True),
        sa.Column("supports_audio_input", sa.Boolean(), nullable=True),
        sa.Column("knowledge_cutoff", sa.String(length=16), nullable=True),
        sa.Column("release_date", sa.String(length=16), nullable=True),
        sa.Column("last_updated", sa.String(length=16), nullable=True),
        sa.Column("price_input", sa.Float(), nullable=True),
        sa.Column("price_output", sa.Float(), nullable=True),
        sa.Column("price_cache_read", sa.Float(), nullable=True),
        sa.Column("open_weights", sa.Boolean(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=True),
        sa.Column("canonical_model_id", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_id", "model_id", name="uq_model_marketplace_models_provider_model"),
    )
    op.create_index("ix_model_marketplace_models_provider_id", "model_marketplace_models", ["provider_id"])
    op.create_index("ix_model_marketplace_models_model_type", "model_marketplace_models", ["model_type"])
    op.create_table(
        "model_marketplace_syncs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ok", sa.Boolean(), nullable=True),
        sa.Column("channel", sa.String(length=32), nullable=True),
        sa.Column("source_version", sa.String(length=64), nullable=True),
        sa.Column("provider_count", sa.Integer(), nullable=True),
        sa.Column("model_count", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("model_marketplace_syncs")
    op.drop_index("ix_model_marketplace_models_model_type", table_name="model_marketplace_models")
    op.drop_index("ix_model_marketplace_models_provider_id", table_name="model_marketplace_models")
    op.drop_table("model_marketplace_models")
    op.drop_table("model_marketplace_providers")
