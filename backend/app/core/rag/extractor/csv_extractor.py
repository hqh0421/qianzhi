"""CSV 文档提取器。"""

from pathlib import Path

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor


class CsvExtractor(BaseExtractor):
    """CSV 文档提取器（.csv）。"""

    def extract(self) -> list[Document]:
        import csv

        rows = []
        with open(self.file_path, encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            for row in reader:
                row_text = "\t".join(row)
                if row_text.strip():
                    rows.append(row_text)

        content = "\n".join(rows)

        return [Document(
            page_content=content,
            metadata={"source": self.file_path.name, "format": "csv"},
        )]
