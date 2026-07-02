"""OpenAI 兼容嵌入模型（复用现有 Provider 模式）。"""

import httpx

from app.core.model.auth import normalize_api_key
from app.core.rag.embedding.base import BaseEmbedding
from app.libs.logging import get_logger

logger = get_logger("rag.embedding")


class OpenAIEmbedding(BaseEmbedding):
    """OpenAI 兼容 API 的嵌入模型。"""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        is_full_url: bool = False,
        model: str = "text-embedding-3-small",
        timeout: float = 120.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.is_full_url = is_full_url
        self.api_key = normalize_api_key(api_key)
        self.model = model
        self.timeout = timeout
        self._dimension = 0

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """批量文档向量化。"""
        if not texts:
            return []

        # 分批处理，Ollama 需要更小的批量
        batch_size = 5 if "ollama" in self.base_url.lower() or self.api_key == "ollama" else 20
        all_embeddings = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            batch_indices = list(range(i, i + batch_size))
            # 重试机制
            for attempt in range(3):
                try:
                    embeddings = await self._embed_batch(batch)
                    all_embeddings.extend(embeddings)
                    break
                except Exception as e:
                    if attempt < 2:
                        import asyncio
                        wait = (attempt + 1) * 2
                        # 打印失败批次的详细信息用于诊断
                        batch_content_preview = []
                        for j, t in enumerate(batch):
                            preview = t[:100] + "..." if len(t) > 100 else t
                            batch_content_preview.append(f"  [{batch_indices[j]}] len={len(t)}: {preview}")
                        logger.error(
                            "Embedding batch [%d-%d] failed (attempt %d):\n%s\nError: %s",
                            i, i + batch_size - 1,
                            attempt + 1,
                            "\n".join(batch_content_preview),
                            str(e),
                        )
                        await asyncio.sleep(wait)
                    else:
                        # 最后一次失败，抛出包含批次信息的异常
                        batch_content_preview = []
                        for j, t in enumerate(batch):
                            preview = t[:100] + "..." if len(t) > 100 else t
                            batch_content_preview.append(f"  [{batch_indices[j]}] len={len(t)}: {preview}")
                        error_msg = (
                            f"Embedding batch [{i}-{i + batch_size - 1}] failed after 3 attempts.\n"
                            f"Batch content preview:\n" + "\n".join(batch_content_preview) + "\n"
                            f"Original error: {str(e)}"
                        )
                        logger.error(error_msg)
                        raise RuntimeError(error_msg) from e

        return all_embeddings

    async def embed_query(self, text: str) -> list[float]:
        """查询文本向量化。"""
        embeddings = await self._embed_batch([text])
        return embeddings[0] if embeddings else []

    async def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        """调用 OpenAI 兼容 API 进行向量化。"""
        url = self.base_url if self.is_full_url else f"{self.base_url}/embeddings"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "input": texts,
        }

        # 本地请求禁用代理（避免代理拦截 localhost 导致 502）
        is_local = "localhost" in self.base_url or "127.0.0.1" in self.base_url
        if is_local:
            transport = httpx.AsyncHTTPTransport(proxy=None)
            async with httpx.AsyncClient(timeout=self.timeout, transport=transport) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
        else:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()

        embeddings = []
        for item in sorted(data.get("data", []), key=lambda x: x["index"]):
            embedding = item.get("embedding", [])
            embeddings.append(embedding)
            if not self._dimension:
                self._dimension = len(embedding)

        return embeddings

    def get_dimension(self) -> int:
        return self._dimension
