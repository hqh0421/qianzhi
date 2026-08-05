"""文档提取统一调度器。

对标 RAGFlow rag/app/naive.py 的 PARSERS 路由机制：
- 所有文件类型统一通过 ExtractProcessor 路由到对应提取器
- PDF 默认走 DeepPdfExtractor（对齐 RAGFlow PARSERS["deepdoc"]）
- 支持通过 parser_id 选择解析器：paddle_ocr / mineru
"""

import os
from pathlib import Path

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor
from app.core.rag.extractor.deep_pdf_extractor import DeepPdfExtractor
from app.core.rag.extractor.text_extractor import TextExtractor
from app.core.rag.extractor.markdown_extractor import MarkdownExtractor
from app.core.rag.extractor.docx_extractor import DocxExtractor
from app.core.rag.extractor.excel_extractor import ExcelExtractor
from app.core.rag.extractor.html_extractor import HtmlExtractor
from app.core.rag.extractor.csv_extractor import CsvExtractor
from app.core.rag.extractor.image_extractor import DirectImageExtractor
from app.libs.logging import get_logger

logger = get_logger("rag.extractor")

# 支持的解析器类型
PARSER_TYPE_PADDLE_OCR = "paddle_ocr"
PARSER_TYPE_MINERU = "mineru"

# 文件扩展名 → 提取器映射
EXTRACTOR_MAP: dict[str, type[BaseExtractor]] = {
    ".txt": TextExtractor,
    ".md": MarkdownExtractor,
    ".markdown": MarkdownExtractor,
    ".mdx": MarkdownExtractor,
    ".pdf": DeepPdfExtractor,  # 默认 PDF 解析器
    ".docx": DocxExtractor,
    ".doc": DocxExtractor,
    ".xlsx": ExcelExtractor,
    ".xls": ExcelExtractor,
    ".htm": HtmlExtractor,
    ".html": HtmlExtractor,
    ".csv": CsvExtractor,
    ".png": DirectImageExtractor,
    ".jpg": DirectImageExtractor,
    ".jpeg": DirectImageExtractor,
    ".gif": DirectImageExtractor,
    ".webp": DirectImageExtractor,
}


class ExtractProcessor:
    """文档提取调度器。

    对标 RAGFlow 的 PARSERS 路由机制：
    - 所有文件类型统一通过此类路由
    - PDF 支持通过 parser_id 选择解析器
    """

    @classmethod
    def extract(
        cls,
        file_path: str | Path,
        source_name: str | None = None,
        parser_id: str | None = None,
    ) -> list[Document]:
        """提取文档内容（统一入口）。

        Args:
            file_path: 文件路径
            source_name: 原始文件名（可选）
            parser_id: PDF 解析器类型（paddle_ocr / mineru），不传则默认使用 paddle_ocr

        Returns:
            Document 列表

        Raises:
            ValueError: 不支持的文件格式
        """
        file_path = Path(file_path)
        suffix = file_path.suffix.lower()

        display_name = source_name or file_path.name

        # PDF 特殊处理：支持解析器选择
        if suffix == ".pdf" and parser_id == PARSER_TYPE_MINERU:
            logger.info("Extracting PDF via MinerU: %s", display_name)
            return cls._extract_with_mineru(file_path, display_name)

        extractor_cls = EXTRACTOR_MAP.get(suffix)
        if extractor_cls is None:
            supported = ", ".join(EXTRACTOR_MAP.keys())
            raise ValueError(f"Unsupported file format: {suffix}. Supported: {supported}")

        logger.info("Extracting file: %s with %s", display_name, extractor_cls.__name__)
        extractor = extractor_cls(file_path, source_name=display_name)
        return extractor.extract()

    @classmethod
    def _extract_with_mineru(
        cls,
        file_path: Path,
        source_name: str,
    ) -> list[Document]:
        """使用 MinerU 在线 API 解析 PDF。

        Args:
            file_path: PDF 文件路径
            source_name: 原始文件名

        Returns:
            Document 列表
        """
        from app.config import settings
        from app.core.rag.extractor.mineru_pdf_extractor import MinerUPdfExtractor

        extractor = MinerUPdfExtractor(
            file_path=file_path,
            source_name=source_name,
            api_key=settings.mineru_api_key,
        )
        return extractor.extract()

    @classmethod
    def is_supported(cls, file_path: str | Path) -> bool:
        """检查文件格式是否支持。"""
        suffix = Path(file_path).suffix.lower()
        return suffix in EXTRACTOR_MAP
