"""知识库 API 请求/响应 Schema。"""

from enum import Enum
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# ── Content Type ──────────────────────────────────────────────────────

class ContentType(str, Enum):
    """文档内容类型。"""

    TEXT = "text"
    TABLE = "table"

    @classmethod
    def values(cls) -> list[str]:
        return [c.value for c in cls]

    @classmethod
    def is_valid(cls, value: str) -> bool:
        return value in cls.values()


# ── Knowledge Base ────────────────────────────────────────────────────

class CreateKnowledgeBaseRequest(BaseModel):
    """创建知识库请求。"""

    name: str = Field(..., min_length=1, max_length=100, description="知识库名称")
    description: str | None = Field(None, max_length=500, description="知识库描述")
    processing_rule: dict | None = Field(None, description="处理规则配置")
    embedding_provider: str | None = Field(None, description="嵌入模型提供方")
    embedding_model: str | None = Field(None, description="嵌入模型名称")
    indexing_technique: str = Field(default="high_quality", description="索引方式：high_quality（高精度）或 economy（低成本）")
    retrieval_model: dict | None = Field(None, description="检索模型配置，包含 search_method / reranking_enable / top_k 等")
    parser_id: str | None = Field(default=None, description="PDF 解析器：paddle_ocr / mineru，不传则使用默认值 paddle_ocr")
    resource_scope: Literal["team", "personal"] = "team"


class UpdateKnowledgeBaseRequest(BaseModel):
    """更新知识库请求。"""

    name: str | None = Field(None, min_length=1, max_length=100, description="知识库名称")
    description: str | None = Field(None, max_length=500, description="知识库描述")
    embedding_provider: str | None = Field(None, description="嵌入模型提供方")
    embedding_model: str | None = Field(None, description="嵌入模型名称")
    indexing_technique: str | None = Field(None, description="索引方式")
    parser_id: str | None = Field(None, description="PDF 解析器：paddle_ocr / mineru")
    retrieval_config: dict | None = Field(None, description="检索配置")


class KnowledgeBaseResponse(BaseModel):
    """知识库响应。"""

    id: str
    workspace_id: str = ""
    name: str
    description: str | None
    embedding_model: str = ""
    embedding_provider: str = ""
    indexing_technique: str = "high_quality"
    parser_id: str = "paddle_ocr"
    retrieval_config: dict = Field(default_factory=dict)
    enabled: bool = True
    document_count: int = 0
    created_by: str | None = None
    resource_scope: Literal["team", "personal"] = "team"
    created_at: str
    updated_at: str


class KnowledgeBaseListResponse(BaseModel):
    """知识库列表响应。"""

    items: list[KnowledgeBaseResponse]
    total: int
    page: int = 1
    page_size: int = 20


class KnowledgeBaseStatisticsResponse(BaseModel):
    """知识库统计响应。"""

    total_documents: int = 0
    total_segments: int = 0
    total_vectors: int = 0


# ── Document ──────────────────────────────────────────────────────────

class DocumentResponse(BaseModel):
    """文档响应。"""

    id: str
    name: str
    path: str
    status: str
    word_count: int
    token_count: int
    created_at: str


class UploadDocumentResponse(BaseModel):
    """上传文档响应。"""

    id: str
    name: str
    path: str
    status: str
    word_count: int
    token_count: int
    created_at: str


class CreateManualDocumentRequest(BaseModel):
    """创建手动文档请求。"""

    name: str = Field(..., min_length=1, max_length=100, description="文档名称")
    content: str = Field(..., min_length=1, description="文档内容")


class KnowledgeDocumentResponse(BaseModel):
    """知识库文档响应。"""

    id: str
    knowledge_base_id: str
    name: str
    path: str
    source_type: str
    status: str
    word_count: int = 0
    token_count: int = 0
    error_message: str | None = None
    enabled: bool = True
    hit_count: int = 0
    created_at: str
    updated_at: str


class KnowledgeDocumentListResponse(BaseModel):
    """知识库文档列表响应。"""

    items: list[KnowledgeDocumentResponse]
    total: int
    page: int = 1
    page_size: int = 20


# ── Document Segment ──────────────────────────────────────────────────

