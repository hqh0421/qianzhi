"""多模态附件实体（对标 Dify core/rag/models/document.py::AttachmentDocument）。

支持文档中的图片、文件等多模态内容。
"""

from dataclasses import dataclass, field


@dataclass
class AttachmentDocument:
    """附件文档实体（图片/文件等多模态内容）。"""

    page_content: str
    """附件描述/替代文本。"""

    metadata: dict = field(default_factory=dict)
    """元数据（source, mime_type, file_path 等）。"""

    vector: list[float] | None = None
    """向量表示（嵌入后填充）。"""

    @property
    def is_image(self) -> bool:
        """判断是否为图片附件。"""
        mime = self.metadata.get("mime_type", "")
        return mime.startswith("image/") or self.metadata.get("type") == "image"

    @property
    def mime_type(self) -> str:
        return self.metadata.get("mime_type", "text/plain")

    @property
    def file_path(self) -> str:
        return self.metadata.get("file_path", "")
