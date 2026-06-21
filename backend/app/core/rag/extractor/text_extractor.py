"""纯文本提取器。"""

from pathlib import Path

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor


class TextExtractor(BaseExtractor):
    """纯文本文件提取器（.txt）。"""

    def extract(self) -> list[Document]:
        content = self.file_path.read_text(encoding="utf-8")
        return [Document(page_content=content, metadata={"source": self.file_path.name})]
