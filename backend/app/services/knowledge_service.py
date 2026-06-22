"""知识库 Service 层（协调 Repository + RAG 管线）。"""

import hashlib
import tempfile
from pathlib import Path
from typing import Any

from app.config import settings
from app.core.rag.embedding.openai_embedding import OpenAIEmbedding
from app.core.rag.entities.document import Document
from app.core.rag.entities.processing_config import ProcessingRule, SegmentationConfig
from app.core.rag.entities.retrieval_config import RetrievalConfig, RetrievalMethod
from app.core.rag.index_processor.paragraph_processor import ParagraphIndexProcessor
from app.core.rag.keyword.pg_keyword import PgKeywordStore
from app.core.rag.retrieval.retrieval_service import RetrievalService
from app.core.rag.vector_store.pgvector_store import PgVectorStore
from app.db.session_factory import session_factory
from app.models.knowledge import KnowledgeBase, KnowledgeDocument, DocumentSegment
from app.repositories.knowledge_repository import KnowledgeRepository
from app.services.model_service import ModelConfigService
from app.schemas.knowledge import (
    CreateKnowledgeBaseRequest,
    RetrieveRequest,
    RetrieveResponse,
    RetrieveResultItem,
)
from app.libs.logging import get_logger

logger = get_logger("service.knowledge")

# 默认处理规则
DEFAULT_PROCESSING_RULE = ProcessingRule(
    mode="automatic",
    segmentation=SegmentationConfig(
        separator="\n",
        max_tokens=500,
        chunk_overlap=50,
    ),
)


