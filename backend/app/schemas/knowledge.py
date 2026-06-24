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

class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    search_method: str = Field(default="semantic_search")  # semantic_search / full_text_search / hybrid_search / keyword_search
    top_k: int = Field(default=5, ge=1, le=20)
    score_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    score_threshold_enabled: bool = Field(default=False)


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
