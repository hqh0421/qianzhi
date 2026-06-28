"""索引管线 - 带状态机、进度回调和错误重试的完整索引流程。

提供完整的文档索引管线：
1. 状态机管理索引状态
2. 进度回调实时更新
3. 失败重试机制
4. 异常处理与恢复
"""

import asyncio
import time
from enum import Enum
from typing import Any, Callable, Protocol

from app.core.rag.embedding.base import BaseEmbedding
from app.core.rag.entities.document import Document
from app.core.rag.entities.processing_config import ProcessingRule
from app.core.rag.index_processor.base import BaseIndexProcessor
from app.core.rag.keyword.base import BaseKeywordStore
from app.core.rag.vector_store.base import BaseVectorStore
from app.libs.logging import get_logger

logger = get_logger("rag.index_pipeline")


class IndexState(str, Enum):
    """索引状态枚举。"""
    PENDING = "pending"
    EXTRACTING = "extracting"
    TRANSFORMING = "transforming"
    EMBEDDING = "embedding"
    LOADING = "loading"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ProgressCallback(Protocol):
    """进度回调协议。"""
    async def __call__(
        self,
        state: IndexState,
        progress: float,
        message: str,
        **kwargs: Any,
    ) -> None: ...


class RetryConfig:
    """重试配置。"""

    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        exponential_base: float = 2.0,
        retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.retryable_exceptions = retryable_exceptions


class IndexResult:
    """索引结果。"""

    def __init__(
        self,
        success: bool,
        document_ids: list[str] | None = None,
        error: str | None = None,
        state: IndexState = IndexState.COMPLETED,
        elapsed_time: float = 0.0,
        chunk_count: int = 0,
    ):
        self.success = success
        self.document_ids = document_ids or []
        self.error = error
        self.state = state
        self.elapsed_time = elapsed_time
        self.chunk_count = chunk_count


