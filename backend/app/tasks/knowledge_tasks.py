"""Knowledge document indexing tasks."""

import asyncio
import json
import re
from pathlib import Path
from sqlalchemy import delete, select, update


def _detect_content_type(content: str) -> str:
    """检测内容类型（对标 RAGFlow 10 种版面类型）。"""
    stripped = content.strip()
    if not stripped:
        return "text"

    if stripped.startswith("<table"):
        return "table"
    if stripped.startswith("$$") and stripped.endswith("$$"):
        return "equation"
    if stripped.startswith("$") and stripped.endswith("$") and len(stripped) > 2:
        return "equation"
    if stripped.startswith("<img") or stripped.startswith("!["):
        return "figure"
    if re.match(r"^(图|图表|图片|Figure|Fig\.?)\s*\d+", stripped, re.IGNORECASE):
        return "figure_caption"
    if re.match(r"^(表|表格|Table)\s*\d+", stripped, re.IGNORECASE):
        return "table_caption"
    if stripped.startswith("#") and len(stripped) < 200:
        return "title"
    if re.match(r"^\[\d+\]", stripped):
        return "reference"

    return "text"

from sqlalchemy import create_engine, select, update
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.libs.logging import get_logger
from app.services.object_storage_service import ObjectStorageService
from app.tasks import celery_app

logger = get_logger("tasks.knowledge")

_sync_engine = None


def _require_workspace_id(workspace_id: str) -> str:
    """Reject unscoped worker jobs before they can touch any tenant data."""
    normalized = str(workspace_id or "").strip()
    if not normalized:
        raise ValueError("知识库后台任务缺少 workspace_id")
    return normalized


