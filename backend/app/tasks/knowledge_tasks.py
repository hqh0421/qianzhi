"""知识库异步索引任务（对标 Dify tasks/document_indexing_task.py）。"""

import asyncio
import os

from sqlalchemy import create_engine, select, update
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.tasks import celery_app
from app.libs.logging import get_logger

logger = get_logger("tasks.knowledge")

# Celery 任务使用同步 Engine（避免 asyncpg + asyncio.run 事件循环冲突）
_sync_engine = None


def _get_sync_session_factory():
    """获取同步 Session Factory（惰性初始化）。"""
    global _sync_engine
    if _sync_engine is None:
        # 将 asyncpg URL 转为 psycopg2 URL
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
    file_path: str | None = None,
    file_name: str = "",
    content: str | None = None,
    source_type: str = "upload",
):
    """异步索引文档。"""
    logger.info(
        "Starting indexing task: kb=%s doc=%s source=%s",
        knowledge_base_id,
        document_id,
        source_type,
    )

    SessionFactory = _get_sync_session_factory()

    from app.models.knowledge import KnowledgeBase, KnowledgeDocument, DocumentSegment

    try:
        # 1. 更新状态为 processing
        with SessionFactory() as session:
            session.execute(
                update(KnowledgeDocument)
                .where(
                    KnowledgeDocument.id == document_id,
                    KnowledgeDocument.workspace_id == workspace_id,
                )
                .values(status="processing", error_message="")
            )
            session.commit()

        # 2. 获取知识库配置
        with SessionFactory() as session:
            kb = session.get(KnowledgeBase, knowledge_base_id)
            if not kb:
                raise ValueError(f"Knowledge base {knowledge_base_id} not found")

        # 3. 构建 RAG 组件
        embedding_provider = kb.embedding_provider or "openai"
        embedding_model_name = kb.embedding_model or "text-embedding-3-small"

        if embedding_provider == "ollama":
            base_url = "http://localhost:11434/v1"
            api_key = "ollama"
        else:
            base_url = getattr(settings, "model_base_url", "https://api.openai.com/v1")
            api_key = getattr(settings, "model_api_key", "")

        # 尝试从数据库读取模型配置
        with SessionFactory() as session:
            from app.models.model_config import ModelConfig
            stmt = select(ModelConfig).where(
                ModelConfig.provider_id == embedding_provider,
                ModelConfig.model == embedding_model_name,
                ModelConfig.model_type == "text-embedding",
                ModelConfig.enabled.is_(True),
            ).limit(1)
            result = session.execute(stmt)
            mc = result.scalar_one_or_none()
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

        logger.info("Using embedding model: provider=%s model=%s base_url=%s", embedding_provider, embedding_model_name, base_url)

        from app.core.rag.embedding.openai_embedding import OpenAIEmbedding
        from app.core.rag.index_processor.paragraph_processor import ParagraphIndexProcessor
        from app.core.rag.keyword.pg_keyword import PgKeywordStore
        from app.core.rag.vector_store.pgvector_store import PgVectorStore
        from app.core.rag.entities.document import Document
        from app.core.rag.entities.processing_config import ProcessingRule, SegmentationConfig

        # 为本次任务创建新的异步 Session Factory（避免事件循环冲突）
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

        # 向量维度根据模型设置
        dimension = 1024 if "bge" in embedding_model_name else (3072 if "large" in embedding_model_name else 1536)
        vector_store = PgVectorStore(collection_name=kb.id, dimension=dimension)
        keyword_store = PgKeywordStore(collection_name=kb.id)

        index_processor = ParagraphIndexProcessor(
            vector_store=vector_store,
            keyword_store=keyword_store,
            embedding=embedding,
        )

        # 4. 提取文档（使用独立事件循环运行异步代码）
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            if file_path:
                documents = loop.run_until_complete(index_processor.extract(file_path))
            elif content:
                documents = [Document(page_content=content, metadata={"source": file_name})]
            else:
                raise ValueError("No file_path or content provided")

            # 5. 转换（清洗 + 切分）
            rule = ProcessingRule(
                mode="automatic",
                segmentation=SegmentationConfig(separator="\n", max_tokens=500, chunk_overlap=50),
            )
            chunks = loop.run_until_complete(index_processor.transform(documents, rule))

            # 6. 加载到存储
            doc_ids = loop.run_until_complete(index_processor.load(kb.id, chunks))
        finally:
            loop.close()

        # 7. 保存片段到数据库（同步）
        import uuid
        with SessionFactory() as session:
            for i, (chunk, vector_id) in enumerate(zip(chunks, doc_ids)):
                segment = DocumentSegment(
                    id=chunk.metadata.get("doc_id", str(uuid.uuid4())),
                    knowledge_base_id=knowledge_base_id,
                    document_id=document_id,
                    workspace_id=workspace_id,
                    content=chunk.page_content,
                    token_count=len(chunk.page_content) // 2,
                    vector_id=vector_id,
                    position=i,
                )
                session.add(segment)

            full_content = "\n\n".join([d.page_content for d in documents])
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

        # 8. 清理上传的文件
        if file_path and os.path.exists(file_path):
            try:
                os.unlink(file_path)
                logger.info("Cleaned up file: %s", file_path)
            except OSError:
                pass

        logger.info("Indexed %d segments for document %s", len(chunks), document_id)

    except Exception as e:
        logger.error("Indexing failed: doc=%s error=%s", document_id, str(e))
        # 更新文档状态为 error
        try:
            with SessionFactory() as session:
                session.execute(
                    update(KnowledgeDocument)
                    .where(KnowledgeDocument.id == document_id, KnowledgeDocument.workspace_id == workspace_id)
                    .values(status="error", error_message=str(e)[:500])
                )
                session.commit()
        except Exception:
            pass

        raise self.retry(exc=e)


@celery_app.task
def batch_index_documents_task(
    knowledge_base_id: str,
    document_ids: list[str],
    workspace_id: str,
):
    """批量索引多个文档。"""
    for doc_id in document_ids:
        index_document_task.delay(
            knowledge_base_id=knowledge_base_id,
            document_id=doc_id,
            workspace_id=workspace_id,
        )
