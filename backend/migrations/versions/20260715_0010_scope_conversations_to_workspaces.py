"""scope conversations to authenticated workspaces

Revision ID: 20260715_0010
Revises: 20260715_0009
Create Date: 2026-07-15
"""

import sqlalchemy as sa
from alembic import op

revision = "20260715_0010"
down_revision = "20260715_0009"
branch_labels = None
depends_on = None


def upgrade():
    # Workflow conversations inherit the authoritative workspace from the
    # workflow row. This repairs legacy rows previously bound to "default".
    op.execute(
        """
        UPDATE conversations AS conversation
        SET workspace_id = workflow.tenant_id
        FROM workflows AS workflow
        JOIN workspaces AS workspace ON workspace.id = workflow.tenant_id
        WHERE conversation.workflow_id = workflow.id
          AND conversation.workspace_id IS DISTINCT FROM workflow.tenant_id
        """
    )
    op.execute(
        """
        UPDATE conversations AS conversation
        SET workspace_id = 'default'
        WHERE conversation.workspace_id IS NULL
           OR conversation.workspace_id = ''
           OR NOT EXISTS (
               SELECT 1
               FROM workspaces AS workspace
               WHERE workspace.id = conversation.workspace_id
           )
        """
    )
    op.alter_column(
        "conversations",
        "workspace_id",
        existing_type=sa.String(100),
        type_=sa.String(36),
        nullable=False,
    )
    op.execute("ALTER TABLE conversations DROP CONSTRAINT IF EXISTS uq_conversations_scope_key")
    op.execute(
        "ALTER TABLE conversations DROP CONSTRAINT IF EXISTS uq_conversations_workspace_scope_key"
    )
    op.create_unique_constraint(
        "uq_conversations_workspace_scope_key",
        "conversations",
        ["workspace_id", "surface", "scope_type", "scope_id", "key"],
    )
    op.execute(
        "ALTER TABLE conversations DROP CONSTRAINT IF EXISTS fk_conversations_workspace_id_workspaces"
    )
    op.create_foreign_key(
        "fk_conversations_workspace_id_workspaces",
        "conversations",
        "workspaces",
        ["workspace_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade():
    op.drop_constraint(
        "fk_conversations_workspace_id_workspaces",
        "conversations",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_conversations_workspace_scope_key",
        "conversations",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_conversations_scope_key",
        "conversations",
        ["surface", "scope_type", "scope_id", "key"],
    )
    op.alter_column(
        "conversations",
        "workspace_id",
        existing_type=sa.String(36),
        type_=sa.String(100),
        nullable=True,
    )
