"""CSV 文档提取器。

对标 RAGFlow：CSV 作为表格 Document 返回（HTML 格式）。
"""

from pathlib import Path

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor


class CsvExtractor(BaseExtractor):
    """CSV 文档提取器（.csv）。

    将 CSV 内容作为表格 Document 返回（HTML 格式）。
    """

    def extract(self) -> list[Document]:
        import csv

        rows = []
        with open(self.file_path, encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            for row in reader:
                if any(cell.strip() for cell in row):
                    rows.append(row)

        if not rows:
            return [Document(
                page_content="",
                content_type="text",
                metadata={"source": self.source_name, "format": "csv"},
            )]

        # 转换为 HTML 表格
        html_lines = ['<table>']

        for row_idx, row in enumerate(rows):
            if row_idx == 0:
                # 第一行作为表头
                html_lines.append("<tr>")
                for cell in row:
                    html_lines.append(f"<th>{cell}</th>")
                html_lines.append("</tr>")
            else:
                html_lines.append("<tr>")
                for cell in row:
                    html_lines.append(f"<td>{cell}</td>")
                html_lines.append("</tr>")

        html_lines.append("</table>")
        html_content = "\n".join(html_lines)

        return [Document(
            page_content=html_content,
            content_type="table",
            metadata={
                "source": self.source_name,
                "format": "csv",
                "row_count": len(rows),
            },
        )]
