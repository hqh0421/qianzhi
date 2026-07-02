"""PPTX 文件解析器。

使用 python-pptx 提取 PowerPoint 演示文稿文本内容。
对齐 Sim 的 PPTX 解析能力。
"""

from __future__ import annotations

import asyncio
from io import BytesIO
from typing import Any

from app.core.file_parsers.base import FileParseResult
from app.libs.logging import get_logger

logger = get_logger("file_parsers.pptx")


class PptxParser:
    """PPTX 文件解析器。"""

    async def parse_buffer(self, buffer: bytes, filename: str = "") -> FileParseResult:
        """解析 PPTX 文件内容。

        Args:
            buffer: PPTX 文件字节内容
            filename: 文件名

        Returns:
            FileParseResult: 包含提取的文本和元数据
        """
        try:
            result = await asyncio.to_thread(self._extract_text, buffer)
            return result
        except Exception as e:
            logger.error("PPTX 解析失败: %s", str(e)[:200])
            return FileParseResult(
                content="",
                metadata={"filename": filename, "error": str(e)[:200]},
                error=str(e),
            )

    def _extract_text(self, buffer: bytes) -> FileParseResult:
        """同步提取 PPTX 文本内容。"""
        from pptx import Presentation

        prs = Presentation(BytesIO(buffer))

        slides_text = []
        total_shapes = 0
        total_chars = 0

        for slide_num, slide in enumerate(prs.slides, 1):
            slide_content = []

            for shape in slide.shapes:
                total_shapes += 1

                if shape.has_text_frame:
                    for paragraph in shape.text_frame.paragraphs:
                        text = paragraph.text.strip()
                        if text:
                            slide_content.append(text)

            if slide_content:
                slide_text = f"\n=== 幻灯片 {slide_num} ===\n" + "\n".join(slide_content)
                slides_text.append(slide_text)
                total_chars += len(slide_text)

        full_text = "\n\n".join(slides_text)

        metadata = {
            "slide_count": len(prs.slides),
            "shape_count": total_shapes,
            "total_chars": total_chars,
            "extraction_method": "python-pptx",
        }

        return FileParseResult(
            content=full_text,
            metadata=metadata,
        )
