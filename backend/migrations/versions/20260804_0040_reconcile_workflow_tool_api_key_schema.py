"""reconcile workflow tool api key schema

Revision ID: 20260804_0040
Revises: 20260804_0039
"""

import sqlalchemy as sa
from alembic import op

revision = "20260804_0040"
down_revision = "20260804_0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "workflow_tool_api_keys" not in inspector.get_table_names():
        return

    op.execute(
        "UPDATE workflow_tool_api_keys SET created_at = now() WHERE created_at IS NULL"
    )
    op.execute(
        "UPDATE workflow_tool_api_keys SET updated_at = now() WHERE updated_at IS NULL"
    )
    op.alter_column(
        "workflow_tool_api_keys",
        "created_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
        existing_server_default=sa.text("now()"),
    )
    op.alter_column(
        "workflow_tool_api_keys",
        "updated_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
        existing_server_default=sa.text("now()"),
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
        nullable=True,
        existing_server_default=sa.text("now()"),
    )
    op.alter_column(
        "workflow_tool_api_keys",
        "created_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=True,
        existing_server_default=sa.text("now()"),
    )
