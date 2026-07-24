"""add table drafts and resource ownership scope

Revision ID: 20260724_0020
Revises: 20260724_0019
Create Date: 2026-07-24
"""

import sqlalchemy as sa
from alembic import op


revision = "20260724_0020"
down_revision = "20260724_0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "data_table_rows",
        sa.Column("is_draft", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    for table_name in ("data_tables", "knowledge_bases", "workspace_files"):
        op.add_column(
            table_name,
            sa.Column("resource_scope", sa.String(length=16), nullable=False, server_default="team"),
        )
    op.add_column("knowledge_bases", sa.Column("created_by", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column("knowledge_bases", "created_by")
    for table_name in ("workspace_files", "knowledge_bases", "data_tables"):
        op.drop_column(table_name, "resource_scope")
    op.drop_column("data_table_rows", "is_draft")
