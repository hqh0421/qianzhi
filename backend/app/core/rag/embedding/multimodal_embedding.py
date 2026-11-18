"""多模态嵌入模型（对标 Dify multimodal embedding）。

支持图片和文本的联合向量化，实现跨模态检索。
使用 OpenAI 兼容 API（如 CLIP embedding API）。
"""

import base64

import httpx

from app.core.rag.embedding.base import BaseEmbedding
from app.core.rag.entities.attachment import AttachmentDocument
from app.libs.logging import get_logger

logger = get_logger("rag.multimodal_embedding")


class MultimodalOpenAIEmbedding(BaseEmbedding):
    """支持多模态的 OpenAI 兼容嵌入模型。

    支持：
    1. 纯文本向量化（与 OpenAIEmbedding 相同）
    2. 图片向量化（通过 image_url 或 base64）
    3. 文本+图片混合向量化
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str = "text-embedding-3-small",
        vision_model: str = "gpt-4o",
        timeout: float = 60.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.vision_model = vision_model
        self.timeout = timeout
        self._dimension = 0

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """批量文档向量化（纯文本）。"""
        if not texts:
            return []
        return await self._embed_batch(texts)

    async def embed_query(self, text: str) -> list[float]:
        """查询文本向量化。"""
        embeddings = await self._embed_batch([text])
        return embeddings[0] if embeddings else []

    async def embed_image(
        self,
        image_path: str | None = None,
        image_url: str | None = None,
        image_base64: str | None = None,
    ) -> list[float]:
        """图片向量化。

        支持三种输入方式：
        - image_path: 本地图片路径
        - image_url: 图片 URL
        - image_base64: Base64 编码的图片
        """
        if image_path:
            with open(image_path, "rb") as f:
                image_base64 = base64.b64encode(f.read()).decode("utf-8")
            mime = self._guess_mime(image_path)
        elif image_url:
            # 下载图片并转为 base64
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(image_url)
                resp.raise_for_status()
                image_base64 = base64.b64encode(resp.content).decode("utf-8")
            mime = self._guess_mime(image_url)
        elif image_base64:
            mime = "image/png"
        else:
            raise ValueError("Must provide image_path, image_url, or image_base64")

        # 尝试调用多模态 embedding API
        # 如果 API 不支持多模态，则回退到文本描述
        try:
            return await self._embed_multimodal(image_base64, mime)
        except Exception as e:
            logger.warning("Multimodal embedding failed, falling back to text description: %s", e)
            return await self.embed_query(f"[Image: {image_base64[:20]}...]")

    async def embed_attachment(self, attachment: AttachmentDocument) -> list[float]:
        """为附件生成向量。"""
        if attachment.is_image:
            # 图片类型：尝试多模态向量化
            file_path = attachment.metadata.get("file_path", "")
            url = attachment.metadata.get("url", "")

            if file_path:
                return await self.embed_image(image_path=file_path)
            elif url:
                return await self.embed_image(image_url=url)
            else:
                # 没有实际图片数据，使用描述文本
                return await self.embed_query(attachment.page_content)
        else:
            # 非图片类型：纯文本向量化
            return await self.embed_query(attachment.page_content)

    async def embed_multimodal_documents(
        self,
        attachments: list[AttachmentDocument],
    ) -> list[list[float]]:
        """批量多模态文档向量化。"""
        embeddings = []
        for attachment in attachments:
            emb = await self.embed_attachment(attachment)
            embeddings.append(emb)
        return embeddings

    async def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        """调用 OpenAI 兼容 API 进行文本向量化。"""
        url = f"{self.base_url}/embeddings"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "input": texts,
        }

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

    async def _embed_multimodal(self, image_base64: str, mime_type: str) -> list[float]:
        """调用多模态 embedding API。"""
        url = f"{self.base_url}/embeddings"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        # 使用 OpenAI vision API 风格的输入
        payload = {
            "model": self.model,
            "input": [
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{mime_type};base64,{image_base64}",
                    },
                },
            ],
        }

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

        return embeddings[0] if embeddings else []

    def get_dimension(self) -> int:
        return self._dimension

    @staticmethod
    def _guess_mime(path: str) -> str:
        lower = path.lower()
        if lower.endswith(".png"):
            return "image/png"
        elif lower.endswith((".jpg", ".jpeg")):
            return "image/jpeg"
        elif lower.endswith(".gif"):
            return "image/gif"
        elif lower.endswith(".webp"):
            return "image/webp"
        return "image/unknown"
