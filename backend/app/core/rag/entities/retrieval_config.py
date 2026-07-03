"""RAG 检索配置实体。"""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class RetrievalMethod(StrEnum):
    """检索方法。"""

    SEMANTIC_SEARCH = "semantic_search"
    FULL_TEXT_SEARCH = "full_text_search"
    HYBRID_SEARCH = "hybrid_search"
    KEYWORD_SEARCH = "keyword_search"


class RerankingMode(StrEnum):
    """重排模式。"""

    WEIGHTED_SCORE = "weighted_score"
    RERANKING_MODEL = "reranking_model"


class RerankingConfig(BaseModel):
    """重排配置。"""

    reranking_enabled: bool = Field(default=False)
    reranking_mode: RerankingMode = Field(default=RerankingMode.WEIGHTED_SCORE)
    vector_weight: float = Field(default=0.7, ge=0.0, le=1.0)
    keyword_weight: float = Field(default=0.3, ge=0.0, le=1.0)
    reranking_model_name: str = Field(default="")
    reranking_model_id: str = Field(default="", description="Rerank 模型配置 ID")


class MetadataCondition(BaseModel):
    """元数据过滤条件。"""

    field: str = Field(..., description="元数据字段名")
    operator: str = Field(..., description="比较操作符：eq, ne, in, not_in, contains, gt, lt, gte, lte")
    value: Any = Field(..., description="比较值")


class MetadataFilter(BaseModel):
    """元数据过滤器。"""

    conditions: list[MetadataCondition] = Field(default_factory=list)
    logical_operator: str = Field(default="and", description="条件组合：and / or")


class RetrievalConfig(BaseModel):
    """检索配置。"""

    search_method: RetrievalMethod = Field(default=RetrievalMethod.SEMANTIC_SEARCH)
    top_k: int = Field(default=5, ge=1, le=20)
    score_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    score_threshold_enabled: bool = Field(default=False)
    reranking_config: RerankingConfig = Field(default_factory=RerankingConfig)
    metadata_filter: MetadataFilter | None = Field(default=None)
