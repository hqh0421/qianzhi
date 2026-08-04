"""add workflow run invocation source

Revision ID: 20260804_0041
Revises: 20260804_0040
"""

import sqlalchemy as sa
from alembic import op

revision = "20260804_0041"
down_revision = "20260804_0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {item["name"] for item in inspector.get_columns("workflow_runs")}
    indexes = {item["name"] for item in inspector.get_indexes("workflow_runs")}
    if "invocation_source" not in columns:
        op.add_column(
            "workflow_runs",
            sa.Column("invocation_source", sa.String(length=32), nullable=False, server_default="platform"),
        )
    if "ix_workflow_runs_invocation_source" not in indexes:
        op.create_index("ix_workflow_runs_invocation_source", "workflow_runs", ["invocation_source"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    indexes = {item["name"] for item in inspector.get_indexes("workflow_runs")}
    columns = {item["name"] for item in inspector.get_columns("workflow_runs")}
    if "ix_workflow_runs_invocation_source" in indexes:
        op.drop_index("ix_workflow_runs_invocation_source", table_name="workflow_runs")
    if "invocation_source" in columns:
        op.drop_column("workflow_runs", "invocation_source")
