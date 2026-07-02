"""Excel 文档提取器（.xlsx/.xls）。

对标 RAGFlow：将每个 sheet 作为独立的表格 Document 返回。
"""

from pathlib import Path

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor
from app.libs.logging import get_logger

logger = get_logger("rag.extractor.excel")


class ExcelExtractor(BaseExtractor):
    """Excel 文档提取器（.xlsx/.xls）。

    将每个 sheet 作为独立的表格 Document 返回（HTML 格式）。
    """

    def extract(self) -> list[Document]:
        import openpyxl

        wb = openpyxl.load_workbook(str(self.file_path), read_only=True, data_only=True)
        result = []

        for sheet_idx, sheet_name in enumerate(wb.sheetnames):
            ws = wb[sheet_name]

            # 收集所有行数据
            rows_data = []
            for row in ws.iter_rows(values_only=True):
                cells = [str(cell) if cell is not None else "" for cell in row]
                # 跳过全空行
                if any(cell.strip() for cell in cells):
                    rows_data.append(cells)

            if not rows_data:
                continue

            # 转换为 HTML 表格
            html_lines = ['<table>']

            for row_idx, cells in enumerate(rows_data):
                if row_idx == 0:
                    # 第一行作为表头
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
            html_content = "\n".join(html_lines)

            result.append(Document(
                page_content=html_content,
                content_type="table",
                metadata={
                    "sheet_name": sheet_name,
                    "sheet_index": sheet_idx,
                    "row_count": len(rows_data),
                },
            ))

        wb.close()

        logger.info("Extracted %d sheets from %s", len(result), self.source_name)
        return result
