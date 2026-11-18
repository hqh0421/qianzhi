"""文档提取模块 - 支持多种文档格式的提取。

模块结构：
- base.py: 基础提取器接口
- extract_processor.py: 统一调度器
- pdf_extractor.py: 基础 PDF 提取器
- deep_pdf_extractor.py: 深度 PDF 提取器（OCR + 版面分析 + 表格识别）
- ocr_engine.py: OCR 引擎
- layout_analyzer.py: 版面分析器
- table_recognizer.py: 表格识别器
- text_extractor.py: TXT 提取器
- markdown_extractor.py: Markdown 提取器
- docx_extractor.py: Word 提取器
- excel_extractor.py: Excel 提取器
- html_extractor.py: HTML 提取器
- csv_extractor.py: CSV 提取器
- parser_router.py: 多解析器路由
- clean_processor.py: 文档清洗器
"""

from app.core.rag.extractor.base import BaseExtractor
from app.core.rag.extractor.clean_processor import CleanProcessor
from app.core.rag.extractor.csv_extractor import CsvExtractor
from app.core.rag.extractor.deep_pdf_extractor import DeepPdfExtractor
from app.core.rag.extractor.docx_extractor import DocxExtractor
from app.core.rag.extractor.excel_extractor import ExcelExtractor
from app.core.rag.extractor.extract_processor import ExtractProcessor
from app.core.rag.extractor.html_extractor import HtmlExtractor
from app.core.rag.extractor.markdown_extractor import MarkdownExtractor
from app.core.rag.extractor.pdf_extractor import PdfExtractor
from app.core.rag.extractor.text_extractor import TextExtractor

__all__ = [
    "BaseExtractor",
    "ExtractProcessor",
    "PdfExtractor",
    "DeepPdfExtractor",
    "TextExtractor",
    "MarkdownExtractor",
    "DocxExtractor",
    "ExcelExtractor",
    "HtmlExtractor",
    "CsvExtractor",
    "CleanProcessor",
]
