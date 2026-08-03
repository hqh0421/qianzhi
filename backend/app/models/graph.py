"""知识图谱 P0 数据模型。

图谱事实与原始文档片段保持来源关联，所有实体、关系和事实都按工作区/知识库隔离。
P0 不在图表中复制向量；向量召回继续使用 PgVector 的 rag_vectors 表，图谱只提供结构化补充证据。
"""

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class GraphEntity(TimestampMixin, Base):
    """工作区知识图谱实体。"""

    __tablename__ = "graph_entities"
    __table_args__ = (
        UniqueConstraint("workspace_id", "knowledge_base_id", "canonical_name", "entity_type", name="uq_graph_entity_natural_key"),
        Index("idx_graph_entities_scope", "workspace_id", "knowledge_base_id", "enabled"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    knowledge_base_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), index=True
    )
    canonical_name: Mapped[str] = mapped_column(String(300))
    entity_type: Mapped[str] = mapped_column(String(80), default="unknown")
    description: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    mention_count: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class GraphRelation(TimestampMixin, Base):
    """实体之间的规范化关系。"""

    __tablename__ = "graph_relations"
    __table_args__ = (
        UniqueConstraint("workspace_id", "knowledge_base_id", "relation_key", name="uq_graph_relation_key"),
        Index("idx_graph_relations_scope", "workspace_id", "knowledge_base_id", "enabled"),
        Index("idx_graph_relations_subject", "subject_entity_id"),
        Index("idx_graph_relations_object", "object_entity_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    knowledge_base_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), index=True
    )
    relation_key: Mapped[str] = mapped_column(String(64))
    subject_entity_id: Mapped[str] = mapped_column(String(64), ForeignKey("graph_entities.id", ondelete="CASCADE"))
    predicate: Mapped[str] = mapped_column(String(160))
    object_entity_id: Mapped[str] = mapped_column(String(64), ForeignKey("graph_entities.id", ondelete="CASCADE"))
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class GraphFact(TimestampMixin, Base):
    """带来源证据的关系事实。"""

    __tablename__ = "graph_facts"
    __table_args__ = (
        UniqueConstraint("workspace_id", "knowledge_base_id", "fact_key", name="uq_graph_fact_key"),
        Index("idx_graph_facts_scope", "workspace_id", "knowledge_base_id", "enabled"),
        Index("idx_graph_facts_segment", "knowledge_base_id", "source_segment_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    knowledge_base_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), index=True
    )
    relation_id: Mapped[str] = mapped_column(String(64), ForeignKey("graph_relations.id", ondelete="CASCADE"), index=True)
    fact_key: Mapped[str] = mapped_column(String(64))
    source_document_id: Mapped[str] = mapped_column(String(64), index=True)
    source_segment_id: Mapped[str] = mapped_column(String(64), index=True)
    evidence_text: Mapped[str] = mapped_column(Text)
    valid_from: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_to: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class GraphBuildRun(TimestampMixin, Base):
    """图谱构建任务及其可重建元数据。"""

    __tablename__ = "graph_build_runs"
    __table_args__ = (Index("idx_graph_build_runs_scope", "workspace_id", "knowledge_base_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    knowledge_base_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), index=True
    )
    extractor_version: Mapped[str] = mapped_column(String(100), default="p0-explicit-v1")
    status: Mapped[str] = mapped_column(String(20), default="running")
    source_document_ids: Mapped[list] = mapped_column(JSONB, default=list)
    stats: Mapped[dict] = mapped_column(JSONB, default=dict)
    error_message: Mapped[str] = mapped_column(Text, default="")
