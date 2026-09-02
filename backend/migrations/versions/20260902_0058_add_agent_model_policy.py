"""add workspace agent model policy

Revision ID: 20260902_0058
Revises: 20260901_0057
Create Date: 2026-09-02
"""

from alembic import op
import sqlalchemy as sa


revision = "20260902_0058"
down_revision = "20260901_0057"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "workspaces",
        sa.Column("agent_model_policy", sa.JSON(), server_default=sa.text("'{}'"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("workspaces", "agent_model_policy")
