"""create workflow run records

Revision ID: 20260612_0001
Revises:
Create Date: 2026-06-12
"""

from alembic import op


revision = "20260612_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS workflow_runs (
            id              VARCHAR(64) PRIMARY KEY,
            workflow_id     VARCHAR(64)   NOT NULL,
            workflow_name   VARCHAR(200)  NOT NULL DEFAULT '',
            input           TEXT          NOT NULL DEFAULT '',
            output          TEXT          NOT NULL DEFAULT '',
            status          VARCHAR(20)   NOT NULL DEFAULT 'pending',
            steps           JSONB         NOT NULL DEFAULT '[]'::jsonb,
            model           VARCHAR(100)  NOT NULL DEFAULT '',
            tokens          INTEGER       NOT NULL DEFAULT 0,
            duration_ms     INTEGER       NOT NULL DEFAULT 0,
            tenant_id       VARCHAR(100),
            created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
            updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_workflow_runs_workflow_id ON workflow_runs(workflow_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_workflow_runs_created_at ON workflow_runs(created_at DESC)")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS workflow_step_runs (
            id              VARCHAR(100) PRIMARY KEY,
            run_id          VARCHAR(64)   NOT NULL REFERENCES workflow_runs(id) ON DELETE CASCADE,
            workflow_id     VARCHAR(64)   NOT NULL,
            node_id         VARCHAR(64)   NOT NULL,
            node_title      VARCHAR(200)  NOT NULL DEFAULT '',
            node_type       VARCHAR(50)   NOT NULL DEFAULT '',
            status          VARCHAR(20)   NOT NULL DEFAULT 'pending',
            input           TEXT          NOT NULL DEFAULT '',
            output          TEXT          NOT NULL DEFAULT '',
            error           TEXT          NOT NULL DEFAULT '',
            duration_ms     INTEGER       NOT NULL DEFAULT 0,
            data            JSONB         NOT NULL DEFAULT '{}'::jsonb,
            created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
            updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_workflow_step_runs_run_id ON workflow_step_runs(run_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_workflow_step_runs_workflow_id ON workflow_step_runs(workflow_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_workflow_step_runs_node_id ON workflow_step_runs(node_id)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_workflow_step_runs_node_id")
    op.execute("DROP INDEX IF EXISTS idx_workflow_step_runs_workflow_id")
    op.execute("DROP INDEX IF EXISTS idx_workflow_step_runs_run_id")
    op.execute("DROP TABLE IF EXISTS workflow_step_runs")
    op.execute("DROP INDEX IF EXISTS idx_workflow_runs_created_at")
    op.execute("DROP INDEX IF EXISTS idx_workflow_runs_workflow_id")
    op.execute("DROP TABLE IF EXISTS workflow_runs")
