"""数据后处理管道。

统一处理检索结果的后处理流程：
1. 重排（加权/模型）
2. 分数过滤
3. Top-K 截断
4. 文档去重
"""

from app.core.rag.entities.document import Document
from app.core.rag.rerank.factory import RerankFactory, RerankMode
from app.core.rag.rerank.base import ScoreFilter
from app.libs.logging import get_logger

logger = get_logger("rag.data_post_processor")


class DataPostProcessor:
    """数据后处理管道。

    负责检索结果的重排、过滤、截断等后处理操作。
    将原本分散在检索服务中的后处理逻辑统一到此管道。
    """

    def __init__(
        self,
        reranking_mode: str = RerankMode.WEIGHTED_SCORE,
        reranking_enabled: bool = True,
        vector_weight: float = 0.7,
        keyword_weight: float = 0.3,
        rerank_model_config: dict | None = None,
        reorder_enabled: bool = False,
    ):
        """初始化后处理管道。

        Args:
            reranking_mode: 重排模式（weighted_score / reranking_model）
            reranking_enabled: 是否启用重排
            vector_weight: 向量分数权重
            keyword_weight: 关键词分数权重
            rerank_model_config: 模型重排配置（base_url, api_key, model 等）
            reorder_enabled: 是否启用重排序（按来源打散）
        """
        self.reranking_mode = reranking_mode
        self.reranking_enabled = reranking_enabled
        self.vector_weight = vector_weight
        self.keyword_weight = keyword_weight
        self.rerank_model_config = rerank_model_config or {}
        self.reorder_enabled = reorder_enabled

    async def process(
        self,
        query: str,
        documents: list[Document],
        top_k: int = 5,
        score_threshold: float = 0.0,
        threshold_enabled: bool = False,
    ) -> list[Document]:
        """执行完整的后处理流程。

        Args:
            query: 查询文本
            documents: 检索结果列表
            top_k: 返回数量
            score_threshold: 分数阈值
            threshold_enabled: 是否启用阈值过滤

        Returns:
            处理后的文档列表
        """
        if not documents:
            return []

        # 1. 文档去重
        documents = self._deduplicate_documents(documents)

        # 2. 重排
        if self.reranking_enabled:
            documents = await self._rerank(
                query=query,
                documents=documents,
                top_k=top_k,
                score_threshold=score_threshold,
                threshold_enabled=threshold_enabled,
            )
        else:
            # 不重排时直接过滤截断
            documents = ScoreFilter.filter_and_limit(
                documents,
                top_k=top_k,
                score_threshold=score_threshold,
                threshold_enabled=threshold_enabled,
            )

        # 3. 重排序（按来源打散）
        if self.reorder_enabled:
            documents = self._reorder(documents)

        logger.info(
            "Post-processed %d documents to %d results",
            len(documents),
            len(documents),
        )
        return documents

    async def _rerank(
        self,
        query: str,
        documents: list[Document],
        top_k: int,
        score_threshold: float,
        threshold_enabled: bool,
    ) -> list[Document]:
        """执行重排。"""
        # 构建重排器参数
        rerank_kwargs = {
            "vector_weight": self.vector_weight,
            "keyword_weight": self.keyword_weight,
        }

        if self.reranking_mode == RerankMode.RERANKING_MODEL:
            rerank_kwargs.update(self.rerank_model_config)

        return await RerankFactory.rerank(
            mode=self.reranking_mode,
            query=query,
            documents=documents,
            top_k=top_k,
            score_threshold=score_threshold,
            threshold_enabled=threshold_enabled,
            **rerank_kwargs,
        )

    @staticmethod
    def _deduplicate_documents(documents: list[Document]) -> list[Document]:
        """文档去重。

        规则：
        - 优先使用 doc_id 去重，保留分数最高的
        - 无 doc_id 时使用内容去重，保留首次出现的
        """
        if not documents:
            return documents

        chosen: dict[str, Document] = {}
        order: list[str] = []

        for doc in documents:
            doc_id = (doc.metadata or {}).get("doc_id")

            if doc_id:
                key = f"doc:{doc_id}"
                if key not in chosen:
                    chosen[key] = doc
                    order.append(key)
                else:
                    # 保留分数更高的
                    new_score = float((doc.metadata or {}).get("score", 0.0))
                    old_score = float((chosen[key].metadata or {}).get("score", 0.0))
                    if new_score > old_score:
                        chosen[key] = doc
            else:
                # 内容去重
                content_key = f"content:{hash(doc.page_content)}"
                if content_key not in chosen:
                    chosen[content_key] = doc
                    order.append(content_key)

        return [chosen[k] for k in order]

    @staticmethod
    def _reorder(documents: list[Document]) -> list[Document]:
        """按来源打散结果。

        避免连续返回来自同一文档的结果，提升结果多样性。
        """
        if not documents:
            return documents

        # 按文档 ID 分组
        groups: dict[str, list[Document]] = {}
        for doc in documents:
            source = (doc.metadata or {}).get("document_id", "unknown")
            if source not in groups:
                groups[source] = []
            groups[source].append(doc)

        # 轮询取结果
        result = []
        sources = list(groups.keys())
        max_len = max(len(v) for v in groups.values())

        for i in range(max_len):
            for source in sources:
                if i < len(groups[source]):
                    result.append(groups[source][i])

        return result
