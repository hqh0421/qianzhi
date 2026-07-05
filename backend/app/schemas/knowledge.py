"""知识库 API 请求/响应 Schema。"""

from enum import Enum
from pydantic import BaseModel, Field


# ── Extraction Strategy ───────────────────────────────────────────────

class ExtractionStrategy(str, Enum):
    """文档提取策略。"""

    AUTO = "auto"          # 自动检测 PDF 类型
    NATIVE = "native"      # 仅原生文本提取
    OCR = "ocr"            # 强制 OCR
    LAYOUT = "layout"      # 版面感知提取


class ExtractionConfig(BaseModel):
    """提取配置。"""

    strategy: ExtractionStrategy = Field(default=ExtractionStrategy.AUTO, description="提取策略")
    use_ocr: bool = Field(default=False, description="是否启用 OCR")
    use_layout: bool = Field(default=False, description="是否启用版面分析")
    use_table: bool = Field(default=True, description="是否启用表格识别")
    ocr_lang: str = Field(default="ch", description="OCR 语言")


# ── Content Type ──────────────────────────────────────────────────────

class ContentType(str, Enum):
    """内容类型（对标 RAGFlow LayoutRecognizer 10 种版面类型）。"""

    TEXT = "text"                  # 普通文本
    TABLE = "table"                # 表格
    FIGURE = "figure"              # 图片/图表
    FIGURE_CAPTION = "figure_caption"  # 图片说明
    TITLE = "title"                # 标题
    TABLE_CAPTION = "table_caption"    # 表格说明
    HEADER = "header"              # 页眉
    FOOTER = "footer"              # 页脚
    REFERENCE = "reference"        # 参考文献
    EQUATION = "equation"          # 公式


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
    embedding_model: str | None = None
    embedding_provider: str | None = None
    indexing_technique: str | None = None
    retrieval_config: dict | None = None


class KnowledgeBaseResponse(BaseModel):
    id: str
    workspace_id: str
    name: str
    description: str
    embedding_model: str
    embedding_provider: str
    embedding_dimension: int | None = None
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


# ── Process Rule (Parser Config) ──────────────────────────────────────

class ProcessRuleResponse(BaseModel):
    """处理规则配置（对标 RAGFlow parser_config）。"""

    id: str | None = None
    knowledge_base_id: str
    mode: str = Field(default="automatic", description="automatic / custom")
    rules: dict = Field(default_factory=dict, description="分段规则：{chunk_token_num, chunk_overlap, separator, ...}")
    created_at: str | None = None
    updated_at: str | None = None

    model_config = {"from_attributes": True}


class UpdateProcessRuleRequest(BaseModel):
    mode: str = Field(default="automatic", description="automatic / custom")
    rules: dict = Field(default_factory=dict)


# ── Segmentation Preview ─────────────────────────────────────────────

class SegmentationPreviewRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=500000, description="要预览的文本内容")
    mode: str = Field(default="automatic", description="automatic / custom")
    rules: dict | None = Field(default=None, description="自定义分段规则")


class SegmentationPreviewItem(BaseModel):
    content: str = Field(description="分段内容")
    char_count: int = Field(description="字符数")
    word_count: int = Field(description="词数")
    token_count: int = Field(description="token 数")
    index: int = Field(description="分段序号")


class SegmentationPreviewResponse(BaseModel):
    segments: list[SegmentationPreviewItem] = Field(description="分段结果")
    total_segments: int = Field(description="分段总数")


# ── Query Log ─────────────────────────────────────────────────────────

class QueryLogResponse(BaseModel):
    """查询日志记录。"""

    id: str
    knowledge_base_id: str
    content: str = Field(description="查询内容")
    source: str = Field(description="来源：api/explorer/workflow/test")
    hit_count: int = Field(description="命中结果数")
    created_at: str = Field(description="查询时间")


class QueryLogListResponse(BaseModel):
    """查询日志列表。"""

    items: list[QueryLogResponse]
    total: int
    page: int
    page_size: int


class QueryStatisticsResponse(BaseModel):
    """查询统计面板。"""

    total_queries: int = Field(description="总查询次数")
    avg_hit_count: float = Field(description="平均命中数")
    queries_by_source: dict = Field(description="按来源统计")
    top_queries: list = Field(description="热门查询 TOP 10")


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
    hit_count: int = 0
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
    content_type: str = "text"  # text|table|figure|figure_caption|title|table_caption|header|footer|reference|equation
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
    reranking_model_id: str = Field(default="", description="Rerank 模型配置 ID")
    reranking_model_name: str = Field(default="", description="Rerank 模型名称（兼容旧版）")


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
