"""add Graph RAG P0 relational graph tables

Revision ID: 20260803_0032
Revises: 20260803_0031
Create Date: 2026-08-03
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20260803_0032"
down_revision = "20260803_0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "graph_entities",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("knowledge_base_id", sa.String(length=64), nullable=False),
        sa.Column("canonical_name", sa.String(length=300), nullable=False),
        sa.Column("entity_type", sa.String(length=80), nullable=False, server_default="unknown"),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("mention_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("workspace_id", "knowledge_base_id", "canonical_name", "entity_type", name="uq_graph_entity_natural_key"),
    )
    op.create_index("idx_graph_entities_scope", "graph_entities", ["workspace_id", "knowledge_base_id", "enabled"])
    op.create_index("ix_graph_entities_workspace_id", "graph_entities", ["workspace_id"])
    op.create_index("ix_graph_entities_knowledge_base_id", "graph_entities", ["knowledge_base_id"])

    op.create_table(
        "graph_relations",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("knowledge_base_id", sa.String(length=64), nullable=False),
        sa.Column("relation_key", sa.String(length=64), nullable=False),
        sa.Column("subject_entity_id", sa.String(length=64), nullable=False),
        sa.Column("predicate", sa.String(length=160), nullable=False),
        sa.Column("object_entity_id", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subject_entity_id"], ["graph_entities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["object_entity_id"], ["graph_entities.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("workspace_id", "knowledge_base_id", "relation_key", name="uq_graph_relation_key"),
    )
    op.create_index("idx_graph_relations_scope", "graph_relations", ["workspace_id", "knowledge_base_id", "enabled"])
    op.create_index("idx_graph_relations_subject", "graph_relations", ["subject_entity_id"])
    op.create_index("idx_graph_relations_object", "graph_relations", ["object_entity_id"])
    op.create_index("ix_graph_relations_workspace_id", "graph_relations", ["workspace_id"])
    op.create_index("ix_graph_relations_knowledge_base_id", "graph_relations", ["knowledge_base_id"])

    op.create_table(
        "graph_facts",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("knowledge_base_id", sa.String(length=64), nullable=False),
        sa.Column("relation_id", sa.String(length=64), nullable=False),
        sa.Column("fact_key", sa.String(length=64), nullable=False),
        sa.Column("source_document_id", sa.String(length=64), nullable=False),
        sa.Column("source_segment_id", sa.String(length=64), nullable=False),
        sa.Column("evidence_text", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["relation_id"], ["graph_relations.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("workspace_id", "knowledge_base_id", "fact_key", name="uq_graph_fact_key"),
    )
    op.create_index("idx_graph_facts_scope", "graph_facts", ["workspace_id", "knowledge_base_id", "enabled"])
    op.create_index("idx_graph_facts_segment", "graph_facts", ["knowledge_base_id", "source_segment_id"])
    op.create_index("ix_graph_facts_workspace_id", "graph_facts", ["workspace_id"])
    op.create_index("ix_graph_facts_knowledge_base_id", "graph_facts", ["knowledge_base_id"])
    op.create_index("ix_graph_facts_relation_id", "graph_facts", ["relation_id"])
    op.create_index("ix_graph_facts_source_document_id", "graph_facts", ["source_document_id"])
    op.create_index("ix_graph_facts_source_segment_id", "graph_facts", ["source_segment_id"])

    op.create_table(
        "graph_build_runs",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("knowledge_base_id", sa.String(length=64), nullable=False),
        sa.Column("extractor_version", sa.String(length=100), nullable=False, server_default="p0-explicit-v1"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="running"),
        sa.Column("source_document_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("stats", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("error_message", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_graph_build_runs_scope", "graph_build_runs", ["workspace_id", "knowledge_base_id", "created_at"])
    op.create_index("ix_graph_build_runs_workspace_id", "graph_build_runs", ["workspace_id"])
    op.create_index("ix_graph_build_runs_knowledge_base_id", "graph_build_runs", ["knowledge_base_id"])


def downgrade() -> None:
    op.drop_table("graph_build_runs")
    op.drop_table("graph_facts")
    op.drop_table("graph_relations")
    op.drop_table("graph_entities")
