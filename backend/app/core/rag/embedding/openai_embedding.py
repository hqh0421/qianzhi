"""OpenAI 兼容嵌入模型（复用现有 Provider 模式）。"""

import re
import httpx

from app.core.model.auth import normalize_api_key
from app.core.rag.embedding.base import BaseEmbedding
from app.libs.logging import get_logger


def _clean_html_tags(text: str) -> str:
    """去除 HTML 标签，对标 RAGFlow 的 tokenize 处理。

    RAGFlow 在向量化前会去除 HTML 标签，只保留纯文本：
    t = re.sub(r"</?(table|td|caption|tr|th)( [^<>]{0,12})?>", " ", txt)

    这里做更通用的 HTML 标签清理。
    """
    # 去除所有 HTML 标签
    text = re.sub(r'<[^>]+>', ' ', text)
    # 去除控制字符（保留换行和制表符）
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
    # 压缩多个空格
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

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
        """批量文档向量化。

        对标 RAGFlow：向量化前去除 HTML 标签，只保留纯文本。
        原始 HTML 保留在 Document.page_content 中用于前端展示。
        """
        if not texts:
            return []

        # 对标 RAGFlow：向量化前去除 HTML 标签和控制字符
        cleaned_texts = [_clean_html_tags(t) for t in texts]

        # 截断超长文本（Ollama 上下文窗口限制）
        MAX_CHUNK_CHARS = 4000
        for idx, t in enumerate(cleaned_texts):
            if len(t) > MAX_CHUNK_CHARS:
                logger.warning(
                    "Chunk %d truncated from %d to %d chars",
                    idx, len(t), MAX_CHUNK_CHARS,
                )
                cleaned_texts[idx] = t[:MAX_CHUNK_CHARS]

        # Ollama 逐个处理避免批量失败（每批 1 个）
        is_ollama = "ollama" in self.base_url.lower() or self.api_key == "ollama"
        batch_size = 1 if is_ollama else 20
        all_embeddings = []

        for i in range(0, len(cleaned_texts), batch_size):
            batch = cleaned_texts[i : i + batch_size]
            chunk_idx = i // batch_size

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
                        logger.warning(
                            "Chunk %d embedding failed (attempt %d), retrying in %ds. "
                            "Length: %d chars. Preview: %s",
                            chunk_idx, attempt + 1, wait,
                            len(batch[0]) if batch else 0,
                            repr(batch[0][:100]) if batch else "",
                        )
                        await asyncio.sleep(wait)
                    else:
                        # 完全失败，记录并跳过
                        logger.error(
                            "Chunk %d embedding failed after 3 attempts. "
                            "Length: %d chars. Full content: %s",
                            chunk_idx, len(batch[0]) if batch else 0,
                            repr(batch[0]) if batch else "",
                        )
                        all_embeddings.append([0.0] * 1024)
                        break

        return all_embeddings

    async def embed_query(self, text: str) -> list[float]:
        """查询文本向量化。

        对标 RAGFlow：向量化前去除 HTML 标签。
        """
        cleaned = _clean_html_tags(text)
        embeddings = await self._embed_batch([cleaned])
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
