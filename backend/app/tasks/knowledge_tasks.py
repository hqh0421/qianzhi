"""Knowledge document indexing tasks."""

import asyncio
import re
from pathlib import Path
from sqlalchemy import select, update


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
    extraction_strategy: str = "auto",
    use_ocr: bool = False,
    use_layout: bool = False,
    use_table: bool = True,
    ocr_lang: str = "ch",
):
    """Index one uploaded or manual knowledge document."""
    logger.info(
        "Starting indexing task: kb=%s doc=%s source=%s strategy=%s",
        knowledge_base_id,
        document_id,
        source_type,
        extraction_strategy,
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
            kb = session.get(KnowledgeBase, knowledge_base_id)
            if not kb:
                raise ValueError(f"Knowledge base {knowledge_base_id} not found")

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
            ).limit(1)
            mc = session.execute(stmt).scalar_one_or_none()
            if not mc:
                fallback_stmt = (
                    select(ModelConfig)
                    .where(
                        ModelConfig.model_type == "text-embedding",
                        ModelConfig.enabled.is_(True),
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

        dimension = 1024 if "bge" in embedding_model_name else (3072 if "large" in embedding_model_name else 1536)
        vector_store = PgVectorStore(collection_name=kb.id, dimension=dimension)
        keyword_store = PgKeywordStore(collection_name=kb.id)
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
                    # PDF 文件使用 DeepPdfExtractor 进行深度提取
                    if suffix.lower() == ".pdf":
                        from app.core.rag.extractor.deep_pdf_extractor import DeepPdfExtractor
                        extractor = DeepPdfExtractor(
                            temp_path,
                            source_name=file_name,
                            strategy=extraction_strategy,
                            use_ocr=use_ocr,
                            use_layout=use_layout,
                            use_table=use_table,
                            ocr_lang=ocr_lang,
                        )
                        documents = extractor.extract()
                    else:
                        documents = loop.run_until_complete(index_processor.extract(temp_path, source_name=file_name))
                finally:
                    storage.cleanup_temporary_path(temp_path)
            elif content:
                documents = [Document(page_content=content, metadata={"source": file_name})]
            else:
                raise ValueError("No object_name or content provided")

            # 读取知识库的处理规则配置
            with session_factory() as session:
                stmt = select(KnowledgeProcessRule).where(
                    KnowledgeProcessRule.knowledge_base_id == knowledge_base_id,
                    KnowledgeProcessRule.workspace_id == workspace_id,
                ).limit(1)
                result = session.execute(stmt)
                db_rule = result.scalar_one_or_none()

            if db_rule and db_rule.rules:
                rules = db_rule.rules
                separator = rules.get("separator", "\n")
                max_tokens = rules.get("chunk_token_num", 1500)
                chunk_overlap = rules.get("chunk_overlap", 100)
                mode = db_rule.mode
            else:
                separator = "\n"
                max_tokens = 1500
                chunk_overlap = 100
                mode = "automatic"

            rule = ProcessingRule(
                mode=mode,
                segmentation=SegmentationConfig(
                    separator=separator,
                    max_tokens=max_tokens,
                    chunk_overlap=chunk_overlap,
                ),
            )
            chunks = loop.run_until_complete(index_processor.transform(documents, rule))
            doc_ids = loop.run_until_complete(index_processor.load(kb.id, chunks))
        finally:
            loop.close()

        import uuid

        with session_factory() as session:
            for i, (chunk, vector_id) in enumerate(zip(chunks, doc_ids)):
                # 从 Document.content_type 获取类型（由提取器设置）
                content = chunk.page_content
                content_type = chunk.content_type

                segment = DocumentSegment(
                    id=chunk.metadata.get("doc_id", str(uuid.uuid4())),
                    knowledge_base_id=knowledge_base_id,
                    document_id=document_id,
                    workspace_id=workspace_id,
                    content=content,
                    content_type=content_type,
                    token_count=len(content) // 2,
                    vector_id=vector_id,
                    position=i,
                )
                session.add(segment)

            full_content = "\n\n".join(item.page_content for item in documents)
            session.execute(
                update(KnowledgeDocument)
                .where(KnowledgeDocument.id == document_id)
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
    for doc_id in document_ids:
        index_document_task.delay(
            knowledge_base_id=knowledge_base_id,
            document_id=doc_id,
            workspace_id=workspace_id,
        )
