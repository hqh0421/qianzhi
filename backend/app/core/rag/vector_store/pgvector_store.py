"""PgVector 统一向量存储。

所有知识库共享同一张向量总表，通过 knowledge_base_id 隔离数据。
相比每张知识库一张独立表的方案，统一总表更利于全局管理和统计。
"""

import json
import re
import uuid

from sqlalchemy import text

from app.core.rag.entities.document import Document
from app.core.rag.vector_store.base import BaseVectorStore
from app.db.session_factory import session_factory
from app.libs.logging import get_logger

logger = get_logger("rag.vector_store")

# 统一向量总表名
UNIFIED_TABLE = "rag_vectors"


# 元数据字段名会被原样拼进 SQL(JSONB 键查找),必须白名单校验防注入。
# 见 2026-08-27 安全审计: security-tests/v1/poc3_sql_metadata_filter.py。
_METADATA_FIELD_PATTERN = re.compile(r"^[A-Za-z0-9_.\-]{1,128}$")


def validate_metadata_field_name(field: str) -> None:
    if not isinstance(field, str) or not _METADATA_FIELD_PATTERN.fullmatch(field):
        raise ValueError(f"非法的元数据字段名: {str(field)[:64]!r}")


class PgVectorStore(BaseVectorStore):
    """基于 PostgreSQL + pgvector 的统一向量存储。

    所有知识库共享 rag_vectors 总表，通过 knowledge_base_id 字段隔离。
    collection_name 参数对应 knowledge_base_id。
    """

    def __init__(self, collection_name: str, dimension: int = 1536):
        super().__init__(collection_name)
        self.dimension = dimension
        self.table_name = UNIFIED_TABLE

    async def _ensure_extension(self) -> None:
        async with session_factory.create_session() as session:
            await session.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await session.commit()

    async def _get_existing_dimension(self) -> int | None:
        """查询现有表的向量维度。"""
        async with session_factory.create_session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT format_type(a.atttypid, a.atttypmod)
                    FROM pg_attribute a
                    JOIN pg_class c ON a.attrelid = c.oid
                    JOIN pg_namespace n ON c.relnamespace = n.oid
                    WHERE n.nspname = current_schema()
                      AND c.relname = :table_name
                      AND a.attname = 'embedding'
                      AND a.attnum > 0
                      AND NOT a.attisdropped
                    """
                ),
                {"table_name": self.table_name},
            )
            type_name = result.scalar_one_or_none()

        if not type_name:
            return None

        match = re.match(r"vector\((\d+)\)", str(type_name))
        return int(match.group(1)) if match else None

    async def _get_row_count(self) -> int:
        async with session_factory.create_session() as session:
            result = await session.execute(
                text(f"SELECT COUNT(*) FROM {self.table_name} WHERE knowledge_base_id = :kb_id"),
                {"kb_id": self.collection_name},
            )
            return int(result.scalar_one())

    async def _create_table(self) -> None:
        """创建统一向量总表（如果不存在）。"""
        stmts = [
            f"""
            CREATE TABLE IF NOT EXISTS {self.table_name} (
                id VARCHAR(64) PRIMARY KEY,
                knowledge_base_id VARCHAR(64) NOT NULL,
                embedding vector({self.dimension}),
                content TEXT NOT NULL,
                metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """,
            f"""
            CREATE INDEX IF NOT EXISTS idx_vectors_kb
            ON {self.table_name}(knowledge_base_id)
            """,
            f"""
            CREATE INDEX IF NOT EXISTS idx_vectors_kb_embedding
            ON {self.table_name} USING hnsw (embedding vector_cosine_ops)
            WHERE knowledge_base_id IS NOT NULL
            """,
        ]
        async with session_factory.create_session() as session:
            for sql in stmts:
                await session.execute(text(sql))
            await session.commit()

        logger.info("Unified vector table %s created", self.table_name)

    async def _recreate_table(self, dimension: int) -> None:
        """重建表（仅在空表且维度不一致时执行）。"""
        async with session_factory.create_session() as session:
            await session.execute(text(f"DROP TABLE IF EXISTS {self.table_name}"))
            await session.commit()
        self.dimension = dimension
        await self._create_table()

    async def _ensure_table(self, dimension_override: int | None = None) -> None:
        """确保表和索引存在，维度兼容。"""
        await self._ensure_extension()
        if dimension_override is not None:
            self.dimension = dimension_override

        existing_dimension = await self._get_existing_dimension()
        if existing_dimension is None:
            await self._create_table()
            return

        if existing_dimension == self.dimension:
            return

        # 仅当表为空时才允许变更维度
        async with session_factory.create_session() as session:
            result = await session.execute(text(f"SELECT COUNT(*) FROM {self.table_name}"))
            row_count = int(result.scalar_one())

        if row_count == 0:
            logger.warning(
                "Recreating empty vector table %s with dimension %d (was %d)",
                self.table_name,
                self.dimension,
                existing_dimension,
            )
            await self._recreate_table(self.dimension)
            return

        raise ValueError(
            f"Vector table {self.table_name} dimension mismatch: existing={existing_dimension}, requested={self.dimension}"
        )

    async def create(self, documents: list[Document], embeddings: list[list[float]]) -> list[str]:
        """批量创建向量。"""
        dimension = len(embeddings[0]) if embeddings else self.dimension
        await self._ensure_table(dimension_override=dimension)
        return await self.add_texts(documents, embeddings)

    async def add_texts(self, documents: list[Document], embeddings: list[list[float]]) -> list[str]:
        """批量添加文本向量到总表。"""
        dimension = len(embeddings[0]) if embeddings else self.dimension
        await self._ensure_table(dimension_override=dimension)

        doc_ids = []
        async with session_factory.create_session() as session:
            for doc, embedding in zip(documents, embeddings):
                doc_id = doc.metadata.get("doc_id", str(uuid.uuid4()))
                doc_ids.append(doc_id)

                await session.execute(
                    text(
                        f"""
                        INSERT INTO {self.table_name}
                            (id, knowledge_base_id, embedding, content, metadata)
                        VALUES
                            (:id, :kb_id, CAST(:embedding AS vector), :content, :metadata)
                        ON CONFLICT (id) DO UPDATE SET
                            content = EXCLUDED.content,
                            metadata = EXCLUDED.metadata,
                            embedding = EXCLUDED.embedding
                        """
                    ),
                    {
                        "id": doc_id,
                        "kb_id": self.collection_name,
                        "embedding": str(embedding),
                        "content": doc.page_content,
                        "metadata": json.dumps(doc.metadata),
                    },
                )
            await session.commit()

        logger.info("Added %d vectors to knowledge base %s", len(doc_ids), self.collection_name)
        return doc_ids

    async def search_by_vector(
        self,
        query_vector: list[float],
        top_k: int = 5,
        score_threshold: float = 0.0,
        metadata_filter: dict | None = None,
    ) -> list[Document]:
        """按向量相似度搜索。

        Args:
            query_vector: 查询向量
            top_k: 返回结果数量
            score_threshold: 分数阈值
            metadata_filter: 元数据过滤条件，格式：
                {"and": [{"field": "source", "op": "eq", "value": "doc1"}]}
                或 {"or": [...]}

        Returns:
            匹配的文档列表
        """
        dimension = len(query_vector) if query_vector else self.dimension
        await self._ensure_table(dimension_override=dimension)

        where_clause = "WHERE knowledge_base_id = :kb_id"
        params: dict = {"query_vector": str(query_vector), "kb_id": self.collection_name, "top_k": top_k}

        # 构建元数据过滤 SQL
        if metadata_filter:
            filter_sql = self._build_metadata_filter_sql(metadata_filter, params)
            if filter_sql:
                where_clause += f" AND {filter_sql}"

        async with session_factory.create_session() as session:
            result = await session.execute(
                text(
                    f"""
                    SELECT id, content, metadata,
                           1 - (embedding <=> CAST(:query_vector AS vector)) / 2 AS score
                    FROM {self.table_name}
                    {where_clause}
                    ORDER BY embedding <=> CAST(:query_vector AS vector)
                    LIMIT :top_k
                    """
                ),
                params,
            )
            rows = result.fetchall()

        documents = []
        for row in rows:
            score = float(row.score)
            if score >= score_threshold:
                documents.append(
                    Document(
                        page_content=row.content,
                        metadata={**(row.metadata or {}), "score": score, "vector_id": row.id},
                    )
                )

        return documents

    @staticmethod
    def _build_metadata_filter_sql(metadata_filter: dict, params: dict) -> str | None:
        """构建元数据过滤 SQL 条件。

        支持的操作符：
        - eq: 等于 (metadata->>'field' = 'value')
        - ne: 不等于
        - in: 包含在列表中
        - not_in: 不包含在列表中
        - contains: JSONB 包含
        - gt/lt/gte/lte: 数值比较
        """
        logical_op = "AND"
        conditions = []

        if "and" in metadata_filter:
            logical_op = "AND"
            conditions = metadata_filter["and"]
        elif "or" in metadata_filter:
            logical_op = "OR"
            conditions = metadata_filter["or"]
        else:
            return None

        if not conditions:
            return None

        sql_parts = []
        for i, cond in enumerate(conditions):
            field = cond.get("field", "")
            op = cond.get("op", "eq")
            value = cond.get("value")

            validate_metadata_field_name(field)

            param_name = f"meta_{i}"

            if op == "eq":
                sql_parts.append(f"metadata->>'{field}' = :{param_name}")
                params[param_name] = str(value)
            elif op == "ne":
                sql_parts.append(f"(metadata->>'{field}' IS NULL OR metadata->>'{field}' != :{param_name})")
                params[param_name] = str(value)
            elif op == "in":
                params[param_name] = [str(v) for v in value]
                sql_parts.append(f"metadata->>'{field}' = ANY(:{param_name})")
            elif op == "not_in":
                params[param_name] = [str(v) for v in value]
                sql_parts.append(f"(metadata->>'{field}' IS NULL OR metadata->>'{field}' != ALL(:{param_name}))")
            elif op == "contains":
                params[param_name] = json.dumps({field: value})
                sql_parts.append(f"metadata @> :{param_name}")
            elif op in ("gt", "lt", "gte", "lte"):
                op_map = {"gt": ">", "lt": "<", "gte": ">=", "lte": "<="}
                sql_parts.append(f"(metadata->>'{field}')::float {op_map[op]} :{param_name}")
                params[param_name] = float(value)

        if not sql_parts:
            return None

        return f"({f' {logical_op} '.join(sql_parts)})"

    async def delete_by_ids(self, ids: list[str]) -> None:
        """按 ID 删除向量（同时校验 knowledge_base_id）。"""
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
        """删除指定知识库的所有向量。"""
        async with session_factory.create_session() as session:
            await session.execute(
                text(f"DELETE FROM {self.table_name} WHERE knowledge_base_id = :kb_id"),
                {"kb_id": self.collection_name},
            )
            await session.commit()

    async def drop_table(self) -> None:
        """删除整个向量总表（谨慎使用，会删除所有知识库的向量数据）。"""
        async with session_factory.create_session() as session:
            await session.execute(text(f"DROP TABLE IF EXISTS {self.table_name}"))
            await session.commit()
