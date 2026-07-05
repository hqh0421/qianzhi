"""Knowledge service coordinating repository and RAG pipeline."""

import re
from pathlib import Path

import redis
from sqlalchemy import select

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
from app.services.model_service import ModelConfigService
from app.services.object_storage_service import ObjectStorageService, build_knowledge_upload_object_name
from app.utils.datetime import format_datetime_or_none

logger = get_logger("service.knowledge")

DEFAULT_PROCESSING_RULE = ProcessingRule(
    mode="automatic",
    segmentation=SegmentationConfig(
        separator="\n",
        max_tokens=1500,
        chunk_overlap=100,
    ),
)


class KnowledgeService:
    """Knowledge base CRUD, indexing, and retrieval."""

    def __init__(self):
        self._embedding_cache: dict[str, OpenAIEmbedding] = {}
        self._object_storage = ObjectStorageService()

    @staticmethod
    def _get_document_object_path(doc: KnowledgeDocument) -> str:
        if doc.path:
            return doc.path
        if doc.file_id:
            return build_knowledge_upload_object_name(doc.knowledge_base_id, doc.file_id, doc.name)
        return ""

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

    async def _get_embedding(self, provider: str, model: str) -> CachedEmbedding:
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
            mc = await self._resolve_embedding_config(provider, model)
            if mc:
                resolved_provider = mc.provider_id or resolved_provider
                resolved_model = mc.model or resolved_model
                base_url = mc.base_url or base_url
                api_key = mc.api_key or api_key
                is_full_url = getattr(mc, "is_full_url", False)
        except Exception:
            pass

        cache_key = f"{resolved_provider}:{resolved_model}:{base_url}:{is_full_url}:{api_key}"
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
        embedding = await self._get_embedding(kb.embedding_provider, kb.embedding_model)

        # 从模型配置获取向量维度
        dimension = kb.embedding_dimension
        if not dimension:
            # 回退：从缓存的 embedding 对象获取维度（如果已初始化）
            try:
                test_vector = await embedding.get_embedding().embed_query("test")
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

    async def create_kb(self, workspace_id: str, req: CreateKnowledgeBaseRequest) -> KnowledgeBase:
        import uuid

        retrieval_config = {}
        if req.processing_rule:
            retrieval_config["processing_rule"] = req.processing_rule

        embedding_provider = req.embedding_provider
        embedding_model = req.embedding_model

        # 解析模型配置
        resolved_embedding = await self._resolve_embedding_config(embedding_provider, embedding_model)
        if resolved_embedding:
            embedding_provider = resolved_embedding.provider_id
            embedding_model = resolved_embedding.model
        else:
            embedding_provider = embedding_provider or "openai"
            embedding_model = embedding_model or "text-embedding-3-small"

        # 直接调用 embedding 获取维度
        embedding_dimension = None
        try:
            embedding = await self._get_embedding(embedding_provider, embedding_model)
            test_vector = await embedding.get_embedding().embed_query("test")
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

        kb = KnowledgeBase(
            id=str(uuid.uuid4()),
            workspace_id=workspace_id,
            name=req.name,
            description=req.description,
            embedding_model=embedding_model,
            embedding_provider=embedding_provider,
            embedding_dimension=embedding_dimension,
            indexing_technique=req.indexing_technique,
            retrieval_config=retrieval_config,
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
                    },
                )
                session.add(process_rule)
                logger.info("KB %s: created process_rule with %s", kb.id, process_rule.rules)
            else:
                logger.warning("KB %s: no processing_rule provided", kb.id)

            await session.commit()

        logger.info(
            "Created knowledge base: %s (%s) model=%s dimension=%s",
            kb.name, kb.id, kb.embedding_model, kb.embedding_dimension,
        )
        return kb

    async def get_kb(self, kb_id: str, workspace_id: str) -> KnowledgeBase | None:
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            return await repo.get_kb(kb_id, workspace_id)

    async def list_kbs(self, workspace_id: str, page: int = 1, page_size: int = 20) -> tuple[list, int]:
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            return await repo.list_kbs(workspace_id, page, page_size)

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
                "retrieval_config": dict(kb.retrieval_config) if kb.retrieval_config else {},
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
        extraction_strategy: str = "auto",
        use_ocr: bool = False,
        use_layout: bool = False,
        use_table: bool = True,
        ocr_lang: str = "ch",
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
                extraction_strategy=extraction_strategy,
                use_ocr=use_ocr,
                use_layout=use_layout,
                use_table=use_table,
                ocr_lang=ocr_lang,
            )
        except Exception as exc:
            logger.warning("Celery unavailable, falling back to sync indexing: %s", str(exc))
            try:
                await self._index_document_from_object(
                    kb, doc, object_name=object_name,
                    extraction_strategy=extraction_strategy,
                    use_ocr=use_ocr,
                    use_layout=use_layout,
                    use_table=use_table,
                    ocr_lang=ocr_lang,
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
        extraction_strategy: str = "auto",
        use_ocr: bool = False,
        use_layout: bool = False,
        use_table: bool = True,
        ocr_lang: str = "ch",
    ) -> None:
        suffix = Path(doc.name or "").suffix
        temp_path = await self._object_storage.download_to_temporary_path(object_name, suffix=suffix)
        try:
            await self._index_document(
                kb, doc, file_path=temp_path,
                extraction_strategy=extraction_strategy,
                use_ocr=use_ocr,
                use_layout=use_layout,
                use_table=use_table,
                ocr_lang=ocr_lang,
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
        extraction_strategy: str = "auto",
        use_ocr: bool = False,
        use_layout: bool = False,
        use_table: bool = True,
        ocr_lang: str = "ch",
    ) -> None:
        _, _, _, index_processor, _ = await self._build_rag_components(kb)

        if file_path:
            from pathlib import Path
            suffix = Path(file_path).suffix.lower()

            # PDF 文件使用 DeepPdfExtractor 进行深度提取
            if suffix == ".pdf":
                from app.core.rag.extractor.deep_pdf_extractor import DeepPdfExtractor
                extractor = DeepPdfExtractor(
                    file_path,
                    source_name=doc.name,
                    strategy=extraction_strategy,
                    use_ocr=use_ocr,
                    use_layout=use_layout,
                    use_table=use_table,
                    ocr_lang=ocr_lang,
                )
                documents = extractor.extract()
            else:
                documents = await index_processor.extract(file_path, source_name=doc.name)
        elif content:
            documents = [Document(page_content=content, metadata={"source": doc.name})]
        else:
            raise ValueError("No file_path or content provided")

        chunks = await index_processor.transform(documents, DEFAULT_PROCESSING_RULE)
        doc_ids = await index_processor.load(kb.id, chunks)

        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            for i, (chunk, vector_id) in enumerate(zip(chunks, doc_ids)):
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
                    vector_id=vector_id,
                    position=i,
                )
                await repo.create_segment(segment)

            doc.content = "\n\n".join([item.page_content for item in documents])
            doc.word_count = len(doc.content)
            doc.token_count = doc.word_count // 2
            doc.status = "completed"
            await session.commit()

        logger.info("Indexed document %s into %d segments", doc.id, len(chunks))

    async def retrieve(self, kb_id: str, workspace_id: str, req: RetrieveRequest) -> RetrieveResponse:
        kb = await self.get_kb(kb_id, workspace_id)
        if not kb:
            raise ValueError(f"Knowledge base {kb_id} not found")

        _, _, _, _, retrieval_svc = await self._build_rag_components(kb)

        # 构建重排配置
        from app.core.rag.entities.retrieval_config import MetadataCondition, MetadataFilter, RerankingConfig, RerankingMode

        if req.reranking_config:
            # 如果有模型 ID，解析为模型名称
            reranking_model_name = req.reranking_config.reranking_model_name
            if req.reranking_config.reranking_model_id and not reranking_model_name:
                try:
                    from app.db.session_factory import session_factory
                    from app.services.model_service import ModelConfigService
                    async with session_factory.create_session() as model_session:
                        model_service = ModelConfigService(model_session)
                        model_config = await model_service.get_config_by_id(req.reranking_config.reranking_model_id, "rerank")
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

        documents = await retrieval_svc.retrieve(req.query, config)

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

        # 构建命中结果（segment_id + score）
        hit_results = []
        for doc in documents:
            hit_results.append({
                "segment_id": doc.metadata.get("segment_id") or doc.metadata.get("vector_id", ""),
                "document_id": doc.metadata.get("document_id", ""),
                "score": doc.metadata.get("score", 0.0),
                "content_preview": doc.page_content[:200],
            })

        # 记录查询日志（含命中结果关联）
        try:
            import uuid
            from app.models.knowledge import KnowledgeQuery
            from app.db.session_factory import session_factory

            query_record = KnowledgeQuery(
                id=str(uuid.uuid4()),
                knowledge_base_id=kb_id,
                workspace_id=workspace_id,
                content=req.query,
                source="test",  # 前端测试检索
                hit_results=hit_results,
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

                await session.commit()
            logger.info("Recorded query log: %d hits for '%s'", len(hit_results), req.query[:50])
        except Exception as exc:
            logger.warning("Failed to record query: %s", exc)

        return RetrieveResponse(query=req.query, results=results, total=len(results))

    async def preview_segmentation(self, req) -> tuple:
        """分段效果预览。

        根据给定的文本和处理规则，实时预览分段效果，不保存到数据库。
        """
        from app.core.rag.splitter.text_splitter import TextSplitter

        # 构建分段配置
        if req.mode == "custom" and req.rules:
            rules = ProcessingRule.model_validate(req.rules)
            segmentation_config = SegmentationConfig(
                mode="custom",
                parent_mode=rules.parent_mode,
                rules=rules,
            )
        else:
            segmentation_config = SegmentationConfig(
                mode="automatic",
                parent_mode="paragraph",
                rules=ProcessingRule(
                    parent_mode="paragraph",
                    rules={
                        "segmentation_type": "automatic",
                        "max_tokens": 1500,
                        "chunk_overlap": 100,
                    },
                ),
            )

        # 获取切分器
        text_splitter = TextSplitter.get_splitter(segmentation_config)

        # 执行切分（不保存）
        documents = text_splitter.split_documents([Document(page_content=req.text)])

        # 构建预览结果
        from app.schemas.knowledge import SegmentationPreviewItem

        segments = []
        for i, doc in enumerate(documents):
            content = doc.page_content
            char_count = len(content)
            word_count = len(content.split())
            token_count = text_splitter._num_tokens_from_string(content)
            segments.append(SegmentationPreviewItem(
                content=content,
                char_count=char_count,
                word_count=word_count,
                token_count=token_count,
                index=i + 1,
            ))

        return segments, len(segments)
