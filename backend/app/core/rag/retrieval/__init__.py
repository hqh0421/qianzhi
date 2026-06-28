"""检索模块。

提供多种检索能力：
- 语义检索 / 全文检索 / 混合检索
- 多知识库检索
- 检索结果格式化
"""

from app.core.rag.retrieval.multi_kb_retrieval import (
    MultiKBResult,
    MultiKBRetrievalConfig,
    MultiKBRetrievalService,
    RetrievalSource,
)
from app.core.rag.retrieval.result_formatter import (
    CitationSource,
    FormattedRetrievalResult,
    FormattedSegment,
    RetrievalResultFormatter,
)
from app.core.rag.retrieval.retrieval_service import RetrievalService

__all__ = [
    "RetrievalService",
    "MultiKBRetrievalService",
    "MultiKBRetrievalConfig",
    "MultiKBResult",
    "RetrievalSource",
    "RetrievalResultFormatter",
    "FormattedRetrievalResult",
    "FormattedSegment",
    "CitationSource",
]
