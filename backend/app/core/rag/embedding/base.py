"""嵌入模型抽象基类（对标 Dify core/rag/embedding/embedding_base.py）。"""

from abc import ABC, abstractmethod


class BaseEmbedding(ABC):
    """嵌入模型接口。"""

    @abstractmethod
    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """批量文档向量化。"""
        raise NotImplementedError

    @abstractmethod
    async def embed_query(self, text: str) -> list[float]:
        """查询文本向量化。"""
        raise NotImplementedError

    def get_dimension(self) -> int:
        """返回向量维度。"""
        raise NotImplementedError
