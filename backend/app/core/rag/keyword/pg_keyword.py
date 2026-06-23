"""PostgreSQL 全文检索实现（基于 tsvector/tsquery）。"""

import json
import uuid

from sqlalchemy import text

from app.core.rag.entities.document import Document
from app.core.rag.keyword.base import BaseKeywordStore
from app.db.session_factory import session_factory
from app.libs.logging import get_logger

logger = get_logger("rag.keyword")

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table} (
    id VARCHAR(64) PRIMARY KEY,
    collection VARCHAR(100) NOT NULL,
    content TEXT NOT NULL,
    tsv tsvector,
    metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_{table}_collection ON {table}(collection);
CREATE INDEX IF NOT EXISTS idx_{table}_tsv ON {table} USING GIN(tsv);
"""


class PgKeywordStore(BaseKeywordStore):
    """基于 PostgreSQL 全文检索的关键词存储。"""

    def __init__(self, collection_name: str, language: str = "simple"):
        super().__init__(collection_name)
        self.language = language
        self.table_name = f"rag_keywords_{collection_name.lower().replace('-', '_')}"

    async def _ensure_table(self) -> None:
        """确保关键词表存在（逐条执行 SQL，asyncpg 不支持多语句）。"""
        table = self.table_name
        stmts = [
            f"CREATE TABLE IF NOT EXISTS {table} ("
            f"id VARCHAR(64) PRIMARY KEY, "
            f"collection VARCHAR(100) NOT NULL, "
            f"content TEXT NOT NULL, "
            f"tsv tsvector, "
            f"metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb, "
            f"created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()"
            f")",
            f"CREATE INDEX IF NOT EXISTS idx_{table}_collection ON {table}(collection)",
            f"CREATE INDEX IF NOT EXISTS idx_{table}_tsv ON {table} USING GIN(tsv)",
        ]
        async with session_factory.create_session() as session:
            for sql in stmts:
                await session.execute(text(sql))
            await session.commit()

    async def add_texts(self, documents: list[Document]) -> list[str]:
        """添加文本到关键词索引。"""
        await self._ensure_table()

        doc_ids = []
        async with session_factory.create_session() as session:
            for doc in documents:
                doc_id = doc.metadata.get("doc_id", str(uuid.uuid4()))
                doc_ids.append(doc_id)

                await session.execute(
                    text(
                        f"""
                        INSERT INTO {self.table_name} (id, collection, content, tsv, metadata)
                        VALUES (:id, :collection, :content,
                                to_tsvector('{self.language}', :content),
                                :metadata)
                        ON CONFLICT (id) DO UPDATE SET
                            content = EXCLUDED.content,
                            tsv = to_tsvector('{self.language}', EXCLUDED.content),
                            metadata = EXCLUDED.metadata
                        """
                    ),
                    {
                        "id": doc_id,
                        "collection": self.collection_name,
                        "content": doc.page_content,
                        "metadata": json.dumps(doc.metadata),
                    },
                )
            await session.commit()

        logger.info("Added %d keyword entries to %s", len(doc_ids), self.collection_name)
        return doc_ids

    async def search(self, query: str, top_k: int = 5) -> list[Document]:
        """全文检索。"""
        await self._ensure_table()

        # 将查询转换为 tsquery 格式
        tsquery = " & ".join(query.split())

        async with session_factory.create_session() as session:
            result = await session.execute(
                text(
                    f"""
                    SELECT id, content, metadata,
                           ts_rank(tsv, to_tsquery('{self.language}', :tsquery)) AS score
                    FROM {self.table_name}
                    WHERE collection = :collection
                      AND tsv @@ to_tsquery('{self.language}', :tsquery)
                    ORDER BY ts_rank(tsv, to_tsquery('{self.language}', :tsquery)) DESC
                    LIMIT :top_k
                    """
                ),
                {
                    "tsquery": tsquery,
                    "collection": self.collection_name,
                    "top_k": top_k,
                },
            )
            rows = result.fetchall()

        documents = []
        for row in rows:
            doc = Document(
                page_content=row.content,
                metadata={**(row.metadata or {}), "score": float(row.score), "keyword_id": row.id},
            )
            documents.append(doc)

        return documents

    async def delete_by_ids(self, ids: list[str]) -> None:
        """按 ID 删除。"""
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

    async def drop_table(self) -> None:
        """删除当前知识库对应的关键词表。"""
        async with session_factory.create_session() as session:
            await session.execute(text(f"DROP TABLE IF EXISTS {self.table_name}"))
            await session.commit()
