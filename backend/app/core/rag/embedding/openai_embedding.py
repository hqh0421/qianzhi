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
        """批量文档向量化。支持逐 chunk 降级。"""
        if not texts:
            return []

        # 分批处理，Ollama 需要更小的批量
        batch_size = 5 if "ollama" in self.base_url.lower() or self.api_key == "ollama" else 20
        all_embeddings: list[list[float] | None] = [None] * len(texts)
        failed_indices: list[int] = []

        # 第一阶段：批量处理
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            batch_indices = list(range(i, i + batch_size))
            try:
                embeddings = await self._embed_batch(batch)
                for j, emb in enumerate(embeddings):
                    all_embeddings[batch_indices[j]] = emb
            except Exception as e:
                # 批量失败，记录需要逐 chunk 重试的索引
                failed_indices.extend(batch_indices)
                batch_content_preview = []
                for j, t in enumerate(batch):
                    preview = t[:80] + "..." if len(t) > 80 else t
                    batch_content_preview.append(f"  [{batch_indices[j]}] len={len(t)}: {preview}")
                logger.warning(
                    "Embedding batch [%d-%d] failed, falling back to per-chunk:\n%s",
                    i, i + batch_size - 1,
                    "\n".join(batch_content_preview),
                )

        # 第二阶段：逐 chunk 处理失败的批次
        if failed_indices:
            logger.info("Retrying %d failed chunks individually", len(failed_indices))
            for idx in failed_indices:
                try:
                    emb = await self._embed_batch([texts[idx]])
                    all_embeddings[idx] = emb[0]
                except Exception as e:
                    preview = texts[idx][:80] + "..." if len(texts[idx]) > 80 else texts[idx]
                    logger.error(
                        "Chunk [%d] embedding failed (skipping): len=%d, preview=%s, error=%s",
                        idx, len(texts[idx]), preview, str(e),
                    )
                    # 保留 None，上层会跳过

        # 保持与输入一一对应；失败项用空列表表示，由索引处理器跳过，不能压缩列表错配文本与向量。
        skipped = sum(1 for item in all_embeddings if item is None)
        if skipped > 0:
            logger.warning("Skipped %d/%d chunks due to embedding failures", skipped, len(texts))

        return [item or [] for item in all_embeddings]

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
