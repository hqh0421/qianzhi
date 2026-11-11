"""add production LangGraph checkpoint and tool-ledger schema

Revision ID: 20260906_0060
Revises: 20260906_0059
"""

from alembic import op

revision = "20260906_0060"
down_revision = "20260906_0059"
branch_labels = None
depends_on = None

SCHEMA = "qianzhi_agent_runtime"


def upgrade() -> None:
    """Materialize the schema expected by langgraph-checkpoint-postgres 3.1.2.

    The upstream saver retains ownership of checkpoint serialization and future
    migrations. Alembic only establishes the pinned production baseline so API
    startup never performs opportunistic DDL.
    """
    op.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {SCHEMA}.checkpoint_migrations (
            v INTEGER PRIMARY KEY
        )
        """
    )
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {SCHEMA}.checkpoints (
            thread_id TEXT NOT NULL,
            checkpoint_ns TEXT NOT NULL DEFAULT '',
            checkpoint_id TEXT NOT NULL,
            parent_checkpoint_id TEXT,
            type TEXT,
            checkpoint JSONB NOT NULL,
            metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
        )
        """
    )
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {SCHEMA}.checkpoint_blobs (
            thread_id TEXT NOT NULL,
            checkpoint_ns TEXT NOT NULL DEFAULT '',
            channel TEXT NOT NULL,
            version TEXT NOT NULL,
            type TEXT NOT NULL,
            blob BYTEA,
            PRIMARY KEY (thread_id, checkpoint_ns, channel, version)
        )
        """
    )
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {SCHEMA}.checkpoint_writes (
            thread_id TEXT NOT NULL,
            checkpoint_ns TEXT NOT NULL DEFAULT '',
            checkpoint_id TEXT NOT NULL,
            task_id TEXT NOT NULL,
            task_path TEXT NOT NULL DEFAULT '',
            idx INTEGER NOT NULL,
            channel TEXT NOT NULL,
            type TEXT,
            blob BYTEA NOT NULL,
            PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
        )
        """
    )
    op.execute(f"CREATE INDEX IF NOT EXISTS checkpoints_thread_id_idx ON {SCHEMA}.checkpoints (thread_id)")
    op.execute(f"CREATE INDEX IF NOT EXISTS checkpoint_blobs_thread_id_idx ON {SCHEMA}.checkpoint_blobs (thread_id)")
    op.execute(f"CREATE INDEX IF NOT EXISTS checkpoint_writes_thread_id_idx ON {SCHEMA}.checkpoint_writes (thread_id)")
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {SCHEMA}.agent_tool_executions (
            thread_id TEXT NOT NULL,
            execution_key TEXT NOT NULL,
            fingerprint TEXT NOT NULL,
            tool_name TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('started', 'completed')),
            result TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (thread_id, execution_key)
        )
        """
    )
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {SCHEMA}.agent_tool_reconciliations (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            thread_id TEXT NOT NULL,
            execution_key TEXT NOT NULL,
            actor TEXT NOT NULL,
            evidence TEXT NOT NULL,
            resolution TEXT NOT NULL,
            result TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    # The schema already represents upstream migrations 0..9 for the pinned
    # saver version. Future saver releases can continue from this ledger.
    op.execute(
        f"""
        INSERT INTO {SCHEMA}.checkpoint_migrations (v)
        SELECT generate_series(0, 9)
        ON CONFLICT (v) DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
