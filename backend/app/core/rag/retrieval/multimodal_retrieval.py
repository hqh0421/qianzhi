"""多模态检索服务（对标 Dify multimodal retrieval）。

支持跨模态检索：文本查询 → 检索文本+图片内容。
"""

from app.core.rag.entities.document import Document
from app.core.rag.entities.retrieval_config import RetrievalConfig
from app.core.rag.embedding.multimodal_embedding import MultimodalOpenAIEmbedding
from app.core.rag.retrieval.retrieval_service import RetrievalService
from app.core.rag.vector_store.base import BaseVectorStore
from app.libs.logging import get_logger

logger = get_logger("rag.multimodal_retrieval")


class MultimodalRetrievalService:
    """多模态检索服务。

    在标准检索服务基础上增加：
    1. 图片查询 → 检索相关图片
    2. 文本查询 → 同时检索文本和图片
    3. 图片结果的元数据增强
    """

    def __init__(
        self,
        vector_store: BaseVectorStore,
        embedding: MultimodalOpenAIEmbedding,
        text_retrieval: RetrievalService | None = None,
    ):
        self.vector_store = vector_store
        self.embedding = embedding
        self.text_retrieval = text_retrieval

    async def retrieve_by_image(
        self,
        image_path: str | None = None,
        image_url: str | None = None,
        config: RetrievalConfig | None = None,
    ) -> list[Document]:
        """通过图片进行检索（以图搜文）。

        Args:
            image_path: 本地图片路径
            image_url: 图片 URL
            config: 检索配置

        Returns:
            检索结果列表
        """
        config = config or RetrievalConfig()

        # 图片向量化
        query_vector = await self.embedding.embed_image(
            image_path=image_path,
            image_url=image_url,
        )

        if not query_vector:
            return []

        # 向量检索
        results = await self.vector_store.search_by_vector(
            query_vector,
            top_k=config.top_k,
            score_threshold=config.score_threshold if config.score_threshold_enabled else 0.0,
        )

        logger.info("Image retrieval found %d results", len(results))
        return results

    async def retrieve_text_with_images(
        self,
        query: str,
        config: RetrievalConfig,
    ) -> list[Document]:
        """文本查询同时检索文本和图片结果。

        先进行标准文本检索，然后额外检索向量空间中最近的图片附件。
        """
        text_results = []
        if self.text_retrieval:
            text_results = await self.text_retrieval.retrieve(query, config)

        # 查询向量化
        query_vector = await self.embedding.embed_query(query)

        # 检索向量空间中的图片（如果有独立的图片向量）
        image_results = await self.vector_store.search_by_vector(
            query_vector,
            top_k=config.top_k,
            score_threshold=0.0,
        )

        # 过滤出图片类型的结果
        image_only = [
            doc for doc in image_results
            if doc.metadata.get("type") == "image"
        ]

        # 合并结果（去重）
        seen_ids = set()
        merged = []

        for doc in text_results + image_only:
            doc_id = doc.metadata.get("doc_id") or doc.metadata.get("vector_id", "")
            if doc_id and doc_id not in seen_ids:
                seen_ids.add(doc_id)
                merged.append(doc)

        # 按分数排序
        merged.sort(key=lambda d: d.metadata.get("score", 0.0), reverse=True)

        return merged[:config.top_k]
