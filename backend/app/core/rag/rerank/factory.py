"""重排器工厂（统一创建和管理不同类型的重排器）。

支持：
1. WeightedReranker - 向量+关键词加权重排
2. ModelReranker - 基于外部 API 的模型重排
"""

from app.core.rag.entities.document import Document
from app.core.rag.rerank.base import BaseReranker
from app.core.rag.rerank.rerank_model import ModelReranker
from app.core.rag.rerank.weighted_rerank import WeightedReranker
from app.libs.logging import get_logger

logger = get_logger("rag.rerank.factory")


class RerankMode:
    """重排模式枚举。"""

    WEIGHTED_SCORE = "weighted_score"
    RERANKING_MODEL = "reranking_model"


class RerankFactory:
    """重排器工厂。

    根据配置创建对应的重排器实例，统一重排接口调用。
    """

    @classmethod
    def create_reranker(
        cls,
        mode: str,
        **kwargs,
    ) -> BaseReranker | None:
        """根据模式创建重排器。

        Args:
            mode: 重排模式（weighted_score / reranking_model）
            **kwargs: 重排器配置参数

        Returns:
            重排器实例，如果配置无效则返回 None
        """
        if mode == RerankMode.WEIGHTED_SCORE:
            return cls._create_weighted_reranker(**kwargs)
        elif mode == RerankMode.RERANKING_MODEL:
            return cls._create_model_reranker(**kwargs)
        else:
            logger.warning("Unknown rerank mode: %s", mode)
            return None

    @classmethod
    def _create_weighted_reranker(
        cls,
        vector_weight: float = 0.7,
        keyword_weight: float = 0.3,
        **kwargs,
    ) -> WeightedReranker:
        """创建加权重排器。"""
        return WeightedReranker(
            vector_weight=vector_weight,
            keyword_weight=keyword_weight,
        )

    @classmethod
    def _create_model_reranker(
        cls,
        base_url: str = "",
        is_full_url: bool = False,
        api_key: str = "",
        model: str = "rerank-multilingual-v3.0",
        **kwargs,
    ) -> ModelReranker | None:
        """创建模型重排器。"""
        if not base_url or not api_key:
            logger.debug("Model reranker not configured, skipping")
            return None

        return ModelReranker(
            base_url=base_url,
            is_full_url=is_full_url,
            api_key=api_key,
            model=model,
        )

    @classmethod
    async def rerank(
        cls,
        mode: str,
        query: str,
        documents: list[Document],
        top_k: int = 5,
        score_threshold: float = 0.0,
        threshold_enabled: bool = False,
        **kwargs,
    ) -> list[Document]:
        """统一重排接口。

        Args:
            mode: 重排模式
            query: 查询文本
            documents: 待重排的文档列表
            top_k: 返回数量
            score_threshold: 分数阈值
            threshold_enabled: 是否启用阈值
            **kwargs: 重排器额外参数

        Returns:
            重排后的文档列表
        """
        if not documents:
            return []

        reranker = cls.create_reranker(mode, **kwargs)
        if reranker is None:
            logger.info("No reranker available, returning original documents")
            return documents[:top_k]

        return await reranker.rerank(
            query=query,
            documents=documents,
            top_k=top_k,
            score_threshold=score_threshold,
            threshold_enabled=threshold_enabled,
        )
