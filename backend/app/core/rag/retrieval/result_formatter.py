"""检索结果格式化 - 结构化输出检索结果，支持引用来源。

参考 RAGFlow format retrieval 设计，提供：
1. 结构化检索结果输出
2. 引用来源信息
3. 结果摘要生成
4. 格式化引用文本（用于 LLM 回答）
"""

from dataclasses import dataclass, field

from app.core.rag.entities.document import Document
from app.libs.logging import get_logger

logger = get_logger("rag.retrieval_formatter")


@dataclass
class CitationSource:
    """引用来源。"""

    document_id: str = ""
    document_name: str = ""
    segment_id: str = ""
    content: str = ""
    score: float = 0.0
    position: str = ""
    page_number: int | None = None
    knowledge_base_id: str = ""
    knowledge_base_name: str = ""


@dataclass
class FormattedSegment:
    """格式化的检索结果片段。"""

    id: str = ""
    content: str = ""
    score: float = 0.0
    position: str = ""
    document: dict = field(default_factory=dict)
    word_count: int = 0


@dataclass
class FormattedRetrievalResult:
    """格式化的检索结果。"""

    query: str = ""
    segments: list[FormattedSegment] = field(default_factory=list)
    citations: list[CitationSource] = field(default_factory=list)
    total_count: int = 0
    retrieval_method: str = ""
    formatted_text: str = ""
    meta: dict = field(default_factory=dict)


class RetrievalResultFormatter:
    """检索结果格式化器。

    将原始 Document 列表转为结构化输出，支持引用来源信息。
    """

    @classmethod
    def format(
        cls,
        documents: list[Document],
        query: str = "",
        retrieval_method: str = "",
        max_citation_length: int = 500,
        include_full_text: bool = False,
    ) -> FormattedRetrievalResult:
        """格式化检索结果。

        Args:
            documents: 检索到的文档列表
            query: 查询文本
            retrieval_method: 检索方法
            max_citation_length: 引用内容最大长度
            include_full_text: 是否包含完整文本

        Returns:
            格式化的检索结果
        """
        if not documents:
            return FormattedRetrievalResult(query=query)

        segments = []
        citations = []
        formatted_parts = []

        for i, doc in enumerate(documents, 1):
            metadata = doc.metadata or {}

            # 构建片段
            segment = cls._build_segment(doc, i)
            segments.append(segment)

            # 构建引用来源
            citation = cls._build_citation(doc, metadata, max_citation_length)
            citations.append(citation)

            # 构建格式化文本
            formatted_parts.append(cls._format_single_segment(doc, i, include_full_text))

        return FormattedRetrievalResult(
            query=query,
            segments=segments,
            citations=citations,
            total_count=len(documents),
            retrieval_method=retrieval_method,
            formatted_text="\n\n---\n\n".join(formatted_parts),
            meta={
                "total_tokens": sum(len(doc.page_content) for doc in documents),
                "avg_score": sum(
                    float((d.metadata or {}).get("score", 0.0)) for d in documents
                ) / len(documents),
            },
        )

    @classmethod
    def _build_segment(cls, doc: Document, index: int) -> FormattedSegment:
        """构建格式化片段。"""
        metadata = doc.metadata or {}
        content = doc.page_content

        return FormattedSegment(
            id=metadata.get("doc_id", f"seg_{index}"),
            content=content,
            score=float(metadata.get("score", 0.0)),
            position=metadata.get("position", ""),
            document={
                "id": metadata.get("document_id", ""),
                "name": metadata.get("document_name", ""),
                "type": metadata.get("doc_type", "segment"),
            },
            word_count=len(content),
        )

    @classmethod
    def _build_citation(
        cls,
        doc: Document,
        metadata: dict,
        max_length: int,
    ) -> CitationSource:
        """构建引用来源。"""
        content = doc.page_content
        if len(content) > max_length:
            content = content[:max_length] + "..."

        return CitationSource(
            document_id=metadata.get("document_id", ""),
            document_name=metadata.get("document_name", ""),
            segment_id=metadata.get("doc_id", ""),
            content=content,
            score=float(metadata.get("score", 0.0)),
            position=metadata.get("position", ""),
            page_number=metadata.get("page_number"),
            knowledge_base_id=metadata.get("knowledge_base_id", ""),
            knowledge_base_name=metadata.get("knowledge_base_name", ""),
        )

    @classmethod
    def _format_single_segment(
        cls,
        doc: Document,
        index: int,
        include_full_text: bool = False,
    ) -> str:
        """格式化单个片段。"""
        metadata = doc.metadata or {}
        doc_name = metadata.get("document_name", "未知文档")
        position = metadata.get("position", "")
        page = metadata.get("page_number")

        # 构建头部
        header = f"### 引用 [{index}]"
        if doc_name:
            header += f" - {doc_name}"
        if page:
            header += f" (第 {page} 页)"
        if position:
            header += f" - {position}"

        # 构建分数信息
        score = float(metadata.get("score", 0.0))
        header += f"\n\n相关度: {score:.2%}"

        # 构建内容
        content = doc.page_content
        if not include_full_text and len(content) > 500:
            content = content[:500] + "..."

        return f"{header}\n\n{content}"

    @classmethod
    def build_llm_context(
        cls,
        documents: list[Document],
        max_tokens: int = 4000,
        context_template: str | None = None,
    ) -> str:
        """构建 LLM 上下文。

        将检索结果格式化为适合 LLM 回答的上下文字符串。

        Args:
            documents: 检索文档列表
            max_tokens: 最大 token 数（按字符数估算）
            context_template: 自定义模板

        Returns:
            格式化的上下文字符串
        """
        if not documents:
            return ""

        if context_template is None:
            context_template = (
                "以下是与问题相关的参考信息：\n\n"
                "{references}\n\n"
                "请根据以上参考信息回答问题。如果参考信息不足以回答问题，请如实告知。"
            )

        references = []
        total_length = 0

        for i, doc in enumerate(documents, 1):
            metadata = doc.metadata or {}
            doc_name = metadata.get("document_name", "")
            source_info = f"[{i}]"
            if doc_name:
                source_info += f" {doc_name}"

            content = doc.page_content

            # 控制总长度
            if total_length + len(content) > max_tokens:
                remaining = max_tokens - total_length
                if remaining > 50:
                    content = content[:remaining - 3] + "..."
                else:
                    break

            references.append(f"{source_info}\n{content}")
            total_length += len(content)

        return context_template.format(references="\n\n---\n\n".join(references))

    @classmethod
    def to_api_response(cls, formatted_result: FormattedRetrievalResult) -> dict:
        """转为 API 响应格式。

        Args:
            formatted_result: 格式化的检索结果

        Returns:
            API 响应字典
        """
        return {
            "query": formatted_result.query,
            "total_count": formatted_result.total_count,
            "retrieval_method": formatted_result.retrieval_method,
            "segments": [
                {
                    "id": seg.id,
                    "content": seg.content,
                    "score": seg.score,
                    "position": seg.position,
                    "document": seg.document,
                    "word_count": seg.word_count,
                }
                for seg in formatted_result.segments
            ],
            "citations": [
                {
                    "document_id": c.document_id,
                    "document_name": c.document_name,
                    "segment_id": c.segment_id,
                    "content": c.content,
                    "score": c.score,
                    "page_number": c.page_number,
                }
                for c in formatted_result.citations
            ],
            "meta": formatted_result.meta,
        }
