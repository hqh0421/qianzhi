"""Excel 文档提取器（.xlsx/.xls）。"""

from pathlib import Path

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor


class ExcelExtractor(BaseExtractor):
    """Excel 文档提取器（.xlsx/.xls）。

    将每个 sheet 的数据转换为文本格式（TSV）。
    """

    def extract(self) -> list[Document]:
        import openpyxl

        wb = openpyxl.load_workbook(str(self.file_path), read_only=True, data_only=True)
        all_text = []

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = []
            for row in ws.iter_rows(values_only=True):
                cells = [str(cell) if cell is not None else "" for cell in row]
                row_text = "\t".join(cells)
                if row_text.strip():
                    rows.append(row_text)

            if rows:
                sheet_text = f"[Sheet: {sheet_name}]\n" + "\n".join(rows)
                all_text.append(sheet_text)

        wb.close()
        content = "\n\n".join(all_text)

        return [Document(
            page_content=content,
            metadata={"source": self.file_path.name, "format": "excel"},
        )]
