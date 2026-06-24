"""文档提取器抽象基类（对标 Dify core/rag/extractor/extractor_base.py）。"""

from abc import ABC, abstractmethod
from pathlib import Path

from app.core.rag.entities.document import Document


class BaseExtractor(ABC):
    """文档提取器接口。每种文件格式实现一个子类。"""

    def __init__(self, file_path: str | Path, source_name: str | None = None):
        self.file_path = Path(file_path)
        self.source_name = source_name or self.file_path.name

    @abstractmethod
    def extract(self) -> list[Document]:
        """提取文档内容，返回 Document 列表。"""
        raise NotImplementedError
