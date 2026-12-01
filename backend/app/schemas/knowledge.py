"""知识库 API 请求/响应 Schema。"""

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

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


class GraphExtractionKnowledgeBaseConfig(BaseModel):
    """知识库级 LLM 图谱抽取灰度和成本预算。"""

    model_config = ConfigDict(populate_by_name=True)

    enabled: bool = False
    default_document_enabled: bool = Field(default=False, alias="defaultDocumentEnabled")
    model_config_id: str = Field(default="", max_length=64, alias="modelConfigId")
    max_input_tokens: int = Field(default=4000, ge=256, le=8000, alias="maxInputTokens")
    max_output_tokens: int = Field(default=1000, ge=128, le=4000, alias="maxOutputTokens")
    max_candidates_per_segment: int = Field(
        default=20,
        ge=1,
        le=50,
        alias="maxCandidatesPerSegment",
    )
    max_segments_per_run: int = Field(default=100, ge=1, le=500, alias="maxSegmentsPerRun")
    max_json_repair_attempts: int = Field(
        default=0,
        ge=0,
        le=2,
        alias="maxJsonRepairAttempts",
    )


class GraphExtractionDocumentConfig(BaseModel):
    """文档级 LLM 图谱抽取灰度覆盖；未配置字段继承知识库。"""

    model_config = ConfigDict(populate_by_name=True)

    enabled: bool | None = None
    model_config_id: str | None = Field(default=None, max_length=64, alias="modelConfigId")
    max_input_tokens: int | None = Field(default=None, ge=256, le=8000, alias="maxInputTokens")
    max_output_tokens: int | None = Field(default=None, ge=128, le=4000, alias="maxOutputTokens")
    max_candidates_per_segment: int | None = Field(
        default=None,
        ge=1,
        le=50,
        alias="maxCandidatesPerSegment",
    )
    max_json_repair_attempts: int | None = Field(
        default=None,
        ge=0,
        le=2,
        alias="maxJsonRepairAttempts",
    )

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
    resource_scope: Literal["team", "personal"] = "personal"
    graph_extraction_config: GraphExtractionKnowledgeBaseConfig | None = Field(
        default=None,
        alias="graphExtractionConfig",
    )


class UpdateKnowledgeBaseRequest(BaseModel):
    """更新知识库请求。"""

    name: str | None = Field(None, min_length=1, max_length=100, description="知识库名称")
    description: str | None = Field(None, max_length=500, description="知识库描述")
    embedding_provider: str | None = Field(None, description="嵌入模型提供方")
    embedding_model: str | None = Field(None, description="嵌入模型名称")
    indexing_technique: str | None = Field(None, description="索引方式")
    parser_id: str | None = Field(None, description="PDF 解析器：paddle_ocr / mineru")
    retrieval_config: dict | None = Field(None, description="检索配置")
    graph_extraction_config: GraphExtractionKnowledgeBaseConfig | None = Field(
        default=None,
        alias="graphExtractionConfig",
    )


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
    graph_extraction_config: dict = Field(default_factory=dict)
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
    graph_extraction_config: dict = Field(default_factory=dict)
    enabled: bool = True
    hit_count: int = 0
    created_at: str
    updated_at: str


class UpdateDocumentGraphExtractionRequest(BaseModel):
    """更新单文档 Graph LLM 抽取灰度覆盖。"""

    config: GraphExtractionDocumentConfig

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
    hit_results: list[dict] = []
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
    document_versions: int = 0
    version_ids: list[str] = Field(default_factory=list)
    stale_runs_reconciled: int = 0


class GraphBuildRequest(BaseModel):
    """Graph RAG 增量构建请求；不传文档 ID 时重建整个知识库。"""

    model_config = ConfigDict(populate_by_name=True)

    document_ids: list[str] = Field(default_factory=list, alias="documentIds", max_length=500)
    replace_existing: bool = Field(default=True, alias="replaceExisting")


class GraphExtractionRunRequest(BaseModel):
    """按灰度配置运行 LLM 候选抽取。"""

    model_config = ConfigDict(populate_by_name=True)

    document_ids: list[str] = Field(default_factory=list, max_length=100, alias="documentIds")


class GraphExtractionRetryRequest(BaseModel):
    """Replay only failed segments recorded by an earlier extraction run."""

    reason: str = Field(default="", max_length=500)