class SegmentResponse(BaseModel):
    """文档分段响应。"""

    id: str
    document_id: str
    content: str
    keywords: list[str]
    enabled: bool
    created_at: str


class DocumentSegmentResponse(BaseModel):
    """文档分段响应（详细）。"""

    id: str
    document_id: str
    content: str
    content_type: str = "text"
    token_count: int = 0
    keywords: list[str] = []
    hit_count: int = 0
    enabled: bool = True
    position: int = 0
    block_type: str = "chunk"
    parent_id: str = ""
    start_position: int = 0
    created_at: str


class DocumentSegmentListResponse(BaseModel):
    """文档分段列表响应。"""

    items: list[DocumentSegmentResponse]
    total: int
    page: int = 1
    page_size: int = 20


class UpdateSegmentRequest(BaseModel):
    """更新文档分段请求。"""

    content: str | None = None
    keywords: list[str] | None = None
    enabled: bool | None = None


# ── Query / Log ───────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    """查询请求。"""

    query: str = Field(..., min_length=1, description="查询内容")
    top_k: int = Field(default=5, ge=1, le=50, description="返回结果数量")


class QueryResultItem(BaseModel):
    """查询结果项。"""

    content: str
    score: float
    document_name: str
    segment_id: str
    page_number: int | None = None


class QueryResponse(BaseModel):
    """查询响应。"""

    results: list[QueryResultItem]


class QueryLogResponse(BaseModel):
    """查询日志响应。"""

    id: str
    knowledge_base_id: str
    content: str
    source: str = "user"
    hit_count: int = 0
    retrieval_config: dict = {}
    created_at: str


class QueryLogListResponse(BaseModel):
    """查询日志列表响应。"""

    items: list[QueryLogResponse]
    total: int
    page: int = 1
    page_size: int = 20


class QueryStatisticsResponse(BaseModel):
    """查询统计响应。"""

    total_queries: int = 0
    avg_hit_count: float = 0.0
    top_queries: list[dict] = []
    queries_by_source: dict[str, int] = {}


class GraphBuildResponse(BaseModel):
    """Graph RAG P0 构建结果。"""

    run_id: str
    status: str
    segments: int = 0
    candidates: int = 0
    entities: int = 0
    relations: int = 0
    facts: int = 0
    replaced_facts: int = 0


class GraphBuildRequest(BaseModel):
    """Graph RAG 增量构建请求；不传文档 ID 时重建整个知识库。"""

    model_config = ConfigDict(populate_by_name=True)

    document_ids: list[str] = Field(default_factory=list, alias="documentIds", max_length=500)
    replace_existing: bool = Field(default=True, alias="replaceExisting")


class GraphSearchRequest(BaseModel):
    """Graph RAG P0/P1 调试查询。"""

    model_config = ConfigDict(populate_by_name=True)

    query: str = Field(..., min_length=1, max_length=500)
    top_k: int = Field(default=10, ge=1, le=50)
    vector_segment_ids: list[str] = Field(default_factory=list, max_length=100, alias="vectorSegmentIds")
    hops: int = Field(default=1, ge=1, le=2)
    as_of: datetime | None = Field(default=None, alias="asOf", description="按事实有效时间查询；不传则使用当前有效事实")
    conflict_policy: Literal["all", "prefer_vector", "prefer_latest"] = Field(
        default="all", alias="conflictPolicy", description="冲突事实返回策略"
    )


class GraphSearchItem(BaseModel):
    """带来源的图谱事实。"""

    kind: str = "graph_fact"
    subject: str
    predicate: str
    object: str
    confidence: float = 1.0
    source_document_id: str
    source_segment_id: str
    evidence_text: str
    hop: int = 1
    vector_overlap: bool = False
    conflict: bool = False
    conflict_count: int = 0
    conflict_group: str = ""
    conflict_rank: int = 0
    valid_from: datetime | None = None
    valid_to: datetime | None = None


class GraphSearchResponse(BaseModel):
    """Graph RAG P1 混合调试查询响应。"""

    query: str
    results: list[GraphSearchItem] = Field(default_factory=list)
    total: int = 0
    route: str = "vector_first"
    route_confidence: float = 0.0
    route_reasons: list[str] = Field(default_factory=list)
    context: str = ""
    citations: list[dict[str, Any]] = Field(default_factory=list)
    as_of: datetime | None = None


