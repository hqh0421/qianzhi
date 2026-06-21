"""Markdown 提取器。"""

from pathlib import Path

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor


class MarkdownExtractor(BaseExtractor):
    """Markdown 文件提取器（.md/.markdown/.mdx）。"""

    def extract(self) -> list[Document]:
        content = self.file_path.read_text(encoding="utf-8")
        return [Document(page_content=content, metadata={"source": self.file_path.name})]
