"""向量存储抽象基类（对标 Dify core/rag/datasource/vdb/vector_base.py）。"""

from abc import ABC, abstractmethod

from app.core.rag.entities.document import Document


class BaseVectorStore(ABC):
    """向量存储接口。"""

    def __init__(self, collection_name: str):
        self.collection_name = collection_name

    @abstractmethod
    async def create(self, documents: list[Document], embeddings: list[list[float]]) -> list[str]:
        """创建向量集合，返回文档 ID 列表。"""
        raise NotImplementedError

    @abstractmethod
    async def add_texts(self, documents: list[Document], embeddings: list[list[float]]) -> list[str]:
        """添加向量文本，返回文档 ID 列表。"""
        raise NotImplementedError

    @abstractmethod
    async def search_by_vector(
        self,
        query_vector: list[float],
        top_k: int = 5,
        score_threshold: float = 0.0,
    ) -> list[Document]:
        """按向量相似度搜索。"""
        raise NotImplementedError

    @abstractmethod
    async def delete_by_ids(self, ids: list[str]) -> None:
        """按 ID 删除向量。"""
        raise NotImplementedError

    @abstractmethod
    async def delete_collection(self) -> None:
        """删除整个集合。"""
        raise NotImplementedError
