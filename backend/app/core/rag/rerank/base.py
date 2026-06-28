"""重排处理器。

提供重排接口定义和基础后处理工具。
"""

from abc import ABC, abstractmethod

from app.core.rag.entities.document import Document


class BaseReranker(ABC):
    """重排器抽象基类。

    所有重排实现都需要继承此类并实现 rerank 方法。
    """

    @abstractmethod
    async def rerank(
        self,
        query: str,
        documents: list[Document],
        top_k: int = 5,
        score_threshold: float = 0.0,
        threshold_enabled: bool = False,
    ) -> list[Document]:
        """对检索结果进行重排序。

        Args:
            query: 查询文本
            documents: 待重排的文档列表
            top_k: 返回数量
            score_threshold: 分数阈值
            threshold_enabled: 是否启用阈值

        Returns:
            重排后的文档列表
        """
        ...


class ScoreFilter:
    """基于分数阈值的简单后处理（MVP 版本）。"""

    @staticmethod
    def filter_and_limit(
        documents: list[Document],
        top_k: int = 5,
        score_threshold: float = 0.0,
        threshold_enabled: bool = False,
    ) -> list[Document]:
        """过滤和截断检索结果。

        Args:
            documents: 检索结果列表
            top_k: 返回数量
            score_threshold: 分数阈值
            threshold_enabled: 是否启用阈值过滤

        Returns:
            过滤后的结果
        """
        result = documents

        # 阈值过滤
        if threshold_enabled and score_threshold > 0:
            result = [
                doc for doc in documents
                if doc.metadata.get("score", 0.0) >= score_threshold
            ]

        # Top-K 截断
        return result[:top_k]
