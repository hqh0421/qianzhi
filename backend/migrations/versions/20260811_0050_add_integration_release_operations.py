"""add durable integration release operations

Revision ID: 20260811_0050
Revises: 20260811_0049
"""

import sqlalchemy as sa
from alembic import op

revision = "20260811_0050"
down_revision = "20260811_0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integration_release_operations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("installation_id", sa.String(length=36), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("plugin_id", sa.String(length=64), nullable=False),
        sa.Column("operation_type", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="in_progress"),
        sa.Column("from_version", sa.String(length=32), nullable=False),
        sa.Column("target_version", sa.String(length=32), nullable=False),
        sa.Column("impact_hash", sa.String(length=64), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("recovery_action", sa.String(length=32), nullable=False, server_default="wait"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["installation_id"],
            ["integration_installations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "operation_type IN ('upgrade', 'rollback')",
            name="ck_integration_release_operations_type",
        ),
        sa.CheckConstraint(
            "status IN ('in_progress', 'succeeded', 'failed')",
            name="ck_integration_release_operations_status",
        ),
    )
    op.create_index(
        "ix_integration_release_operations_workspace_id",
        "integration_release_operations",
        ["workspace_id"],
    )
    op.create_index(
        "ix_integration_release_operations_installation_id",
        "integration_release_operations",
        ["installation_id"],
    )
    op.create_index(
        "ix_integration_release_operations_actor_user_id",
        "integration_release_operations",
        ["actor_user_id"],
    )
    op.create_index(
        "ix_integration_release_ops_workspace_installation_created",
        "integration_release_operations",
        ["workspace_id", "installation_id", "created_at"],
    )
    op.create_index(
        "ix_integration_release_ops_workspace_status",
        "integration_release_operations",
        ["workspace_id", "status"],
    )


def downgrade() -> None:
    op.drop_table("integration_release_operations")
