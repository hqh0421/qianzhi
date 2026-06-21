"""关键词存储抽象基类。"""

from abc import ABC, abstractmethod

from app.core.rag.entities.document import Document


class BaseKeywordStore(ABC):
    """关键词检索接口。"""

    def __init__(self, collection_name: str):
        self.collection_name = collection_name

    @abstractmethod
    async def add_texts(self, documents: list[Document]) -> list[str]:
        """添加文本到关键词索引。"""
        raise NotImplementedError

    @abstractmethod
    async def search(self, query: str, top_k: int = 5) -> list[Document]:
        """关键词搜索。"""
        raise NotImplementedError

    @abstractmethod
    async def delete_by_ids(self, ids: list[str]) -> None:
        """按 ID 删除。"""
        raise NotImplementedError