class KnowledgeService:
    """知识库业务逻辑。"""

    def __init__(self):
        self._embedding_cache: dict[str, OpenAIEmbedding] = {}

    async def _resolve_embedding_config(self, provider: str, model: str):
        async with session_factory.create_session() as session:
            service = ModelConfigService(session)
            resolved = await service.resolve_config(
                model_type="text-embedding",
                provider_id=provider or None,
                model=model or None,
            )
            await session.commit()
            return resolved

    async def _get_embedding(self, provider: str, model: str) -> OpenAIEmbedding:
        """获取或创建嵌入模型实例（缓存）。"""
        cache_key = f"{provider}:{model}"
        if cache_key not in self._embedding_cache:
            # 根据 provider 设置默认 base_url 和 api_key
            if provider == "ollama":
                base_url = "http://localhost:11434/v1"
                api_key = "ollama"
            else:
                base_url = settings.model_base_url if hasattr(settings, "model_base_url") else "https://api.openai.com/v1"
                api_key = settings.model_api_key if hasattr(settings, "model_api_key") else ""

            mc = None
            try:
                mc = await self._resolve_embedding_config(provider, model)
                if mc:
                    base_url = mc.base_url or base_url
                    api_key = mc.api_key or api_key
            except Exception:
                pass

            self._embedding_cache[cache_key] = OpenAIEmbedding(
                base_url=base_url,
                is_full_url=getattr(mc, "is_full_url", False),
                api_key=api_key,
                model=model,
            )
        return self._embedding_cache[cache_key]

    async def _build_rag_components(self, kb: KnowledgeBase):
        """构建 RAG 组件（向量存储、关键词存储、嵌入模型、处理器）。"""
        embedding = await self._get_embedding(kb.embedding_provider, kb.embedding_model)

        # 根据模型设置向量维度
        model_name = kb.embedding_model or ""
        if "large" in model_name:
            dimension = 3072
        elif "bge-m3" in model_name:
            dimension = 1024
        else:
            dimension = 1536

        vector_store = PgVectorStore(
            collection_name=kb.id,
            dimension=dimension,
        )
        keyword_store = PgKeywordStore(collection_name=kb.id)

        index_processor = ParagraphIndexProcessor(
            vector_store=vector_store,
            keyword_store=keyword_store,
            embedding=embedding,
        )

        retrieval_service = RetrievalService(
            vector_store=vector_store,
            keyword_store=keyword_store,
            embedding=embedding,
        )

        return embedding, vector_store, keyword_store, index_processor, retrieval_service

    # ── KnowledgeBase CRUD ─────────────────────────────────────────────

    async def create_kb(self, workspace_id: str, req: CreateKnowledgeBaseRequest) -> KnowledgeBase:
        """创建知识库。"""
        import uuid

        # 构建检索配置（含分段规则）
        retrieval_config = {}
        if req.processing_rule:
            retrieval_config["processing_rule"] = req.processing_rule

        embedding_provider = req.embedding_provider
        embedding_model = req.embedding_model
        resolved_embedding = await self._resolve_embedding_config(embedding_provider, embedding_model)
        if resolved_embedding:
            embedding_provider = resolved_embedding.provider_id
            embedding_model = resolved_embedding.model
        else:
            embedding_provider = embedding_provider or "openai"
            embedding_model = embedding_model or "text-embedding-3-small"

        kb = KnowledgeBase(
            id=str(uuid.uuid4()),
            workspace_id=workspace_id,
            name=req.name,
            description=req.description,
            embedding_model=embedding_model,
            embedding_provider=embedding_provider,
            indexing_technique=req.indexing_technique,
            retrieval_config=retrieval_config,
        )

        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            kb = await repo.create_kb(kb)
            await session.commit()

        logger.info("Created knowledge base: %s (%s)", kb.name, kb.id)
        return kb

    async def get_kb(self, kb_id: str, workspace_id: str) -> KnowledgeBase | None:
        """获取知识库详情。"""
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            return await repo.get_kb(kb_id, workspace_id)

    async def list_kbs(self, workspace_id: str, page: int = 1, page_size: int = 20) -> tuple[list, int]:
        """列出知识库。"""
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            items, total = await repo.list_kbs(workspace_id, page, page_size)
            return items, total

    async def update_kb(self, kb_id: str, workspace_id: str, **kwargs) -> KnowledgeBase | None:
        """更新知识库。"""
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            kb = await repo.update_kb(kb_id, workspace_id, **kwargs)
            await session.commit()
            return kb

    async def delete_kb(self, kb_id: str, workspace_id: str) -> bool:
        """删除知识库。"""
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            result = await repo.delete_kb(kb_id, workspace_id)
            await session.commit()

            if result:
                # 清理向量索引
                vector_store = PgVectorStore(collection_name=kb_id)
                try:
                    await vector_store.delete_collection()
                except Exception as e:
                    logger.warning("Failed to delete vector collection: %s", e)

            return result

    # ── Document Management ────────────────────────────────────────────

    async def upload_document(
        self,
        kb_id: str,
        workspace_id: str,
        file_path: str,
        file_name: str,
    ) -> KnowledgeDocument:
        """上传文件并触发索引。"""
        kb = await self.get_kb(kb_id, workspace_id)
        if not kb:
            raise ValueError(f"Knowledge base {kb_id} not found")

        import uuid

        doc = KnowledgeDocument(
            id=str(uuid.uuid4()),
            knowledge_base_id=kb_id,
            workspace_id=workspace_id,
            name=file_name,
            source_type="upload",
            status="pending",
        )

        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            doc = await repo.create_document(doc)
            await session.commit()

        # 触发异步索引（Celery 任务）
        try:
            from app.tasks.knowledge_tasks import index_document_task
            index_document_task.delay(
                knowledge_base_id=kb_id,
                document_id=doc.id,
                workspace_id=workspace_id,
                file_path=file_path,
                file_name=file_name,
                source_type="upload",
            )
        except Exception as e:
            # Celery 不可用时回退到同步索引
            logger.warning("Celery unavailable, falling back to sync indexing: %s", str(e))
            try:
                await self._index_document(kb, doc, file_path=file_path)
            except Exception as e2:
                logger.error("Failed to index document %s: %s", doc.id, str(e2))
                async with session_factory.create_session() as session:
                    repo = KnowledgeRepository(session)
                    await repo.update_document_status(doc.id, workspace_id, "error", str(e2))
                    await session.commit()

        return doc

    async def create_manual_document(
        self,
        kb_id: str,
        workspace_id: str,
        name: str,
        content: str,
    ) -> KnowledgeDocument:
        """手动创建文档并触发索引。"""
        kb = await self.get_kb(kb_id, workspace_id)
        if not kb:
            raise ValueError(f"Knowledge base {kb_id} not found")

        import uuid

        doc = KnowledgeDocument(
            id=str(uuid.uuid4()),
            knowledge_base_id=kb_id,
            workspace_id=workspace_id,
            name=name,
            content=content,
            source_type="manual",
            status="pending",
            word_count=len(content),
            token_count=len(content) // 2,  # 粗略估算
        )

        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            doc = await repo.create_document(doc)
            await session.commit()

        # 触发异步索引
        try:
            from app.tasks.knowledge_tasks import index_document_task
            index_document_task.delay(
                knowledge_base_id=kb_id,
                document_id=doc.id,
                workspace_id=workspace_id,
                content=content,
                file_name=name,
                source_type="manual",
            )
        except Exception as e:
            logger.warning("Celery unavailable, falling back to sync indexing: %s", str(e))
            try:
                await self._index_document(kb, doc, content=content)
            except Exception as e2:
                logger.error("Failed to index document %s: %s", doc.id, str(e2))
                async with session_factory.create_session() as session:
                    repo = KnowledgeRepository(session)
                    await repo.update_document_status(doc.id, workspace_id, "error", str(e2))
                    await session.commit()

        return doc

    async def delete_document(self, doc_id: str, workspace_id: str) -> bool:
        """删除文档。"""
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            result = await repo.delete_document(doc_id, workspace_id)
            await session.commit()
            return result

    async def list_documents(
        self,
        kb_id: str,
        workspace_id: str,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list, int]:
        """列出文档。"""
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            return await repo.list_documents(kb_id, workspace_id, page, page_size)

    async def list_segments(
        self,
        doc_id: str,
        workspace_id: str,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list, int]:
        """列出片段。"""
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            return await repo.list_segments(doc_id, workspace_id, page, page_size)

    async def update_segment_enabled(
        self,
        segment_id: str,
        workspace_id: str,
        enabled: bool,
    ) -> bool:
        """更新片段启用状态。"""
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            result = await repo.update_segment_enabled(segment_id, workspace_id, enabled)
            await session.commit()
            return result

    # ── Indexing ───────────────────────────────────────────────────────

    async def _index_document(
        self,
        kb: KnowledgeBase,
        doc: KnowledgeDocument,
        file_path: str | None = None,
        content: str | None = None,
    ) -> None:
        """索引文档内容。"""
        _, _, _, index_processor, _ = await self._build_rag_components(kb)

        # 1. 提取文档
        if file_path:
            documents = await index_processor.extract(file_path)
        elif content:
            documents = [Document(page_content=content, metadata={"source": doc.name})]
        else:
            raise ValueError("No file_path or content provided")

        # 2. 转换（清洗 + 切分）
        chunks = await index_processor.transform(documents, DEFAULT_PROCESSING_RULE)

        # 3. 加载到存储
        doc_ids = await index_processor.load(kb.id, chunks)

        # 4. 保存片段到数据库
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            for i, (chunk, vector_id) in enumerate(zip(chunks, doc_ids)):
                segment = DocumentSegment(
                    id=chunk.metadata.get("doc_id", ""),
                    knowledge_base_id=kb.id,
                    document_id=doc.id,
                    workspace_id=kb.workspace_id,
                    content=chunk.page_content,
                    token_count=len(chunk.page_content) // 2,
                    vector_id=vector_id,
                    position=i,
                )
                await repo.create_segment(segment)

            # 更新文档状态
            doc.content = "\n\n".join([d.page_content for d in documents])
            doc.word_count = len(doc.content)
            doc.token_count = doc.word_count // 2
            doc.status = "completed"
            await session.commit()

        logger.info("Indexed document %s into %d segments", doc.id, len(chunks))

    # ── Retrieval ──────────────────────────────────────────────────────

    async def retrieve(
        self,
        kb_id: str,
        workspace_id: str,
        req: RetrieveRequest,
    ) -> RetrieveResponse:
        """检索知识库。"""
        kb = await self.get_kb(kb_id, workspace_id)
        if not kb:
            raise ValueError(f"Knowledge base {kb_id} not found")

        _, _, _, _, retrieval_svc = await self._build_rag_components(kb)

        config = RetrievalConfig(
            search_method=RetrievalMethod(req.search_method),
            top_k=req.top_k,
            score_threshold=req.score_threshold,
            score_threshold_enabled=req.score_threshold_enabled,
        )

        documents = await retrieval_svc.retrieve(req.query, config)

        # 转换为响应格式
        results = []
        for doc in documents:
            results.append(RetrieveResultItem(
                content=doc.page_content,
                score=doc.metadata.get("score", 0.0),
                document_id=doc.metadata.get("document_id", ""),
                document_name=doc.metadata.get("source", ""),
                metadata=doc.metadata,
            ))

        return RetrieveResponse(
            query=req.query,
            results=results,
            total=len(results),
        )
