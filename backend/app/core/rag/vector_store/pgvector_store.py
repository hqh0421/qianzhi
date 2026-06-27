"""PgVector vector store implementation."""

import json
import re
import uuid

from sqlalchemy import text

from app.core.rag.entities.document import Document
from app.core.rag.vector_store.base import BaseVectorStore
from app.db.session_factory import session_factory
from app.libs.logging import get_logger

logger = get_logger("rag.vector_store")


class PgVectorStore(BaseVectorStore):
    """Vector store backed by PostgreSQL + pgvector."""

    def __init__(self, collection_name: str, dimension: int = 1536):
        super().__init__(collection_name)
        self.dimension = dimension
        self.table_name = f"rag_vectors_{collection_name.lower().replace('-', '_')}"

    async def _ensure_extension(self) -> None:
        async with session_factory.create_session() as session:
            await session.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await session.commit()

    async def _get_existing_dimension(self) -> int | None:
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
            result = await session.execute(text(f"SELECT COUNT(*) FROM {self.table_name}"))
            return int(result.scalar_one())

    async def _create_table(self) -> None:
        stmts = [
            f"CREATE TABLE IF NOT EXISTS {self.table_name} ("
            f"id VARCHAR(64) PRIMARY KEY, "
            f"collection VARCHAR(100) NOT NULL, "
            f"embedding vector({self.dimension}), "
            f"content TEXT NOT NULL, "
            f"metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb, "
            f"created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()"
            f")",
            f"CREATE INDEX IF NOT EXISTS idx_{self.table_name}_collection ON {self.table_name}(collection)",
        ]
        async with session_factory.create_session() as session:
            for sql in stmts:
                await session.execute(text(sql))
            await session.commit()

    async def _recreate_table(self, dimension: int) -> None:
        async with session_factory.create_session() as session:
            await session.execute(text(f"DROP TABLE IF EXISTS {self.table_name}"))
            await session.commit()
        self.dimension = dimension
        await self._create_table()

    async def _ensure_table(self, dimension_override: int | None = None) -> None:
        await self._ensure_extension()
        if dimension_override is not None:
            self.dimension = dimension_override

        existing_dimension = await self._get_existing_dimension()
        if existing_dimension is None:
            await self._create_table()
            return

        if existing_dimension == self.dimension:
            return

        row_count = await self._get_row_count()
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
        dimension = len(embeddings[0]) if embeddings else self.dimension
        await self._ensure_table(dimension_override=dimension)
        return await self.add_texts(documents, embeddings)

    async def add_texts(self, documents: list[Document], embeddings: list[list[float]]) -> list[str]:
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

        where_clause = "WHERE collection = :collection"
        params: dict = {"query_vector": str(query_vector), "collection": self.collection_name, "top_k": top_k}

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

            param_name = f"meta_{i}"

            if op == "eq":
                sql_parts.append(f"metadata->>'{field}' = :{param_name}")
                params[param_name] = str(value)
            elif op == "ne":
                sql_parts.append(f"(metadata->>'{field}' IS NULL OR metadata->>'{field}' != :{param_name})")
                params[param_name] = str(value)
            elif op == "in":
                # value 应该是列表
                params[param_name] = [str(v) for v in value]
                sql_parts.append(f"metadata->>'{field}' = ANY(:{param_name})")
            elif op == "not_in":
                params[param_name] = [str(v) for v in value]
                sql_parts.append(f"(metadata->>'{field}' IS NULL OR metadata->>'{field}' != ALL(:{param_name}))")
            elif op == "contains":
                # JSONB 包含操作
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
        if not ids:
            return

        async with session_factory.create_session() as session:
            await session.execute(
                text(f"DELETE FROM {self.table_name} WHERE id = ANY(:ids) AND collection = :collection"),
                {"ids": ids, "collection": self.collection_name},
            )
            await session.commit()

    async def delete_collection(self) -> None:
        async with session_factory.create_session() as session:
            await session.execute(text(f"DELETE FROM {self.table_name} WHERE collection = :collection"), {"collection": self.collection_name})
            await session.commit()

    async def drop_table(self) -> None:
        async with session_factory.create_session() as session:
            await session.execute(text(f"DROP TABLE IF EXISTS {self.table_name}"))
            await session.commit()
