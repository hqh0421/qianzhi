"""向量存储工厂（对标 Dify core/rag/datasource/vdb/vector_factory.py）。"""

from app.core.rag.vector_store.base import BaseVectorStore
from app.core.rag.vector_store.pgvector_store import PgVectorStore


class VectorStoreFactory:
    """向量存储工厂。"""

    _registry: dict[str, type[BaseVectorStore]] = {
        "pgvector": PgVectorStore,
    }

    @classmethod
    def create(
        cls,
        store_type: str,
        collection_name: str,
        **kwargs,
    ) -> BaseVectorStore:
        """创建向量存储实例。

        Args:
            store_type: 存储类型（pgvector 等）
            collection_name: 集合名称
            **kwargs: 额外参数

        Returns:
            向量存储实例
        """
        store_cls = cls._registry.get(store_type)
        if store_cls is None:
            supported = ", ".join(cls._registry.keys())
            raise ValueError(f"Unsupported vector store type: {store_type}. Supported: {supported}")

        return store_cls(collection_name=collection_name, **kwargs)

    @classmethod
    def register(cls, store_type: str, store_cls: type[BaseVectorStore]) -> None:
        """注册新的向量存储类型。"""
        cls._registry[store_type] = store_cls
