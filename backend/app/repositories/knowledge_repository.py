"""知识库 Repository 层。"""

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.file_system.visibility import is_visible, visible_condition
from app.libs.logging import get_logger
from app.models.knowledge import DocumentSegment, KnowledgeBase, KnowledgeDocument, KnowledgeProcessRule

logger = get_logger("repo.knowledge")


class KnowledgeRepository:
    """知识库数据访问层。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ── KnowledgeBase ──────────────────────────────────────────────────

    async def create_kb(self, kb: KnowledgeBase) -> KnowledgeBase:
        self.session.add(kb)
        await self.session.flush()
        return kb

    async def get_kb(
        self,
        kb_id: str,
        workspace_id: str,
        *,
        actor_user_id: str | None = None,
        actor_is_owner_admin: bool = False,
    ) -> KnowledgeBase | None:
        """获取知识库记录。

        04/FR-1：提供 actor 时应用可见集合；personal 知识库对非创建者非管理员
        返回 None（与"不存在"一致）。
        """
        stmt = select(KnowledgeBase).where(
            KnowledgeBase.id == kb_id,
            KnowledgeBase.workspace_id == workspace_id,
        )
        result = await self.session.execute(stmt)
        kb = result.scalar_one_or_none()
        if kb is None:
            return None
        if actor_user_id and not is_visible(kb, user_id=actor_user_id, admin_level=actor_is_owner_admin):
            # 05/FR-4：越权探测留审计（不含库名/内容）；响应侧统一按不存在处理。
            try:
                from app.services.identity_service import append_audit_log

                await append_audit_log(
                    self.session,
                    workspace_id=kb.workspace_id,
                    actor_id=actor_user_id,
                    action="access.denied",
                    resource_type="knowledge_base",
                    resource_id=kb_id,
                    metadata={"reason": "scope", "resource_scope": kb.resource_scope},
                )
                await self.session.flush()
            except Exception:
                pass
            return None
        return kb

    async def list_kbs(
        self,
        workspace_id: str,
        page: int = 1,
        page_size: int = 20,
        *,
        actor_user_id: str | None = None,
        actor_is_owner_admin: bool = False,
    ) -> tuple[list[dict], int]:
        """列出知识库，包含文档数量。

        04/FR-1：提供 actor 时按可见集合过滤（team 全部 + 自己的 personal；
        管理员另可读成员 personal）。

        Returns:
            (items, total) 其中 items 为 dict 列表，包含 kb 对象和 document_count
        """
        offset = (page - 1) * page_size

        count_stmt = select(func.count()).select_from(KnowledgeBase).where(
            KnowledgeBase.workspace_id == workspace_id,
        )
        if actor_user_id:
            count_stmt = count_stmt.where(
                visible_condition(
                    KnowledgeBase,
                    user_id=actor_user_id,
                    admin_level=actor_is_owner_admin,
                )
            )
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        # 使用子查询统计每个知识库的文档数量
        doc_count_subq = (
            select(
                KnowledgeDocument.knowledge_base_id,
                func.count(KnowledgeDocument.id).label("doc_count"),
            )
            .where(KnowledgeDocument.workspace_id == workspace_id)
            .group_by(KnowledgeDocument.knowledge_base_id)
            .subquery()
        )

        list_stmt = (
            select(KnowledgeBase, doc_count_subq.c.doc_count.label("document_count"))
            .outerjoin(doc_count_subq, KnowledgeBase.id == doc_count_subq.c.knowledge_base_id)
            .where(KnowledgeBase.workspace_id == workspace_id)
            .order_by(KnowledgeBase.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        if actor_user_id:
            list_stmt = list_stmt.where(
                visible_condition(
                    KnowledgeBase,
                    user_id=actor_user_id,
                    admin_level=actor_is_owner_admin,
                )
            )
        result = await self.session.execute(list_stmt)
        rows = result.all()

        items = [
            {"kb": row[0], "document_count": row[1] or 0}
            for row in rows
        ]

        return items, total

    async def update_kb(self, kb_id: str, workspace_id: str, **kwargs) -> KnowledgeBase | None:
        kb = await self.get_kb(kb_id, workspace_id)
        if not kb:
            return None
        for key, value in kwargs.items():
            if hasattr(kb, key):
                setattr(kb, key, value)
        await self.session.flush()
        return kb

    async def delete_kb(self, kb_id: str, workspace_id: str) -> bool:
        kb = await self.get_kb(kb_id, workspace_id)
        if not kb:
            return False
        await self.session.delete(kb)
        await self.session.flush()
        return True

    # ── KnowledgeProcessRule ───────────────────────────────────────────

    async def get_process_rule(self, kb_id: str, workspace_id: str) -> KnowledgeProcessRule | None:
        stmt = select(KnowledgeProcessRule).where(
            KnowledgeProcessRule.knowledge_base_id == kb_id,
            KnowledgeProcessRule.workspace_id == workspace_id,
        ).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    # ── KnowledgeDocument ──────────────────────────────────────────────

    async def create_document(self, doc: KnowledgeDocument) -> KnowledgeDocument:
        self.session.add(doc)
        await self.session.flush()
        return doc

    async def get_document(self, doc_id: str, workspace_id: str) -> KnowledgeDocument | None:
        stmt = select(KnowledgeDocument).where(
            KnowledgeDocument.id == doc_id,
            KnowledgeDocument.workspace_id == workspace_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_document_hit_counts(
        self, doc_ids: list[str], workspace_id: str
    ) -> dict[str, int]:
        """批量查询文档的 segment hit_count 总和。

        Returns:
            {doc_id: total_hit_count}
        """
        if not doc_ids:
            return {}

        stmt = (
            select(
                DocumentSegment.document_id,
                func.coalesce(func.sum(DocumentSegment.hit_count), 0).label("total_hit"),
            )
            .where(
                DocumentSegment.document_id.in_(doc_ids),
                DocumentSegment.workspace_id == workspace_id,
            )
            .group_by(DocumentSegment.document_id)
        )
        result = await self.session.execute(stmt)
        return {row.document_id: row.total_hit for row in result.fetchall()}

    async def list_documents(
        self,
        knowledge_base_id: str,
        workspace_id: str,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[KnowledgeDocument], int]:
        offset = (page - 1) * page_size

        count_stmt = select(func.count()).select_from(KnowledgeDocument).where(
            KnowledgeDocument.knowledge_base_id == knowledge_base_id,
            KnowledgeDocument.workspace_id == workspace_id,
        )
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        list_stmt = (
            select(KnowledgeDocument)
            .where(
                KnowledgeDocument.knowledge_base_id == knowledge_base_id,
                KnowledgeDocument.workspace_id == workspace_id,
            )
            .order_by(KnowledgeDocument.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        result = await self.session.execute(list_stmt)
        items = list(result.scalars().all())

        return items, total

    async def list_documents_by_kb(self, knowledge_base_id: str, workspace_id: str) -> list[KnowledgeDocument]:
        stmt = (
            select(KnowledgeDocument)
            .where(
                KnowledgeDocument.knowledge_base_id == knowledge_base_id,
                KnowledgeDocument.workspace_id == workspace_id,
            )
            .order_by(KnowledgeDocument.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def delete_document(self, doc_id: str, workspace_id: str) -> bool:
        doc = await self.get_document(doc_id, workspace_id)
        if not doc:
            return False
        await self.session.delete(doc)
        await self.session.flush()
        return True

    async def update_document_status(
        self, doc_id: str, workspace_id: str, status: str, error_message: str = ""
    ) -> bool:
        stmt = (
            update(KnowledgeDocument)
            .where(
                KnowledgeDocument.id == doc_id,
                KnowledgeDocument.workspace_id == workspace_id,
            )
            .values(status=status, error_message=error_message)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0

    # ── DocumentSegment ────────────────────────────────────────────────

    async def create_segment(self, segment: DocumentSegment) -> DocumentSegment:
        self.session.add(segment)
        await self.session.flush()
        return segment

    async def list_segments(
        self,
        document_id: str,
        workspace_id: str,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[DocumentSegment], int]:
        offset = (page - 1) * page_size

        count_stmt = select(func.count()).select_from(DocumentSegment).where(
            DocumentSegment.document_id == document_id,
            DocumentSegment.workspace_id == workspace_id,
        )
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        list_stmt = (
            select(DocumentSegment)
            .where(
                DocumentSegment.document_id == document_id,
                DocumentSegment.workspace_id == workspace_id,
            )
            .order_by(DocumentSegment.position)
            .offset(offset)
            .limit(page_size)
        )
        result = await self.session.execute(list_stmt)
        items = list(result.scalars().all())

        return items, total

    async def get_segment(self, segment_id: str, workspace_id: str) -> DocumentSegment | None:
        """获取单个分段。"""
        stmt = select(DocumentSegment).where(
            DocumentSegment.id == segment_id,
            DocumentSegment.workspace_id == workspace_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_segment_enabled(self, segment_id: str, workspace_id: str, enabled: bool) -> bool:
        stmt = (
            update(DocumentSegment)
            .where(
                DocumentSegment.id == segment_id,
                DocumentSegment.workspace_id == workspace_id,
            )
            .values(enabled=enabled)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0

    async def list_segment_vector_ids(self, document_id: str, workspace_id: str) -> list[str]:
        stmt = (
            select(DocumentSegment.vector_id)
            .where(
                DocumentSegment.document_id == document_id,
                DocumentSegment.workspace_id == workspace_id,
                DocumentSegment.vector_id != "",
            )
        )
        result = await self.session.execute(stmt)
        return [value for value in result.scalars().all() if value]

    async def delete_segments_by_document(self, document_id: str, workspace_id: str) -> int:
        stmt = delete(DocumentSegment).where(
            DocumentSegment.document_id == document_id,
            DocumentSegment.workspace_id == workspace_id,
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount or 0

    async def list_segment_vector_ids_by_kb(self, knowledge_base_id: str, workspace_id: str) -> list[str]:
        stmt = (
            select(DocumentSegment.vector_id)
            .where(
                DocumentSegment.knowledge_base_id == knowledge_base_id,
                DocumentSegment.workspace_id == workspace_id,
                DocumentSegment.vector_id != "",
            )
        )
        result = await self.session.execute(stmt)
        return [value for value in result.scalars().all() if value]

    async def delete_segments_by_kb(self, knowledge_base_id: str, workspace_id: str) -> int:
        stmt = delete(DocumentSegment).where(
            DocumentSegment.knowledge_base_id == knowledge_base_id,
            DocumentSegment.workspace_id == workspace_id,
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount or 0

    async def list_segments_by_kb(
        self,
        knowledge_base_id: str,
        workspace_id: str,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[DocumentSegment], int]:
        """按知识库列出所有片段。"""
        offset = (page - 1) * page_size

        count_stmt = select(func.count()).select_from(DocumentSegment).where(
            DocumentSegment.knowledge_base_id == knowledge_base_id,
            DocumentSegment.workspace_id == workspace_id,
        )
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        list_stmt = (
            select(DocumentSegment)
            .where(
                DocumentSegment.knowledge_base_id == knowledge_base_id,
                DocumentSegment.workspace_id == workspace_id,
            )
            .order_by(DocumentSegment.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        result = await self.session.execute(list_stmt)
        items = list(result.scalars().all())

        return items, total

    async def get_kb_statistics(self, knowledge_base_id: str, workspace_id: str) -> dict:
        """获取知识库统计信息。

        Returns:
            包含 document_count, completed_document_count, segment_count,
            total_token_count, total_word_count 的字典
        """
        # 文档统计
        doc_count_stmt = select(func.count()).select_from(KnowledgeDocument).where(
            KnowledgeDocument.knowledge_base_id == knowledge_base_id,
            KnowledgeDocument.workspace_id == workspace_id,
        )
        doc_count_result = await self.session.execute(doc_count_stmt)
        document_count = doc_count_result.scalar() or 0

        # 已完成文档统计
        completed_doc_stmt = select(func.count()).select_from(KnowledgeDocument).where(
            KnowledgeDocument.knowledge_base_id == knowledge_base_id,
            KnowledgeDocument.workspace_id == workspace_id,
            KnowledgeDocument.status == "completed",
        )
        completed_doc_result = await self.session.execute(completed_doc_stmt)
        completed_document_count = completed_doc_result.scalar() or 0

        # 片段统计（通过 document 关联）
        seg_count_stmt = (
            select(func.count())
            .select_from(DocumentSegment)
            .join(KnowledgeDocument, DocumentSegment.document_id == KnowledgeDocument.id)
            .where(
                DocumentSegment.knowledge_base_id == knowledge_base_id,
                KnowledgeDocument.workspace_id == workspace_id,
            )
        )
        seg_count_result = await self.session.execute(seg_count_stmt)
        segment_count = seg_count_result.scalar() or 0

        # token 统计
        token_stmt = (
            select(func.coalesce(func.sum(DocumentSegment.token_count), 0))
            .join(KnowledgeDocument, DocumentSegment.document_id == KnowledgeDocument.id)
            .where(
                DocumentSegment.knowledge_base_id == knowledge_base_id,
                KnowledgeDocument.workspace_id == workspace_id,
            )
        )
        token_result = await self.session.execute(token_stmt)
        total_token_count = int(token_result.scalar() or 0)

        # 字数统计（使用文档表的 word_count）
        word_stmt = (
            select(func.coalesce(func.sum(KnowledgeDocument.word_count), 0))
            .where(
                KnowledgeDocument.knowledge_base_id == knowledge_base_id,
                KnowledgeDocument.workspace_id == workspace_id,
            )
        )
        word_result = await self.session.execute(word_stmt)
        total_word_count = int(word_result.scalar() or 0)

        return {
            "document_count": document_count,
            "completed_document_count": completed_document_count,
            "segment_count": segment_count,
            "total_token_count": total_token_count,
            "total_word_count": total_word_count,
        }

    async def list_query_logs(
        self,
        knowledge_base_id: str,
        workspace_id: str,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list, int]:
        """列出知识库的查询日志。"""
        from app.models.knowledge import KnowledgeQuery

        offset = (page - 1) * page_size

        # 总数
        count_stmt = (
            select(func.count())
            .select_from(KnowledgeQuery)
            .where(
                KnowledgeQuery.knowledge_base_id == knowledge_base_id,
                KnowledgeQuery.workspace_id == workspace_id,
            )
        )
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        # 列表
        list_stmt = (
            select(KnowledgeQuery)
            .where(
                KnowledgeQuery.knowledge_base_id == knowledge_base_id,
                KnowledgeQuery.workspace_id == workspace_id,
            )
            .order_by(KnowledgeQuery.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        result = await self.session.execute(list_stmt)
        items = list(result.scalars().all())

        return items, total

    async def get_query_statistics(self, knowledge_base_id: str, workspace_id: str) -> dict:
        """获取知识库查询统计信息。

        Returns:
            包含 total_queries, avg_hit_count, top_queries, queries_by_source 的字典
        """
        from app.models.knowledge import KnowledgeQuery

        # 总查询次数
        total_stmt = select(func.count()).select_from(KnowledgeQuery).where(
            KnowledgeQuery.knowledge_base_id == knowledge_base_id,
            KnowledgeQuery.workspace_id == workspace_id,
        )
        total_result = await self.session.execute(total_stmt)
        total_queries = total_result.scalar() or 0

        # 平均命中数
        avg_hit_stmt = select(func.avg(func.jsonb_array_length(KnowledgeQuery.hit_results))).where(
            KnowledgeQuery.knowledge_base_id == knowledge_base_id,
            KnowledgeQuery.workspace_id == workspace_id,
        )
        avg_hit_result = await self.session.execute(avg_hit_stmt)
        avg_hit_count = float((avg_hit_result.scalar() or 0))

        # 按来源统计
        source_stmt = (
            select(KnowledgeQuery.source, func.count().label("count"))
            .where(
                KnowledgeQuery.knowledge_base_id == knowledge_base_id,
                KnowledgeQuery.workspace_id == workspace_id,
            )
            .group_by(KnowledgeQuery.source)
        )
        source_result = await self.session.execute(source_stmt)
        queries_by_source = {row[0]: row[1] for row in source_result.all()}

        # 热门查询：归并输入框带来的换行、制表符和多余空格。
        normalized_content = func.btrim(
            func.regexp_replace(KnowledgeQuery.content, r"\s+", " ", "g")
        )
        top_stmt = (
            select(normalized_content.label("content"), func.count().label("count"))
            .where(
                KnowledgeQuery.knowledge_base_id == knowledge_base_id,
                KnowledgeQuery.workspace_id == workspace_id,
            )
            .group_by(normalized_content)
            .order_by(func.count().desc())
            .limit(10)
        )
        top_result = await self.session.execute(top_stmt)
        top_queries = [{"query": row[0], "count": row[1]} for row in top_result.all()]

        return {
            "total_queries": total_queries,
            "avg_hit_count": round(avg_hit_count, 2),
            "queries_by_source": queries_by_source,
            "top_queries": top_queries,
        }
