"""add workflow run target node scope

Revision ID: 20260803_0032
Revises: 20260803_0031
Create Date: 2026-08-03
"""

from alembic import op

revision = "20260803_0032"
down_revision = "20260803_0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS target_node_id VARCHAR(128)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_workflow_runs_target_node_id "
        "ON workflow_runs (target_node_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_workflow_runs_target_node_id")
    op.execute("ALTER TABLE workflow_runs DROP COLUMN IF EXISTS target_node_id")
