"""PDF 提取器（使用 PyMuPDF）。"""

from pathlib import Path

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor


class PdfExtractor(BaseExtractor):
    """PDF 文件提取器（.pdf）。"""

    def extract(self) -> list[Document]:
        import fitz  # PyMuPDF

        doc = fitz.open(str(self.file_path))
        pages = []
        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text()
            if text.strip():
                pages.append(text)
        doc.close()

        content = "\n\n".join(pages)
        return [Document(page_content=content, metadata={"source": self.file_path.name, "pages": len(pages)})]
