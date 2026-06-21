"""PgVector 向量存储实现。"""

import json
import uuid

from sqlalchemy import text

from app.core.rag.entities.document import Document
from app.core.rag.vector_store.base import BaseVectorStore
from app.db.session_factory import session_factory
from app.libs.logging import get_logger

logger = get_logger("rag.vector_store")

# PgVector 表结构 DDL
_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table} (
    id VARCHAR(64) PRIMARY KEY,
    collection VARCHAR(100) NOT NULL,
    embedding vector({dimension}),
    content TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_{table}_collection ON {table}(collection);
CREATE INDEX IF NOT EXISTS idx_{table}_embedding ON {table} USING ivfflat(embedding vector_cosine_ops) WITH (lists = 100);
"""


class PgVectorStore(BaseVectorStore):
    """基于 PostgreSQL + pgvector 的向量存储。"""

    def __init__(
        self,
        collection_name: str,
        dimension: int = 1536,
    ):
        super().__init__(collection_name)
        self.dimension = dimension
        self.table_name = f"rag_vectors_{collection_name.lower().replace('-', '_')}"

    async def _ensure_table(self) -> None:
        """确保向量表存在（逐条执行 SQL，asyncpg 不支持多语句）。"""
        table = self.table_name
        dimension = self.dimension
        stmts = [
            f"CREATE TABLE IF NOT EXISTS {table} ("
            f"id VARCHAR(64) PRIMARY KEY, "
            f"collection VARCHAR(100) NOT NULL, "
            f"embedding vector({dimension}), "
            f"content TEXT NOT NULL, "
            f"metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb, "
            f"created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()"
            f")",
            f"CREATE INDEX IF NOT EXISTS idx_{table}_collection ON {table}(collection)",
        ]
        async with session_factory.create_session() as session:
            for sql in stmts:
                await session.execute(text(sql))
            await session.commit()

    async def create(self, documents: list[Document], embeddings: list[list[float]]) -> list[str]:
        """创建向量集合。"""
        await self._ensure_table()
        return await self.add_texts(documents, embeddings)

    async def add_texts(self, documents: list[Document], embeddings: list[list[float]]) -> list[str]:
        """添加向量文本。"""
        await self._ensure_table()

        doc_ids = []
        async with session_factory.create_session() as session:
            for doc, embedding in zip(documents, embeddings):
                doc_id = doc.metadata.get("doc_id", str(uuid.uuid4()))
                doc_ids.append(doc_id)

                await session.execute(
                    text(
                        f"""
                        INSERT INTO {self.table_name} (id, collection, embedding, content, metadata)
                        VALUES (:id, :collection, CAST(:embedding AS vector), :content, :metadata)
                        ON CONFLICT (id) DO UPDATE SET
                            content = EXCLUDED.content,
                            metadata = EXCLUDED.metadata,
                            embedding = EXCLUDED.embedding
                        """
                    ),
                    {
                        "id": doc_id,
                        "collection": self.collection_name,
                        "embedding": str(embedding),
                        "content": doc.page_content,
                        "metadata": json.dumps(doc.metadata),
                    },
                )
            await session.commit()

        logger.info("Added %d vectors to %s", len(doc_ids), self.collection_name)
        return doc_ids

    async def search_by_vector(
        self,
        query_vector: list[float],
        top_k: int = 5,
        score_threshold: float = 0.0,
    ) -> list[Document]:
        """按向量相似度搜索。

        余弦距离范围 [0, 2]，转换为相似度分数 [0, 1]：
        score = 1 - (distance / 2)
        """
        await self._ensure_table()

        async with session_factory.create_session() as session:
            result = await session.execute(
                text(
                    f"""
                    SELECT id, content, metadata,
                           1 - (embedding <=> CAST(:query_vector AS vector)) / 2 AS score
                    FROM {self.table_name}
                    WHERE collection = :collection
                    ORDER BY embedding <=> CAST(:query_vector AS vector)
                    LIMIT :top_k
                    """
                ),
                {
                    "query_vector": str(query_vector),
                    "collection": self.collection_name,
                    "top_k": top_k,
                },
            )
            rows = result.fetchall()

        documents = []
        for row in rows:
            score = float(row.score)
            if score >= score_threshold:
                doc = Document(
                    page_content=row.content,
                    metadata={**(row.metadata or {}), "score": score, "vector_id": row.id},
                )
                documents.append(doc)

        return documents

    async def delete_by_ids(self, ids: list[str]) -> None:
        """按 ID 删除向量。"""
        if not ids:
            return

        async with session_factory.create_session() as session:
            await session.execute(
                text(
                    f"DELETE FROM {self.table_name} WHERE id = ANY(:ids) AND collection = :collection"
                ),
                {"ids": ids, "collection": self.collection_name},
            )
            await session.commit()

    async def delete_collection(self) -> None:
        """删除整个集合。"""
        async with session_factory.create_session() as session:
            await session.execute(
                text(f"DELETE FROM {self.table_name} WHERE collection = :collection"),
                {"collection": self.collection_name},
            )
            await session.commit()
