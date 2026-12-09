"""Knowledge service coordinating repository and RAG pipeline."""

import asyncio
import re
import time
import uuid
from pathlib import Path

import redis
from sqlalchemy import select

from app.api.v1.identity import current_actor_context
from app.config import settings
from app.core.rag.embedding.cached_embedding import CachedEmbedding
from app.core.rag.embedding.openai_embedding import OpenAIEmbedding
from app.core.rag.entities.document import Document
from app.core.rag.entities.processing_config import ProcessingRule, SegmentationConfig
from app.core.rag.entities.retrieval_config import RetrievalConfig, RetrievalMethod
from app.core.rag.index_processor.paragraph_processor import ParagraphIndexProcessor
from app.core.rag.keyword.pg_keyword import PgKeywordStore
from app.core.rag.retrieval.retrieval_service import RetrievalService
from app.core.rag.vector_store.pgvector_store import PgVectorStore
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.models.knowledge import DocumentSegment, KnowledgeBase, KnowledgeDocument, KnowledgeProcessRule
from app.repositories.knowledge_repository import KnowledgeRepository
from app.schemas.knowledge import (
    CreateKnowledgeBaseRequest,
    RetrieveRequest,
    RetrieveResponse,
    RetrieveResultItem,
)
from app.services.graph_service import (
    GraphService,
    build_hybrid_context,
    fuse_graph_vector_evidence,
    route_graph_query,
)
from app.services.model_service import ModelConfigService
from app.services.object_storage_service import ObjectStorageService, build_legacy_knowledge_upload_object_name
from app.utils.datetime import format_datetime_or_none

logger = get_logger("service.knowledge")


def normalize_query_log_content(query: str) -> str:
    """Keep whitespace-only variations in one statistics bucket."""
    return re.sub(r"\s+", " ", query).strip()


DEFAULT_PROCESSING_RULE = ProcessingRule(
    mode="automatic",
    segmentation=SegmentationConfig(
        separator="\n",
        max_tokens=1500,
        chunk_overlap=100,
    ),
)




def _request_actor() -> tuple[str | None, bool]:
    """当前请求的 (用户 ID, 是否 Owner/Admin)——无请求上下文时返回 (None, False) 表示系统视角。"""
    actor = current_actor_context()
    if actor is None or not actor.user_id:
        return None, False
    return actor.user_id, actor.role in {"owner", "admin"}

