"""add embedding dimension, remove model dimension

Revision ID: 20260628_0002
Revises: 20260612_0001
Create Date: 2026-06-28
"""
from alembic import op
import sqlalchemy as sa

revision = '20260628_0002'
down_revision = '20260612_0001'
branch_labels = None
depends_on = None


def upgrade():
    # 添加 knowledge_bases.embedding_dimension（如果列已存在则跳过）
    op.execute(
        "ALTER TABLE knowledge_bases ADD COLUMN IF NOT EXISTS embedding_dimension INTEGER"
    )
    # 删除 model_configs.dimension（冗余设计，如果列不存在则跳过）
    op.execute(
        "ALTER TABLE model_configs DROP COLUMN IF EXISTS dimension"
    )


def downgrade():
    op.add_column('model_configs', sa.Column('dimension', sa.Integer(), nullable=True))
    op.drop_column('knowledge_bases', 'embedding_dimension')
