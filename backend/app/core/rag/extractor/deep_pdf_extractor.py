"""深度 PDF 提取器 - 自动检测 + 全文处理（RAGFlow 模式）。

参考 RAGFlow deepdoc/parser/pdf_parser.py 设计，始终：
1. 自动检测 PDF 类型（文字型/扫描件/混合型），无需用户手动选择策略
2. 原生文本提取 + OCR 乱码回退
3. 表格结构提取
4. 扫描件自动全量 OCR
"""

from __future__ import annotations

import html as html_module
import re
from pathlib import Path
from typing import Any

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor
from app.libs.logging import get_logger

logger = get_logger("rag.extractor.deep_pdf")


class DeepPdfExtractor(BaseExtractor):
    """深度 PDF 提取器（RAGFlow 模式）。

    对标 RAGFlow deepdoc/parser/pdf_parser.py：
    - 自动检测 PDF 类型，无需用户手动选择策略
    - 始终尝试原生文本 + 表格提取
    - 扫描件/乱码自动回退 OCR
    """

    def __init__(
        self,
        file_path: str | Path,
        source_name: str | None = None,
        ocr_lang: str = "ch",
        ocr_dpi: int = 200,
    ):
        """初始化深度 PDF 提取器。

        Args:
            file_path: PDF 文件路径
            source_name: 原始文件名
            ocr_lang: OCR 语言（ch/en）
            ocr_dpi: OCR 渲染 DPI
        """
        super().__init__(file_path, source_name)
        self.use_table = True  # 始终启用表格提取（对标 RAGFlow）
        self.ocr_lang = ocr_lang
        self.ocr_dpi = ocr_dpi

    def extract(self) -> list[Document]:
        """提取 PDF 文档内容。

        Returns:
            Document 列表
        """
        import fitz  # PyMuPDF

        # Windows 上直接 open 文件路径会导致文件锁，改用内存流方式
        pdf_bytes = Path(self.file_path).read_bytes()
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        del pdf_bytes  # 释放字节引用

        total_pages = len(doc)
        logger.info("Extracting PDF: %s (%d pages)", self.source_name, total_pages)

        # 检测 PDF 类型
        pdf_type = self._detect_pdf_type(doc)
        logger.info("PDF type detected: %s", pdf_type)

        # RAGFlow 模式：根据 PDF 类型自动选择处理路径
        if pdf_type == "scanned":
            documents = self._extract_ocr(doc)
        elif pdf_type == "mixed":
            documents = self._extract_with_layout(doc)
        else:
            # text 类型：原生文本 + 表格提取 + OCR 乱码回退
            documents = self._extract_text_with_tables(doc)

        doc.close()
        del doc

        if not documents:
            return [Document(
                page_content="",
                content_type="text",
                metadata={"source": self.source_name, "pages": 0, "pdf_type": pdf_type},
            )]

        # 检测语言
        all_content = "\n".join(d.page_content for d in documents)
        is_english = self._detect_language(all_content)

        # 给所有 Document 添加通用 metadata
        for d in documents:
            d.metadata.update({
                "source": self.source_name,
                "pages": total_pages,
                "pdf_type": pdf_type,
                "is_english": is_english,
            })

        return documents

    @staticmethod
    def _escape_html(text: str) -> str:
        """HTML 实体转义，防止单元格内容破坏 HTML 结构。"""
        return html_module.escape(str(text)) if text else ""

    def _detect_pdf_type(self, doc) -> str:
        """检测 PDF 类型。

        参考 RAGFlow __images__() 的乱码检测策略：
        - 检测原生文本是否有大量乱码（CID/PUA 字符）
        - 如果乱码比例高，即使有文字也视为 scanned

        Returns:
            'text': 文字型 PDF
            'scanned': 扫描件/图片型 PDF
            'mixed': 混合型 PDF
        """
        text_pages = 0
        garbled_pages = 0
        total_pages = len(doc)

        for i in range(min(total_pages, 10)):  # 检测前 10 页
            page = doc[i]
            text = page.get_text().strip()
            if len(text) > 50:  # 有足够文字
                text_pages += 1
                # 检测乱码（参考 RAGFlow 的 CID/PUA 乱码检测）
                if self.is_garbled_text(text, threshold=0.3):
                    garbled_pages += 1

        checked = min(total_pages, 10)
        if checked == 0:
            return "scanned"

        text_ratio = text_pages / checked
        garbled_ratio = garbled_pages / checked if text_pages > 0 else 0

        # 如果文字页中超过 50% 是乱码，视为扫描件
        if garbled_ratio > 0.5:
            logger.info("PDF has garbled text (%.0f%% pages garbled), treating as scanned", garbled_ratio * 100)
            return "scanned"

        if text_ratio > 0.8:
            return "text"
        elif text_ratio < 0.2:
            return "scanned"
        else:
            return "mixed"

    def _build_table_html(self, rows: list[tuple]) -> str:
        """将表格数据构建为 HTML。

        参考 RAGFlow table_structure_recognizer.py 的表格输出，
        对单元格内容做 HTML 实体转义。

        Args:
            rows: 表格行数据

        Returns:
            HTML 字符串
        """
        html_lines = ['<table>']
        for row_idx, row in enumerate(rows):
            cells = [self._escape_html(str(cell).strip()) if cell else "" for cell in row]
            tag = "th" if row_idx == 0 else "td"
            html_lines.append("<tr>")
            for cell in cells:
                html_lines.append(f"<{tag}>{cell}</{tag}>")
            html_lines.append("</tr>")
        html_lines.append("</table>")
        return "\n".join(html_lines)

    def _extract_text_with_tables(self, doc) -> list[Document]:
        """原生文本提取 + 表格提取 + OCR 乱码回退（用于文字型 PDF）。

        对标 RAGFlow：文本和表格作为独立的 Document 返回，
        表格不被合并到文本流中，保持独立的 content_type。
        乱码页自动回退 OCR。

        Args:
            doc: PyMuPDF 文档对象

        Returns:
            Document 列表（text 和 table 交错）
        """
        import fitz
        import numpy as np

        result = []
        ocr_engine = None  # 延迟加载

        for i in range(len(doc)):
            page = doc[i]

            # 1. 提取原生文本（含乱码 OCR 回退）
            text = page.get_text()
            if text.strip() and self.is_garbled_text(text, threshold=0.3):
                logger.debug("Page %d garbled text detected, falling back to OCR", i)
                if ocr_engine is None:
                    from app.core.rag.extractor.ocr_engine import get_ocr_engine
                    ocr_engine = get_ocr_engine(lang=self.ocr_lang)

                if ocr_engine.is_available():
                    mat = fitz.Matrix(self.ocr_dpi / 72, self.ocr_dpi / 72)
                    pix = page.get_pixmap(matrix=mat)
                    img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
                    ocr_results = ocr_engine.recognize_from_array(img_array)
                    ocr_results.sort(key=lambda r: r.y0)
                    text = "\n".join(r.text for r in ocr_results)

            if text.strip():
                result.append(Document(
                    page_content=text,
                    content_type="text",
                    metadata={"page_number": i + 1},
                ))

            # 2. 提取表格（独立 Document）
            try:
                tables = page.find_tables()
                for table in tables:
                    extracted = table.extract()
                    if not extracted:
                        continue
                    html = self._build_table_html(extracted)
                    result.append(Document(
                        page_content=html,
                        content_type="table",
                        metadata={
                            "page_number": i + 1,
                            "table_index": len([d for d in result if d.content_type == "table"]),
                        },
                    ))
            except Exception as e:
                logger.debug("Table extraction failed for page %d: %s", i, e)

        return result

    def _extract_ocr(self, doc) -> list[Document]:
        """OCR 增强提取 + 表格提取（用于扫描件/图片型 PDF）。

        Args:
            doc: PyMuPDF 文档对象

        Returns:
            Document 列表
        """
        from app.core.rag.extractor.ocr_engine import get_ocr_engine

        ocr_engine = get_ocr_engine(lang=self.ocr_lang)

        if not ocr_engine.is_available():
            logger.warning("OCR engine not available, falling back to native extraction")
            return self._extract_text_with_tables(doc)

        import numpy as np
        import fitz
        result = []

        for i in range(len(doc)):
            page = doc[i]
            mat = fitz.Matrix(self.ocr_dpi / 72, self.ocr_dpi / 72)
            pix = page.get_pixmap(matrix=mat)

            img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
            ocr_results = ocr_engine.recognize_from_array(img_array)

            # 按 y 坐标排序，从上到下
            ocr_results.sort(key=lambda r: r.y0)
            text = "\n".join(r.text for r in ocr_results)

            if text.strip():
                result.append(Document(
                    page_content=text,
                    content_type="text",
                    metadata={"page_number": i + 1},
                ))
            else:
                # OCR 失败，回退到原生提取
                native_text = page.get_text()
                if native_text.strip():
                    result.append(Document(
                        page_content=native_text,
                        content_type="text",
                        metadata={"page_number": i + 1},
                    ))

            # 表格提取（独立 Document）
            try:
                tables = page.find_tables()
                for table in tables:
                    extracted = table.extract()
                    if not extracted:
                        continue
                    html = self._build_table_html(extracted)
                    result.append(Document(
                        page_content=html,
                        content_type="table",
                        metadata={
                            "page_number": i + 1,
                            "table_index": len([d for d in result if d.content_type == "table"]),
                        },
                    ))
            except Exception as e:
                logger.debug("Table extraction failed for page %d in OCR mode: %s", i, e)

        return result

    def _extract_with_layout(self, doc) -> list[Document]:
        """版面感知提取（用于混合型 PDF）。

        参考 RAGFlow 的处理流程：
        1. OCR 识别文字 + 版面分析标注区域类型
        2. 表格结构识别提取表格
        3. 文本和表格作为独立 Document 返回
        4. 标题/页眉页脚/参考文献等垃圾区域被过滤

        Args:
            doc: PyMuPDF 文档对象

        Returns:
            Document 列表（text 和 table 交错）
        """
        import fitz
        import numpy as np
        from app.core.rag.extractor.ocr_engine import get_ocr_engine
        from app.core.rag.extractor.layout_analyzer import LayoutAnalyzer, LayoutType

        ocr_engine = get_ocr_engine(lang=self.ocr_lang)
        use_ocr = ocr_engine.is_available()
        layout_analyzer = LayoutAnalyzer(use_model=False)

        result = []

        for i in range(len(doc)):
            page = doc[i]
            page_width = page.rect.width
            page_height = page.rect.height

            # 1. 提取原生文本
            native_text = page.get_text()

            # 2. 乱码检测 + OCR 回退
            if native_text.strip() and self.is_garbled_text(native_text, threshold=0.3):
                logger.debug("Page %d garbled in layout mode, using OCR", i)
                native_text = ""

            # 3. 版面分析 + 文本提取
            if len(native_text.strip()) < 50 and use_ocr:
                mat = fitz.Matrix(self.ocr_dpi / 72, self.ocr_dpi / 72)
                pix = page.get_pixmap(matrix=mat)
                img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
                ocr_results = ocr_engine.recognize_from_array(img_array)

                if ocr_results:
                    scale = self.ocr_dpi / 72
                    page_w = page_width * scale
                    page_h = page_height * scale
                    layout_blocks = layout_analyzer.analyze_page_with_ocr(
                        ocr_results, page_h, page_w, i
                    )

                    text_parts = []
                    for block in layout_blocks:
                        if block.layout_type == LayoutType.TITLE:
                            text_parts.append(f"## {block.text}")
                        elif block.layout_type in (LayoutType.TEXT, LayoutType.FIGURE_CAPTION):
                            text_parts.append(block.text)

                    native_text = "\n".join(text_parts)
                else:
                    native_text = ""

            elif native_text.strip():
                lines = native_text.split("\n")
                blocks = layout_analyzer.infer_layout_from_native_text(lines, i)

                text_parts = []
                for block in blocks:
                    if block.layout_type == LayoutType.TITLE:
                        text_parts.append(f"## {block.text}")
                    elif block.layout_type == LayoutType.TEXT:
                        text_parts.append(block.text)
                    elif block.layout_type == LayoutType.REFERENCE:
                        continue

                native_text = "\n".join(text_parts)

            # 4. 添加文本
            if native_text.strip():
                result.append(Document(
                    page_content=native_text,
                    content_type="text",
                    metadata={"page_number": i + 1},
                ))

            # 5. 提取表格（独立 Document）
            try:
                tables = page.find_tables()
                for table in tables:
                    extracted = table.extract()
                    if not extracted:
                        continue
                    html = self._build_table_html(extracted)
                    result.append(Document(
                        page_content=html,
                        content_type="table",
                        metadata={
                            "page_number": i + 1,
                            "table_index": len([d for d in result if d.content_type == "table"]),
                        },
                    ))
            except Exception as e:
                logger.debug("Table extraction failed for page %d: %s", i, e)

        return result

    def extract_with_metadata(self) -> list[Document]:
        """提取文档，保留每页的元数据。"""
        import fitz

        doc = fitz.open(str(self.file_path))
        documents = []

        for i in range(len(doc)):
            page = doc[i]
            text = page.get_text()
            if text.strip():
                documents.append(Document(
                    page_content=text,
                    content_type="text",
                    metadata={
                        "source": self.source_name,
                        "page_number": i + 1,
                        "total_pages": len(doc),
                    },
                ))

        doc.close()
        del doc
        return documents

    @staticmethod
    def _detect_language(text: str, sample_size: int = 1000) -> bool:
        """检测文本是否为英文。"""
        sample = text[:sample_size]
        ascii_count = sum(1 for c in sample if ord(c) < 128 and c.isalpha())
        total_alpha = sum(1 for c in sample if c.isalpha())

        if total_alpha == 0:
            return False

        return ascii_count / total_alpha > 0.5

    @staticmethod
    def is_garbled_text(text: str, threshold: float = 0.3) -> bool:
        """检测文本是否为乱码。"""
        if not text or not text.strip():
            return False

        cid_pattern = re.compile(r"\(cid\s*:\s*\d+\s*\)")
        if cid_pattern.search(text):
            return True

        garbled_count = 0
        total_count = 0
        for ch in text:
            if ch.isspace():
                continue
            total_count += 1
            cp = ord(ch)
            if 0xE000 <= cp <= 0xF8FF or 0xF0000 <= cp <= 0xFFFFF or 0x100000 <= cp <= 0x10FFFF:
                garbled_count += 1
            elif cp == 0xFFFD:
                garbled_count += 1

        if total_count == 0:
            return False

        return garbled_count / total_count >= threshold