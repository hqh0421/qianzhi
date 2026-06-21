"""RAG 检索配置实体。"""

from enum import StrEnum
from pydantic import BaseModel, Field


class RetrievalMethod(StrEnum):
    """检索方法。"""

    SEMANTIC_SEARCH = "semantic_search"
    FULL_TEXT_SEARCH = "full_text_search"
    HYBRID_SEARCH = "hybrid_search"
    KEYWORD_SEARCH = "keyword_search"


class RetrievalConfig(BaseModel):
    """检索配置。"""

    search_method: RetrievalMethod = Field(default=RetrievalMethod.SEMANTIC_SEARCH)
    top_k: int = Field(default=5, ge=1, le=20)
    score_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    score_threshold_enabled: bool = Field(default=False)
