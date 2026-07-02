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
            for i, chunk in enumerate(chunks):
                metadata = doc.metadata.copy()
                metadata["chunk_index"] = i
                metadata["total_chunks"] = len(chunks)
                result.append(Document(
                    page_content=chunk,
                    metadata=metadata,
                    content_type=doc.content_type,  # 保留内容类型
                ))
        return result
