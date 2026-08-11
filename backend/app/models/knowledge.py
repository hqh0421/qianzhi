"""知识库数据模型（对标 Dify Dataset/Document/DocumentSegment）。

提供知识库、文档、文档片段的 ORM 定义。
"""

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, PrimaryKeyConstraint, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class KnowledgeBase(TimestampMixin, Base):
    """知识库定义。"""

    __tablename__ = "knowledge_bases"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    embedding_model: Mapped[str] = mapped_column(String(100), default="")
    embedding_provider: Mapped[str] = mapped_column(String(100), default="")
    embedding_dimension: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)  # 向量维度
    parser_id: Mapped[str] = mapped_column(String(32), default="paddle_ocr")  # 解析器: paddle_ocr / mineru
    retrieval_config: Mapped[dict] = mapped_column(JSONB, default=dict)
    graph_extraction_config: Mapped[dict] = mapped_column(
        JSONB, default=dict, comment="知识库级 Graph LLM 抽取灰度、模型和预算配置"
    )
    indexing_technique: Mapped[str] = mapped_column(String(20), default="high_quality")  # high_quality / economy
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resource_scope: Mapped[str] = mapped_column(String(16), default="team")

    documents: Mapped[list["KnowledgeDocument"]] = relationship(
        back_populates="knowledge_base",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @hybrid_property
    def document_count(self) -> int:
        """文档数量（仅在加载了 relationship 后有效）。"""
        return len(self.documents) if self.documents is not None else 0


class KnowledgeDocument(TimestampMixin, Base):
    """知识库文档。"""

    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    knowledge_base_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        index=True,
    )
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(500))
    content: Mapped[str] = mapped_column(Text, default="")
    file_id: Mapped[str] = mapped_column(String(64), nullable=True)
    path: Mapped[str] = mapped_column(String(1000), default="")
    source_type: Mapped[str] = mapped_column(String(50), default="manual")  # upload / url / manual
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending / processing / completed / error
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    token_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str] = mapped_column(Text, default="")
    graph_extraction_config: Mapped[dict] = mapped_column(
        JSONB, default=dict, comment="文档级 Graph LLM 抽取灰度覆盖配置"
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    knowledge_base: Mapped["KnowledgeBase"] = relationship(back_populates="documents")
    segments: Mapped[list["DocumentSegment"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class DocumentSegment(TimestampMixin, Base):
    """文档片段（索引后的 chunk）。"""

    __tablename__ = "document_segments"
    __table_args__ = (
        PrimaryKeyConstraint("knowledge_base_id", "id"),
        Index("idx_segments_knowledge", "knowledge_base_id", "enabled"),
    )

    id: Mapped[str] = mapped_column(String(64))
    knowledge_base_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        index=True,
    )
    document_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
        index=True,
    )
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    content: Mapped[str] = mapped_column(Text)
    # text | table | figure | figure_caption | title | table_caption
    # header | footer | reference | equation
    content_type: Mapped[str] = mapped_column(String(32), default="text")
    token_count: Mapped[int] = mapped_column(Integer, default=0)
    keywords: Mapped[list] = mapped_column(JSONB, default=list)
    vector_id: Mapped[str] = mapped_column(String(100), default="")
    hit_count: Mapped[int] = mapped_column(Integer, default=0)
    score: Mapped[float] = mapped_column(Float, nullable=True)  # 检索时临时存储分数
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    block_type: Mapped[str] = mapped_column(String(16), default="chunk")
    parent_id: Mapped[str] = mapped_column(String(64), default="")
    start_position: Mapped[int] = mapped_column(Integer, default=0)

    document: Mapped["KnowledgeDocument"] = relationship(back_populates="segments")


class KnowledgeProcessRule(TimestampMixin, Base):
    """知识库处理规则（对标 Dify DatasetProcessRule）。"""

    __tablename__ = "knowledge_process_rules"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    knowledge_base_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        index=True,
    )
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    mode: Mapped[str] = mapped_column(String(20), default="automatic")  # automatic / custom
    rules: Mapped[dict] = mapped_column(JSONB, default=dict)  # 切分规则配置

    knowledge_base: Mapped["KnowledgeBase"] = relationship()


class KnowledgeQuery(TimestampMixin, Base):
    """知识库查询记录（对标 Dify DatasetQuery）。"""

    __tablename__ = "knowledge_queries"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    knowledge_base_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        index=True,
    )
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    content: Mapped[str] = mapped_column(Text)  # 查询内容
    source: Mapped[str] = mapped_column(String(50), default="api")  # api / explorer / workflow
    source_app_id: Mapped[str] = mapped_column(String(64), nullable=True)
    created_by_role: Mapped[str] = mapped_column(String(50), default="user")
    created_by: Mapped[str] = mapped_column(String(64), default="")
    hit_results: Mapped[list] = mapped_column(JSONB, default=list, nullable=True)  # 命中结果（segment_id + score）
    retrieval_config: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=True)
