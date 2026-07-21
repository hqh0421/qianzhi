"""模型重排器（对标 Dify core/rag/rerank/rerank_model.py）。

基于 Cross-Encoder 模型的重排，支持多种外部重排 API：
- Cohere Rerank API
- Jina Rerank API
- BGE-Reranker (OpenAI 兼容接口)
- 任意 OpenAI 兼容接口
"""

from enum import Enum

import httpx

from app.core.model.auth import normalize_api_key
from app.core.rag.entities.document import Document
from app.core.rag.rerank.base import BaseReranker
from app.libs.logging import get_logger

logger = get_logger("rag.rerank")


class RerankProvider(str, Enum):
    """重排 API 提供者。"""
    COHERE = "cohere"
    JINA = "jina"
    BGE = "bge"
    OPENAI_COMPATIBLE = "openai_compatible"
    SILICONFLOW = "siliconflow"


# 各提供者的默认端点
DEFAULT_ENDPOINTS = {
    RerankProvider.COHERE: "https://api.cohere.ai/v1/rerank",
    RerankProvider.JINA: "https://api.jina.ai/v1/rerank",
    RerankProvider.BGE: "http://localhost:8080/v1/rerank",
    RerankProvider.OPENAI_COMPATIBLE: "https://api.openai.com/v1/rerank",
    RerankProvider.SILICONFLOW: "https://api.siliconflow.cn/v1/rerank",
}


class ModelReranker(BaseReranker):
    """基于外部 API 的模型重排。

    支持多种重排服务提供者。
    """

    def __init__(
        self,
        base_url: str = "",
        is_full_url: bool = False,
        api_key: str = "",
        model: str = "rerank-multilingual-v3.0",
        provider: str = "",
        timeout: float = 30.0,
        strict: bool = False,
    ):
        """初始化模型重排器。

        Args:
            base_url: API 基础 URL
            is_full_url: base_url 是否为完整端点 URL
            api_key: API 密钥
            model: 重排模型名称
            provider: 提供者类型（自动推断端点格式）
            timeout: 请求超时时间（秒）
            strict: 连接验证时抛出上游异常，不执行静默降级
        """
        self.provider = self._resolve_provider(provider, model)
        self.api_key = normalize_api_key(api_key)
        self.model = model
        self.timeout = timeout
        self.strict = strict

        # 确定最终 URL
        if is_full_url:
            self.url = base_url
        elif base_url:
            self.url = base_url.rstrip("/") + "/rerank"
        else:
            # 使用默认端点
            self.url = DEFAULT_ENDPOINTS.get(self.provider, "")

    def _resolve_provider(self, provider_str: str, model: str) -> RerankProvider:
        """根据配置和模型名推断提供者。"""
        if provider_str:
            try:
                return RerankProvider(provider_str.lower())
            except ValueError:
                pass

        # 根据模型名推断
        if "cohere" in model.lower():
            return RerankProvider.COHERE
        elif "jina" in model.lower():
            return RerankProvider.JINA
        elif "bge" in model.lower():
            return RerankProvider.BGE
        elif "siliconflow" in model.lower():
            return RerankProvider.SILICONFLOW

        return RerankProvider.OPENAI_COMPATIBLE

    async def rerank(
        self,
        query: str,
        documents: list[Document],
        top_k: int = 5,
        score_threshold: float = 0.0,
        threshold_enabled: bool = False,
    ) -> list[Document]:
        """调用重排模型对检索结果进行重排序。

        如果 API 不可用，直接返回原列表。
        """
        if not self.url or not self.api_key:
            logger.warning("Rerank model not configured, returning original order")
            return documents[:top_k]

        if not documents:
            return []

        try:
            texts = [doc.page_content for doc in documents]

            # 构建请求头和负载
            headers = self._build_headers()
            payload = self._build_payload(query, texts, top_k)

            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(self.url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()

            # 解析重排结果
            results = self._parse_results(data, documents)

            # 应用阈值过滤
            if threshold_enabled and score_threshold > 0:
                results = [
                    doc for doc in results
                    if float((doc.metadata or {}).get("score", 0.0)) >= score_threshold
                ]

            logger.info(
                "Model reranked %d documents to %d results",
                len(documents),
                len(results),
            )
            return results[:top_k]

        except httpx.TimeoutException:
            logger.warning("Rerank model request timed out")
            if self.strict:
                raise
            return documents[:top_k]
        except httpx.HTTPStatusError as e:
            logger.warning("Rerank model HTTP error %d: %s", e.response.status_code, str(e))
            if self.strict:
                raise
            return documents[:top_k]
        except Exception as e:
            logger.warning("Model rerank failed, returning original order: %s", str(e))
            if self.strict:
                raise
            return documents[:top_k]

    def _build_headers(self) -> dict:
        """构建请求头。"""
        headers = {
            "Content-Type": "application/json",
        }

        if self.provider == RerankProvider.COHERE:
            headers["Authorization"] = f"Bearer {self.api_key}"
        elif self.provider == RerankProvider.JINA:
            headers["Authorization"] = f"Bearer {self.api_key}"
            headers["X-Reranker-Model"] = self.model
        elif self.provider == RerankProvider.SILICONFLOW:
            headers["Authorization"] = f"Bearer {self.api_key}"
        else:
            # OpenAI compatible
            headers["Authorization"] = f"Bearer {self.api_key}"

        return headers

    def _build_payload(self, query: str, texts: list[str], top_k: int) -> dict:
        """构建请求负载。"""
        if self.provider == RerankProvider.COHERE:
            return {
                "model": self.model,
                "query": query,
                "documents": texts,
                "top_n": top_k,
                "return_documents": False,
            }
        elif self.provider == RerankProvider.JINA:
            return {
                "model": self.model,
                "query": query,
                "documents": texts,
                "top_n": top_k,
            }
        else:
            # OpenAI compatible / BGE / SiliconFlow
            return {
                "model": self.model,
                "query": query,
                "documents": texts,
                "top_n": top_k,
            }

    def _parse_results(self, data: dict, documents: list[Document]) -> list[Document]:
        """解析重排结果。

        Args:
            data: API 响应数据
            documents: 原始文档列表

        Returns:
            重排后的文档列表
        """
        results = data.get("results", [])
        if not results:
            # 尝试其他字段名
            results = data.get("data", [])

        reranked = []
        for item in results:
            idx = item.get("index", item.get("document_index", 0))

            # 获取分数（不同提供者可能使用不同字段名）
            relevance_score = item.get(
                "relevance_score",
                item.get("score", 0.0),
            )

            if isinstance(idx, int) and idx < len(documents):
                doc = documents[idx]
                if doc.metadata:
                    doc.metadata["score"] = float(relevance_score)
                    doc.metadata["rerank_score"] = float(relevance_score)
                    doc.metadata["rerank_provider"] = self.provider.value
                reranked.append(doc)

        # 如果没有索引信息，按原始顺序返回
        if not reranked and results:
            for item in results:
                score = float(item.get("relevance_score", item.get("score", 0.0)))
                # 尝试从 data 字段获取文档
                doc_data = item.get("document", {})
                text = doc_data.get("text", "")
                if text:
                    doc = Document(page_content=text, metadata={"score": score})
                    reranked.append(doc)

        return reranked
