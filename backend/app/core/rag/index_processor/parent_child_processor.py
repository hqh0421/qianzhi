"""父子文档索引处理器。

参考 Dify ParentChildIndexProcessor 设计，实现双层索引策略：
1. 父块（大段，含完整上下文）用于返回给用户
2. 子块（小段，精确匹配）用于检索
3. 检索命中子块时返回对应的父块作为结果
"""

import uuid
from typing import Any

from app.core.rag.embedding.base import BaseEmbedding
from app.core.rag.entities.document import Document
from app.core.rag.entities.processing_config import ProcessingRule
from app.core.rag.index_processor.base import BaseIndexProcessor
from app.core.rag.keyword.base import BaseKeywordStore
from app.core.rag.splitter.recursive_splitter import RecursiveCharacterSplitter
from app.core.rag.vector_store.base import BaseVectorStore
from app.libs.logging import get_logger

logger = get_logger("rag.index_processor.parent_child")


class ParentChildConfig:
    """父子索引配置。"""

    def __init__(
        self,
        parent_chunk_size: int = 2000,
        child_chunk_size: int = 400,
        parent_overlap: int = 100,
        child_overlap: int = 50,
    ):
        self.parent_chunk_size = parent_chunk_size
        self.child_chunk_size = child_chunk_size
        self.parent_overlap = parent_overlap
        self.child_overlap = child_overlap


class ParentChildIndexProcessor(BaseIndexProcessor):
    """父子文档索引处理器。

    索引策略：
    1. 文档切分为父块（大段，保留完整上下文）
    2. 每个父块进一步切分为子块（小段，提高检索精度）
    3. 子块建立索引用于检索
    4. 父块存储用于返回完整答案
    5. 通过 parent_id 关联父子块
    """

    def __init__(
        self,
        vector_store: BaseVectorStore,
        keyword_store: BaseKeywordStore | None,
        embedding: BaseEmbedding,
        config: ParentChildConfig | None = None,
    ):
        self.vector_store = vector_store
        self.keyword_store = keyword_store
        self.embedding = embedding
        self.config = config or ParentChildConfig()

    async def extract(self, file_path: str, source_name: str | None = None) -> list[Document]:
        """提取文档内容。"""
        from app.core.rag.extractor.extract_processor import ExtractProcessor

        return ExtractProcessor.extract(file_path, source_name=source_name)

    async def transform(
        self,
        documents: list[Document],
        rule: ProcessingRule,
    ) -> list[Document]:
        """转换文档：生成父子块。

        Returns:
            子块列表（用于索引），每个子块包含 parent_content 指向父块
        """
        from app.core.rag.extractor.clean_processor import CleanProcessor

        all_child_chunks = []

        for doc in documents:
            # 1. 清洗
            if rule.pre_processing_rules:
                rules = [{"id": r.id, "enabled": r.enabled} for r in rule.pre_processing_rules]
            else:
                rules = None
            cleaned = CleanProcessor.clean(doc.page_content, rules)
            doc.page_content = cleaned

            # 2. 切分父块
            seg = rule.segmentation
            parent_splitter = RecursiveCharacterSplitter(
                chunk_size=self.config.parent_chunk_size,
                chunk_overlap=self.config.parent_overlap,
                separators=[seg.separator, "\n\n", "\n", "。", ". ", " ", ""],
            )
            parent_chunks = parent_splitter.split_documents([doc])

            # 3. 每个父块切分为子块
            child_splitter = RecursiveCharacterSplitter(
                chunk_size=self.config.child_chunk_size,
                chunk_overlap=self.config.child_overlap,
                separators=[seg.separator, "\n\n", "\n", "。", ". ", " ", ""],
            )

            for parent in parent_chunks:
                parent_id = f"parent_{uuid.uuid4()}"
                parent.metadata["chunk_type"] = "parent"
                parent.metadata["parent_id"] = parent_id

                children = child_splitter.split_documents([parent])

                for child in children:
                    child.metadata["chunk_type"] = "child"
                    child.metadata["parent_id"] = parent_id
                    child.metadata["parent_content"] = parent.page_content
                    child.metadata["doc_id"] = parent.metadata.get("doc_id", "")

                all_child_chunks.extend(children)

        logger.info(
            "Transformed %d documents into %d parent chunks and %d child chunks",
            len(documents),
            len(parent_chunks),
            len(all_child_chunks),
        )
        return all_child_chunks

    async def load(
        self,
        knowledge_base_id: str,
        documents: list[Document],
        embeddings: list[list[float]] | None = None,
        **kwargs: Any,
    ) -> list[str]:
        """加载子块到存储。

        策略：
        1. 子块用于向量检索
        2. 父块内容存储在 metadata 中
        3. 通过 parent_id 关联
        """
        doc_ids = []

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

            doc_ids.append(doc.metadata["doc_id"])

        # 向量化
        if embeddings is None:
            texts = [doc.page_content for doc in documents]
            embeddings = await self.embedding.embed_documents(texts)

        # 存储到向量库
        await self.vector_store.create(documents, embeddings)

        # 存储到关键词索引
        if self.keyword_store:
            await self.keyword_store.add_texts(documents)

        logger.info(
            "Loaded %d child chunks to knowledge base %s",
            len(documents),
            knowledge_base_id,
        )
        return doc_ids

    async def retrieve_with_context(
        self,
        child_results: list[Document],
    ) -> list[Document]:
        """将子块检索结果转换为父块结果。

        当检索命中子块时，返回对应的父块内容，提供更完整的上下文。
        """
        # 按 parent_id 去重，保留分数最高的子块对应的父块
        parent_map: dict[str, Document] = {}
        parent_scores: dict[str, float] = {}

        for doc in child_results:
            parent_id = (doc.metadata or {}).get("parent_id")
            if not parent_id:
                continue

            parent_content = (doc.metadata or {}).get("parent_content", doc.page_content)
            score = float((doc.metadata or {}).get("score", 0.0))

            if parent_id not in parent_map or score > parent_scores.get(parent_id, 0):
                parent_map[parent_id] = Document(
                    page_content=parent_content,
                    metadata={
                        **doc.metadata,
                        "content_type": "parent",
                        "retrieved_from": doc.page_content,
                    },
                )
                parent_scores[parent_id] = score

        return list(parent_map.values())
