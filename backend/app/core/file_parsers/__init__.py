"""文件解析模块。

对齐 Sim 的 file-parsers 架构，提供统一的文件解析入口。
支持 PDF、DOCX、XLSX、PPTX 以及多种文本格式。

使用示例:
    from app.core.file_parsers import parse_file

    result = await parse_file(buffer, filename="document.pdf")
    print(result.content)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.file_parsers.base import FileParseResult
from app.libs.logging import get_logger

logger = get_logger("file_parsers")

# 文件扩展名到解析器的映射
PARSER_MAP: dict[str, str] = {
    # PDF
    ".pdf": "pdf",
    # Word
    ".docx": "docx",
    ".doc": "docx",  # 旧版 Word 也尝试用 docx 解析
    # Excel
    ".xlsx": "xlsx",
    ".xls": "xlsx",  # 旧版 Excel 也尝试用 xlsx 解析
    # PowerPoint
    ".pptx": "pptx",
    ".ppt": "pptx",  # 旧版 PPT 也尝试用 pptx 解析
    # 文本格式
    ".txt": "text",
    ".md": "text",
    ".markdown": "text",
    ".csv": "text",
    ".json": "text",
    ".xml": "text",
    ".html": "text",
    ".htm": "text",
    ".rtf": "text",
}

# 支持的 MIME 类型映射
MIME_MAP: dict[str, str] = {
    "application/pdf": "pdf",
    "application/msword": "docx",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.ms-excel": "xlsx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.ms-powerpoint": "pptx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    "text/plain": "text",
    "text/markdown": "text",
    "text/csv": "text",
    "application/json": "text",
    "application/xml": "text",
    "text/xml": "text",
    "text/html": "text",
}


def _detect_parser(filename: str, mime_type: str = "") -> str:
    """根据文件名或 MIME 类型检测解析器。

    Args:
        filename: 文件名
        mime_type: MIME 类型

    Returns:
        str: 解析器名称
    """
    # 优先使用 MIME 类型
    if mime_type:
        parser = MIME_MAP.get(mime_type.lower())
        if parser:
            return parser

    # 使用文件扩展名
    if filename:
        ext = Path(filename).suffix.lower()
        parser = PARSER_MAP.get(ext)
        if parser:
            return parser

    # 默认使用文本解析器
    return "text"


async def parse_file(
    buffer: bytes,
    filename: str = "",
    mime_type: str = "",
) -> FileParseResult:
    """统一文件解析入口。

    根据文件扩展名或 MIME 类型自动选择解析器。

    Args:
        buffer: 文件字节内容
        filename: 文件名（用于检测格式）
        mime_type: MIME 类型（用于检测格式）

    Returns:
        FileParseResult: 解析结果

    Example:
        >>> result = await parse_file(pdf_bytes, filename="report.pdf")
        >>> print(result.content[:500])
        >>> print(result.metadata)
    """
    if not buffer:
        return FileParseResult(
            content="",
            metadata={"error": "Empty buffer"},
            error="文件内容为空",
        )

    parser_name = _detect_parser(filename, mime_type)
    logger.info("解析文件: filename=%s mime_type=%s parser=%s", filename, mime_type, parser_name)

    try:
        if parser_name == "pdf":
            from app.core.file_parsers.pdf_parser import PdfParser
            parser = PdfParser()
        elif parser_name == "docx":
            from app.core.file_parsers.docx_parser import DocxParser
            parser = DocxParser()
        elif parser_name == "xlsx":
            from app.core.file_parsers.xlsx_parser import XlsxParser
            parser = XlsxParser()
        elif parser_name == "pptx":
            from app.core.file_parsers.pptx_parser import PptxParser
            parser = PptxParser()
        else:
            from app.core.file_parsers.text_parser import TextParser
            parser = TextParser()

        result = await parser.parse_buffer(buffer, filename)

        # 添加文件名到元数据
        if filename:
            result.metadata["filename"] = filename
        if mime_type:
            result.metadata["mime_type"] = mime_type
        result.metadata["parser"] = parser_name

        return result

    except Exception as e:
        logger.error("文件解析失败: filename=%s error=%s", filename, str(e)[:200])
        return FileParseResult(
            content="",
            metadata={"filename": filename, "error": str(e)[:200]},
            error=str(e),
        )


def is_supported_file(filename: str, mime_type: str = "") -> bool:
    """检查文件是否支持解析。

    Args:
        filename: 文件名
        mime_type: MIME 类型

    Returns:
        bool: 是否支持
    """
    parser_name = _detect_parser(filename, mime_type)
    return parser_name in ("pdf", "docx", "xlsx", "pptx", "text")


def get_supported_extensions() -> list[str]:
    """获取支持的文件扩展名列表。"""
    return list(PARSER_MAP.keys())


def get_supported_mime_types() -> list[str]:
    """获取支持的 MIME 类型列表。"""
    return list(MIME_MAP.keys())