class GraphExtractionRunResponse(BaseModel):
    """LLM 候选抽取成本与质量审计。"""

    run_id: str
    status: Literal["completed", "failed"]
    candidate_count: int = 0
    rejected_output_count: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cost_cents: int = 0
    failed_segment_count: int = 0
    failed_segments: list[dict[str, Any]] = Field(default_factory=list)
    repair_attempt_count: int = 0
    repaired_segment_count: int = 0
    retry_of_run_id: str | None = None
    retry_reason: str = ""
    skipped_document_ids: list[str] = Field(default_factory=list)
    auto_materialized_facts: Literal[0] = 0


class GraphExtractionCandidateItem(BaseModel):
    """保留原始值、来源和审核结果的图谱候选。"""

    candidate_id: str
    build_run_id: str | None = None
    source_document_id: str
    source_segment_id: str
    subject: str
    predicate: str
    object: str
    subject_type: str = "unknown"
    object_type: str = "unknown"
    evidence_text: str
    confidence: float = 0.0
    status: Literal["pending", "accepted", "rejected"]
    extractor_version: str
    raw_payload: dict[str, Any] = Field(default_factory=dict)
    review_metadata: dict[str, Any] = Field(default_factory=dict)
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    accepted_fact_id: str | None = None
    created_at: datetime
    updated_at: datetime


class GraphExtractionCandidateListResponse(BaseModel):
    candidates: list[GraphExtractionCandidateItem] = Field(default_factory=list)
    total: int = 0


class GraphEntityDisambiguationSuggestion(BaseModel):
    """Read-only entity candidate; never implies an automatic semantic merge."""

    entity_id: str
    canonical_name: str
    entity_type: str = "unknown"
    aliases: list[str] = Field(default_factory=list)
    score: float = 0.0
    reasons: list[str] = Field(default_factory=list)
    safe_auto_merge: bool = False
    mention_count: int = 0
    feedback_decision: Literal["relevant", "not_relevant", "unsure"] | None = None
    feedback_reason: str = ""


class GraphCandidateDisambiguationResponse(BaseModel):
    candidate_id: str
    subject_suggestions: list[GraphEntityDisambiguationSuggestion] = Field(
        default_factory=list
    )
    object_suggestions: list[GraphEntityDisambiguationSuggestion] = Field(
        default_factory=list
    )
    automatic_merge_performed: Literal[False] = False


class GraphDisambiguationFeedbackRequest(BaseModel):
    """Record human relevance feedback without merging an entity."""

    model_config = ConfigDict(populate_by_name=True)

    side: Literal["subject", "object"]
    suggested_entity_id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        alias="suggestedEntityId",
    )
    decision: Literal["relevant", "not_relevant", "unsure"]
    reason: str = Field(default="", max_length=500)


class GraphDisambiguationFeedbackResponse(BaseModel):
    run_id: str
    candidate_id: str
    feedback: dict[str, Any]
    feedback_count: int = 0
    automatic_merge_performed: Literal[False] = False


class GraphCandidateReviewRequest(BaseModel):
    """接受或拒绝候选；接受时可显式给出消歧后的规范名称。"""

    model_config = ConfigDict(populate_by_name=True)

    action: Literal["accept", "reject"]
    reason: str = Field(default="", max_length=500)
    canonical_subject: str | None = Field(
        default=None,
        max_length=300,
        alias="canonicalSubject",
    )
    canonical_predicate: str | None = Field(
        default=None,
        max_length=160,
        alias="canonicalPredicate",
    )
    canonical_object: str | None = Field(
        default=None,
        max_length=300,
        alias="canonicalObject",
    )
    confirm_subject_alias: bool = Field(default=False, alias="confirmSubjectAlias")
    confirm_object_alias: bool = Field(default=False, alias="confirmObjectAlias")


class GraphCandidateReviewResponse(BaseModel):
    run_id: str
    candidate: GraphExtractionCandidateItem
    accepted_fact_id: str | None = None
    conflicting_fact_count: int = 0

class GraphBuildRunItem(BaseModel):
    """Auditable Graph RAG build run."""

    run_id: str
    status: str
    extractor_version: str
    source_document_ids: list[str] = Field(default_factory=list)
    stats: dict[str, Any] = Field(default_factory=dict)
    error_message: str = ""
    created_at: datetime
    updated_at: datetime


class GraphGovernanceResponse(BaseModel):
    """Graph RAG production-governance status."""

    status: Literal["healthy", "degraded"] = "healthy"
    entities: int = 0
    relations: int = 0
    facts: int = 0
    orphan_facts: int = 0
    stale_runs: int = 0
    run_counts: dict[str, int] = Field(default_factory=dict)
    last_completed_at: datetime | None = None
    recent_runs: list[GraphBuildRunItem] = Field(default_factory=list)


