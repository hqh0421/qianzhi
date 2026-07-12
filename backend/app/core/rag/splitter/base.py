"""文本切分器抽象基类（对标 Dify core/rag/splitter/text_splitter.py）。"""

from abc import ABC, abstractmethod

from app.core.rag.entities.document import Document


class BaseSplitter(ABC):
    """文本切分器接口。"""

    def __init__(
        self,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
        separators: list[str] | None = None,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = separators or ["\n\n", "\n", "。", ". ", " ", ""]

    @abstractmethod
    def split_text(self, text: str) -> list[str]:
        """将文本切分为多个块。"""
        raise NotImplementedError

    def split_documents(self, documents: list[Document]) -> list[Document]:
        """将文档列表切分为片段列表，保留 content_type。"""
        result = []
        for doc in documents:
            chunks = self.split_text(doc.page_content)
            previous_chunk = ""
            previous_start = 0
            for i, chunk in enumerate(chunks):
                metadata = doc.metadata.copy()
                metadata["chunk_index"] = i
                metadata["total_chunks"] = len(chunks)
                overlap_chars = self._overlap_length(previous_chunk, chunk) if i else 0
                if i:
                    start = previous_start + len(previous_chunk) - overlap_chars
                else:
                    start = doc.page_content.find(chunk)
                metadata["start_position"] = max(0, start)
                metadata["overlap_chars"] = overlap_chars
                previous_chunk, previous_start = chunk, max(0, start)
                result.append(Document(
                    page_content=chunk,
                    metadata=metadata,
                    content_type=doc.content_type,  # 保留内容类型
                ))
        return result

    @staticmethod
    def _overlap_length(previous: str, current: str) -> int:
        """返回 current 前缀与 previous 后缀完全相同的最大字符数。"""
        for length in range(min(len(previous), len(current)), 0, -1):
            if previous[-length:] == current[:length]:
                return length
        return 0
