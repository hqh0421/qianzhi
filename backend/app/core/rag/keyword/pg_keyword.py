"""PostgreSQL 统一关键词索引存储。

所有知识库共享同一张关键词总表，通过 knowledge_base_id 隔离数据。
使用 PostgreSQL tsvector/tsquery 实现全文检索。
"""

import json
import uuid

from sqlalchemy import text

from app.core.rag.entities.document import Document
from app.core.rag.keyword.base import BaseKeywordStore
from app.db.session_factory import session_factory
from app.libs.logging import get_logger

logger = get_logger("rag.keyword")

# 统一关键词总表名
UNIFIED_KEYWORD_TABLE = "rag_keywords"


class PgKeywordStore(BaseKeywordStore):
    """基于 PostgreSQL 全文检索的统一关键词存储。

    所有知识库共享 rag_keywords 总表，通过 knowledge_base_id 字段隔离。
    collection_name 参数对应 knowledge_base_id。
    """

    def __init__(self, collection_name: str, language: str = "simple"):
        super().__init__(collection_name)
        self.language = language
        self.table_name = UNIFIED_KEYWORD_TABLE

    async def _ensure_table(self) -> None:
        """确保统一关键词总表存在。"""
        stmts = [
            f"""
            CREATE TABLE IF NOT EXISTS {self.table_name} (
                id VARCHAR(64) PRIMARY KEY,
                knowledge_base_id VARCHAR(64) NOT NULL,
                content TEXT NOT NULL,
                tsv tsvector,
                metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """,
            f"""
            CREATE INDEX IF NOT EXISTS idx_keywords_kb
            ON {self.table_name}(knowledge_base_id)
            """,
            f"""
            CREATE INDEX IF NOT EXISTS idx_keywords_tsv
            ON {self.table_name} USING GIN(tsv)
            """,
        ]
        async with session_factory.create_session() as session:
            for sql in stmts:
                await session.execute(text(sql))
            await session.commit()

    async def add_texts(self, documents: list[Document]) -> list[str]:
        """添加文本到统一关键词索引。"""
        await self._ensure_table()

        doc_ids = []
        async with session_factory.create_session() as session:
            for doc in documents:
                doc_id = doc.metadata.get("doc_id", str(uuid.uuid4()))
                doc_ids.append(doc_id)

                await session.execute(
                    text(
                        f"""
                        INSERT INTO {self.table_name}
                            (id, knowledge_base_id, content, tsv, metadata)
                        VALUES
                            (:id, :kb_id, :content,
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
                        "kb_id": self.collection_name,
                        "content": doc.page_content,
                        "metadata": json.dumps(doc.metadata),
                    },
                )
            await session.commit()

        logger.info("Added %d keyword entries to knowledge base %s", len(doc_ids), self.collection_name)
        return doc_ids

    async def search(self, query: str, top_k: int = 5) -> list[Document]:
        """全文检索（仅限当前知识库）。"""
        await self._ensure_table()

        # 将查询转为 tsquery 格式：空格分隔的词用 AND 连接
        tsquery = " & ".join(query.split())

        async with session_factory.create_session() as session:
            result = await session.execute(
                text(
                    f"""
                    SELECT id, content, metadata,
                           ts_rank(tsv, to_tsquery('{self.language}', :tsquery)) AS score
                    FROM {self.table_name}
                    WHERE knowledge_base_id = :kb_id
                      AND tsv @@ to_tsquery('{self.language}', :tsquery)
                    ORDER BY ts_rank(tsv, to_tsquery('{self.language}', :tsquery)) DESC
                    LIMIT :top_k
                    """
                ),
                {
                    "tsquery": tsquery,
                    "kb_id": self.collection_name,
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
        """按 ID 删除（同时校验 knowledge_base_id）。"""
        if not ids:
            return

        async with session_factory.create_session() as session:
            await session.execute(
                text(
                    f"DELETE FROM {self.table_name}"
                    " WHERE id = ANY(:ids) AND knowledge_base_id = :kb_id"
                ),
                {"ids": ids, "kb_id": self.collection_name},
            )
            await session.commit()

    async def delete_collection(self) -> None:
        """删除指定知识库的所有关键词数据。"""
        async with session_factory.create_session() as session:
            await session.execute(
                text(f"DELETE FROM {self.table_name} WHERE knowledge_base_id = :kb_id"),
                {"kb_id": self.collection_name},
            )
            await session.commit()

    async def drop_table(self) -> None:
        """删除整个关键词总表（谨慎使用）。"""
        async with session_factory.create_session() as session:
            await session.execute(text(f"DROP TABLE IF EXISTS {self.table_name}"))
            await session.commit()