class GraphOrphanRepairRequest(BaseModel):
    """受控孤儿事实修复请求；默认仅预览，不修改数据库。"""

    model_config = ConfigDict(populate_by_name=True)

    dry_run: bool = Field(default=True, alias="dryRun")
    limit: int = Field(default=100, ge=1, le=500)
    operator_reason: str = Field(default="", max_length=500, alias="operatorReason")


class GraphOrphanRepairItem(BaseModel):
    """可复核的孤儿事实及失效来源原因。"""

    fact_id: str
    source_document_id: str
    source_segment_id: str
    reasons: list[
        Literal["document_missing_or_disabled", "segment_missing_disabled_or_mismatched"]
    ] = Field(default_factory=list)


class GraphOrphanRepairResponse(BaseModel):
    """孤儿事实预览或软隔离结果。"""

    run_id: str | None = None
    action: Literal["preview", "quarantine"]
    dry_run: bool
    candidates: int = 0
    quarantined_facts: int = 0
    remaining_orphan_facts: int = 0
    items: list[GraphOrphanRepairItem] = Field(default_factory=list)

class GraphDocumentVersionItem(BaseModel):
    """Auditable document-level graph snapshot."""

    version_id: str
    document_id: str
    build_run_id: str
    previous_version_id: str | None = None
    version_number: int
    status: Literal["active", "superseded", "rolled_back"]
    fact_count: int = 0
    activated_at: datetime | None = None
    superseded_at: datetime | None = None
    rolled_back_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class GraphDocumentVersionListResponse(BaseModel):
    """Document graph version history."""

    versions: list[GraphDocumentVersionItem] = Field(default_factory=list)
    total: int = 0


class GraphRollbackResponse(BaseModel):
    """Audited document graph rollback result."""

    run_id: str
    document_id: str
    action: Literal["rollback"] = "rollback"
    rolled_back_version_id: str
    restored_version_id: str | None = None
    disabled_facts: int = 0
    restored_facts: int = 0
    skipped_quarantined_facts: int = 0


class GraphSearchRequest(BaseModel):
    """Graph RAG P0/P1 调试查询。"""

    model_config = ConfigDict(populate_by_name=True)

    max_nodes: int = Field(default=50, ge=2, le=500, alias="maxNodes")
    timeout_ms: int = Field(default=1500, ge=50, le=30000, alias="timeoutMs")
    context_max_tokens: int = Field(default=2000, ge=128, le=32000, alias="contextMaxTokens")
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
    subject_aliases: list[str] = Field(default_factory=list)
    predicate: str
    object: str
    object_aliases: list[str] = Field(default_factory=list)
    confidence: float = 1.0
    vector_score: float = 0.0
    graph_vector_score: float = 0.0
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
    timed_out: bool = False
    context_truncated: bool = False
    context_token_estimate: int = 0
    context_budget_tokens: int = 0


# ── Retrieve ──────────────────────────────────────────────────────────


class MetadataConditionRequest(BaseModel):
    """元数据过滤条件请求。"""

    field: str = Field(..., description="元数据字段名")
    operator: str = Field(..., description="比较操作符：eq, ne, in, not_in, contains, gt, lt, gte, lte")
    value: Any = Field(..., description="比较值")

    @field_validator("field")
    @classmethod
    def validate_field_name(cls, value: str) -> str:
        # 字段名会进入 SQL 拼接,白名单校验(与向量库执行侧同一校验函数)。
        # 注意: 必须抛 PydanticCustomError 而非裸 ValueError —— 裸异常对象会进入
        # exc.errors() 的 ctx, 导致全局 422 处理器 json.dumps 失败变成 500。
        from pydantic_core import PydanticCustomError

        from app.core.rag.vector_store.pgvector_store import validate_metadata_field_name

        try:
            validate_metadata_field_name(value)
        except ValueError as exc:
            raise PydanticCustomError("metadata_field_invalid", str(exc)) from exc
        return value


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

    graph_max_nodes: int = Field(default=50, ge=2, le=500, alias="graphMaxNodes")
    graph_max_results: int = Field(
        default=20,
        ge=1,
        le=100,
        alias="graphMaxResults",
        description="图谱增强最多返回的事实数，与向量 top_k 独立",
    )
    graph_timeout_ms: int = Field(default=1500, ge=50, le=30000, alias="graphTimeoutMs")
    graph_context_max_tokens: int = Field(default=2000, ge=128, le=32000, alias="graphContextMaxTokens")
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

    graph_timed_out: bool = False
    graph_latency_ms: float = 0.0
    context_truncated: bool = False
    context_token_estimate: int = 0
    context_budget_tokens: int = 0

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
