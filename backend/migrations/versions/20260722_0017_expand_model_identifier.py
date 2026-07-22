"""expand model identifier for RAGFlow-compatible model names

Revision ID: 20260722_0017
Revises: 20260721_0016
Create Date: 2026-07-22
"""

import sqlalchemy as sa
from alembic import op

revision = "20260722_0017"
down_revision = "20260721_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "model_configs",
        "model",
        type_=sa.String(length=255),
        existing_type=sa.String(length=100),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "model_configs",
        "model",
        type_=sa.String(length=100),
        existing_type=sa.String(length=255),
        existing_nullable=False,
    )
