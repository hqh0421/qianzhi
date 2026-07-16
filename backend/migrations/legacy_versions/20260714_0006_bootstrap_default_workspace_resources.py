"""bind legacy tenant-aware resources to bootstrap workspace

Revision ID: 20260714_0006
Revises: 20260714_0005
Create Date: 2026-07-14
"""
from alembic import op


revision = "20260714_0006"
down_revision = "20260714_0005"
branch_labels = None
depends_on = None


def upgrade():
    # Existing single-workspace deployments used the literal `default` scope.
    # Preserve those records under one explicit bootstrap workspace before
    # authenticated workspaces are enabled.
    op.execute(
        """
        INSERT INTO workspaces (id, name, slug)
        VALUES ('default', '默认工作区', 'default')
        ON CONFLICT (id) DO NOTHING
        """
    )
    for table in ("workflows", "workflow_runs", "model_configs"):
        op.execute(f"UPDATE {table} SET tenant_id = 'default' WHERE tenant_id IS NULL OR tenant_id = ''")
    for table in ("knowledge_bases", "knowledge_documents", "document_segments", "knowledge_process_rules", "knowledge_queries", "workspace_files", "workspace_skills", "workspace_mcp_servers", "workspace_mcp_tools", "conversations"):
        op.execute(f"UPDATE {table} SET workspace_id = 'default' WHERE workspace_id IS NULL OR workspace_id = ''")


def downgrade():
    # Data ownership must not be discarded on downgrade.
    pass
