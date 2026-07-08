"""文档提取统一调度器。

对标 RAGFlow rag/app/naive.py 的 PARSERS 路由机制：
- 所有文件类型统一通过 ExtractProcessor 路由到对应提取器
- PDF 默认走 DeepPdfExtractor（对齐 RAGFlow PARSERS["deepdoc"]）
"""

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
from app.libs.logging import get_logger

logger = get_logger("rag.extractor")

# 文件扩展名 → 提取器映射
EXTRACTOR_MAP: dict[str, type[BaseExtractor]] = {
    ".txt": TextExtractor,
    ".md": MarkdownExtractor,
    ".markdown": MarkdownExtractor,
    ".mdx": MarkdownExtractor,
    ".pdf": DeepPdfExtractor,
    ".docx": DocxExtractor,
    ".doc": DocxExtractor,
    ".xlsx": ExcelExtractor,
    ".xls": ExcelExtractor,
    ".htm": HtmlExtractor,
    ".html": HtmlExtractor,
    ".csv": CsvExtractor,
}


class ExtractProcessor:
    """文档提取调度器。

    对标 RAGFlow 的 PARSERS 路由机制：
    - 所有文件类型统一通过此类路由
    - PDF 默认走 DeepPdfExtractor（RAGFlow 模式：自动检测，无需策略选择）

    使用方式：
        docs = ExtractProcessor.extract("doc.pdf")
        docs = ExtractProcessor.extract("readme.md")
    """

    @classmethod
    def extract(
        cls,
        file_path: str | Path,
        source_name: str | None = None,
    ) -> list[Document]:
        """提取文档内容（统一入口）。

        RAGFlow 模式：PDF 自动检测类型，无需手动选择策略。

        Args:
            file_path: 文件路径
            source_name: 原始文件名（可选）

        Returns:
            Document 列表

        Raises:
            ValueError: 不支持的文件格式
        """
        file_path = Path(file_path)
        suffix = file_path.suffix.lower()

        display_name = source_name or file_path.name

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