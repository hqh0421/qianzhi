"""link declarative schedule nodes to managed schedules

Revision ID: 20260810_0043
Revises: 20260810_0042
"""

import sqlalchemy as sa
from alembic import op

revision = "20260810_0043"
down_revision = "20260810_0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("workflow_schedules", sa.Column("source_node_id", sa.String(64), nullable=True))
    op.create_index("ix_workflow_schedules_source_node_id", "workflow_schedules", ["source_node_id"])
    op.create_unique_constraint(
        "uq_workflow_schedules_workflow_source_node",
        "workflow_schedules",
        ["workflow_id", "source_node_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_workflow_schedules_workflow_source_node", "workflow_schedules", type_="unique")
    op.drop_index("ix_workflow_schedules_source_node_id", table_name="workflow_schedules")
    op.drop_column("workflow_schedules", "source_node_id")
