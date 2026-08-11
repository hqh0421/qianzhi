"""add governed LLM graph extraction candidates

Revision ID: 20260811_0046
Revises: 20260810_0045
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260811_0046"
down_revision = "20260810_0045"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "knowledge_bases",
        sa.Column(
            "graph_extraction_config",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
            comment="知识库级 Graph LLM 抽取灰度、模型和预算配置",
        ),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column(
            "graph_extraction_config",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
            comment="文档级 Graph LLM 抽取灰度覆盖配置",
        ),
    )
    op.create_table(
        "graph_extraction_candidates",
        sa.Column("id", sa.String(length=64), primary_key=True, comment="候选 ID"),
        sa.Column("workspace_id", sa.String(length=64), nullable=False, comment="工作区 ID"),
        sa.Column("knowledge_base_id", sa.String(length=64), nullable=False, comment="知识库 ID"),
        sa.Column("build_run_id", sa.String(length=64), nullable=True, comment="LLM 抽取任务 ID"),
        sa.Column("candidate_key", sa.String(length=64), nullable=False, comment="任务内稳定去重键"),
        sa.Column("source_document_id", sa.String(length=64), nullable=False, comment="来源文档 ID"),
        sa.Column("source_segment_id", sa.String(length=64), nullable=False, comment="来源片段 ID"),
        sa.Column("subject", sa.String(length=300), nullable=False, comment="模型提取的原始主体"),
        sa.Column("predicate", sa.String(length=160), nullable=False, comment="模型提取的原始关系"),
        sa.Column("object", sa.String(length=300), nullable=False, comment="模型提取的原始客体"),
        sa.Column(
            "subject_type",
            sa.String(length=80),
            nullable=False,
            server_default="unknown",
            comment="主体类型候选",
        ),
        sa.Column(
            "object_type",
            sa.String(length=80),
            nullable=False,
            server_default="unknown",
            comment="客体类型候选",
        ),
        sa.Column("evidence_text", sa.Text(), nullable=False, comment="必须能回溯到来源片段的证据文本"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0", comment="模型置信度"),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="pending",
            comment="pending/accepted/rejected",
        ),
        sa.Column(
            "extractor_version",
            sa.String(length=100),
            nullable=False,
            server_default="llm-candidate-v1",
            comment="抽取器版本",
        ),
        sa.Column(
            "raw_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
            comment="原始模型候选及解析信息",
        ),
        sa.Column(
            "review_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
            comment="消歧、冲突和人工审核记录",
        ),
        sa.Column("reviewed_by", sa.String(length=64), nullable=True, comment="服务端可信审核人 ID"),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True, comment="审核时间"),
        sa.Column("accepted_fact_id", sa.String(length=64), nullable=True, comment="接受后生成或复用的事实 ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["build_run_id"], ["graph_build_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["accepted_fact_id"], ["graph_facts.id"], ondelete="SET NULL"),
        sa.UniqueConstraint(
            "workspace_id",
            "knowledge_base_id",
            "build_run_id",
            "candidate_key",
            name="uq_graph_extraction_candidate_run_key",
        ),
        comment="LLM 图谱抽取的可审查候选、来源和接受/拒绝审计",
    )
    op.create_index(
        "idx_graph_extraction_candidates_scope",
        "graph_extraction_candidates",
        ["workspace_id", "knowledge_base_id", "status", "created_at"],
    )
    op.create_index(
        "idx_graph_extraction_candidates_source",
        "graph_extraction_candidates",
        ["knowledge_base_id", "source_document_id", "source_segment_id"],
    )
    for column in (
        "workspace_id",
        "knowledge_base_id",
        "build_run_id",
        "source_document_id",
        "source_segment_id",
    ):
        op.create_index(
            f"ix_graph_extraction_candidates_{column}",
            "graph_extraction_candidates",
            [column],
        )


def downgrade() -> None:
    op.drop_table("graph_extraction_candidates")
    op.drop_column("knowledge_documents", "graph_extraction_config")
    op.drop_column("knowledge_bases", "graph_extraction_config")
