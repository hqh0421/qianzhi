"""add agent runtime states

Revision ID: 20260703_0003
Revises: 20260628_0002
Create Date: 2026-07-03
"""

from alembic import op


revision = "20260703_0003"
down_revision = "20260628_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_runtime_states (
            id              VARCHAR(80) PRIMARY KEY,
            conversation_id VARCHAR(80)   NOT NULL,
            workflow_id     VARCHAR(64),
            user_id         VARCHAR(100),
            status          VARCHAR(20)   NOT NULL DEFAULT 'running',
            current_step    INTEGER       NOT NULL DEFAULT 0,
            messages        JSONB         NOT NULL DEFAULT '[]'::jsonb,
            tool_results    JSONB         NOT NULL DEFAULT '{}'::jsonb,
            error_message   TEXT,
            extra           JSONB         NOT NULL DEFAULT '{}'::jsonb,
            created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
            updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_agent_runtime_states_conversation_id ON agent_runtime_states(conversation_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_agent_runtime_states_workflow_id ON agent_runtime_states(workflow_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_agent_runtime_states_user_id ON agent_runtime_states(user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_agent_runtime_states_created_at ON agent_runtime_states(created_at DESC)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_agent_runtime_states_created_at")
    op.execute("DROP INDEX IF EXISTS idx_agent_runtime_states_user_id")
    op.execute("DROP INDEX IF EXISTS idx_agent_runtime_states_workflow_id")
    op.execute("DROP INDEX IF EXISTS idx_agent_runtime_states_conversation_id")
    op.execute("DROP TABLE IF EXISTS agent_runtime_states")
