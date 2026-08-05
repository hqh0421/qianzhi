"""图片提取器 - 从 Markdown 和 PDF 中提取图片。

支持：
1. Markdown 图片语法 ![alt](url) 的解析
2. PDF 中嵌入图片的提取（使用 PyMuPDF）
3. 图片文件直接提取
"""

import re
from pathlib import Path

from app.core.rag.entities.attachment import AttachmentDocument
from app.core.rag.extractor.base import BaseExtractor
from app.libs.logging import get_logger

logger = get_logger("rag.extractor.image")


class MarkdownImageExtractor:
    """从 Markdown 内容中提取图片引用。"""

    # 匹配 ![alt](url) 和 ![alt](url "title")
    IMAGE_PATTERN = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")

    @classmethod
    def extract(cls, content: str) -> list[AttachmentDocument]:
        """从 Markdown 文本中提取图片引用。

        Returns:
            AttachmentDocument 列表，每个代表一张图片
        """
        attachments = []
        for match in cls.IMAGE_PATTERN.finditer(content):
            alt_text = match.group(1)
            url = match.group(2)

            attachments.append(AttachmentDocument(
                page_content=alt_text or "image",
                metadata={
                    "type": "image",
                    "url": url,
                    "mime_type": cls._guess_mime(url),
                    "source": "markdown",
                    "position": match.start(),
                },
            ))

        return attachments

    @staticmethod
    def _guess_mime(url: str) -> str:
        """根据 URL 后缀猜测 MIME 类型。"""
        lower = url.lower()
        if lower.endswith(".png"):
            return "image/png"
        elif lower.endswith((".jpg", ".jpeg")):
            return "image/jpeg"
        elif lower.endswith(".gif"):
            return "image/gif"
        elif lower.endswith(".webp"):
            return "image/webp"
        elif lower.endswith(".svg"):
            return "image/svg+xml"
        return "image/unknown"

    @classmethod
    def remove_images_from_text(cls, content: str) -> str:
        """从 Markdown 文本中移除图片语法，保留文本。"""
        return cls.IMAGE_PATTERN.sub("", content).strip()


class PdfImageExtractor:
    """从 PDF 中提取嵌入图片。"""

    @classmethod
    def extract(cls, file_path: str | Path) -> list[AttachmentDocument]:
        """提取 PDF 中的图片。

        Returns:
            AttachmentDocument 列表
        """
        try:
            import fitz  # PyMuPDF

            attachments = []
            doc = fitz.open(str(file_path))

            for page_num in range(len(doc)):
                page = doc[page_num]
                image_list = page.get_images(full=True)

                for img_idx, img_info in enumerate(image_list):
                    xref = img_info[0]
                    try:
                        base_image = doc.extract_image(xref)
                        image_bytes = base_image.get("image", b"")
                        ext = base_image.get("ext", "png")
                        width = base_image.get("width", 0)
                        height = base_image.get("height", 0)

                        if image_bytes and len(image_bytes) > 1024:  # 忽略小于 1KB 的图片
                            attachments.append(AttachmentDocument(
                                page_content=f"PDF image from page {page_num + 1}",
                                metadata={
                                    "type": "image",
                                    "mime_type": f"image/{ext}",
                                    "file_path": str(file_path),
                                    "page": page_num,
                                    "image_index": img_idx,
                                    "width": width,
                                    "height": height,
                                    "size_bytes": len(image_bytes),
                                    "source": "pdf",
                                },
                            ))
                    except Exception as e:
                        logger.warning("Failed to extract image xref=%d: %s", xref, str(e))

            doc.close()
            return attachments

        except ImportError:
            logger.warning("PyMuPDF not installed, cannot extract PDF images")
            return []


class DirectImageExtractor(BaseExtractor):
    """直接提取图片文件内容（.png/.jpg/.jpeg/.gif/.webp）。"""

    def extract(self) -> list:
        """将图片文件转换为 AttachmentDocument。"""
        suffix = self.file_path.suffix.lower()
        mime_map = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".gif": "image/gif",
            ".webp": "image/webp",
            ".svg": "image/svg+xml",
        }
        mime_type = mime_map.get(suffix, "image/unknown")

        from app.core.rag.entities.document import Document

        ocr_text = ""
        ocr_count = 0
        try:
            from app.core.rag.extractor.ocr_engine import get_ocr_engine

            results = get_ocr_engine(lang="ch").recognize_image(self.file_path)
            results.sort(key=lambda item: (item.y0, item.x0))
            ocr_text = "\n".join(item.text for item in results if item.text).strip()
            ocr_count = len(results)
        except Exception as exc:
            logger.warning("Image OCR failed for %s: %s", self.source_name, str(exc)[:200])

        return [Document(
            page_content=ocr_text or f"[Image: {self.source_name}]",
            metadata={
                "type": "image",
                "mime_type": mime_type,
                "file_path": str(self.file_path),
                "source": "direct_upload",
                "ocr": True,
                "ocr_result_count": ocr_count,
            },
        )]
