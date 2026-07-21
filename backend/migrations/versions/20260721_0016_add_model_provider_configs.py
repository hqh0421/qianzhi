"""add workspace model provider configs

Revision ID: 20260721_0016
Revises: 20260717_0015
Create Date: 2026-07-21
"""

import sqlalchemy as sa
from alembic import op

revision = "20260721_0016"
down_revision = "20260717_0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("model_configs", "provider_id", type_=sa.String(length=64), existing_type=sa.String(length=50))
    op.alter_column("model_configs", "api_key", type_=sa.String(length=2048), existing_type=sa.String(length=500))
    op.create_table(
        "model_provider_configs",
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("short_label", sa.String(length=12), nullable=False),
        sa.Column("vendor", sa.String(length=100), nullable=False),
        sa.Column("supported_types", sa.JSON(), nullable=False),
        sa.Column("credential_base_url", sa.String(length=500), nullable=False),
        sa.Column("credential_full_url", sa.Boolean(), nullable=False),
        sa.Column("credential_api_key", sa.String(length=2048), nullable=False),
        sa.Column("docs_url", sa.String(length=500), nullable=False),
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "provider_id", name="uq_model_provider_configs_workspace_provider"),
    )
    op.create_index("ix_model_provider_configs_workspace_id", "model_provider_configs", ["workspace_id"])
    op.create_index("ix_model_provider_configs_provider_id", "model_provider_configs", ["provider_id"])

    # Normalize legacy aliases before natural-key de-duplication.
    op.execute("UPDATE model_configs SET model_type = 'text-embedding' WHERE model_type = 'embedding'")
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM model_configs
                WHERE provider_id !~ '^[a-z][a-z0-9_-]{0,63}$'
            ) THEN
                RAISE EXCEPTION 'model_configs contains provider_id values incompatible with the model catalog';
            END IF;
            IF EXISTS (
                SELECT 1 FROM model_configs
                WHERE model_type NOT IN ('llm', 'text-embedding', 'rerank')
                   OR btrim(model) = ''
            ) THEN
                RAISE EXCEPTION 'model_configs contains unsupported model types or blank model identifiers';
            END IF;
            IF EXISTS (
                SELECT 1 FROM model_configs
                WHERE base_url <> 'local://mock'
                  AND base_url !~* '^https?://[^/@[:space:]]+([/?#][^[:space:]]*)?$'
            ) THEN
                RAISE EXCEPTION 'model_configs contains endpoints incompatible with the model catalog';
            END IF;
        END $$;
        """
    )
    op.execute(
        """
        DELETE FROM model_configs duplicate
        USING model_configs keeper
        WHERE duplicate.workspace_id = keeper.workspace_id
          AND duplicate.provider_id = keeper.provider_id
          AND duplicate.model_type = keeper.model_type
          AND duplicate.model = keeper.model
          AND (duplicate.updated_at, duplicate.id) < (keeper.updated_at, keeper.id)
        """
    )
    # Older catalog writes allowed a disabled row to retain the default flag.
    # The new catalog contract rejects that state, so repair it before serving.
    op.execute("UPDATE model_configs SET is_default = false WHERE enabled = false AND is_default = true")
    op.execute(
        """
        WITH ranked_defaults AS (
            SELECT id, row_number() OVER (
                PARTITION BY workspace_id, model_type
                ORDER BY updated_at DESC, id DESC
            ) AS position
            FROM model_configs
            WHERE is_default = true AND enabled = true
        )
        UPDATE model_configs
        SET is_default = false
        WHERE id IN (SELECT id FROM ranked_defaults WHERE position > 1)
        """
    )
    op.create_unique_constraint(
        "uq_model_configs_workspace_provider_type_model",
        "model_configs",
        ["workspace_id", "provider_id", "model_type", "model"],
        deferrable=True,
        initially="DEFERRED",
    )
    op.create_index(
        "uq_model_configs_workspace_default_type",
        "model_configs",
        ["workspace_id", "model_type"],
        unique=True,
        postgresql_where=sa.text("is_default = true AND enabled = true"),
    )

    # Preserve existing provider-level credentials without decrypting them.
    op.execute(
        """
        INSERT INTO model_provider_configs (
            id, workspace_id, provider_id, name, description, short_label, vendor,
            supported_types, credential_base_url, credential_full_url,
            credential_api_key, docs_url, created_at, updated_at
        )
        SELECT DISTINCT ON (workspace_id, provider_id)
            md5(workspace_id || ':' || provider_id), workspace_id, provider_id,
            CASE provider_id
                WHEN 'openai' THEN 'OpenAI'
                WHEN 'anthropic' THEN 'Anthropic'
                WHEN 'ollama' THEN 'Ollama'
                ELSE initcap(replace(replace(provider_id, '-', ' '), '_', ' '))
            END,
            CASE WHEN provider_id IN ('openai', 'anthropic', 'ollama')
                THEN '' ELSE '工作区自定义 OpenAI 兼容模型服务。' END,
            CASE provider_id WHEN 'openai' THEN 'O' WHEN 'anthropic' THEN 'A' WHEN 'ollama' THEN 'Ol' ELSE 'API' END,
            CASE WHEN provider_id = 'anthropic' THEN 'anthropic' WHEN provider_id = 'ollama' THEN 'ollama'
                WHEN provider_id = 'openai' THEN 'openai' ELSE 'openai-compatible' END,
            CASE provider_id
                WHEN 'openai' THEN '["llm", "text-embedding"]'::json
                WHEN 'anthropic' THEN '["llm"]'::json
                WHEN 'ollama' THEN '["llm", "text-embedding"]'::json
                ELSE '["llm", "text-embedding", "rerank"]'::json
            END,
            base_url, is_full_url, api_key, '', created_at, updated_at
        FROM model_configs
        ORDER BY workspace_id, provider_id, updated_at DESC
        ON CONFLICT (workspace_id, provider_id) DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_index("uq_model_configs_workspace_default_type", table_name="model_configs")
    op.drop_constraint(
        "uq_model_configs_workspace_provider_type_model",
        "model_configs",
        type_="unique",
    )
    op.drop_index("ix_model_provider_configs_provider_id", table_name="model_provider_configs")
    op.drop_index("ix_model_provider_configs_workspace_id", table_name="model_provider_configs")
    op.drop_table("model_provider_configs")
    op.alter_column("model_configs", "api_key", type_=sa.String(length=500), existing_type=sa.String(length=2048))
    op.alter_column("model_configs", "provider_id", type_=sa.String(length=50), existing_type=sa.String(length=64))
