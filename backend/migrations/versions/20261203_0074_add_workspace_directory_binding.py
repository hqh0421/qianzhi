"""组织目录骨架（01/FR-V2-3，v2.9.5）：工作区 ↔ Casdoor 组织绑定表

目录事实源在 Casdoor（不复制部门树）；本表只登记工作区级绑定作用域。
列与 app.models.workspace_directory_binding.WorkspaceDirectoryBinding 一致。
Revision ID: 20261203_0074
Revises: 20261203_0073
"""

import sqlalchemy as sa
from alembic import op

revision = "20261203_0074"
down_revision = "20261203_0073"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workspace_directory_bindings",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("casdoor_org_name", sa.String(length=120), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", name="uq_workspace_directory_binding"),
    )
    op.create_index(
        "ix_workspace_directory_bindings_workspace_id",
        "workspace_directory_bindings",
        ["workspace_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_workspace_directory_bindings_workspace_id", table_name="workspace_directory_bindings"
    )
    op.drop_table("workspace_directory_bindings")
