"""RAG 文档实体（对标 Dify core/rag/models/document.py）。

Document 是 RAG 管线中传递的核心数据载体。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.core.rag.entities.attachment import AttachmentDocument


@dataclass
class Document:
    """文档片段实体。"""

    page_content: str
    """文档/片段内容。"""

    metadata: dict = field(default_factory=dict)
    """元数据（doc_id, doc_hash, source, position, content_type 等）。"""

    content_type: str = "text"
    """内容类型（对标 RAGFlow 10 种版面类型）：
    text | table | figure | figure_caption | title | table_caption | header | footer | reference | equation
    """

    vector: list[float] | None = None
    """向量表示（嵌入后填充）。"""

    children: list[Document] | None = None
    """子文档列表（父子文档索引模式）。"""

    attachments: list[AttachmentDocument] | None = None
    """附件列表（图片等多模态内容）。"""

    @property
    def has_attachments(self) -> bool:
        """是否有附件。"""
        return bool(self.attachments)

    @property
    def image_attachments(self) -> list[AttachmentDocument]:
        """获取所有图片附件。"""
        if not self.attachments:
            return []
        return [a for a in self.attachments if a.is_image]
