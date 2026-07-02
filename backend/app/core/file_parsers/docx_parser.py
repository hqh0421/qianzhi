"""DOCX 文件解析器。

使用 python-docx 提取 Word 文档文本内容。
对齐 Sim 的 DOCX 解析能力。
"""

from __future__ import annotations

import asyncio
from io import BytesIO
from typing import Any

from app.core.file_parsers.base import FileParseResult
from app.libs.logging import get_logger

logger = get_logger("file_parsers.docx")


class DocxParser:
    """DOCX 文件解析器。"""

    async def parse_buffer(self, buffer: bytes, filename: str = "") -> FileParseResult:
        """解析 DOCX 文件内容。

        Args:
            buffer: DOCX 文件字节内容
            filename: 文件名

        Returns:
            FileParseResult: 包含提取的文本和元数据
        """
        try:
            result = await asyncio.to_thread(self._extract_text, buffer)
            return result
        except Exception as e:
            logger.error("DOCX 解析失败: %s", str(e)[:200])
            return FileParseResult(
                content="",
                metadata={"filename": filename, "error": str(e)[:200]},
                error=str(e),
            )

    def _extract_text(self, buffer: bytes) -> FileParseResult:
        """同步提取 DOCX 文本内容。"""
        from docx import Document

        doc = Document(BytesIO(buffer))

        paragraphs = []
        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                paragraphs.append(text)

        # 提取表格内容
        tables_text = []
        for table in doc.tables:
            table_rows = []
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                table_rows.append("\t".join(cells))
            if table_rows:
                tables_text.append("\n".join(table_rows))

        full_text = "\n\n".join(paragraphs)
        if tables_text:
            full_text += "\n\n=== 表格内容 ===\n\n" + "\n\n---\n\n".join(tables_text)

        metadata = {
            "paragraph_count": len(paragraphs),
            "table_count": len(doc.tables),
            "total_chars": len(full_text),
            "extraction_method": "python-docx",
        }

        return FileParseResult(
            content=full_text,
            metadata=metadata,
        )
