"""PDF 文件解析器。

使用 PyMuPDF (fitz) 提取 PDF 文本内容。
对齐 Sim 的 PDF 解析能力，但不依赖外部 OCR 服务。
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.core.file_parsers.base import FileParseResult
from app.libs.logging import get_logger

logger = get_logger("file_parsers.pdf")


class PdfParser:
    """PDF 文件解析器。"""

    async def parse_buffer(self, buffer: bytes, filename: str = "") -> FileParseResult:
        """解析 PDF 文件内容。

        Args:
            buffer: PDF 文件字节内容
            filename: 文件名

        Returns:
            FileParseResult: 包含提取的文本和元数据
        """
        try:
            import fitz  # PyMuPDF

            # 在异步环境中运行同步的 PDF 解析
            result = await asyncio.to_thread(self._extract_text, buffer)
            return result
        except Exception as e:
            logger.error("PDF 解析失败: %s", str(e)[:200])
            return FileParseResult(
                content="",
                metadata={"filename": filename, "error": str(e)[:200]},
                error=str(e),
            )

    def _extract_text(self, buffer: bytes) -> FileParseResult:
        """同步提取 PDF 文本内容。"""
        import fitz  # PyMuPDF

        doc = fitz.open(stream=buffer, filetype="pdf")

        try:
            pages = []
            total_chars = 0

            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text()
                pages.append({
                    "page": page_num + 1,
                    "text": text,
                    "char_count": len(text),
                })
                total_chars += len(text)

            # 合并所有页面文本
            full_text = "\n\n".join(p["text"] for p in pages if p["text"].strip())

            metadata = {
                "page_count": len(doc),
                "total_chars": total_chars,
                "pages": pages,
                "extraction_method": "pymupdf",
            }

            return FileParseResult(
                content=full_text,
                metadata=metadata,
            )
        finally:
            doc.close()
