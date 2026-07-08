"""段落索引处理器（对标 Dify core/rag/index_processor/processor/paragraph_index_processor.py）。

最通用的索引方式：文档 → 切分为段落/块 → 向量化 → 存储。
"""

import uuid
from typing import Any

from app.core.rag.embedding.base import BaseEmbedding
from app.core.rag.entities.document import Document
from app.core.rag.entities.processing_config import ProcessingRule
from app.core.rag.extractor.clean_processor import CleanProcessor
from app.core.rag.extractor.extract_processor import ExtractProcessor
from app.core.rag.index_processor.base import BaseIndexProcessor
from app.core.rag.keyword.base import BaseKeywordStore
from app.core.rag.splitter.recursive_splitter import RecursiveCharacterSplitter
from app.core.rag.vector_store.base import BaseVectorStore
from app.libs.logging import get_logger

logger = get_logger("rag.index_processor")


class ParagraphIndexProcessor(BaseIndexProcessor):
    """段落索引处理器。"""

    def __init__(
        self,
        vector_store: BaseVectorStore,
        keyword_store: BaseKeywordStore | None,
        embedding: BaseEmbedding,
    ):
        self.vector_store = vector_store
        self.keyword_store = keyword_store
        self.embedding = embedding

    async def extract(self, file_path: str, source_name: str | None = None) -> list[Document]:
        """提取文档内容。"""
        return ExtractProcessor.extract(file_path, source_name=source_name)

    async def transform(
        self,
        documents: list[Document],
        rule: ProcessingRule,
    ) -> list[Document]:
        """转换文档：清洗 + 切分。

        table 类型的文档保持完整 HTML 结构不切分；
        text 类型按规则切分为段落块。
        """
        all_chunks = []

        for doc in documents:
            # table 类型：保持完整 HTML 不切分
            if doc.content_type == "table":
                cleaned = CleanProcessor.clean(doc.page_content, None)
                doc.page_content = cleaned
                all_chunks.append(doc)
                continue

            # text 类型：按规则清洗 + 切分
            if rule.pre_processing_rules:
                rules = [{"id": r.id, "enabled": r.enabled} for r in rule.pre_processing_rules]
            else:
                rules = None
            cleaned = CleanProcessor.clean(doc.page_content, rules)
            doc.page_content = cleaned

            seg = rule.segmentation
            splitter = RecursiveCharacterSplitter(
                chunk_size=seg.max_tokens,
                chunk_overlap=seg.chunk_overlap,
                separators=[seg.separator, "\n\n", "\n", "。", ". ", " ", ""],
            )
            chunks = splitter.split_documents([doc])
            all_chunks.extend(chunks)

        logger.info("Transformed %d documents into %d chunks", len(documents), len(all_chunks))
        return all_chunks

    async def load(
        self,
        knowledge_base_id: str,
        documents: list[Document],
        embeddings: list[list[float]] | None = None,
        **kwargs: Any,
    ) -> list[str]:
        """加载到向量/关键词存储。"""
        # 1. 生成 doc_id 和 hash，设置 segment_id 和 document_id
        for doc in documents:
            if "doc_id" not in doc.metadata:
                doc.metadata["doc_id"] = str(uuid.uuid4())
            if "doc_hash" not in doc.metadata:
                import hashlib
                doc.metadata["doc_hash"] = hashlib.md5(doc.page_content.encode()).hexdigest()

            # 设置 segment_id 和 document_id（用于查询日志关联）
            doc.metadata["segment_id"] = doc.metadata["doc_id"]
            doc.metadata["document_id"] = doc.metadata.get("source", "")
            doc.metadata["document_name"] = doc.metadata.get("source", "")

        doc_ids = [doc.metadata["doc_id"] for doc in documents]

        # 2. 向量化（如果没有提供预计算的向量）
        if embeddings is None:
            texts = [doc.page_content for doc in documents]
            embeddings = await self.embedding.embed_documents(texts)

        # 处理 embeddings 数量不匹配的情况（部分 chunk embedding 失败）
        if len(embeddings) != len(documents):
            logger.warning(
                "Embedding count mismatch: %d docs vs %d embeddings, filtering failed chunks",
                len(documents), len(embeddings),
            )
            # 只保留成功 embedding 的 documents
            valid_docs = []
            valid_ids = []
            emb_idx = 0
            for doc, doc_id in zip(documents, doc_ids):
                if emb_idx < len(embeddings):
                    valid_docs.append(doc)
                    valid_ids.append(doc_id)
                    emb_idx += 1
            documents = valid_docs
            doc_ids = valid_ids

        # 3. 存储到向量库
        await self.vector_store.create(documents, embeddings)

        # 4. 存储到关键词索引（如果启用）
        if self.keyword_store:
            await self.keyword_store.add_texts(documents)

        logger.info("Loaded %d chunks to knowledge base %s", len(documents), knowledge_base_id)
        return doc_ids
