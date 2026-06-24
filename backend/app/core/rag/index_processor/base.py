"""索引处理器抽象基类（对标 Dify core/rag/index_processor/index_processor_base.py）。"""

from abc import ABC, abstractmethod
from typing import Any

from app.core.rag.entities.document import Document
from app.core.rag.entities.processing_config import ProcessingRule


class BaseIndexProcessor(ABC):
    """索引处理器接口。"""

    @abstractmethod
    async def extract(self, file_path: str, source_name: str | None = None) -> list[Document]:
        """提取文档内容。"""
        raise NotImplementedError

    @abstractmethod
    async def transform(
        self,
        documents: list[Document],
        rule: ProcessingRule,
    ) -> list[Document]:
        """转换文档（清洗 + 切分）。"""
        raise NotImplementedError

    @abstractmethod
    async def load(
        self,
        knowledge_base_id: str,
        documents: list[Document],
        embeddings: list[list[float]],
        **kwargs: Any,
    ) -> list[str]:
        """加载到向量/关键词存储，返回文档 ID 列表。"""
        raise NotImplementedError