class IndexPipeline:
    """索引管线。

    管理完整的文档索引流程，支持：
    - 状态机控制
    - 进度回调
    - 错误重试
    - 取消操作
    """

    def __init__(
        self,
        index_processor: BaseIndexProcessor,
        embedding: BaseEmbedding,
        retry_config: RetryConfig | None = None,
    ):
        """初始化索引管线。

        Args:
            index_processor: 索引处理器
            embedding: 嵌入模型
            retry_config: 重试配置
        """
        self.index_processor = index_processor
        self.embedding = embedding
        self.retry_config = retry_config or RetryConfig()
        self._cancelled = False
        self._progress_callback: ProgressCallback | None = None
        self._current_state = IndexState.PENDING

    def set_progress_callback(self, callback: ProgressCallback) -> None:
        """设置进度回调。

        Args:
            callback: 进度回调函数
        """
        self._progress_callback = callback

    def cancel(self) -> None:
        """取消索引操作。"""
        self._cancelled = True
        self._current_state = IndexState.CANCELLED
        logger.info("Index operation cancelled")

    async def _notify_progress(
        self,
        state: IndexState,
        progress: float,
        message: str,
        **kwargs: Any,
    ) -> None:
        """通知进度更新。"""
        self._current_state = state
        if self._progress_callback:
            try:
                await self._progress_callback(
                    state=state,
                    progress=progress,
                    message=message,
                    **kwargs,
                )
            except Exception as e:
                logger.warning("Progress callback failed: %s", e)

    async def _retry_async(self, func: Callable, *args: Any, **kwargs: Any) -> Any:
        """带重试的异步调用。

        Args:
            func: 异步函数
            *args: 位置参数
            **kwargs: 关键字参数

        Returns:
            函数返回值

        Raises:
            Exception: 最后一次重试仍然失败的异常
        """
        last_exception = None

        for attempt in range(self.retry_config.max_retries + 1):
            try:
                return await func(*args, **kwargs)
            except self.retry_config.retryable_exceptions as e:
                last_exception = e
                if attempt == self.retry_config.max_retries:
                    logger.error(
                        "Operation failed after %d retries: %s",
                        self.retry_config.max_retries,
                        str(e),
                    )
                    raise

                # 计算退避延迟
                delay = min(
                    self.retry_config.base_delay * (self.retry_config.exponential_base ** attempt),
                    self.retry_config.max_delay,
                )
                logger.warning(
                    "Attempt %d failed, retrying in %.1f seconds: %s",
                    attempt + 1,
                    delay,
                    str(e),
                )
                await asyncio.sleep(delay)

        raise last_exception

    async def index(
        self,
        file_path: str,
        knowledge_base_id: str,
        processing_rule: ProcessingRule,
        source_name: str | None = None,
        **kwargs: Any,
    ) -> IndexResult:
        """执行完整的索引流程。

        Args:
            file_path: 文件路径
            knowledge_base_id: 知识库 ID
            processing_rule: 处理规则
            source_name: 来源名称
            **kwargs: 额外参数

        Returns:
            索引结果
        """
        self._cancelled = False
        start_time = time.monotonic()

        try:
            # Step 1: 提取
            await self._notify_progress(
                IndexState.EXTRACTING,
                0.0,
                f"Extracting content from {file_path}",
            )

            if self._cancelled:
                return self._cancelled_result(start_time)

            documents = await self._retry_async(
                self.index_processor.extract,
                file_path,
                source_name,
            )

            if not documents:
                return self._failed_result(
                    start_time,
                    "No content extracted from file",
                )

            await self._notify_progress(
                IndexState.EXTRACTING,
                25.0,
                f"Extracted {len(documents)} document(s)",
            )

            # Step 2: 转换
            await self._notify_progress(
                IndexState.TRANSFORMING,
                25.0,
                "Transforming documents (cleaning + splitting)",
            )

            if self._cancelled:
                return self._cancelled_result(start_time)

            chunks = await self._retry_async(
                self.index_processor.transform,
                documents,
                processing_rule,
            )

            await self._notify_progress(
                IndexState.TRANSFORMING,
                50.0,
                f"Generated {len(chunks)} chunk(s)",
            )

            # Step 3: 向量化
            await self._notify_progress(
                IndexState.EMBEDDING,
                50.0,
                f"Embedding {len(chunks)} chunk(s)",
            )

            if self._cancelled:
                return self._cancelled_result(start_time)

            texts = [chunk.page_content for chunk in chunks]
            embeddings = await self._retry_async(
                self.embedding.embed_documents,
                texts,
            )

            await self._notify_progress(
                IndexState.EMBEDDING,
                75.0,
                "Embedding completed",
            )

            # Step 4: 加载
            await self._notify_progress(
                IndexState.LOADING,
                75.0,
                f"Loading {len(chunks)} chunk(s) to storage",
            )

            if self._cancelled:
                return self._cancelled_result(start_time)

            doc_ids = await self._retry_async(
                self.index_processor.load,
                knowledge_base_id,
                chunks,
                embeddings,
                **kwargs,
            )

            await self._notify_progress(
                IndexState.COMPLETED,
                100.0,
                f"Indexing completed. {len(doc_ids)} chunk(s) indexed.",
            )

            elapsed = time.monotonic() - start_time
            return IndexResult(
                success=True,
                document_ids=doc_ids,
                state=IndexState.COMPLETED,
                elapsed_time=elapsed,
                chunk_count=len(doc_ids),
            )

        except Exception as e:
            elapsed = time.monotonic() - start_time
            logger.error("Indexing failed: %s", str(e), exc_info=True)

            await self._notify_progress(
                IndexState.FAILED,
                0.0,
                f"Indexing failed: {str(e)}",
            )

            return IndexResult(
                success=False,
                error=str(e),
                state=IndexState.FAILED,
                elapsed_time=elapsed,
            )

    async def index_texts(
        self,
        texts: list[str],
        knowledge_base_id: str,
        processing_rule: ProcessingRule,
        **kwargs: Any,
    ) -> IndexResult:
        """索引纯文本列表。

        Args:
            texts: 文本列表
            knowledge_base_id: 知识库 ID
            processing_rule: 处理规则
            **kwargs: 额外参数

        Returns:
            索引结果
        """
        self._cancelled = False
        start_time = time.monotonic()

        try:
            # 将文本转为 Document
            documents = [Document(page_content=t) for t in texts]

            # 转换
            await self._notify_progress(
                IndexState.TRANSFORMING,
                20.0,
                "Transforming texts",
            )

            chunks = await self._retry_async(
                self.index_processor.transform,
                documents,
                processing_rule,
            )

            # 向量化
            await self._notify_progress(
                IndexState.EMBEDDING,
                50.0,
                f"Embedding {len(chunks)} chunk(s)",
            )

            texts_to_embed = [c.page_content for c in chunks]
            embeddings = await self._retry_async(
                self.embedding.embed_documents,
                texts_to_embed,
            )

            # 加载
            await self._notify_progress(
                IndexState.LOADING,
                80.0,
                "Loading to storage",
            )

            doc_ids = await self._retry_async(
                self.index_processor.load,
                knowledge_base_id,
                chunks,
                embeddings,
                **kwargs,
            )

            elapsed = time.monotonic() - start_time
            await self._notify_progress(
                IndexState.COMPLETED,
                100.0,
                f"Indexing completed. {len(doc_ids)} chunk(s) indexed.",
            )

            return IndexResult(
                success=True,
                document_ids=doc_ids,
                state=IndexState.COMPLETED,
                elapsed_time=elapsed,
                chunk_count=len(doc_ids),
            )

        except Exception as e:
            elapsed = time.monotonic() - start_time
            logger.error("Text indexing failed: %s", str(e), exc_info=True)

            await self._notify_progress(
                IndexState.FAILED,
                0.0,
                f"Indexing failed: {str(e)}",
            )

            return IndexResult(
                success=False,
                error=str(e),
                state=IndexState.FAILED,
                elapsed_time=elapsed,
            )

    @staticmethod
    def _cancelled_result(start_time: float) -> IndexResult:
        """创建取消结果。"""
        return IndexResult(
            success=False,
            error="Operation cancelled",
            state=IndexState.CANCELLED,
            elapsed_time=time.monotonic() - start_time,
        )

    @staticmethod
    def _failed_result(start_time: float, error: str) -> IndexResult:
        """创建失败结果。"""
        return IndexResult(
            success=False,
            error=error,
            state=IndexState.FAILED,
            elapsed_time=time.monotonic() - start_time,
        )

    @property
    def current_state(self) -> IndexState:
        """当前状态。"""
        return self._current_state
