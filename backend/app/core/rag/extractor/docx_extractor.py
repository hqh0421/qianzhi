"""Word 文档提取器（.docx）。"""

from pathlib import Path

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor


class DocxExtractor(BaseExtractor):
    """Word 文档提取器（.docx）。

    使用 python-docx 库解析 Word 文档。
    """

    def extract(self) -> list[Document]:
        from docx import Document as DocxDoc

        doc = DocxDoc(str(self.file_path))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        content = "\n\n".join(paragraphs)

        return [Document(
            page_content=content,
            metadata={"source": self.file_path.name, "format": "docx"},
        )]