class KnowledgeService:
    """Knowledge base CRUD, indexing, and retrieval."""

    def __init__(self):
        self._embedding_cache: dict[str, OpenAIEmbedding] = {}
        self._object_storage = ObjectStorageService()
        self._graph_service = GraphService()

    @staticmethod
    def _get_document_object_path(doc: KnowledgeDocument) -> str:
        if doc.path:
            return doc.path
        if doc.file_id:
            return build_legacy_knowledge_upload_object_name(doc.knowledge_base_id, doc.file_id, doc.name)
        return ""

    async def _resolve_embedding_config(self, workspace_id: str, provider: str, model: str):
        async with session_factory.create_session() as session:
            service = ModelConfigService(session)
            resolved = await service.resolve_config(
                model_type="text-embedding",
                workspace_id=workspace_id,
                provider_id=provider or None,
                model=model or None,
            )
            await session.commit()
            return resolved

    async def _get_embedding(self, workspace_id: str, provider: str, model: str) -> CachedEmbedding:
        """Resolve the active embedding config from model_configs and cache by full config."""
        if provider == "ollama":
            base_url = "http://localhost:11434/v1"
            api_key = "ollama"
        else:
            base_url = settings.model_base_url if hasattr(settings, "model_base_url") else "https://api.openai.com/v1"
            api_key = settings.model_api_key if hasattr(settings, "model_api_key") else ""

        resolved_provider = provider
        resolved_model = model
        is_full_url = False
        try:
            mc = await self._resolve_embedding_config(workspace_id, provider, model)
            if mc:
                resolved_provider = mc.provider_id or resolved_provider
                resolved_model = mc.model or resolved_model
                base_url = mc.base_url or base_url
                api_key = mc.api_key or api_key
                is_full_url = getattr(mc, "is_full_url", False)
        except Exception:
            pass

        cache_key = f"{workspace_id}:{resolved_provider}:{resolved_model}:{base_url}:{is_full_url}:{api_key}"
        if cache_key not in self._embedding_cache:
            logger.info(
                "Resolved retrieval embedding config: provider=%s model=%s base_url=%s is_full_url=%s",
                resolved_provider,
                resolved_model,
                base_url,
                is_full_url,
            )
            raw_embedding = OpenAIEmbedding(
                base_url=base_url,
                is_full_url=is_full_url,
                api_key=api_key,
                model=resolved_model,
            )
            # 尝试获取 Redis 连接用于查询缓存
            try:
                redis_client = redis.from_url(
                    settings.redis_url,
                    decode_responses=False,
                    socket_timeout=2,
                    socket_connect_timeout=2,
                )
                redis_client.ping()
            except Exception:
                redis_client = None

            self._embedding_cache[cache_key] = CachedEmbedding(
                embedding=raw_embedding,
                provider_name=resolved_provider,
                model_name=resolved_model,
                redis_client=redis_client,
            )
        return self._embedding_cache[cache_key]

    async def _build_rag_components(self, kb: KnowledgeBase):
        embedding = await self._get_embedding(kb.workspace_id, kb.embedding_provider, kb.embedding_model)

        # 从模型配置获取向量维度
        dimension = kb.embedding_dimension
        if not dimension:
            # 回退：从缓存的 embedding 对象获取维度（如果已初始化）
            try:
                test_vector = await embedding.embed_query("test")
                dimension = len(test_vector)
            except Exception:
                # 最后回退：根据模型名称推断
                model_name = kb.embedding_model or ""
                if "large" in model_name:
                    dimension = 3072
                elif "bge-m3" in model_name:
                    dimension = 1024
                else:
                    dimension = 1536

        logger.info(
            "Building RAG components for kb=%s: model=%s dimension=%d",
            kb.id,
            kb.embedding_model,
            dimension,
        )

        vector_store = PgVectorStore(collection_name=kb.id, dimension=dimension)
        keyword_store = PgKeywordStore(collection_name=kb.id)

        # 检查是否使用父子分段模式
        from app.core.rag.index_processor.parent_child_processor import (
            ParentChildConfig,
            ParentChildIndexProcessor,
        )
        from app.db.session_factory import session_factory
        from app.repositories.knowledge_repository import KnowledgeRepository

        process_rules: dict = {}
        use_parent_child = False
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            rule = await repo.get_process_rule(kb.id, kb.workspace_id)
            process_rules = rule.rules if rule else {}
            # `strategy` is the current source of truth. `chunk_mode` is kept
            # only for old records and must not override a newly selected
            # strategy (for example strategy=recursive with stale
            # chunk_mode=parent_child).
            effective_strategy = process_rules.get("strategy") or process_rules.get("chunk_mode")
            if effective_strategy == "parent_child":
                use_parent_child = True

        if use_parent_child:
            index_processor = ParentChildIndexProcessor(
                vector_store=vector_store,
                keyword_store=keyword_store,
                embedding=embedding,
                config=ParentChildConfig(
                    parent_chunk_size=int(process_rules.get("parent_chunk_size", 2000)),
                    child_chunk_size=int(process_rules.get("child_chunk_size", 400)),
                    parent_overlap=int(process_rules.get("parent_overlap", process_rules.get("chunk_overlap", 100))),
                    child_overlap=int(process_rules.get("child_overlap", process_rules.get("chunk_overlap", 50))),
                ),
            )
            logger.info("Using ParentChildIndexProcessor for kb=%s", kb.id)
        else:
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

    async def create_kb(
        self, workspace_id: str, req: CreateKnowledgeBaseRequest, *, created_by: str | None = None
    ) -> dict:
        import uuid
        from datetime import datetime, timezone

        retrieval_config = {}
        if req.processing_rule:
            retrieval_config["processing_rule"] = req.processing_rule
        if req.retrieval_model:
            retrieval_config["retrieval_model"] = req.retrieval_model
            # 提取 reranking 配置到顶层，供检索服务使用
            rm = req.retrieval_model
            if rm.get("reranking_enable") or rm.get("rerank_model_id"):
                retrieval_config["reranking"] = {
                    "reranking_enabled": bool(rm.get("reranking_enable", False)),
                    "reranking_model_id": rm.get("rerank_model_id", ""),
                }

        embedding_provider = req.embedding_provider
        embedding_model = req.embedding_model

        # 嵌入模型必须来自已保存且启用的配置；不再静默写入虚构默认值。
        if not embedding_provider or not embedding_model:
            raise ValueError("创建知识库必须明确选择嵌入模型，系统不会自动套用默认模型。")
        resolved_embedding = await self._resolve_embedding_config(workspace_id, embedding_provider, embedding_model)
        if resolved_embedding:
            embedding_provider = resolved_embedding.provider_id
            embedding_model = resolved_embedding.model
        else:
            raise ValueError("未找到可用的嵌入模型。请在创建知识库时选择已配置且启用的 Text Embedding 模型。")

        # 直接调用 embedding 获取维度
        embedding_dimension = None
        try:
            embedding = await self._get_embedding(workspace_id, embedding_provider, embedding_model)
            test_vector = await embedding.embed_query("test")
            embedding_dimension = len(test_vector)
            logger.info("Resolved embedding dimension for %s: %d", embedding_model, embedding_dimension)
        except Exception as e:
            logger.warning("Failed to get embedding dimension: %s, using fallback", e)
            # 回退：根据模型名称推断
            if "large" in embedding_model:
                embedding_dimension = 3072
            elif "bge-m3" in embedding_model:
                embedding_dimension = 1024
            else:
                embedding_dimension = 1536

        # 解析器选择
        parser_id = req.parser_id or "paddle_ocr"
        now = datetime.now(timezone.utc)

        kb = KnowledgeBase(
            id=str(uuid.uuid4()),
            workspace_id=workspace_id,
            name=req.name,
            description=req.description,
            embedding_model=embedding_model,
            embedding_provider=embedding_provider,
            embedding_dimension=embedding_dimension,
            parser_id=parser_id,
            indexing_technique=req.indexing_technique,
            retrieval_config=retrieval_config,
            graph_extraction_config=(
                req.graph_extraction_config.model_dump(exclude_none=True)
                if req.graph_extraction_config
                else {}
            ),
            created_by=created_by,
            resource_scope=req.resource_scope,
        )

        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            kb = await repo.create_kb(kb)

            # 创建处理规则记录（对标 RAGFlow parser_config）
            logger.info("KB %s creation: processing_rule=%s", kb.id, req.processing_rule)
            if req.processing_rule:
                rules = req.processing_rule
                # 提取分段配置
                seg = rules.get("segmentation", {})
                logger.info("KB %s segmentation config: %s", kb.id, seg)
                process_rule = KnowledgeProcessRule(
                    id=str(uuid.uuid4()),
                    knowledge_base_id=kb.id,
                    workspace_id=workspace_id,
                    mode="custom",
                    rules={
                        "chunk_token_num": seg.get("max_tokens", 1500),
                        "chunk_overlap": seg.get("chunk_overlap", 100),
                        "separator": seg.get("separator", "\n"),
                        "token_unit": seg.get("token_unit", "characters"),
                        "chunk_mode": rules.get("mode", "normal"),
                        "strategy": seg.get("strategy", "recursive"),
                        "similarity_threshold": seg.get("similarity_threshold", 0.75),
                        "window_size": seg.get("window_size"),
                        "window_step": seg.get("window_step"),
                        "parent_chunk_size": seg.get("parent_chunk_size", 2000),
                        "child_chunk_size": seg.get("child_chunk_size", 400),
                    },
                )
                session.add(process_rule)
                logger.info("KB %s: created process_rule with %s", kb.id, process_rule.rules)
            else:
                logger.warning("KB %s: no processing_rule provided", kb.id)

            await session.commit()
            # 在 commit 后读取标量属性构造返回 dict，避免 detached ORM 问题
            result = {
                "id": kb.id,
                "workspace_id": kb.workspace_id,
                "name": kb.name,
                "description": kb.description,
                "created_by": kb.created_by,
                "resource_scope": kb.resource_scope,
                "embedding_model": kb.embedding_model,
                "embedding_provider": kb.embedding_provider or "",
                "embedding_dimension": kb.embedding_dimension,
                "indexing_technique": kb.indexing_technique,
                "parser_id": kb.parser_id or "paddle_ocr",
                "retrieval_config": dict(kb.retrieval_config) if kb.retrieval_config else {},
                "graph_extraction_config": dict(kb.graph_extraction_config or {}),
                "enabled": kb.enabled,
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
            }

        logger.info(
            "Created knowledge base: %s (%s) model=%s dimension=%s",
            result["name"], result["id"], result["embedding_model"], result["embedding_dimension"],
        )
        return result

    async def get_kb(
        self,
        kb_id: str,
        workspace_id: str,
        *,
        actor_user_id: str | None = None,
        actor_is_owner_admin: bool = False,
    ) -> KnowledgeBase | None:
        if actor_user_id is None:
            actor_user_id, actor_is_owner_admin = _request_actor()
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            return await repo.get_kb(
                kb_id,
                workspace_id,
                actor_user_id=actor_user_id,
                actor_is_owner_admin=actor_is_owner_admin,
            )

    async def list_kbs(
        self,
        workspace_id: str,
        page: int = 1,
        page_size: int = 20,
        *,
        actor_user_id: str | None = None,
        actor_is_owner_admin: bool = False,
    ) -> tuple[list, int]:
        if actor_user_id is None:
            actor_user_id, actor_is_owner_admin = _request_actor()
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            return await repo.list_kbs(
                workspace_id,
                page,
                page_size,
                actor_user_id=actor_user_id,
                actor_is_owner_admin=actor_is_owner_admin,
            )

    async def get_kb_statistics(self, kb_id: str, workspace_id: str) -> dict:
        """获取知识库统计信息。"""
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            return await repo.get_kb_statistics(kb_id, workspace_id)

    async def list_query_logs(self, kb_id: str, workspace_id: str, page: int = 1, page_size: int = 20) -> tuple:
        """列出知识库的查询日志。"""
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            return await repo.list_query_logs(kb_id, workspace_id, page, page_size)

    async def get_query_statistics(self, kb_id: str, workspace_id: str) -> dict:
        """获取知识库查询统计面板数据。"""
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            return await repo.get_query_statistics(kb_id, workspace_id)

    async def update_kb(self, kb_id: str, workspace_id: str, **kwargs) -> dict | None:
        """更新知识库，返回 dict 而非 ORM 对象，避免 detached session 问题。"""
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            kb = await repo.update_kb(kb_id, workspace_id, **kwargs)
            if not kb:
                return None
            # 在 commit 前只读取已加载的标量属性，不访问 server_default 字段
            result = {
                "id": kb.id,
                "workspace_id": kb.workspace_id,
                "name": kb.name,
                "description": kb.description,
                "embedding_model": kb.embedding_model,
                "embedding_provider": kb.embedding_provider or "",
                "embedding_dimension": kb.embedding_dimension,
                "indexing_technique": kb.indexing_technique,
                "parser_id": kb.parser_id or "paddle_ocr",
                "retrieval_config": dict(kb.retrieval_config) if kb.retrieval_config else {},
                "graph_extraction_config": dict(kb.graph_extraction_config or {}),
                "enabled": kb.enabled,
                "created_at": "",
                "updated_at": now.isoformat(),
            }
            await session.commit()
            return result

    async def delete_kb(self, kb_id: str, workspace_id: str) -> bool:
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            kb = await repo.get_kb(kb_id, workspace_id)
            if not kb:
                return False

            documents = await repo.list_documents_by_kb(kb_id, workspace_id)
            vector_ids = await repo.list_segment_vector_ids_by_kb(kb_id, workspace_id)

            if vector_ids:
                vector_store = PgVectorStore(collection_name=kb_id)
                try:
                    await vector_store.delete_by_ids(vector_ids)
                except Exception as exc:
                    logger.warning("Failed to delete vectors for knowledge base %s: %s", kb_id, exc)
                    raise

            await repo.delete_segments_by_kb(kb_id, workspace_id)

            for doc in documents:
                object_path = self._get_document_object_path(doc)
                if doc.source_type == "upload" and object_path:
                    try:
                        await self._object_storage.delete_object(object_path)
                    except Exception as exc:
                        logger.warning("Failed to delete uploaded object %s: %s", object_path, exc)

            result = await repo.delete_kb(kb_id, workspace_id)
            await session.commit()

            if result:
                # 统一总表模式下：删除指定知识库的向量/关键词数据，而非删除整表
                vector_store = PgVectorStore(collection_name=kb_id)
                keyword_store = PgKeywordStore(collection_name=kb_id)
                try:
                    await vector_store.delete_collection()
                except Exception as exc:
                    logger.warning("Failed to delete vectors for knowledge base %s: %s", kb_id, exc)
                try:
                    await keyword_store.delete_collection()
                except Exception as exc:
                    logger.warning("Failed to delete keywords for knowledge base %s: %s", kb_id, exc)
            return result

    async def upload_document(
        self,
        kb_id: str,
        workspace_id: str,
        file_name: str,
        file_id: str,
        object_name: str,
    ) -> KnowledgeDocument:
        kb = await self.get_kb(kb_id, workspace_id)
        if not kb:
            raise ValueError(f"Knowledge base {kb_id} not found")

        import uuid

        doc = KnowledgeDocument(
            id=str(uuid.uuid4()),
            knowledge_base_id=kb_id,
            workspace_id=workspace_id,
            name=file_name,
            file_id=file_id,
            path=object_name,
            source_type="upload",
            status="pending",
        )

        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            doc = await repo.create_document(doc)
            await session.commit()

        try:
            from app.tasks.knowledge_tasks import index_document_task

            index_document_task.delay(
                knowledge_base_id=kb_id,
                document_id=doc.id,
                workspace_id=workspace_id,
                file_name=file_name,
                file_id=file_id,
                object_name=object_name,
                source_type="upload",
            )
        except Exception as exc:
            logger.warning("Celery unavailable, falling back to sync indexing: %s", str(exc))
            try:
                await self._index_document_from_object(
                    kb, doc, object_name=object_name,
                )
            except Exception as fallback_exc:
                logger.error("Failed to index document %s: %s", doc.id, str(fallback_exc))
                async with session_factory.create_session() as session:
                    repo = KnowledgeRepository(session)
                    await repo.update_document_status(doc.id, workspace_id, "error", str(fallback_exc))
                    await session.commit()
        return doc

    async def create_manual_document(
        self,
        kb_id: str,
        workspace_id: str,
        name: str,
        content: str,
    ) -> KnowledgeDocument:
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
            token_count=len(content) // 2,
        )

        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            doc = await repo.create_document(doc)
            await session.commit()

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
        except Exception as exc:
            logger.warning("Celery unavailable, falling back to sync indexing: %s", str(exc))
            try:
                await self._index_document(kb, doc, content=content)
            except Exception as fallback_exc:
                logger.error("Failed to index document %s: %s", doc.id, str(fallback_exc))
                async with session_factory.create_session() as session:
                    repo = KnowledgeRepository(session)
                    await repo.update_document_status(doc.id, workspace_id, "error", str(fallback_exc))
                    await session.commit()
        return doc

    async def get_document(self, doc_id: str, workspace_id: str):
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            return await repo.get_document(doc_id, workspace_id)

    async def delete_document(self, doc_id: str, workspace_id: str) -> bool:
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            doc = await repo.get_document(doc_id, workspace_id)
            if not doc:
                return False

            graph_cleanup = await self._graph_service.delete_for_document(
                session,
                workspace_id=workspace_id,
                knowledge_base_id=doc.knowledge_base_id,
                document_id=doc_id,
            )

            vector_ids = await repo.list_segment_vector_ids(doc_id, workspace_id)
            if vector_ids:
                vector_store = PgVectorStore(collection_name=doc.knowledge_base_id)
                try:
                    await vector_store.delete_by_ids(vector_ids)
                except Exception as exc:
                    logger.warning("Failed to delete vectors for document %s: %s", doc_id, exc)
                    raise

            await repo.delete_segments_by_document(doc_id, workspace_id)
            result = await repo.delete_document(doc_id, workspace_id)
            await session.commit()
            logger.info("Deleted graph evidence for document %s: %s", doc_id, graph_cleanup)

            object_path = self._get_document_object_path(doc)
            if result and doc.source_type == "upload" and object_path:
                try:
                    await self._object_storage.delete_object(object_path)
                except Exception as exc:
                    logger.warning("Failed to delete uploaded object %s: %s", object_path, exc)
            return result

    async def _index_document_from_object(
        self,
        kb: KnowledgeBase,
        doc: KnowledgeDocument,
        object_name: str,
    ) -> None:
        suffix = Path(doc.name or "").suffix
        temp_path = await self._object_storage.download_to_temporary_path(object_name, suffix=suffix)
        try:
            await self._index_document(
                kb, doc, file_path=temp_path,
                parser_id=kb.parser_id,
            )
        finally:
            self._object_storage.cleanup_temporary_path(temp_path)

    async def list_documents(
        self,
        kb_id: str,
        workspace_id: str,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list, int]:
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
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            return await repo.list_segments(doc_id, workspace_id, page, page_size)

    async def update_segment_enabled(self, segment_id: str, workspace_id: str, enabled: bool) -> bool:
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            result = await repo.update_segment_enabled(segment_id, workspace_id, enabled)
            await session.commit()
            return result

    async def update_segment(
        self,
        segment_id: str,
        workspace_id: str,
        enabled: bool | None = None,
        content: str | None = None,
        keywords: list[str] | None = None,
    ) -> bool:
        """更新分段内容、关键词或启用状态。"""
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)

            # 获取分段信息
            segment = await repo.get_segment(segment_id, workspace_id)
            if not segment:
                return False

            # 更新字段
            if enabled is not None:
                segment.enabled = enabled
            if content is not None:
                segment.content = content
                segment.token_count = len(content) // 2
            if keywords is not None:
                segment.keywords = keywords

            await session.commit()

            # 如果内容变更，需要更新向量存储
            if content is not None:
                try:
                    # 获取知识库信息
                    kb = await self.get_kb(segment.knowledge_base_id, workspace_id)
                    if not kb:
                        return True  # 知识库不存在，但至少更新了数据库

                    _, _, _, _, retrieval_svc = await self._build_rag_components(kb)
                    if retrieval_svc and segment.vector_id:
                        # 删除旧向量
                        await retrieval_svc.vector_store.delete_by_ids([segment.vector_id])
                        # 创建新向量
                        from app.core.rag.entities.document import Document
                        new_doc = Document(
                            page_content=content,
                            metadata={"source": segment.document.name if segment.document else ""},
                        )
                        chunks = await retrieval_svc.index_processor.transform([new_doc], DEFAULT_PROCESSING_RULE)
                        if chunks:
                            doc_ids = await retrieval_svc.vector_store.add_documents(
                                retrieval_svc.knowledge_base_id,
                                chunks,
                            )
                            if doc_ids:
                                segment.vector_id = doc_ids[0]
                                await session.commit()
                except Exception as e:
                    logger.warning("Failed to update vector for segment %s: %s", segment_id, str(e))

            return True

    async def get_process_rule(self, kb_id: str, workspace_id: str) -> dict:
        """获取知识库的处理规则配置。

        返回默认配置如果尚未创建。
        """
        async with session_factory.create_session() as session:
            stmt = select(KnowledgeProcessRule).where(
                KnowledgeProcessRule.knowledge_base_id == kb_id
            ).limit(1)
            result = await session.execute(stmt)
            rule = result.scalar_one_or_none()

            if rule:
                return {
                    "id": rule.id,
                    "knowledge_base_id": rule.knowledge_base_id,
                    "mode": rule.mode,
                    "rules": rule.rules or {},
                    "created_at": format_datetime_or_none(rule.created_at),
                    "updated_at": format_datetime_or_none(rule.updated_at),
                }
            else:
                # 返回默认配置
                return {
                    "id": None,
                    "knowledge_base_id": kb_id,
                    "mode": "automatic",
                    "rules": {
                        "chunk_token_num": 1500,
                        "chunk_overlap": 100,
                        "separator": "\n",
                    },
                    "created_at": None,
                    "updated_at": None,
                }

    async def update_process_rule(
        self, kb_id: str, workspace_id: str, mode: str, rules: dict
    ) -> dict:
        """更新知识库的处理规则配置。"""
        # Remove the legacy selector once the modern strategy is supplied, so
        # API consumers cannot accidentally interpret conflicting values.
        rules = dict(rules)
        if rules.get("strategy"):
            rules.pop("chunk_mode", None)

        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            rule = await repo.get_process_rule(kb_id, workspace_id)

            if rule:
                rule.mode = mode
                rule.rules = rules
            else:
                rule = KnowledgeProcessRule(
                    id=str(uuid.uuid4()),
                    knowledge_base_id=kb_id,
                    workspace_id=workspace_id,
                    mode=mode,
                    rules=rules,
                )
                session.add(rule)

            await session.commit()
            await session.refresh(rule)
            logger.info(
                "Saved process rule: kb=%s strategy=%s chunk_size=%s overlap=%s",
                kb_id,
                (rule.rules or {}).get("strategy", (rule.rules or {}).get("chunk_mode", "recursive")),
                (rule.rules or {}).get("chunk_token_num"),
                (rule.rules or {}).get("chunk_overlap"),
            )

            return {
                "id": rule.id,
                "knowledge_base_id": rule.knowledge_base_id,
                "mode": rule.mode,
                "rules": rule.rules or {},
                "created_at": format_datetime_or_none(rule.created_at),
                "updated_at": format_datetime_or_none(rule.updated_at),
            }

    @staticmethod
    def _detect_content_type(content: str) -> str:
        """检测内容类型（对标 RAGFlow 10 种版面类型）。

        根据内容格式特征自动识别类型。
        """
        stripped = content.strip()
        if not stripped:
            return "text"

        # 1. 表格：<table> 标签
        if stripped.startswith("<table"):
            return "table"

        # 2. 公式：LaTeX 格式（$...$ 或 $$...$$）
        if stripped.startswith("$$") and stripped.endswith("$$"):
            return "equation"
        if stripped.startswith("$") and stripped.endswith("$") and len(stripped) > 2:
            return "equation"

        # 3. 图片：<img> 标签或 base64 图片
        if stripped.startswith("<img") or stripped.startswith("!["):
            return "figure"

        # 4. 图片说明/表格说明
        if re.match(r"^(图|图表|图片|Figure|Fig\.?)\s*\d+", stripped, re.IGNORECASE):
            return "figure_caption"
        if re.match(r"^(表|表格|Table)\s*\d+", stripped, re.IGNORECASE):
            return "table_caption"

        # 5. 标题：短文本、不含句号、通常以 # 开头
        if stripped.startswith("#") and len(stripped) < 200:
            return "title"

        # 6. 页眉/页脚：短文本、通常包含页码或网站名
        if len(stripped) < 100 and re.match(r"^(第?\s*\d+\s*页|Page\s*\d+|www\.)", stripped, re.IGNORECASE):
            # 简单判断，实际应由版面分析器标记
            return "header" if "页" in stripped or "Page" in stripped else "text"

        # 7. 参考文献：以 [1] 或 [Ref] 开头
        if re.match(r"^\[\d+\]", stripped):
            return "reference"

        # 默认为普通文本
        return "text"

    async def _index_document(
        self,
        kb: KnowledgeBase,
        doc: KnowledgeDocument,
        file_path: str | None = None,
        content: str | None = None,
        parser_id: str | None = None,
    ) -> None:
        _, _, _, index_processor, _ = await self._build_rag_components(kb)

        if file_path:
            from app.core.rag.extractor.extract_processor import ExtractProcessor

            # v3.0.1 P1（事件循环冻结 A1）：PDF 解析（paddle/mineru，内含轮询
            # sleep）是秒~分钟级同步重操作，必须出线程——不冻结全实例并发。
            documents = await asyncio.to_thread(
                ExtractProcessor.extract,
                file_path,
                source_name=doc.name,
                parser_id=parser_id or kb.parser_id,
            )
        elif content:
            documents = [Document(page_content=content, metadata={"source": doc.name})]
        else:
            raise ValueError("No file_path or content provided")

        for extracted_document in documents:
            extracted_document.metadata["knowledge_document_id"] = doc.id

        processing_rule = await self._get_processing_rule(kb.id, kb.workspace_id)
        chunks = await index_processor.transform(documents, processing_rule)
        doc_ids = await index_processor.load(kb.id, chunks)

        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            stored_chunks = []
            for chunk in chunks:
                stored_chunks.append(chunk)
                stored_chunks.extend(chunk.children or [])
            vector_by_id = {doc_id: doc_id for doc_id in doc_ids}
            for i, chunk in enumerate(stored_chunks):
                # 从 Document.content_type 获取类型（由提取器设置）
                content = chunk.page_content
                content_type = chunk.content_type

                segment = DocumentSegment(
                    id=chunk.metadata.get("doc_id", ""),
                    knowledge_base_id=kb.id,
                    document_id=doc.id,
                    workspace_id=kb.workspace_id,
                    content=content,
                    content_type=content_type,
                    token_count=len(content) // 2,
                    vector_id=(
                        vector_by_id.get(chunk.metadata.get("doc_id", ""), "")
                        if chunk.metadata.get("chunk_type") != "parent"
                        else ""
                    ),
                    position=i,
                    block_type=chunk.metadata.get("chunk_type", "chunk"),
                    parent_id=chunk.metadata.get("parent_id", ""),
                    start_position=int(chunk.metadata.get("start_position", 0)),
                )
                await repo.create_segment(segment)

            doc.content = "\n\n".join([item.page_content for item in documents])
            doc.word_count = len(doc.content)
            doc.token_count = doc.word_count // 2
            doc.status = "completed"
            await session.commit()

        logger.info("Indexed document %s into %d segments", doc.id, len(chunks))

    async def _get_processing_rule(self, kb_id: str, workspace_id: str) -> ProcessingRule:
        """将数据库 JSON 规则规范化为分块引擎的强类型配置。"""
        rule = await self.get_process_rule(kb_id, workspace_id)
        values = rule.get("rules") or {}
        logger.info(
            "Using process rule for indexing: kb=%s strategy=%s",
            kb_id,
            values.get("strategy", values.get("chunk_mode", "recursive")),
        )
        return ProcessingRule(
            mode=rule.get("mode", "custom"),
            segmentation=SegmentationConfig(
                separator=values.get("separator", "\n\n"),
                max_tokens=int(values.get("chunk_token_num", values.get("max_tokens", 1500))),
                chunk_overlap=int(values.get("chunk_overlap", 100)),
                strategy=values.get("strategy", "recursive"),
                similarity_threshold=float(values.get("similarity_threshold", .75)),
                window_size=values.get("window_size"), window_step=values.get("window_step"),
                parent_chunk_size=int(values.get("parent_chunk_size", 2000)),
                child_chunk_size=int(values.get("child_chunk_size", 400)),
            ),
        )

    async def retrieve(
        self,
        kb_id: str,
        workspace_id: str,
        req: RetrieveRequest,
        *,
        actor_user_id: str | None = None,
        actor_is_owner_admin: bool = False,
    ) -> RetrieveResponse:
        """04/FR-2：检索前置可见性门禁——不可见知识库按不存在处理（统一 not found）。"""
        kb = await self.get_kb(
            kb_id,
            workspace_id,
            actor_user_id=actor_user_id,
            actor_is_owner_admin=actor_is_owner_admin,
        )
        if not kb:
            raise ValueError(f"Knowledge base {kb_id} not found")

        _, _, _, _, retrieval_svc = await self._build_rag_components(kb)

        # 知序替换点：开关开启时只换检索腿，摄入/图谱增强/响应封装沿用原链路。
        # 知序不可用时显式失败，不静默退回本地 RAG——否则会拿到两套口径的证据。
        retrieval_backend = retrieval_svc
        if settings.zhixu_enabled:
            from app.core.rag.retrieval.zhixu_adapter import ZhiXuRetrievalAdapter

            retrieval_backend = ZhiXuRetrievalAdapter(workspace_id=workspace_id, kb_id=kb_id)

        # 构建重排配置
        from app.core.rag.entities.retrieval_config import (
            MetadataCondition,
            MetadataFilter,
            RerankingConfig,
            RerankingMode,
        )

        if req.reranking_config:
            # 如果有模型 ID，解析为模型名称
            reranking_model_name = req.reranking_config.reranking_model_name
            if req.reranking_config.reranking_model_id and not reranking_model_name:
                try:
                    from app.db.session_factory import session_factory
                    from app.services.model_service import ModelConfigService
                    async with session_factory.create_session() as model_session:
                        model_service = ModelConfigService(model_session)
                        model_config = await model_service.get_config_by_id(
                            req.reranking_config.reranking_model_id,
                            workspace_id,
                            "rerank",
                        )
                        if model_config:
                            reranking_model_name = model_config.model
                except Exception:
                    logger.exception("Failed to resolve rerank model ID")

            reranking_config = RerankingConfig(
                reranking_enabled=req.reranking_config.reranking_enabled,
                reranking_mode=RerankingMode(req.reranking_config.reranking_mode),
                vector_weight=req.reranking_config.vector_weight,
                keyword_weight=req.reranking_config.keyword_weight,
                reranking_model_name=reranking_model_name,
            )
        else:
            reranking_config = RerankingConfig()

        # 构建元数据过滤配置
        if req.metadata_filter and req.metadata_filter.conditions:
            metadata_conditions = [
                MetadataCondition(
                    field=cond.field,
                    operator=cond.operator,
                    value=cond.value,
                )
                for cond in req.metadata_filter.conditions
            ]
            metadata_filter = MetadataFilter(
                conditions=metadata_conditions,
                logical_operator=req.metadata_filter.logical_operator,
            )
        else:
            metadata_filter = None

        config = RetrievalConfig(
            search_method=RetrievalMethod(req.search_method),
            top_k=req.top_k,
            score_threshold=req.score_threshold,
            score_threshold_enabled=req.score_threshold_enabled,
            reranking_config=reranking_config,
            metadata_filter=metadata_filter,
        )

        documents = await retrieval_backend.retrieve(req.query, config)

        # 批量查询文档名称（避免 N+1 查询）
        document_ids = set()
        for doc in documents:
            doc_id = doc.metadata.get("document_id", "")
            if doc_id:
                document_ids.add(doc_id)

        document_name_map = {}
        if document_ids:
            from app.db.session_factory import session_factory
            from app.repositories.knowledge_repository import KnowledgeRepository
            async with session_factory.create_session() as session:
                repo = KnowledgeRepository(session)
                for doc_id in document_ids:
                    doc_record = await repo.get_document(doc_id, kb.workspace_id)
                    if doc_record:
                        document_name_map[doc_id] = doc_record.name

        results = [
            RetrieveResultItem(
                content=doc.page_content,
                score=doc.metadata.get("score", 0.0),
                document_id=doc.metadata.get("document_id", ""),
                document_name=document_name_map.get(
                    doc.metadata.get("document_id", ""),
                    doc.metadata.get("source", "")
                ),
                metadata=doc.metadata,
            )
            for doc in documents
        ]

        graph_route = route_graph_query(req.query)
        graph_results: list[dict] = []
        graph_timed_out = False
        graph_latency_ms = 0.0
        hybrid_context = {
            "context": "",
            "citations": [],
            "context_truncated": False,
            "context_token_estimate": 0,
            "context_budget_tokens": req.graph_context_max_tokens,
        }
        vector_hits = [
            {
                "content": item.content,
                "segment_id": item.metadata.get("segment_id") or item.metadata.get("vector_id", ""),
                "document_id": item.document_id,
                "document_name": item.document_name,
                "score": item.score,
            }
            for item in results
        ]
        if req.graph_enabled and graph_route["route"] == "graph_relation":
            vector_segment_ids = [item["segment_id"] for item in vector_hits if item.get("segment_id")]
            graph_started_at = time.perf_counter()
            try:
                async with session_factory.create_session() as graph_session:
                    graph_results = await asyncio.wait_for(
                        self._graph_service.search_hybrid(
                            graph_session,
                            workspace_id=workspace_id,
                            knowledge_base_id=kb_id,
                            query=req.query,
                            vector_segment_ids=vector_segment_ids,
                            top_k=min(req.graph_max_results, req.graph_max_nodes),
                            hops=req.graph_hops,
                            conflict_policy=req.graph_conflict_policy,
                            max_nodes=req.graph_max_nodes,
                        ),
                        timeout=req.graph_timeout_ms / 1000,
                    )
            except TimeoutError:
                graph_timed_out = True
                logger.warning(
                    "Graph RAG enhancement timed out after %d ms for knowledge base %s",
                    req.graph_timeout_ms,
                    kb_id,
                )
            except Exception:
                logger.exception("Graph RAG enhancement failed for knowledge base %s", kb_id)
            finally:
                graph_latency_ms = round((time.perf_counter() - graph_started_at) * 1000, 3)
        if req.graph_enabled:
            graph_results = fuse_graph_vector_evidence(graph_results, vector_hits)
            hybrid_context = build_hybrid_context(
                req.query,
                graph_results=graph_results,
                vector_hits=vector_hits,
                max_tokens=req.graph_context_max_tokens,
            )

        # 构建命中结果：父子检索返回父块时，同时保留实际命中的子块 ID。
        hit_results = []
        for doc in documents:
            child_chunks = doc.metadata.get("child_chunks") or []
            if child_chunks:
                hit_results.extend({
                    "segment_id": child.get("doc_id", ""),
                    "parent_id": doc.metadata.get("parent_id", ""),
                    "document_id": doc.metadata.get("document_id", ""),
                    "score": child.get("score", doc.metadata.get("score", 0.0)),
                    "content_preview": child.get("content", "")[:200],
                } for child in child_chunks)
            else:
                hit_results.append({
                    "segment_id": doc.metadata.get("segment_id") or doc.metadata.get("vector_id", ""),
                    "parent_id": doc.metadata.get("parent_id", ""),
                    "document_id": doc.metadata.get("document_id", ""),
                    "score": doc.metadata.get("score", 0.0),
                    "content_preview": doc.page_content[:200],
                })

        # 记录查询日志（含命中结果关联）
        try:
            import uuid

            from app.db.session_factory import session_factory
            from app.models.knowledge import KnowledgeQuery

            vector_source_segment_ids = sorted({
                str(item["segment_id"]) for item in hit_results if item.get("segment_id")
            })
            graph_source_segment_ids = sorted({
                str(item["source_segment_id"])
                for item in graph_results
                if item.get("source_segment_id")
            })
            citation_source_segment_ids = sorted({
                str(item["segment_id"])
                for item in hybrid_context.get("citations", [])
                if item.get("segment_id")
            })

            query_record = KnowledgeQuery(
                id=str(uuid.uuid4()),
                knowledge_base_id=kb_id,
                workspace_id=workspace_id,
                content=normalize_query_log_content(req.query),
                source="test",  # 前端测试检索
                hit_results=hit_results,
                retrieval_config={
                    "search_method": req.search_method,
                    "top_k": req.top_k,
                    "score_threshold": req.score_threshold if req.score_threshold_enabled else None,
                    "vector_weight": reranking_config.vector_weight,
                    "keyword_weight": reranking_config.keyword_weight,
                    "reranking_enabled": reranking_config.reranking_enabled,
                    "reranking_model": reranking_config.reranking_model_name or "",
                    "graph_rag_enabled": req.graph_enabled,
                    "graph_route": graph_route["route"],
                    "graph_route_confidence": graph_route["confidence"],
                    "graph_route_reasons": graph_route["reasons"],
                    "graph_hops": req.graph_hops,
                    "graph_conflict_policy": req.graph_conflict_policy,
                    "graph_max_nodes": req.graph_max_nodes,
                    "graph_max_results": req.graph_max_results,
                    "graph_timeout_ms": req.graph_timeout_ms,
                    "graph_context_max_tokens": req.graph_context_max_tokens,
                    "graph_timed_out": graph_timed_out,
                    "graph_latency_ms": graph_latency_ms,
                    "graph_result_count": len(graph_results),
                    "graph_citation_count": len(hybrid_context.get("citations", [])),
                    "graph_context_truncated": hybrid_context.get("context_truncated", False),
                    "graph_context_token_estimate": hybrid_context.get("context_token_estimate", 0),
                    "vector_source_segment_ids": vector_source_segment_ids,
                    "graph_source_segment_ids": graph_source_segment_ids,
                    "citation_source_segment_ids": citation_source_segment_ids,
                },
            )
            async with session_factory.create_session() as session:
                session.add(query_record)

                # 更新命中段落的 hit_count
                segment_ids = [
                    h["segment_id"] for h in hit_results if h.get("segment_id")
                ]
                if segment_ids:
                    from sqlalchemy import update

                    from app.models.knowledge import DocumentSegment
                    await session.execute(
                        update(DocumentSegment)
                        .where(DocumentSegment.id.in_(segment_ids))
                        .values(hit_count=DocumentSegment.hit_count + 1)
                    )
                # 父块也记录一次命中，便于文档页同时展示“上下文块”和“命中子块”的使用情况。
                parent_ids = list({h["parent_id"] for h in hit_results if h.get("parent_id")})
                if parent_ids:
                    await session.execute(
                        update(DocumentSegment)
                        .where(
                            DocumentSegment.knowledge_base_id == kb_id,
                            DocumentSegment.parent_id.in_(parent_ids),
                            DocumentSegment.block_type == "parent",
                        )
                        .values(hit_count=DocumentSegment.hit_count + 1)
                    )

                await session.commit()
            logger.info("Recorded query log: %d hits for '%s'", len(hit_results), req.query[:50])
        except Exception as exc:
            logger.warning("Failed to record query: %s", exc)

        return RetrieveResponse(
            query=req.query,
            results=results,
            total=len(results),
            retrieval_route=graph_route["route"],
            route_confidence=graph_route["confidence"],
            route_reasons=graph_route["reasons"],
            graph_results=graph_results,
            graph_timed_out=graph_timed_out,
            graph_latency_ms=graph_latency_ms,
            context=hybrid_context.get("context", ""),
            citations=hybrid_context.get("citations", []),
            context_truncated=hybrid_context.get("context_truncated", False),
            context_token_estimate=hybrid_context.get("context_token_estimate", 0),
            context_budget_tokens=hybrid_context.get("context_budget_tokens", req.graph_context_max_tokens),
        )

    async def preview_segmentation(self, req) -> tuple:
        """分段效果预览。

        根据给定的文本和处理规则，实时预览分段效果，不保存到数据库。
        """
        values = (req.rules or {}).get("segmentation", req.rules or {})
        config = SegmentationConfig.model_validate(values)
        from app.core.rag.splitter.strategy_splitter import StrategySplitter
        splitter = StrategySplitter(strategy=config.strategy, similarity_threshold=config.similarity_threshold,
            window_size=config.window_size, window_step=config.window_step, chunk_size=config.max_tokens,
            chunk_overlap=config.chunk_overlap, separators=[config.separator, "\n\n", "\n", "。", ". ", " ", ""])
        documents = splitter.split_documents([Document(page_content=req.text)])

        # 构建预览结果
        from app.schemas.knowledge import SegmentationPreviewItem

        segments = []
        for i, doc in enumerate(documents):
            content = doc.page_content
            char_count = len(content)
            word_count = len(content.split())
            token_count = len(content) // 2
            segments.append(SegmentationPreviewItem(
                content=content,
                char_count=char_count,
                word_count=word_count,
                token_count=token_count,
                index=i + 1,
                block_type=doc.metadata.get("chunk_type", "chunk"),
                parent_id=doc.metadata.get("parent_id", ""),
                start_position=doc.metadata.get("start_position", 0),
            ))

        return segments, len(segments)
