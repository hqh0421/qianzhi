"""reapply workflow tool api key constraints and prefix index

Revision ID: 20260810_0045
Revises: 20260810_0044
"""

import sqlalchemy as sa
from alembic import op

revision = "20260810_0045"
down_revision = "20260810_0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "workflow_tool_api_keys" not in inspector.get_table_names():
        return

    # Some development databases were stamped past 0040 before that migration
    # gained these repairs. Reapply them as a new forward-only revision so the
    # recorded Alembic version and physical schema converge again.
    op.execute("UPDATE workflow_tool_api_keys SET created_at = now() WHERE created_at IS NULL")
    op.execute("UPDATE workflow_tool_api_keys SET updated_at = now() WHERE updated_at IS NULL")
    op.alter_column(
        "workflow_tool_api_keys",
        "created_at",
        existing_type=sa.DateTime(timezone=True),
        existing_server_default=sa.text("now()"),
        nullable=False,
    )
    op.alter_column(
        "workflow_tool_api_keys",
        "updated_at",
        existing_type=sa.DateTime(timezone=True),
        existing_server_default=sa.text("now()"),
        nullable=False,
    )

    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("workflow_tool_api_keys")}
    if "ix_workflow_tool_api_keys_key_prefix" not in indexes:
        op.create_index(
            "ix_workflow_tool_api_keys_key_prefix",
            "workflow_tool_api_keys",
            ["key_prefix"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "workflow_tool_api_keys" not in inspector.get_table_names():
        return

    indexes = {item["name"] for item in inspector.get_indexes("workflow_tool_api_keys")}
    if "ix_workflow_tool_api_keys_key_prefix" in indexes:
        op.drop_index("ix_workflow_tool_api_keys_key_prefix", table_name="workflow_tool_api_keys")
    op.alter_column(
        "workflow_tool_api_keys",
        "updated_at",
        existing_type=sa.DateTime(timezone=True),
        existing_server_default=sa.text("now()"),
        nullable=True,
    )
    op.alter_column(
        "workflow_tool_api_keys",
        "created_at",
        existing_type=sa.DateTime(timezone=True),
        existing_server_default=sa.text("now()"),
        nullable=True,
    )
