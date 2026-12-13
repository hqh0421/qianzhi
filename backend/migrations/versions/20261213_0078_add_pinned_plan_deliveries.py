"""Store pinned-plan run delivery snapshots and reviews.

Revision ID: 20261213_0078
Revises: 20261210_0077
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261213_0078"
down_revision = "20261210_0077"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_trigger_runs", sa.Column("delivery_snapshot", JSONB(), nullable=True))
    op.add_column("agent_trigger_runs", sa.Column("delivery_review", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("agent_trigger_runs", "delivery_review")
    op.drop_column("agent_trigger_runs", "delivery_snapshot")
