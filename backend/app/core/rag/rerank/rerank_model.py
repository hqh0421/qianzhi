"""模型重排器（对标 Dify core/rag/rerank/rerank_model.py）。

基于 Cross-Encoder 模型的重排。
目前为占位实现，后续可接入 Cohere Rerank、BGE-Reranker 等模型。
"""

import httpx

from app.core.model.auth import normalize_api_key
from app.core.rag.entities.document import Document
from app.libs.logging import get_logger

logger = get_logger("rag.rerank")


class ModelReranker:
    """基于外部 API 的模型重排。

    支持 Cohere Rerank API 兼容接口。
    """

    def __init__(
        self,
        base_url: str = "",
        is_full_url: bool = False,
        api_key: str = "",
        model: str = "rerank-multilingual-v3.0",
        timeout: float = 30.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.is_full_url = is_full_url
        self.api_key = normalize_api_key(api_key)
        self.model = model
        self.timeout = timeout

    async def rerank(
        self,
        query: str,
        documents: list[Document],
        top_k: int = 5,
    ) -> list[Document]:
        """调用重排模型对检索结果进行重排序。

        如果 API 不可用，直接返回原列表。
        """
        if not self.base_url or not self.api_key:
            logger.warning("Rerank model not configured, returning original order")
            return documents[:top_k]

        if not documents:
            return []

        try:
            texts = [doc.page_content for doc in documents]

            url = self.base_url if self.is_full_url else f"{self.base_url}/rerank"
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": self.model,
                "query": query,
                "documents": texts,
                "top_n": top_k,
                "return_documents": False,
            }

            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()

            # 解析重排结果
            results = data.get("results", [])
            reranked = []
            for item in results:
                idx = item.get("index", 0)
                relevance_score = item.get("relevance_score", 0.0)
                doc = documents[idx]
                doc.metadata["score"] = relevance_score
                doc.metadata["rerank_score"] = relevance_score
                reranked.append(doc)

            logger.info("Model reranked %d documents to %d", len(documents), len(reranked))
            return reranked[:top_k]

        except Exception as e:
            logger.warning("Model rerank failed, returning original order: %s", str(e))
            return documents[:top_k]
