"""reconcile existing schema drift

Revision ID: 20260717_0015
Revises: 20260716_0014
Create Date: 2026-07-17
"""

from alembic import op


revision = "20260717_0015"
down_revision = "20260716_0014"
branch_labels = None
depends_on = None


def upgrade():
    """Bring databases stamped before the consolidated baseline into ORM parity."""
    for table, column in (
        ("conversations", "surface"),
        ("conversations", "scope_type"),
        ("conversations", "scope_id"),
        ("conversation_messages", "surface"),
        ("conversation_messages", "scope_type"),
        ("conversation_messages", "scope_id"),
    ):
        op.execute(f"CREATE INDEX IF NOT EXISTS ix_{table}_{column} ON {table}({column})")

    # The old development schema made this index unique before workspace_id was introduced.
    op.execute("DROP INDEX IF EXISTS ix_dynamic_tools_name")
    op.execute("CREATE INDEX IF NOT EXISTS ix_dynamic_tools_name ON dynamic_tools(name)")

    op.execute("ALTER TABLE workflow_edges ALTER COLUMN id TYPE VARCHAR(128)")
    op.execute("UPDATE workflow_runs SET trace_spans = '[]'::jsonb WHERE trace_spans IS NULL")
    op.execute("UPDATE workflow_runs SET trace_summary = '{}'::jsonb WHERE trace_summary IS NULL")
    op.execute("ALTER TABLE workflow_runs ALTER COLUMN trace_spans SET NOT NULL")
    op.execute("ALTER TABLE workflow_runs ALTER COLUMN trace_summary SET NOT NULL")


def downgrade():
    # The migration normalizes historical development schemas; do not restore drift.
    pass
