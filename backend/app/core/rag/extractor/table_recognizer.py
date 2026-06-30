"""表格结构识别 - 从 PDF/图片中识别和提取表格。

参考 RAGFlow deepdoc/vision/table_structure_recognizer.py 设计，提供：
1. 表格区域检测
2. 表格结构识别（行列/表头/合并单元格）
3. 表格转 HTML/Markdown/文本
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.libs.logging import get_logger

logger = get_logger("rag.extractor.table")


@dataclass
class TableCell:
    """表格单元格。"""

    row: int
    col: int
    text: str = ""
    row_span: int = 1
    col_span: int = 1
    is_header: bool = False
    bbox: tuple[float, float, float, float] | None = None  # (x0, y0, x1, y1)


@dataclass
class TableData:
    """表格数据。"""

    cells: list[TableCell] = field(default_factory=list)
    rows: int = 0
    cols: int = 0
    caption: str = ""
    bbox: tuple[float, float, float, float] | None = None
    page_number: int = 0

    def to_html(self) -> str:
        """转换为 HTML 表格。"""
        if not self.cells:
            return "<table></table>"

        # 构建二维数组
        grid: list[list[TableCell]] = [["" for _ in range(self.cols)] for _ in range(self.rows)]
        for cell in self.cells:
            if 0 <= cell.row < self.rows and 0 <= cell.col < self.cols:
                grid[cell.row][cell.col] = cell

        html = "<table>"
        if self.caption:
            html += f"<caption>{self.caption}</caption>"

        for r in range(self.rows):
            html += "<tr>"
            for c in range(self.cols):
                cell = grid[r][c]
                if not cell or not isinstance(cell, TableCell):
                    html += "<td></td>" if r > 0 else "<th></th>"
                    continue

                # 检查是否是 span 的延续（已被前面的单元格覆盖）
                if cell.row_span == 0 or cell.col_span == 0:
                    continue

                attrs = ""
                if cell.col_span > 1:
                    attrs += f' colspan="{cell.col_span}"'
                if cell.row_span > 1:
                    attrs += f' rowspan="{cell.row_span}"'

                if r == 0 or cell.is_header:
                    html += f"<th{attrs}>{cell.text}</th>"
                else:
                    html += f"<td{attrs}>{cell.text}</td>"
            html += "</tr>"

        html += "</table>"
        return html

    def to_markdown(self) -> str:
        """转换为 Markdown 表格。"""
        if not self.cells:
            return ""

        # 构建二维数组
        grid: list[list[str]] = [["" for _ in range(self.cols)] for _ in range(self.rows)]
        for cell in self.cells:
            if 0 <= cell.row < self.rows and 0 <= cell.col < self.cols:
                grid[cell.row][cell.col] = cell.text

        lines = []
        # 表头
        header = "| " + " | ".join(grid[0]) + " |"
        lines.append(header)

        # 分隔线
        separator = "| " + " | ".join(["---"] * self.cols) + " |"
        lines.append(separator)

        # 数据行
        for r in range(1, self.rows):
            row = "| " + " | ".join(grid[r]) + " |"
            lines.append(row)

        return "\n".join(lines)

    def to_plain_text(self) -> str:
        """转换为纯文本（每行一条记录）。"""
        if not self.cells:
            return ""

        # 构建二维数组
        grid: list[list[str]] = [["" for _ in range(self.cols)] for _ in range(self.rows)]
        for cell in self.cells:
            if 0 <= cell.row < self.rows and 0 <= cell.col < self.cols:
                grid[cell.row][cell.col] = cell.text

        # 获取表头
        headers = grid[0] if self.rows > 0 else []

        lines = []
        if self.caption:
            lines.append(f"来自表格: {self.caption}")

        for r in range(1, self.rows):
            row_data = []
            for c in range(self.cols):
                if headers[c]:
                    row_data.append(f"{headers[c]}: {grid[r][c]}")
                else:
                    row_data.append(grid[r][c])
            lines.append("; ".join(row_data))

        return "\n".join(lines)


class TableRecognizer:
    """表格识别器。

    支持两种模式：
    1. PDF 原生表格：从 PDF 中提取原生表格（使用 pdfplumber）
    2. 图片表格：从图片中识别表格（基于 OCR + 规则）
    """

    def __init__(self):
        """初始化表格识别器。"""
        pass

    def extract_table_from_pdf(
        self,
        pdf_path: str | Path,
        page_num: int = 0,
        method: str = "grid",
    ) -> list[TableData]:
        """从 PDF 中提取表格。

        Args:
            pdf_path: PDF 文件路径
            page_num: 页码（从 0 开始）
            method: 提取方法 ('grid' 基于线条, 'lattice' 基于网格, 'stream' 基于文本流)

        Returns:
            表格数据列表
        """
        try:
            import pdfplumber
        except ImportError:
            logger.warning("pdfplumber not installed. Install with: pip install pdfplumber")
            return []

        tables_data = []
        with pdfplumber.open(str(pdf_path)) as pdf:
            if page_num >= len(pdf.pages):
                logger.warning("Page %d out of range", page_num)
                return []

            page = pdf.pages[page_num]

            if method == "grid":
                tables = page.find_tables(table_settings={"strategy": "lines_strict"})
            elif method == "lattice":
                tables = page.find_tables(table_settings={"strategy": "lines"})
            else:
                tables = page.find_tables(table_settings={"strategy": "text"})

            for table in tables:
                table_data = self._convert_pdf_table(table, page_num)
                tables_data.append(table_data)

        return tables_data

    def _convert_pdf_table(self, table, page_num: int) -> TableData:
        """将 pdfplumber 表格转换为 TableData。

        Args:
            table: pdfplumber 表格对象
            page_num: 页码

        Returns:
            TableData 对象
        """
        cells = []
        extracted = table.extract()

        if not extracted:
            return TableData(page_number=page_num)

        rows = len(extracted)
        cols = max(len(row) for row in extracted) if extracted else 0

        # 检测表头（第一行通常是表头）
        for r, row in enumerate(extracted):
            for c, cell_text in enumerate(row):
                cells.append(
                    TableCell(
                        row=r,
                        col=c,
                        text=str(cell_text).strip() if cell_text else "",
                        is_header=(r == 0),
                    )
                )

        # 获取表格边界框
        bbox = None
        if hasattr(table, "bbox") and table.bbox:
            bbox = tuple(float(x) for x in table.bbox)

        return TableData(
            cells=cells,
            rows=rows,
            cols=cols,
            bbox=bbox,
            page_number=page_num,
        )

    def extract_table_from_ocr(
        self,
        ocr_results,
        page_width: float,
        page_height: float,
        page_num: int = 0,
    ) -> list[TableData]:
        """从 OCR 结果中识别表格。

        基于以下规则识别表格：
        1. 多个文本块在同一水平线上对齐
        2. 多个文本块在垂直方向上列对齐
        3. 文本内容通常是数字或短文本

        Args:
            ocr_results: OCR 结果列表
            page_width: 页面宽度
            page_height: 页面高度
            page_num: 页码

        Returns:
            表格数据列表
        """
        if not ocr_results:
            return []

        # 寻找表格区域（基于文本块的对齐关系）
        table_regions = self._detect_table_regions(ocr_results, page_width)

        tables = []
        for region in table_regions:
            table_data = self._construct_table_from_ocr(region, page_num)
            if table_data and table_data.rows > 1 and table_data.cols > 1:
                tables.append(table_data)

        return tables

    def _detect_table_regions(
        self,
        ocr_results,
        page_width: float,
        min_cols: int = 2,
        min_rows: int = 2,
    ) -> list[list[Any]]:
        """检测表格区域。

        Args:
            ocr_results: OCR 结果列表
            page_width: 页面宽度
            min_cols: 最少列数
            min_rows: 最少行数

        Returns:
            表格区域列表（每个区域是 OCR 结果列表）
        """
        # 按 y 坐标分组（行）
        y_tolerance = 10  # y 坐标容差
        rows: list[list[Any]] = []
        current_row = []
        last_y = None

        sorted_results = sorted(ocr_results, key=lambda r: r.y0)

        for result in sorted_results:
            if last_y is None or abs(result.y0 - last_y) > y_tolerance:
                if current_row:
                    rows.append(current_row)
                current_row = [result]
                last_y = result.y0
            else:
                current_row.append(result)

        if current_row:
            rows.append(current_row)

        # 寻找连续的多行，且每行的列数对齐
        table_regions = []
        current_region = []
        col_positions = None

        for row in rows:
            # 计算该行的 x 坐标（列位置）
            x_positions = sorted(set(r.x0 for r in row))

            if col_positions is None:
                # 第一行
                if len(x_positions) >= min_cols:
                    col_positions = x_positions
                    current_region = row
            else:
                # 检查列位置是否匹配
                matched_cols = sum(1 for xp in x_positions if any(abs(xp - cp) < 20 for cp in col_positions))
                if matched_cols >= min_cols and len(row) >= min_cols:
                    current_region.extend(row)
                else:
                    # 区域结束
                    if len(current_region) >= min_rows * min_cols:
                        table_regions.append(current_region)
                    # 新区域
                    if len(x_positions) >= min_cols:
                        col_positions = x_positions
                        current_region = row
                    else:
                        col_positions = None
                        current_region = []

        if current_region and len(current_region) >= min_rows * min_cols:
            table_regions.append(current_region)

        return table_regions

    def _construct_table_from_ocr(
        self,
        ocr_results,
        page_num: int,
        x_tolerance: float = 20.0,
        y_tolerance: float = 10.0,
    ) -> TableData:
        """从 OCR 结果构建表格。

        Args:
            ocr_results: OCR 结果列表
            page_num: 页码
            x_tolerance: x 坐标容差
            y_tolerance: y 坐标容差

        Returns:
            TableData 对象
        """
        if not ocr_results:
            return TableData(page_number=page_num)

        # 识别唯一的 x 坐标（列）
        x_positions = sorted(set(round(r.x0 / x_tolerance) * x_tolerance for r in ocr_results))
        col_map = {xp: i for i, xp in enumerate(x_positions)}

        # 识别唯一的 y 坐标（行）
        y_positions = sorted(set(round(r.y0 / y_tolerance) * y_tolerance for r in ocr_results))
        row_map = {yp: i for i, yp in enumerate(y_positions)}

        rows = len(y_positions)
        cols = len(x_positions)

        cells = []
        for result in ocr_results:
            row_idx = row_map.get(round(result.y0 / y_tolerance) * y_tolerance, 0)
            col_idx = col_map.get(round(result.x0 / x_tolerance) * x_tolerance, 0)

            cells.append(
                TableCell(
                    row=row_idx,
                    col=col_idx,
                    text=result.text.strip(),
                    is_header=(row_idx == 0),
                    bbox=(float(result.x0), float(result.y0), float(result.x1), float(result.y1)),
                )
            )

        return TableData(
            cells=cells,
            rows=rows,
            cols=cols,
            page_number=page_num,
        )

    def detect_caption(self, text: str) -> str | None:
        """检测文本是否为表格/图片标题。

        Args:
            text: 文本内容

        Returns:
            标题文本，如果不是标题则返回 None
        """
        patterns = [
            r"[图表]+[ 0-9:：]{2,}",
            r"(?i)Fig\.?\s*\d+",
            r"(?i)Figure\s+\d+",
            r"(?i)Table\s+\d+",
        ]
        for pattern in patterns:
            match = re.match(pattern, text.strip())
            if match:
                return match.group()
        return None

    def extract_table_as_text(
        self,
        pdf_path: str | Path,
        page_num: int = 0,
    ) -> list[str]:
        """提取 PDF 中的表格为可读文本。

        Args:
            pdf_path: PDF 文件路径
            page_num: 页码

        Returns:
            表格文本列表
        """
        tables = self.extract_table_from_pdf(pdf_path, page_num)
        texts = []
        for table in tables:
            if table.caption:
                texts.append(f"来自表格: {table.caption}")
            texts.append(table.to_plain_text())
        return texts

    def extract_table_as_html(
        self,
        pdf_path: str | Path,
        page_num: int = 0,
    ) -> list[str]:
        """提取 PDF 中的表格为 HTML。

        Args:
            pdf_path: PDF 文件路径
            page_num: 页码

        Returns:
            HTML 表格列表
        """
        tables = self.extract_table_from_pdf(pdf_path, page_num)
        return [table.to_html() for table in tables]
