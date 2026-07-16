"""add parser_id to knowledge_bases

Revision ID: 20260709_0004
Revises: 20260703_0003
Create Date: 2026-07-09
"""
from alembic import op
import sqlalchemy as sa

revision = '20260709_0004'
down_revision = '20260703_0003'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'knowledge_bases',
        sa.Column('parser_id', sa.String(32), nullable=False, server_default='paddle_ocr')
    )


def downgrade():
    op.drop_column('knowledge_bases', 'parser_id')