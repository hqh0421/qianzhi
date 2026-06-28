"""add embedding dimension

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
    op.add_column('knowledge_bases', sa.Column('embedding_dimension', sa.Integer(), nullable=True))
    op.add_column('model_configs', sa.Column('dimension', sa.Integer(), nullable=True))


def downgrade():
    op.drop_column('model_configs', 'dimension')
    op.drop_column('knowledge_bases', 'embedding_dimension')