def _get_sync_session_factory():
    """Get a sync Session factory for Celery worker tasks."""
    global _sync_engine
    if _sync_engine is None:
        sync_url = settings.database_url.replace("+asyncpg", "").replace("asyncpg", "psycopg2")
        _sync_engine = create_engine(
            sync_url,
            echo=False,
            pool_size=2,
            max_overflow=2,
            pool_pre_ping=True,
        )
    return sessionmaker(bind=_sync_engine, expire_on_commit=False)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def index_document_task(
    self,
    knowledge_base_id: str,
    document_id: str,
    workspace_id: str,
    file_name: str = "",
    file_id: str = "",
    object_name: str | None = None,
    content: str | None = None,
    source_type: str = "upload",
):
    """Index one uploaded or manual knowledge document."""
    workspace_id = _require_workspace_id(workspace_id)
    logger.info(
        "Starting indexing task: kb=%s doc=%s source=%s",
        knowledge_base_id,
        document_id,
        source_type,
    )

    session_factory = _get_sync_session_factory()

    from app.models.knowledge import DocumentSegment, KnowledgeBase, KnowledgeDocument, KnowledgeProcessRule

    try:
        with session_factory() as session:
            session.execute(
                update(KnowledgeDocument)
                .where(
                    KnowledgeDocument.id == document_id,
                    KnowledgeDocument.workspace_id == workspace_id,
                )
                .values(status="processing", error_message="")
            )
            session.commit()

        with session_factory() as session:
            kb = session.execute(
                select(KnowledgeBase).where(
                    KnowledgeBase.id == knowledge_base_id,
                    KnowledgeBase.workspace_id == workspace_id,
                )
            ).scalar_one_or_none()
            if not kb:
                # 知识库可能在任务排队期间被删除，或 worker 仍持有旧任务；这是不可重试的永久状态。
                logger.warning("Skip indexing orphan task: knowledge base %s no longer exists", knowledge_base_id)
                session.execute(
                    update(KnowledgeDocument)
                    .where(KnowledgeDocument.id == document_id, KnowledgeDocument.workspace_id == workspace_id)
                    .values(status="error", error_message="知识库不存在或已删除，索引任务已取消")
                )
                session.commit()
                return {"status": "skipped", "reason": "knowledge_base_not_found"}

        embedding_provider = kb.embedding_provider or "openai"
        embedding_model_name = kb.embedding_model or "text-embedding-3-small"

        if embedding_provider == "ollama":
            base_url = "http://localhost:11434/v1"
            api_key = "ollama"
        else:
            base_url = getattr(settings, "model_base_url", "https://api.openai.com/v1")
            api_key = getattr(settings, "model_api_key", "")

        with session_factory() as session:
            from app.models.model_config import ModelConfig

            stmt = select(ModelConfig).where(
                ModelConfig.provider_id == embedding_provider,
                ModelConfig.model == embedding_model_name,
                ModelConfig.model_type == "text-embedding",
                ModelConfig.enabled.is_(True),
                ModelConfig.workspace_id == workspace_id,
            ).limit(1)
            mc = session.execute(stmt).scalar_one_or_none()
            if not mc:
                fallback_stmt = (
                    select(ModelConfig)
                    .where(
                        ModelConfig.model_type == "text-embedding",
                        ModelConfig.enabled.is_(True),
                        ModelConfig.workspace_id == workspace_id,
                    )
                    .order_by(ModelConfig.is_default.desc(), ModelConfig.updated_at.desc())
                    .limit(1)
                )
                mc = session.execute(fallback_stmt).scalar_one_or_none()

        if mc:
            embedding_provider = mc.provider_id or embedding_provider
            embedding_model_name = mc.model or embedding_model_name
            base_url = mc.base_url or base_url
            api_key = mc.api_key or api_key
            is_full_url = getattr(mc, "is_full_url", False)
        else:
            is_full_url = False

        logger.info(
            "Using embedding model: provider=%s model=%s base_url=%s",
            embedding_provider,
            embedding_model_name,
            base_url,
        )

        from app.core.rag.embedding.openai_embedding import OpenAIEmbedding
        from app.core.rag.entities.document import Document
        from app.core.rag.entities.processing_config import ProcessingRule, SegmentationConfig
        from app.core.rag.index_processor.paragraph_processor import ParagraphIndexProcessor
        from app.core.rag.index_processor.parent_child_processor import (
            ParentChildIndexProcessor,
            ParentChildConfig,
        )
        from app.core.rag.keyword.pg_keyword import PgKeywordStore
        from app.core.rag.vector_store.pgvector_store import PgVectorStore
        from app.db.session_factory import configure as configure_sf

        new_engine = create_async_engine(
            settings.database_url,
            echo=False,
            pool_size=2,
            max_overflow=2,
            pool_pre_ping=True,
            pool_recycle=300,
        )
        configure_sf(new_engine)

        embedding = OpenAIEmbedding(
            base_url=base_url,
            is_full_url=is_full_url,
            api_key=api_key,
            model=embedding_model_name,
        )

        # 优先使用 KB 上存储的维度（创建时已解析），兜底用启发式
        dimension = kb.embedding_dimension or (
            1024 if "bge" in embedding_model_name
            else (3072 if "large" in embedding_model_name else 1536)
        )
        vector_store = PgVectorStore(collection_name=kb.id, dimension=dimension)
        keyword_store = PgKeywordStore(collection_name=kb.id)

        # 检查是否使用父子分段模式
        chunk_mode = "normal"
        with session_factory() as session:
            stmt = select(KnowledgeProcessRule).where(
                KnowledgeProcessRule.knowledge_base_id == knowledge_base_id,
                KnowledgeProcessRule.workspace_id == workspace_id,
            ).limit(1)
            result = session.execute(stmt)
            db_rule = result.scalar_one_or_none()
            task_rules = dict(db_rule.rules) if db_rule and db_rule.rules else {}
            task_rule_mode = db_rule.mode if db_rule else "automatic"
            effective_strategy = task_rules.get("strategy") or task_rules.get("chunk_mode")
            if effective_strategy == "parent_child":
                chunk_mode = "parent_child"

        if chunk_mode == "parent_child":
            index_processor = ParentChildIndexProcessor(
                vector_store=vector_store,
                keyword_store=keyword_store,
                embedding=embedding,
                config=ParentChildConfig(
                    parent_chunk_size=int(db_rule.rules.get("parent_chunk_size", 2000)),
                    child_chunk_size=int(db_rule.rules.get("child_chunk_size", 400)),
                    parent_overlap=int(db_rule.rules.get("chunk_overlap", 100)),
                    child_overlap=int(db_rule.rules.get("chunk_overlap", 50)),
                ),
            )
        else:
            index_processor = ParagraphIndexProcessor(
                vector_store=vector_store,
                keyword_store=keyword_store,
                embedding=embedding,
            )

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            if object_name:
                storage = ObjectStorageService()
                suffix = Path(file_name or "").suffix
                temp_path = loop.run_until_complete(storage.download_to_temporary_path(object_name, suffix=suffix))
                try:
                    from app.core.rag.extractor.extract_processor import ExtractProcessor
                    documents = ExtractProcessor.extract(
                        temp_path,
                        source_name=file_name,
                        parser_id=kb.parser_id,
                    )
                finally:
                    storage.cleanup_temporary_path(temp_path)
            elif content:
                documents = [Document(page_content=content, metadata={"source": file_name})]
            else:
                raise ValueError("No object_name or content provided")

            for extracted_document in documents:
                extracted_document.metadata["knowledge_document_id"] = document_id

            # 读取知识库的处理规则配置
            if task_rules:
                rules = task_rules
                rule_snapshot = json.dumps(rules, sort_keys=True, ensure_ascii=False)
                separator = rules.get("separator", "\n")
                max_tokens = rules.get("chunk_token_num", 1500)
                chunk_overlap = rules.get("chunk_overlap", 100)
                strategy = rules.get("strategy", "recursive")
                similarity_threshold = rules.get("similarity_threshold", .75)
                window_size = rules.get("window_size")
                window_step = rules.get("window_step")
                mode = task_rule_mode
            else:
                rule_snapshot = json.dumps({}, sort_keys=True)
                separator = "\n"
                max_tokens = 1500
                chunk_overlap = 100
                strategy = "recursive"
                similarity_threshold = .75
                window_size = None
                window_step = None
                mode = "automatic"

            rule = ProcessingRule(
                mode=mode,
                segmentation=SegmentationConfig(
                    separator=separator,
                    max_tokens=max_tokens,
                    chunk_overlap=chunk_overlap,
                    strategy=strategy,
                    similarity_threshold=similarity_threshold,
                    window_size=window_size,
                    window_step=window_step,
                ),
            )
            chunks = loop.run_until_complete(index_processor.transform(documents, rule))
            doc_ids = loop.run_until_complete(index_processor.load(kb.id, chunks))

            # A document upload and a settings-triggered reindex may overlap.  Do
            # not allow a slow task created with an older rule to overwrite the
            # segments produced by the newer rule.
            with session_factory() as session:
                current_rule = session.execute(
                    select(KnowledgeProcessRule).where(
                        KnowledgeProcessRule.knowledge_base_id == knowledge_base_id,
                        KnowledgeProcessRule.workspace_id == workspace_id,
                    ).limit(1)
                ).scalar_one_or_none()
                current_snapshot = json.dumps(
                    current_rule.rules if current_rule and current_rule.rules else {},
                    sort_keys=True,
                    ensure_ascii=False,
                )
            if current_snapshot != rule_snapshot:
                if doc_ids:
                    loop.run_until_complete(vector_store.delete_by_ids(list(doc_ids)))
                logger.warning(
                    "Discarded stale indexing result: kb=%s doc=%s rule changed while task was running",
                    knowledge_base_id,
                    document_id,
                )
                return {"status": "stale", "reason": "process_rule_changed"}
        finally:
            loop.close()

        import uuid

        with session_factory() as session:
            # 先清理已存在的 segments（处理重试场景）
            session.execute(
                delete(DocumentSegment).where(
                    DocumentSegment.knowledge_base_id == knowledge_base_id,
                    DocumentSegment.document_id == document_id,
                    DocumentSegment.workspace_id == workspace_id,
                )
            )

            stored_chunks = []
            for chunk in chunks:
                stored_chunks.append(chunk)
                stored_chunks.extend(chunk.children or [])
            vector_ids = set(doc_ids)
            for i, chunk in enumerate(stored_chunks):
                # 从 Document.content_type 获取类型（由提取器设置）
                content = chunk.page_content
                content_type = chunk.content_type

                # 父子分段模式：父块没有向量索引，vector_id 置空
                # 子块只存储在向量库中，不创建 DocumentSegment
                # 普通模式：vector_id 是向量库中的真实 ID
                is_parent_chunk = chunk.metadata.get("chunk_type") == "parent" or (chunk.children is not None and len(chunk.children) > 0)
                segment_vector_id = "" if is_parent_chunk else (chunk.metadata.get("doc_id", "") if chunk.metadata.get("doc_id", "") in vector_ids else "")

                segment = DocumentSegment(
                    id=chunk.metadata.get("doc_id", str(uuid.uuid4())),
                    knowledge_base_id=knowledge_base_id,
                    document_id=document_id,
                    workspace_id=workspace_id,
                    content=content,
                    content_type=content_type,
                    token_count=len(content) // 2,
                    vector_id=segment_vector_id,
                    position=i,
                    block_type=chunk.metadata.get("chunk_type", "chunk"),
                    parent_id=chunk.metadata.get("parent_id", ""),
                    start_position=int(chunk.metadata.get("start_position", 0)),
                )
                session.add(segment)

            full_content = "\n\n".join(item.page_content for item in documents)
            session.execute(
                update(KnowledgeDocument)
                .where(KnowledgeDocument.id == document_id, KnowledgeDocument.workspace_id == workspace_id)
                .values(
                    status="completed",
                    content=full_content,
                    word_count=len(full_content),
                    token_count=len(full_content) // 2,
                )
            )
            session.commit()

        logger.info("Indexed %d segments for document %s", len(chunks), document_id)

    except Exception as exc:
        logger.error("Indexing failed: doc=%s error=%s", document_id, str(exc))
        try:
            with session_factory() as session:
                session.execute(
                    update(KnowledgeDocument)
                    .where(KnowledgeDocument.id == document_id, KnowledgeDocument.workspace_id == workspace_id)
                    .values(status="error", error_message=str(exc)[:500])
                )
                session.commit()
        except Exception:
            pass

        raise self.retry(exc=exc)


@celery_app.task
def batch_index_documents_task(
    knowledge_base_id: str,
    document_ids: list[str],
    workspace_id: str,
):
    """Index multiple documents by dispatching per-document tasks."""
    workspace_id = _require_workspace_id(workspace_id)
    for doc_id in document_ids:
        index_document_task.delay(
            knowledge_base_id=knowledge_base_id,
            document_id=doc_id,
            workspace_id=workspace_id,
        )
