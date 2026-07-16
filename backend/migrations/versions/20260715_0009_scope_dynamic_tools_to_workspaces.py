"""scope dynamic tools to authenticated workspaces

Revision ID: 20260715_0009
Revises: 20260715_0008
Create Date: 2026-07-15
"""

import sqlalchemy as sa
from alembic import op

revision = "20260715_0009"
down_revision = "20260715_0008"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        """
        UPDATE dynamic_tools AS tool
        SET workspace_id = 'default'
        WHERE tool.workspace_id IS NULL
           OR tool.workspace_id = ''
           OR NOT EXISTS (
               SELECT 1 FROM workspaces AS workspace WHERE workspace.id = tool.workspace_id
           )
        """
    )
    op.alter_column(
        "dynamic_tools",
        "workspace_id",
        existing_type=sa.String(64),
        type_=sa.String(36),
        existing_nullable=False,
    )
    op.execute("ALTER TABLE dynamic_tools DROP CONSTRAINT IF EXISTS dynamic_tools_name_key")
    op.execute("ALTER TABLE dynamic_tools DROP CONSTRAINT IF EXISTS uq_dynamic_tools_workspace_name")
    op.create_unique_constraint(
        "uq_dynamic_tools_workspace_name",
        "dynamic_tools",
        ["workspace_id", "name"],
    )
    op.execute(
        "ALTER TABLE dynamic_tools DROP CONSTRAINT IF EXISTS fk_dynamic_tools_workspace_id_workspaces"
    )
    op.create_foreign_key(
        "fk_dynamic_tools_workspace_id_workspaces",
        "dynamic_tools",
        "workspaces",
        ["workspace_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade():
    op.drop_constraint(
        "fk_dynamic_tools_workspace_id_workspaces",
        "dynamic_tools",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_dynamic_tools_workspace_name",
        "dynamic_tools",
        type_="unique",
    )
    op.create_unique_constraint("dynamic_tools_name_key", "dynamic_tools", ["name"])
    op.alter_column(
        "dynamic_tools",
        "workspace_id",
        existing_type=sa.String(36),
        type_=sa.String(64),
        existing_nullable=False,
    )
