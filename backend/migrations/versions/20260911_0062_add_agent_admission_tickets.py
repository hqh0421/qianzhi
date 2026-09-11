"""add durable Agent admission tickets

Revision ID: 20260911_0062
Revises: 20260910_0061
"""

from alembic import op

revision = "20260911_0062"
down_revision = "20260910_0061"
branch_labels = None
depends_on = None

SCHEMA = "qianzhi_agent_runtime"


def upgrade() -> None:
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {SCHEMA}.agent_admission_tickets (
            ticket_id UUID PRIMARY KEY,
            tenant_id TEXT NOT NULL,
            thread_id TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('queued', 'claimed', 'completed', 'cancelled', 'expired')),
            claim_token UUID,
            claimed_by TEXT,
            claim_expires_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            expires_at TIMESTAMPTZ NOT NULL,
            CHECK ((status = 'claimed') =
                   (claim_token IS NOT NULL AND claimed_by IS NOT NULL AND claim_expires_at IS NOT NULL))
        )
        """
    )
    op.execute(
        f"CREATE UNIQUE INDEX IF NOT EXISTS uq_agent_admission_active_thread "
        f"ON {SCHEMA}.agent_admission_tickets (thread_id) WHERE status IN ('queued', 'claimed')"
    )
    op.execute(
        f"CREATE INDEX IF NOT EXISTS ix_agent_admission_dispatch "
        f"ON {SCHEMA}.agent_admission_tickets (status, created_at, ticket_id)"
    )
    op.execute(
        f"CREATE INDEX IF NOT EXISTS ix_agent_admission_tenant_status "
        f"ON {SCHEMA}.agent_admission_tickets (tenant_id, status)"
    )


def downgrade() -> None:
    op.execute(f"DROP TABLE IF EXISTS {SCHEMA}.agent_admission_tickets")
