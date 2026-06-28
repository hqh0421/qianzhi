"""加权重排器（对标 Dify core/rag/rerank/weight_rerank.py）。

根据向量分数和关键词分数按权重合并计算综合分数。
"""

from app.core.rag.entities.document import Document
from app.core.rag.rerank.base import BaseReranker
from app.libs.logging import get_logger

logger = get_logger("rag.rerank")


class WeightedReranker(BaseReranker):
    """基于向量分数 + 关键词分数的加权重排。

    当混合检索时，语义分数和关键词分数可以按权重合并。
    """

    def __init__(
        self,
        vector_weight: float = 0.7,
        keyword_weight: float = 0.3,
    ):
        self.vector_weight = vector_weight
        self.keyword_weight = keyword_weight

    async def rerank(
        self,
        query: str,
        documents: list[Document],
        top_k: int = 5,
        score_threshold: float = 0.0,
        threshold_enabled: bool = False,
    ) -> list[Document]:
        """加权重排检索结果。

        期望每个 Document 的 metadata 包含：
        - semantic_score: 语义检索分数
        - keyword_score: 关键词检索分数
        - score: 综合分数（如果不存在则计算）

        如果没有 semantic_score/keyword_score，则直接使用 score。
        """
        for doc in documents:
            semantic_score = doc.metadata.get("semantic_score", doc.metadata.get("score", 0.0))
            keyword_score = doc.metadata.get("keyword_score", 0.0)

            # 如果两者都有值，加权计算
            if semantic_score > 0 and keyword_score > 0:
                doc.metadata["score"] = (
                    self.vector_weight * semantic_score
                    + self.keyword_weight * keyword_score
                )
            elif semantic_score > 0:
                doc.metadata["score"] = semantic_score
            elif keyword_score > 0:
                doc.metadata["score"] = keyword_score

        # 按加权分数排序
        documents.sort(key=lambda d: d.metadata.get("score", 0.0), reverse=True)

        # 阈值过滤
        if threshold_enabled and score_threshold > 0:
            documents = [
                doc for doc in documents
                if doc.metadata.get("score", 0.0) >= score_threshold
            ]

        return documents[:top_k]
