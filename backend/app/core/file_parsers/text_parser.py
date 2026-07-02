"""文本文件解析器。

处理纯文本、Markdown、CSV、JSON、XML 等文本格式。
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from app.core.file_parsers.base import FileParseResult
from app.libs.logging import get_logger

logger = get_logger("file_parsers.text")


class TextParser:
    """文本文件解析器。"""

    async def parse_buffer(self, buffer: bytes, filename: str = "") -> FileParseResult:
        """解析文本文件内容。

        Args:
            buffer: 文件字节内容
            filename: 文件名（用于检测格式）

        Returns:
            FileParseResult: 包含提取的文本和元数据
        """
        try:
            # 检测文件类型
            ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

            if ext == "csv":
                return self._parse_csv(buffer, filename)
            elif ext in ("json",):
                return self._parse_json(buffer, filename)
            elif ext in ("xml", "html", "htm"):
                return self._parse_xml_html(buffer, filename)
            else:
                # 默认作为纯文本处理
                return self._parse_plain_text(buffer, filename)
        except Exception as e:
            logger.error("文本文件解析失败: %s", str(e)[:200])
            return FileParseResult(
                content="",
                metadata={"filename": filename, "error": str(e)[:200]},
                error=str(e),
            )

    def _parse_plain_text(self, buffer: bytes, filename: str) -> FileParseResult:
        """解析纯文本文件。"""
        # 尝试多种编码
        for encoding in ["utf-8", "gbk", "gb2312", "latin-1"]:
            try:
                text = buffer.decode(encoding)
                return FileParseResult(
                    content=text,
                    metadata={
                        "encoding": encoding,
                        "total_chars": len(text),
                        "extraction_method": "plain_text",
                    },
                )
            except (UnicodeDecodeError, LookupError):
                continue

        # 最后尝试忽略错误
        text = buffer.decode("utf-8", errors="ignore")
        return FileParseResult(
            content=text,
            metadata={
                "encoding": "utf-8 (errors ignored)",
                "total_chars": len(text),
                "extraction_method": "plain_text",
            },
        )

    def _parse_csv(self, buffer: bytes, filename: str) -> FileParseResult:
        """解析 CSV 文件。"""
        text = buffer.decode("utf-8", errors="ignore")
        reader = csv.reader(io.StringIO(text))

        rows = list(reader)
        if not rows:
            return FileParseResult(
                content="",
                metadata={"row_count": 0, "extraction_method": "csv"},
            )

        # 转换为 TSV 格式（更易读）
        tsv_lines = []
        for row in rows:
            tsv_lines.append("\t".join(row))

        full_text = "\n".join(tsv_lines)

        return FileParseResult(
            content=full_text,
            metadata={
                "row_count": len(rows),
                "column_count": len(rows[0]) if rows else 0,
                "total_chars": len(full_text),
                "extraction_method": "csv",
            },
        )

    def _parse_json(self, buffer: bytes, filename: str) -> FileParseResult:
        """解析 JSON 文件。"""
        text = buffer.decode("utf-8", errors="ignore")

        try:
            data = json.loads(text)
            # 格式化输出
            formatted = json.dumps(data, ensure_ascii=False, indent=2)
            return FileParseResult(
                content=formatted,
                metadata={
                    "total_chars": len(formatted),
                    "extraction_method": "json",
                    "is_valid_json": True,
                },
            )
        except json.JSONDecodeError as e:
            # JSON 解析失败，返回原始文本
            return FileParseResult(
                content=text,
                metadata={
                    "total_chars": len(text),
                    "extraction_method": "json",
                    "is_valid_json": False,
                    "json_error": str(e)[:200],
                },
            )

    def _parse_xml_html(self, buffer: bytes, filename: str) -> FileParseResult:
        """解析 XML/HTML 文件。"""
        text = buffer.decode("utf-8", errors="ignore")

        # 简单的 HTML 标签清理
        import re
        clean_text = re.sub(r'<[^>]+>', ' ', text)
        clean_text = re.sub(r'\s+', ' ', clean_text).strip()

        return FileParseResult(
            content=clean_text,
            metadata={
                "total_chars": len(clean_text),
                "original_chars": len(text),
                "extraction_method": "xml_html_strip",
            },
        )
