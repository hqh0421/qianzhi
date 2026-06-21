"""检索服务（对标 Dify core/rag/datasource/retrieval_service.py）。

提供语义检索、全文检索、混合检索，支持重排。
"""

from app.core.rag.entities.document import Document
from app.core.rag.entities.retrieval_config import RetrievalConfig, RetrievalMethod
from app.core.rag.embedding.base import BaseEmbedding
from app.core.rag.keyword.base import BaseKeywordStore
from app.core.rag.rerank.base import ScoreFilter
from app.core.rag.rerank.weighted_rerank import WeightedReranker
from app.core.rag.rerank.rerank_model import ModelReranker
from app.core.rag.vector_store.base import BaseVectorStore
from app.libs.logging import get_logger

logger = get_logger("rag.retrieval")


class RetrievalService:
    """RAG 检索服务。"""

    def __init__(
        self,
        vector_store: BaseVectorStore,
        keyword_store: BaseKeywordStore | None,
        embedding: BaseEmbedding,
        reranker: WeightedReranker | ModelReranker | None = None,
    ):
        self.vector_store = vector_store
        self.keyword_store = keyword_store
        self.embedding = embedding
        self.reranker = reranker

    async def retrieve(
        self,
        query: str,
        config: RetrievalConfig,
    ) -> list[Document]:
        """执行检索。

        Args:
            query: 查询文本
            config: 检索配置

        Returns:
            检索结果列表（已排序和过滤）
        """
        documents: list[Document] = []

        if config.search_method == RetrievalMethod.SEMANTIC_SEARCH:
            documents = await self._semantic_search(query, config)
        elif config.search_method == RetrievalMethod.FULL_TEXT_SEARCH:
            documents = await self._full_text_search(query, config)
        elif config.search_method == RetrievalMethod.HYBRID_SEARCH:
            documents = await self._hybrid_search(query, config)
        elif config.search_method == RetrievalMethod.KEYWORD_SEARCH:
            documents = await self._keyword_search(query, config)

        # 应用重排（如果有）
        if self.reranker and documents:
            if isinstance(self.reranker, WeightedReranker):
                documents = self.reranker.rerank(
                    query, documents,
                    top_k=config.top_k,
                    score_threshold=config.score_threshold,
                    threshold_enabled=config.score_threshold_enabled,
                )
            elif isinstance(self.reranker, ModelReranker):
                documents = await self.reranker.rerank(query, documents, top_k=config.top_k)
            # 过滤和截断（如果重排未处理）
            documents = ScoreFilter.filter_and_limit(
                documents,
                top_k=config.top_k,
                score_threshold=config.score_threshold,
                threshold_enabled=config.score_threshold_enabled,
            )
        else:
            # 无重排时直接过滤截断
            documents = ScoreFilter.filter_and_limit(
                documents,
                top_k=config.top_k,
                score_threshold=config.score_threshold,
                threshold_enabled=config.score_threshold_enabled,
            )

        logger.info(
            "Retrieved %d documents for query (method=%s)",
            len(documents),
            config.search_method,
        )
        return documents

    async def _semantic_search(self, query: str, config: RetrievalConfig) -> list[Document]:
        """语义检索。"""
        query_vector = await self.embedding.embed_query(query)
        return await self.vector_store.search_by_vector(
            query_vector,
            top_k=config.top_k,
            score_threshold=config.score_threshold if config.score_threshold_enabled else 0.0,
        )

    async def _full_text_search(self, query: str, config: RetrievalConfig) -> list[Document]:
        """全文检索。"""
        if not self.keyword_store:
            logger.warning("Keyword store not available, falling back to empty results")
            return []
        return await self.keyword_store.search(query, top_k=config.top_k)

    async def _hybrid_search(self, query: str, config: RetrievalConfig) -> list[Document]:
        """混合检索（语义 + 全文，加权重排合并）。"""
        semantic_docs = await self._semantic_search(query, config)
        keyword_docs = []
        if self.keyword_store:
            keyword_docs = await self._full_text_search(query, config)

        # 为语义结果标记来源分数
        for doc in semantic_docs:
            doc.metadata["semantic_score"] = doc.metadata.get("score", 0.0)

        # 为关键词结果标记来源分数
        for doc in keyword_docs:
            doc.metadata["keyword_score"] = doc.metadata.get("score", 0.0)

        # 合并去重
        merged = self._merge_results(semantic_docs, keyword_docs)
        return merged

    async def _keyword_search(self, query: str, config: RetrievalConfig) -> list[Document]:
        """关键词检索（精确匹配）。"""
        return await self._full_text_search(query, config)

    @staticmethod
    def _merge_results(
        semantic_docs: list[Document],
        keyword_docs: list[Document],
    ) -> list[Document]:
        """合并语义和关键词检索结果。

        策略：按 doc_id 去重，保留两个来源的分数。
        """
        seen: dict[str, Document] = {}

        for doc in semantic_docs:
            doc_id = doc.metadata.get("vector_id", "")
            if not doc_id:
                continue
            score = doc.metadata.get("score", 0.0)
            if doc_id not in seen or seen[doc_id].metadata.get("semantic_score", 0.0) < score:
                seen[doc_id] = doc

        for doc in keyword_docs:
            doc_id = doc.metadata.get("keyword_id", "")
            if not doc_id:
                continue
            score = doc.metadata.get("score", 0.0)
            if doc_id in seen:
                # 两个来源都有分数，用于加权重排
                seen[doc_id].metadata["keyword_score"] = score
            else:
                seen[doc_id] = doc

        # 按分数排序
        result = sorted(seen.values(), key=lambda d: d.metadata.get("score", 0.0), reverse=True)
        return result
