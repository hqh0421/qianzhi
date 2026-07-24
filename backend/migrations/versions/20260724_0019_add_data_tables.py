"""add workspace data tables

Revision ID: 20260724_0019
Revises: 20260722_0018
Create Date: 2026-07-24
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260724_0019"
down_revision = "20260722_0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "data_tables",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("schema", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("row_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_rows", sa.Integer(), nullable=False, server_default="100000"),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_data_tables_workspace_id", "data_tables", ["workspace_id"])
    op.create_index("ix_data_tables_workspace_archived", "data_tables", ["workspace_id", "archived_at"])
    op.create_index(
        "uq_data_tables_workspace_active_name",
        "data_tables",
        ["workspace_id", "name"],
        unique=True,
        postgresql_where=sa.text("archived_at IS NULL"),
    )

    op.create_table(
        "data_table_rows",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("table_id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("order_key", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["table_id"], ["data_tables.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_data_table_rows_table_id", "data_table_rows", ["table_id"])
    op.create_index("ix_data_table_rows_workspace_id", "data_table_rows", ["workspace_id"])
    op.create_index("ix_data_table_rows_table_position", "data_table_rows", ["table_id", "position"])
    op.create_index("ix_data_table_rows_workspace_table", "data_table_rows", ["workspace_id", "table_id"])
    op.create_index(
        "ix_data_table_rows_data_gin",
        "data_table_rows",
        ["data"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_data_table_rows_data_gin", table_name="data_table_rows", postgresql_using="gin")
    op.drop_index("ix_data_table_rows_workspace_table", table_name="data_table_rows")
    op.drop_index("ix_data_table_rows_table_position", table_name="data_table_rows")
    op.drop_index("ix_data_table_rows_workspace_id", table_name="data_table_rows")
    op.drop_index("ix_data_table_rows_table_id", table_name="data_table_rows")
    op.drop_table("data_table_rows")
    op.drop_index("uq_data_tables_workspace_active_name", table_name="data_tables")
    op.drop_index("ix_data_tables_workspace_archived", table_name="data_tables")
    op.drop_index("ix_data_tables_workspace_id", table_name="data_tables")
    op.drop_table("data_tables")
