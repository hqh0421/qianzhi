"""backfill default workspace members for legacy resources

Revision ID: 20260716_0013
Revises: 20260715_0012
Create Date: 2026-07-16
"""

from alembic import op


revision = "20260716_0013"
down_revision = "20260715_0012"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        """
        INSERT INTO workspace_members (id, workspace_id, user_id, role, created_at)
        SELECT gen_random_uuid()::text, 'default', users.id, 'owner', NOW()
        FROM users
        WHERE NOT EXISTS (
            SELECT 1
            FROM workspace_members AS member
            WHERE member.workspace_id = 'default'
              AND member.user_id = users.id
        )
          AND EXISTS (
            SELECT 1
            FROM (
                SELECT workspace_id FROM model_configs
                UNION ALL SELECT workspace_id FROM knowledge_bases
                UNION ALL SELECT tenant_id AS workspace_id FROM workflows
                UNION ALL SELECT workspace_id FROM workspace_files
            ) AS resource
            WHERE resource.workspace_id = 'default'
        )
        """
    )


def downgrade():
    # Do not remove memberships on downgrade; they may have become real user data.
    pass
