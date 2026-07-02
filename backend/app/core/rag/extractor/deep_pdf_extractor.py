"""深度 PDF 提取器 - 结合 OCR、版面分析、表格结构识别。

参考 RAGFlow deepdoc/parser/pdf_parser.py 设计，提供：
1. 原生 PDF 文本提取（快速路径）
2. OCR 增强提取（针对扫描件/图片型 PDF）
3. 版面感知提取（保留标题/段落/表格结构）
4. 表格结构提取（HTML/Markdown/纯文本）
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor
from app.libs.logging import get_logger

logger = get_logger("rag.extractor.deep_pdf")


class DeepPdfExtractor(BaseExtractor):
    """深度 PDF 提取器。

    提取策略（按优先级）：
    1. 原生文本提取：直接从 PDF 提取文字（最快，适用于文字型 PDF）
    2. OCR 增强提取：使用 OCR 识别扫描件/图片中的文字
    3. 版面感知提取：结合版面分析和表格识别，保留结构化信息

    使用方式：
    ```python
    extractor = DeepPdfExtractor("document.pdf", strategy="auto")
    docs = extractor.extract()
    ```
    """

    def __init__(
        self,
        file_path: str | Path,
        source_name: str | None = None,
        strategy: str = "auto",
        use_ocr: bool = False,
        use_layout: bool = False,
        use_table: bool = True,
        ocr_lang: str = "ch",
        ocr_dpi: int = 200,
    ):
        """初始化深度 PDF 提取器。

        Args:
            file_path: PDF 文件路径
            source_name: 原始文件名
            strategy: 提取策略
                - 'auto': 自动选择（检测是否为扫描件）
                - 'native': 仅原生文本
                - 'ocr': 使用 OCR
                - 'layout': 版面感知提取
            use_ocr: 是否启用 OCR（当策略为 auto 时）
            use_layout: 是否启用版面分析
            use_table: 是否启用表格识别
            ocr_lang: OCR 语言
            ocr_dpi: OCR 渲染 DPI
        """
        super().__init__(file_path, source_name)
        self.strategy = strategy
        self.use_ocr = use_ocr
        self.use_layout = use_layout
        self.use_table = use_table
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
        logger.info("Extracting PDF: %s (%d pages, strategy=%s)", self.source_name, total_pages, self.strategy)

        # 检测 PDF 类型
        pdf_type = self._detect_pdf_type(doc)
        logger.info("PDF type detected: %s", pdf_type)

        # 根据策略选择提取方法
        # 返回分离的 text/table Document 列表（对标 RAGFlow tokenize 流程）
        if self.strategy == "native":
            documents = self._extract_native(doc)
        elif self.strategy == "ocr":
            documents = self._extract_ocr(doc)
        elif self.strategy == "layout":
            documents = self._extract_with_layout(doc)
        else:  # auto
            if pdf_type == "scanned":
                documents = self._extract_ocr(doc)
            elif pdf_type == "mixed":
                documents = self._extract_with_layout(doc)
            else:
                # text 类型也提取表格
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
                "strategy": self.strategy,
            })

        return documents

    def _detect_pdf_type(self, doc) -> str:
        """检测 PDF 类型。

        Returns:
            'text': 文字型 PDF
            'scanned': 扫描件/图片型 PDF
            'mixed': 混合型 PDF
        """
        text_pages = 0
        total_pages = len(doc)

        for i in range(min(total_pages, 10)):  # 检测前 10 页
            page = doc[i]
            text = page.get_text().strip()
            if len(text) > 50:  # 有足够文字
                text_pages += 1

        ratio = text_pages / min(total_pages, 10)

        if ratio > 0.8:
            return "text"
        elif ratio < 0.2:
            return "scanned"
        else:
            return "mixed"

    def _extract_native(self, doc) -> list[Document]:
        """原生文本提取。

        Args:
            doc: PyMuPDF 文档对象

        Returns:
            Document 列表（每页一个，content_type="text"）
        """
        result = []
        for i in range(len(doc)):
            page = doc[i]
            text = page.get_text()
            if text.strip():
                result.append(Document(
                    page_content=text,
                    content_type="text",
                    metadata={"page_number": i + 1},
                ))
        return result

    def _extract_text_with_tables(self, doc) -> list[Document]:
        """原生文本提取 + 表格提取（用于文字型 PDF）。

        对标 RAGFlow：文本和表格作为独立的 Document 返回，
        表格不被合并到文本流中，保持独立的 content_type。

        Args:
            doc: PyMuPDF 文档对象

        Returns:
            Document 列表（text 和 table 交错）
        """
        result = []
        for i in range(len(doc)):
            page = doc[i]

            # 1. 提取原生文本
            text = page.get_text()
            if text.strip():
                result.append(Document(
                    page_content=text,
                    content_type="text",
                    metadata={"page_number": i + 1},
                ))

            # 2. 提取表格（独立 Document）
            if self.use_table:
                try:
                    tables = page.find_tables()
                    for table in tables:
                        extracted = table.extract()
                        if not extracted:
                            continue
                        # 构建 HTML 表格
                        html_lines = ['<table>']
                        for row_idx, row in enumerate(extracted):
                            cells = [str(cell).strip() if cell else "" for cell in row]
                            if row_idx == 0:
                                html_lines.append("<tr>")
                                for cell in cells:
                                    html_lines.append(f"<th>{cell}</th>")
                                html_lines.append("</tr>")
                            else:
                                html_lines.append("<tr>")
                                for cell in cells:
                                    html_lines.append(f"<td>{cell}</td>")
                                html_lines.append("</tr>")
                        html_lines.append("</table>")
                        if len(html_lines) > 2:
                            result.append(Document(
                                page_content="\n".join(html_lines),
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
        """OCR 增强提取。

        Args:
            doc: PyMuPDF 文档对象

        Returns:
            Document 列表
        """
        from app.core.rag.extractor.ocr_engine import get_ocr_engine

        ocr_engine = get_ocr_engine(lang=self.ocr_lang)

        if not ocr_engine.is_available():
            logger.warning("OCR engine not available, falling back to native extraction")
            return self._extract_native(doc)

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

        return result

    def _extract_with_layout(self, doc) -> list[Document]:
        """版面感知提取。

        对标 RAGFlow：文本和表格作为独立的 Document 返回。

        Args:
            doc: PyMuPDF 文档对象

        Returns:
            Document 列表（text 和 table 交错）
        """
        import fitz
        import numpy as np
        from app.core.rag.extractor.ocr_engine import get_ocr_engine

        ocr_engine = get_ocr_engine(lang=self.ocr_lang)
        use_ocr = ocr_engine.is_available()

        result = []

        for i in range(len(doc)):
            page = doc[i]

            # 1. 提取原生文本
            native_text = page.get_text()

            # 2. 检测是否为扫描件
            if len(native_text.strip()) < 50 and use_ocr:
                # 扫描件，使用 OCR
                mat = fitz.Matrix(self.ocr_dpi / 72, self.ocr_dpi / 72)
                pix = page.get_pixmap(matrix=mat)
                img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
                ocr_results = ocr_engine.recognize_from_array(img_array)
                ocr_results.sort(key=lambda r: r.y0)
                native_text = "\n".join(r.text for r in ocr_results)

            # 3. 添加文本
            if native_text.strip():
                result.append(Document(
                    page_content=native_text,
                    content_type="text",
                    metadata={"page_number": i + 1},
                ))

            # 4. 提取表格（独立 Document）
            if self.use_table:
                try:
                    tables = page.find_tables()
                    for table in tables:
                        extracted = table.extract()
                        if not extracted:
                            continue

                        # 构建 HTML 表格
                        html_lines = ['<table>']
                        for row_idx, row in enumerate(extracted):
                            cells = [str(cell).strip() if cell else "" for cell in row]
                            if row_idx == 0:
                                html_lines.append("<tr>")
                                for cell in cells:
                                    html_lines.append(f"<th>{cell}</th>")
                                html_lines.append("</tr>")
                            else:
                                html_lines.append("<tr>")
                                for cell in cells:
                                    html_lines.append(f"<td>{cell}</td>")
                                html_lines.append("</tr>")
                        html_lines.append("</table>")

                        if len(html_lines) > 2:
                            result.append(Document(
                                page_content="\n".join(html_lines),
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
        """提取文档，保留每页的元数据。

        Returns:
            Document 列表，每个 Document 对应 PDF 的一页
        """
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
        """检测文本是否为英文。

        Args:
            text: 文本内容
            sample_size: 采样大小

        Returns:
            True 表示英文，False 表示中文/其他
        """
        sample = text[:sample_size]
        # 简单的英文检测：检查 ASCII 字符比例
        ascii_count = sum(1 for c in sample if ord(c) < 128 and c.isalpha())
        total_alpha = sum(1 for c in sample if c.isalpha())

        if total_alpha == 0:
            return False

        return ascii_count / total_alpha > 0.5

    @staticmethod
    def is_garbled_text(text: str, threshold: float = 0.3) -> bool:
        """检测文本是否为乱码。

        Args:
            text: 文本内容
            threshold: 乱码阈值

        Returns:
            True 表示乱码
        """
        if not text or not text.strip():
            return False

        # 检测 CID 占位符
        cid_pattern = re.compile(r"\(cid\s*:\s*\d+\s*\)")
        if cid_pattern.search(text):
            return True

        # 检测私有区字符
        garbled_count = 0
        total_count = 0
        for ch in text:
            if ch.isspace():
                continue
            total_count += 1
            cp = ord(ch)
            # Unicode 私有区
            if 0xE000 <= cp <= 0xF8FF or 0xF0000 <= cp <= 0xFFFFF or 0x100000 <= cp <= 0x10FFFF:
                garbled_count += 1
            # 替换字符
            elif cp == 0xFFFD:
                garbled_count += 1

        if total_count == 0:
            return False

        return garbled_count / total_count >= threshold
