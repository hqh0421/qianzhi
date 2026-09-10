"""add Agent run fencing tokens and capacity lease records

Revision ID: 20260910_0061
Revises: 20260906_0060
"""

from alembic import op

revision = "20260910_0061"
down_revision = "20260906_0060"
branch_labels = None
depends_on = None

SCHEMA = "qianzhi_agent_runtime"


def upgrade() -> None:
    op.execute(f"CREATE SEQUENCE IF NOT EXISTS {SCHEMA}.agent_run_fencing_tokens AS BIGINT")
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {SCHEMA}.agent_run_leases (
            thread_id TEXT PRIMARY KEY,
            fencing_token BIGINT NOT NULL,
            owner_id TEXT NOT NULL,
            capacity_slot INTEGER NOT NULL,
            acquired_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            released_at TIMESTAMPTZ
        )
        """
    )
    op.execute(
        f"ALTER TABLE {SCHEMA}.agent_tool_executions "
        "ADD COLUMN IF NOT EXISTS fencing_token BIGINT"
    )
    op.execute(
        f"UPDATE {SCHEMA}.agent_tool_executions SET fencing_token = 0 "
        "WHERE fencing_token IS NULL"
    )
    op.execute(
        f"ALTER TABLE {SCHEMA}.agent_tool_executions "
        "ALTER COLUMN fencing_token SET NOT NULL"
    )


def downgrade() -> None:
    op.execute(f"ALTER TABLE {SCHEMA}.agent_tool_executions DROP COLUMN IF EXISTS fencing_token")
    op.execute(f"DROP TABLE IF EXISTS {SCHEMA}.agent_run_leases")
    op.execute(f"DROP SEQUENCE IF EXISTS {SCHEMA}.agent_run_fencing_tokens")
