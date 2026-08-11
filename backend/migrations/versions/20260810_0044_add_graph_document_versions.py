"""add document-level Graph RAG versions and rollback lineage

Revision ID: 20260810_0044
Revises: 20260810_0043
"""

import importlib.util
from pathlib import Path

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20260810_0044"
down_revision = "20260810_0043"
branch_labels = None
depends_on = None


def _reconcile_graph_rag_p0_tables() -> None:
    """Repair databases stamped past 0032 without its Graph RAG tables."""
    inspector = sa.inspect(op.get_bind())
    existing_tables = set(inspector.get_table_names())
    p0_tables = {
        "graph_entities",
        "graph_relations",
        "graph_facts",
        "graph_build_runs",
    }
    existing_p0_tables = p0_tables & existing_tables
    if existing_p0_tables == p0_tables:
        return
    if existing_p0_tables:
        missing = ", ".join(sorted(p0_tables - existing_p0_tables))
        raise RuntimeError(
            "Partial Graph RAG P0 schema detected; refusing an unsafe automatic repair. "
            f"Missing tables: {missing}"
        )

    migration_path = Path(__file__).with_name("20260803_0032_add_graph_rag_p0.py")
    spec = importlib.util.spec_from_file_location("graph_rag_p0_repair", migration_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load Graph RAG P0 migration: {migration_path}")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    migration.upgrade()


def upgrade() -> None:
    # A local pre-revision build may already have applied this schema under the
    # colliding 20260810_0042 revision. Its tables, constraints and backfill are
    # complete, so retain them while Alembic advances through the unified chain.
    if "graph_document_versions" in sa.inspect(op.get_bind()).get_table_names():
        return

    _reconcile_graph_rag_p0_tables()

    op.create_table(
        "graph_document_versions",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("knowledge_base_id", sa.String(length=64), nullable=False),
        sa.Column("document_id", sa.String(length=64), nullable=False),
        sa.Column("build_run_id", sa.String(length=64), nullable=False),
        sa.Column("previous_version_id", sa.String(length=64), nullable=True),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("fact_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rolled_back_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["knowledge_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["build_run_id"], ["graph_build_runs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["previous_version_id"], ["graph_document_versions.id"], ondelete="SET NULL"),
        sa.UniqueConstraint(
            "workspace_id",
            "knowledge_base_id",
            "document_id",
            "version_number",
            name="uq_graph_document_version_number",
        ),
        comment="文档级图谱事实版本、活动状态与回滚血缘",
    )
    op.create_index(
        "idx_graph_document_versions_scope",
        "graph_document_versions",
        ["workspace_id", "knowledge_base_id", "document_id", "status"],
    )
    op.create_index("idx_graph_document_versions_build_run", "graph_document_versions", ["build_run_id"])
    op.create_index("idx_graph_document_versions_previous", "graph_document_versions", ["previous_version_id"])
    op.create_index("ix_graph_document_versions_workspace_id", "graph_document_versions", ["workspace_id"])
    op.create_index("ix_graph_document_versions_knowledge_base_id", "graph_document_versions", ["knowledge_base_id"])
    op.create_index("ix_graph_document_versions_document_id", "graph_document_versions", ["document_id"])
    op.create_index(
        "uq_graph_document_version_active",
        "graph_document_versions",
        ["workspace_id", "knowledge_base_id", "document_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )

    op.add_column("graph_facts", sa.Column("document_version_id", sa.String(length=64), nullable=True))
    op.add_column("graph_facts", sa.Column("build_run_id", sa.String(length=64), nullable=True))
    op.create_foreign_key(
        "fk_graph_facts_document_version",
        "graph_facts",
        "graph_document_versions",
        ["document_version_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_graph_facts_build_run",
        "graph_facts",
        "graph_build_runs",
        ["build_run_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("idx_graph_facts_document_version", "graph_facts", ["document_version_id"])
    op.create_index("idx_graph_facts_build_run", "graph_facts", ["build_run_id"])

    # Existing facts become immutable version 1 snapshots. Invalid source-document
    # rows stay unversioned and remain visible to the governance orphan counter.
    op.execute(
        """
        INSERT INTO graph_build_runs (
            id, workspace_id, knowledge_base_id, extractor_version, status,
            source_document_ids, stats, error_message, created_at, updated_at
        )
        SELECT
            'gbr_legacy_' || md5(gf.workspace_id || chr(31) || gf.knowledge_base_id),
            gf.workspace_id,
            gf.knowledge_base_id,
            'legacy-backfill-v1',
            'completed',
            jsonb_agg(DISTINCT gf.source_document_id),
            jsonb_build_object('action', 'version_backfill', 'facts', count(*)),
            '',
            min(gf.created_at),
            now()
        FROM graph_facts gf
        JOIN knowledge_documents kd
          ON kd.id = gf.source_document_id
         AND kd.workspace_id = gf.workspace_id
         AND kd.knowledge_base_id = gf.knowledge_base_id
        GROUP BY gf.workspace_id, gf.knowledge_base_id
        ON CONFLICT (id) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO graph_document_versions (
            id, workspace_id, knowledge_base_id, document_id, build_run_id,
            version_number, status, fact_count, activated_at, metadata_json,
            created_at, updated_at
        )
        SELECT
            'gdv_legacy_' || md5(gf.workspace_id || chr(31) || gf.knowledge_base_id || chr(31) || gf.source_document_id),
            gf.workspace_id,
            gf.knowledge_base_id,
            gf.source_document_id,
            'gbr_legacy_' || md5(gf.workspace_id || chr(31) || gf.knowledge_base_id),
            1,
            'active',
            count(*),
            min(gf.created_at),
            '{"legacy_backfill": true}'::jsonb,
            min(gf.created_at),
            now()
        FROM graph_facts gf
        JOIN knowledge_documents kd
          ON kd.id = gf.source_document_id
         AND kd.workspace_id = gf.workspace_id
         AND kd.knowledge_base_id = gf.knowledge_base_id
        GROUP BY gf.workspace_id, gf.knowledge_base_id, gf.source_document_id
        ON CONFLICT (id) DO NOTHING
        """
    )
    op.execute(
        """
        UPDATE graph_facts gf
        SET document_version_id = gdv.id,
            build_run_id = gdv.build_run_id
        FROM graph_document_versions gdv
        WHERE gdv.workspace_id = gf.workspace_id
          AND gdv.knowledge_base_id = gf.knowledge_base_id
          AND gdv.document_id = gf.source_document_id
          AND gdv.version_number = 1
          AND gf.document_version_id IS NULL
        """
    )


def downgrade() -> None:
    op.drop_index("idx_graph_facts_build_run", table_name="graph_facts")
    op.drop_index("idx_graph_facts_document_version", table_name="graph_facts")
    op.drop_constraint("fk_graph_facts_build_run", "graph_facts", type_="foreignkey")
    op.drop_constraint("fk_graph_facts_document_version", "graph_facts", type_="foreignkey")
    op.drop_column("graph_facts", "build_run_id")
    op.drop_column("graph_facts", "document_version_id")
    op.drop_table("graph_document_versions")
    op.execute("DELETE FROM graph_build_runs WHERE extractor_version = 'legacy-backfill-v1'")
