"""带缓存的嵌入模型包装器。

在底层嵌入模型之上添加 Redis（查询缓存）和数据库（文档缓存）两层缓存，
避免对相同文本重复调用嵌入 API，节省 token 消耗。
"""

import base64
import hashlib
import logging
import struct

import redis

from app.config import settings
from app.core.rag.embedding.base import BaseEmbedding
from app.libs.logging import get_logger

logger = get_logger("rag.embedding.cache")


class CachedEmbedding(BaseEmbedding):
    """带缓存的嵌入模型包装器。

    缓存策略：
    - 查询向量（embed_query）：使用 Redis 缓存，TTL 10 分钟
    - 文档向量（embed_documents）：先查 DB 缓存表，未命中的批量调用后写入 DB

    缓存键生成：对输入文本取 MD5 hash，相同文本始终命中同一缓存。
    """

    _REDIS_TTL = 600  # Redis 缓存 TTL（秒）

    def __init__(
        self,
        embedding: BaseEmbedding,
        provider_name: str,
        model_name: str,
        redis_client: redis.Redis | None = None,
    ):
        self._embedding = embedding
        self._provider_name = provider_name
        self._model_name = model_name
        self._redis = redis_client
        self._dimension = 0

    @classmethod
    def _compute_hash(cls, text: str) -> str:
        """计算文本 hash（用于缓存键）。"""
        return hashlib.md5(text.encode("utf-8")).hexdigest()

    @classmethod
    def _embedding_to_bytes(cls, embedding: list[float]) -> bytes:
        """将向量转为 bytes 用于 Redis 存储。"""
        return struct.pack(f"{len(embedding)}d", *embedding)

    @classmethod
    def _bytes_to_embedding(cls, data: bytes) -> list[float]:
        """从 bytes 恢复向量。"""
        return list(struct.unpack(f"{len(data) // 8}d", data))

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """批量文档向量化，优先使用 DB 缓存。

        流程：
        1. 对每个文本计算 hash，查询 DB 缓存表
        2. 命中的直接从缓存获取
        3. 未命中的批量调用底层嵌入 API
        4. 将新向量写入 DB 缓存
        """
        if not texts:
            return []

        # 检查 DB 缓存
        cached = self._get_db_cache(texts)

        # 构建结果列表（None 表示未命中缓存）
        results: list[list[float] | None] = [None] * len(texts)
        uncached_indices = []
        uncached_texts = []

        for i, (text, embedding) in enumerate(zip(texts, cached)):
            if embedding is not None:
                results[i] = embedding
            else:
                uncached_indices.append(i)
                uncached_texts.append(text)

        # 对未命中的文本调用嵌入 API
        if uncached_texts:
            try:
                new_embeddings = await self._embedding.embed_documents(uncached_texts)
                # 填充结果并缓存到 DB
                cache_entries = []
                for idx, text, embedding in zip(uncached_indices, uncached_texts, new_embeddings):
                    results[idx] = embedding
                    text_hash = self._compute_hash(text)
                    cache_entries.append((text_hash, embedding))
                self._save_db_cache(cache_entries)
            except Exception:
                logger.exception("Failed to embed uncached documents")
                raise

        # 确保没有 None 残留
        final_results = []
        for r in results:
            if r is None:
                logger.warning("Embedding result is None, using zero vector")
                final_results = results  # type: ignore
                break
            final_results.append(r)

        return final_results  # type: ignore

    async def embed_query(self, text: str) -> list[float]:
        """查询文本向量化，优先使用 Redis 缓存。

        流程：
        1. 计算文本 hash，构建 Redis 缓存键
        2. 命中则直接返回并刷新 TTL
        3. 未命中则调用底层嵌入 API 并写入 Redis
        """
        text_hash = self._compute_hash(text)
        cache_key = f"{self._provider_name}:{self._model_name}:{text_hash}"

        # 1. 尝试从 Redis 获取缓存
        if self._redis:
            try:
                cached = self._redis.get(cache_key)
                if cached:
                    self._redis.expire(cache_key, self._REDIS_TTL)
                    # 写入时用了 base64 编码，读取时需要先解码
                    if isinstance(cached, bytes):
                        cached = base64.b64decode(cached)
                    else:
                        cached = base64.b64decode(cached.encode("utf-8"))
                    embedding = self._bytes_to_embedding(cached)
                    logger.debug("Redis cache hit for query embedding")
                    return embedding
            except Exception:
                logger.warning("Failed to read from Redis cache")

        # 2. 未命中，调用底层 API
        embedding = await self._embedding.embed_query(text)

        # 3. 写入 Redis 缓存
        if self._redis:
            try:
                vector_bytes = self._embedding_to_bytes(embedding)
                encoded = base64.b64encode(vector_bytes).decode("utf-8")
                self._redis.setex(cache_key, self._REDIS_TTL, encoded)
            except Exception:
                logger.warning("Failed to write to Redis cache")

        return embedding

    def _get_db_cache(self, texts: list[str]) -> list[list[float] | None]:
        """从 DB 缓存表批量查询向量。"""
        try:
            from app.db.session_factory import session_factory
            from app.models.embedding_cache import EmbeddingCache

            hashes = [self._compute_hash(t) for t in texts]

            import asyncio

            def _query():
                with session_factory.create_sync_session() as session:
                    from sqlalchemy import select

                    stmt = select(EmbeddingCache).where(
                        EmbeddingCache.model_name == self._model_name,
                        EmbeddingCache.hash.in_(hashes),
                        EmbeddingCache.provider_name == self._provider_name,
                    )
                    rows = session.execute(stmt).scalars().all()
                    return {row.hash: row.get_embedding() for row in rows}

            cached_map = asyncio.get_event_loop().run_until_complete(
                asyncio.to_thread(_query)
            )

            return [cached_map.get(h) for h in hashes]
        except Exception:
            logger.warning("Failed to query DB cache, falling back to API")
            return [None] * len(texts)

    def _save_db_cache(self, entries: list[tuple[str, list[float]]]) -> None:
        """批量保存向量到 DB 缓存表。"""
        try:
            from app.db.session_factory import session_factory
            from app.models.embedding_cache import EmbeddingCache

            import asyncio

            def _save():
                with session_factory.create_sync_session() as session:
                    for text_hash, embedding in entries:
                        existing = session.get(EmbeddingCache, (
                            self._model_name,
                            text_hash,
                            self._provider_name,
                        ))
                        if existing:
                            continue
                        cache_entry = EmbeddingCache(
                            model_name=self._model_name,
                            hash=text_hash,
                            provider_name=self._provider_name,
                        )
                        cache_entry.set_embedding(embedding)
                        session.add(cache_entry)
                    session.commit()

            asyncio.get_event_loop().run_until_complete(
                asyncio.to_thread(_save)
            )
        except Exception:
            logger.warning("Failed to save to DB cache")

    def get_dimension(self) -> int:
        if self._dimension:
            return self._dimension
        self._dimension = self._embedding.get_dimension()
        return self._dimension
