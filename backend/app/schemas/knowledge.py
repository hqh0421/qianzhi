"""知识库 API 请求/响应 Schema。"""

from pydantic import BaseModel, Field


# ── KnowledgeBase ──────────────────────────────────────────────────────

class CreateKnowledgeBaseRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    embedding_model: str = Field(default="")
    embedding_provider: str = Field(default="")
    indexing_technique: str = Field(default="high_quality")  # high_quality / economy
    processing_rule: dict | None = Field(default=None, description="分段规则配置")


class UpdateKnowledgeBaseRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    retrieval_config: dict | None = None


class KnowledgeBaseResponse(BaseModel):
    id: str
    workspace_id: str
    name: str
    description: str
    embedding_model: str
    embedding_provider: str
    indexing_technique: str
    retrieval_config: dict
    enabled: bool
    document_count: int = 0
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


class KnowledgeBaseListResponse(BaseModel):
    items: list[KnowledgeBaseResponse]
    total: int
    page: int
    page_size: int


class KnowledgeBaseStatisticsResponse(BaseModel):
    """知识库统计信息。"""

    document_count: int = Field(description="文档总数")
    completed_document_count: int = Field(description="已完成索引的文档数")
    segment_count: int = Field(description="片段总数")
    total_token_count: int = Field(description="总 token 数")
    total_word_count: int = Field(description="总字数")


# ── KnowledgeDocument ─────────────────────────────────────────────────

class CreateManualDocumentRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., min_length=1)


class UploadDocumentResponse(BaseModel):
    id: str
    name: str
    path: str = ""
    status: str
    word_count: int
    token_count: int
    created_at: str

    model_config = {"from_attributes": True}


class KnowledgeDocumentResponse(BaseModel):
    id: str
    knowledge_base_id: str
    name: str
    path: str
    source_type: str
    status: str
    word_count: int
    token_count: int
    error_message: str
    enabled: bool
    segment_count: int = 0
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


class KnowledgeDocumentListResponse(BaseModel):
    items: list[KnowledgeDocumentResponse]
    total: int
    page: int
    page_size: int


# ── DocumentSegment ───────────────────────────────────────────────────

class DocumentSegmentResponse(BaseModel):
    id: str
    document_id: str
    content: str
    token_count: int
    keywords: list
    hit_count: int
    enabled: bool
    position: int
    created_at: str

    model_config = {"from_attributes": True}


class DocumentSegmentListResponse(BaseModel):
    items: list[DocumentSegmentResponse]
    total: int
    page: int
    page_size: int


class UpdateSegmentRequest(BaseModel):
    enabled: bool | None = None
    content: str | None = None
    keywords: list[str] | None = None


# ── Retrieval ─────────────────────────────────────────────────────────

class RerankingConfigRequest(BaseModel):
    reranking_enabled: bool = Field(default=False)
    reranking_mode: str = Field(default="weighted_score")  # weighted_score / reranking_model
    vector_weight: float = Field(default=0.7, ge=0.0, le=1.0)
    keyword_weight: float = Field(default=0.3, ge=0.0, le=1.0)


class MetadataConditionRequest(BaseModel):
    field: str = Field(..., description="元数据字段名")
    operator: str = Field(..., description="比较操作符：eq, ne, in, not_in, contains, gt, lt, gte, lte")
    value: str | int | float | list | None = Field(None, description="比较值")


class MetadataFilterRequest(BaseModel):
    conditions: list[MetadataConditionRequest] = Field(default_factory=list)
    logical_operator: str = Field(default="and", description="条件组合：and / or")


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    search_method: str = Field(default="semantic_search")  # semantic_search / full_text_search / hybrid_search / keyword_search
    top_k: int = Field(default=5, ge=1, le=20)
    score_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    score_threshold_enabled: bool = Field(default=False)
    reranking_config: RerankingConfigRequest | None = Field(default=None)
    metadata_filter: MetadataFilterRequest | None = Field(default=None)


class RetrieveResultItem(BaseModel):
    content: str
    score: float
    document_id: str
    document_name: str
    metadata: dict


class RetrieveResponse(BaseModel):
    query: str
    results: list[RetrieveResultItem]
    total: int
