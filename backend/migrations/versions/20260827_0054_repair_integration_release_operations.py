"""repair integration release operations on stamped bootstrap databases

Revision ID: 20260827_0054
Revises: 20260823_0053
Create Date: 2026-08-27
"""

import sqlalchemy as sa
from alembic import op

revision = "20260827_0054"
down_revision = "20260823_0053"
branch_labels = None
depends_on = None


_TABLE = "integration_release_operations"


def upgrade() -> None:
    # Some older ZIP/bootstrap databases were stamped past 0050 without
    # creating this table. Keep this repair safe for normally migrated databases.
    if not sa.inspect(op.get_bind()).has_table(_TABLE):
        op.create_table(
            _TABLE,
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

    op.execute(
        f"CREATE INDEX IF NOT EXISTS ix_integration_release_operations_workspace_id "
        f"ON {_TABLE} (workspace_id)"
    )
    op.execute(
        f"CREATE INDEX IF NOT EXISTS ix_integration_release_operations_installation_id "
        f"ON {_TABLE} (installation_id)"
    )
    op.execute(
        f"CREATE INDEX IF NOT EXISTS ix_integration_release_operations_actor_user_id "
        f"ON {_TABLE} (actor_user_id)"
    )
    op.execute(
        f"CREATE INDEX IF NOT EXISTS ix_integration_release_ops_workspace_installation_created "
        f"ON {_TABLE} (workspace_id, installation_id, created_at)"
    )
    op.execute(
        f"CREATE INDEX IF NOT EXISTS ix_integration_release_ops_workspace_status "
        f"ON {_TABLE} (workspace_id, status)"
    )


def downgrade() -> None:
    # This repairs an object required since 0050. Removing it would damage
    # databases where the original migration ran normally.
    pass
