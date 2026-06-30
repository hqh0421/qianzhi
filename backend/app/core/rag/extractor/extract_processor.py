"""文档提取统一调度器（对标 Dify core/rag/extractor/extract_processor.py）。

根据文件扩展名自动选择对应的提取器。
支持深度提取模式（OCR + 版面分析 + 表格识别）。
"""

from pathlib import Path

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor
from app.core.rag.extractor.pdf_extractor import PdfExtractor
from app.core.rag.extractor.deep_pdf_extractor import DeepPdfExtractor
from app.core.rag.extractor.text_extractor import TextExtractor
from app.core.rag.extractor.markdown_extractor import MarkdownExtractor
from app.core.rag.extractor.docx_extractor import DocxExtractor
from app.core.rag.extractor.excel_extractor import ExcelExtractor
from app.core.rag.extractor.html_extractor import HtmlExtractor
from app.core.rag.extractor.csv_extractor import CsvExtractor
from app.libs.logging import get_logger

logger = get_logger("rag.extractor")

# 文件扩展名 → 提取器映射
EXTRACTOR_MAP: dict[str, type[BaseExtractor]] = {
    ".txt": TextExtractor,
    ".md": MarkdownExtractor,
    ".markdown": MarkdownExtractor,
    ".mdx": MarkdownExtractor,
    ".pdf": PdfExtractor,
    ".docx": DocxExtractor,
    ".doc": DocxExtractor,
    ".xlsx": ExcelExtractor,
    ".xls": ExcelExtractor,
    ".htm": HtmlExtractor,
    ".html": HtmlExtractor,
    ".csv": CsvExtractor,
}


class ExtractProcessor:
    """文档提取调度器。根据文件类型自动选择提取器。"""

    @classmethod
    def extract(
        cls,
        file_path: str | Path,
        source_name: str | None = None,
        use_deep_extraction: bool = False,
        **kwargs,
    ) -> list[Document]:
        """提取文档内容。

        Args:
            file_path: 文件路径
            source_name: 原始文件名（可选，用于替代 file_path.name）
            use_deep_extraction: 是否使用深度提取（OCR + 版面分析 + 表格识别）
            **kwargs: 传递给提取器的额外参数

        Returns:
            Document 列表

        Raises:
            ValueError: 不支持的文件格式
        """
        file_path = Path(file_path)
        suffix = file_path.suffix.lower()

        display_name = source_name or file_path.name

        # PDF 文件支持深度提取
        if suffix == ".pdf" and use_deep_extraction:
            logger.info("Extracting file with deep extraction: %s", display_name)
            extractor = DeepPdfExtractor(file_path, source_name=display_name, **kwargs)
            return extractor.extract()

        extractor_cls = EXTRACTOR_MAP.get(suffix)
        if extractor_cls is None:
            supported = ", ".join(EXTRACTOR_MAP.keys())
            raise ValueError(f"Unsupported file format: {suffix}. Supported: {supported}")

        logger.info("Extracting file: %s with %s", display_name, extractor_cls.__name__)
        extractor = extractor_cls(file_path, source_name=display_name)
        return extractor.extract()

    @classmethod
    def is_supported(cls, file_path: str | Path) -> bool:
        """检查文件格式是否支持。"""
        suffix = Path(file_path).suffix.lower()
        return suffix in EXTRACTOR_MAP