# ── Retrieve ──────────────────────────────────────────────────────────


class MetadataConditionRequest(BaseModel):
    """元数据过滤条件请求。"""

    field: str = Field(..., description="元数据字段名")
    operator: str = Field(..., description="比较操作符：eq, ne, in, not_in, contains, gt, lt, gte, lte")
    value: Any = Field(..., description="比较值")


class MetadataFilterRequest(BaseModel):
    """元数据过滤器请求。"""

    conditions: list[MetadataConditionRequest] = Field(default_factory=list)
    logical_operator: str = Field(default="and", description="条件组合：and / or")


class RerankingConfigRequest(BaseModel):
    """重排配置请求。"""

    reranking_enabled: bool = Field(default=False)
    reranking_mode: str = Field(default="weighted_score")
    vector_weight: float = Field(default=0.7, ge=0.0, le=1.0)
    keyword_weight: float = Field(default=0.3, ge=0.0, le=1.0)
    reranking_model_name: str = Field(default="")
    reranking_model_id: str = Field(default="", description="Rerank 模型配置 ID")


class RetrieveRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    graph_enabled: bool = Field(default=True, alias="graphEnabled", description="是否启用关系问题的图谱增强")
    graph_hops: int = Field(default=1, ge=1, le=2, alias="graphHops", description="关系问题的图谱扩展跳数")
    graph_conflict_policy: Literal["all", "prefer_vector", "prefer_latest"] = Field(
        default="all", alias="graphConflictPolicy", description="关系冲突事实返回策略"
    )
    """检索请求。"""

    query: str = Field(..., description="检索内容")
    top_k: int = Field(default=5, ge=1, le=100, description="返回结果数量")
    search_method: str = Field(default="hybrid_search", description="检索方式")
    score_threshold: float = Field(default=0.0, ge=0.0, le=1.0, description="分数阈值")
    score_threshold_enabled: bool = Field(default=False, description="是否启用分数阈值")
    reranking_config: RerankingConfigRequest | None = Field(None, description="重排配置")
    metadata_filter: MetadataFilterRequest | None = Field(None, description="元数据过滤配置")


class RetrieveResultItem(BaseModel):
    """检索结果项。"""

    content: str
    score: float
    document_id: str = ""
    document_name: str = ""
    metadata: dict = {}


class RetrieveResponse(BaseModel):
    """检索响应。"""

    query: str = ""
    results: list[RetrieveResultItem] = []
    total: int = 0
    retrieval_route: str = "vector_first"
    route_confidence: float = 0.0
    route_reasons: list[str] = []
    graph_results: list[dict] = []
    context: str = ""
    citations: list[dict] = []


# ── Segmentation Preview ──────────────────────────────────────────────

class SegmentationPreviewRequest(BaseModel):
    """分段预览请求。"""

    text: str = Field(..., description="待分段的文本内容")
    mode: str = Field(default="automatic", description="分段模式")
    rules: dict | None = Field(None, description="分段规则")


class SegmentationPreviewItem(BaseModel):
    """分段预览项。"""

    content: str
    char_count: int = 0
    word_count: int = 0
    token_count: int = 0
    index: int = 0
    block_type: str = "chunk"
    parent_id: str = ""
    start_position: int = 0


class SegmentationPreviewResponse(BaseModel):
    """分段预览响应。"""

    segments: list[SegmentationPreviewItem] = []
    total_segments: int = 0


# ── Process Rule ──────────────────────────────────────────────────────

class ProcessRuleRequest(BaseModel):
    """处理规则请求。"""

    mode: str = Field(default="automatic", description="处理模式")
    rules: dict | None = None


class ProcessRuleResponse(BaseModel):
    """处理规则响应。"""

    mode: str
    rules: dict | None


class UpdateProcessRuleRequest(BaseModel):
    """更新处理规则请求。"""

    mode: str = Field(default="automatic", description="处理模式")
    rules: dict | None = Field(None, description="处理规则")


class ReindexAllRequest(BaseModel):
    """批量重建请求；可携带页面当前规则，后端先保存再重建。"""

    mode: str | None = Field(None, description="处理模式")
    rules: dict | None = Field(None, description="当前分段规则")
