"""scope model configs to authenticated workspaces

Revision ID: 20260715_0008
Revises: 20260714_0007
Create Date: 2026-07-15
"""

import sqlalchemy as sa
from alembic import op

revision = "20260715_0008"
down_revision = "20260714_0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("model_configs", sa.Column("workspace_id", sa.String(36), nullable=True))
    op.execute(
        """
        UPDATE model_configs
        SET workspace_id = COALESCE(NULLIF(tenant_id, ''), 'default')
        WHERE workspace_id IS NULL
        """
    )
    op.alter_column("model_configs", "workspace_id", nullable=False)
    op.create_foreign_key(
        "fk_model_configs_workspace_id_workspaces",
        "model_configs",
        "workspaces",
        ["workspace_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(
        "ix_model_configs_workspace_id",
        "model_configs",
        ["workspace_id"],
    )
    op.drop_column("model_configs", "tenant_id")


def downgrade():
    op.add_column("model_configs", sa.Column("tenant_id", sa.String(100), nullable=True))
    op.execute("UPDATE model_configs SET tenant_id = workspace_id")
    op.drop_index("ix_model_configs_workspace_id", table_name="model_configs")
    op.drop_constraint(
        "fk_model_configs_workspace_id_workspaces",
        "model_configs",
        type_="foreignkey",
    )
    op.drop_column("model_configs", "workspace_id")
