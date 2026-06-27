"""Embedding 缓存模型。

用于缓存已计算的向量，避免对相同文本重复调用嵌入 API。
"""

import pickle

from sqlalchemy import LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class EmbeddingCache(Base, TimestampMixin):
    """Embedding 缓存表。

    存储文本 hash 到向量的映射，按 (model_name, hash, provider_name) 联合主键去重。
    """

    __tablename__ = "embedding_caches"

    model_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    hash: Mapped[str] = mapped_column(String(32), primary_key=True)
    provider_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)

    def set_embedding(self, embedding: list[float]) -> None:
        """将向量序列化后存储。"""
        self.embedding = pickle.dumps(embedding, protocol=pickle.HIGHEST_PROTOCOL)

    def get_embedding(self) -> list[float] | None:
        """反序列化获取向量。"""
        if self.embedding is None:
            return None
        return pickle.loads(self.embedding)
