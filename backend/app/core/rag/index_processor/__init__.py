"""索引处理器模块。

提供文档索引的核心能力：
- 段落索引处理器（通用）
- QA 索引处理器（问答对）
- 父子文档索引处理器（双层索引）
- 索引管线（状态机 + 进度回调 + 重试）
"""

from app.core.rag.index_processor.base import BaseIndexProcessor
from app.core.rag.index_processor.paragraph_processor import ParagraphIndexProcessor
from app.core.rag.index_processor.parent_child_processor import (
    ParentChildConfig,
    ParentChildIndexProcessor,
)
from app.core.rag.index_processor.pipeline import (
    IndexPipeline,
    IndexResult,
    IndexState,
    RetryConfig,
)
from app.core.rag.index_processor.qa_processor import QAIndexProcessor

__all__ = [
    "BaseIndexProcessor",
    "ParagraphIndexProcessor",
    "QAIndexProcessor",
    "ParentChildIndexProcessor",
    "ParentChildConfig",
    "IndexPipeline",
    "IndexResult",
    "IndexState",
    "RetryConfig",
]
