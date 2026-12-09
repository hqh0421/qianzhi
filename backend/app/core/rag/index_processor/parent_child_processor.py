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
        import asyncio

        from app.core.rag.extractor.extract_processor import ExtractProcessor

        # v3.0.1 P1（A1）：解析重操作出事件循环线程。
        return await asyncio.to_thread(ExtractProcessor.extract, file_path, source_name=source_name)

    async def transform(
        self,
        documents: list[Document],
        rule: ProcessingRule,
    ) -> list[Document]:
        """转换文档：生成父子块。

        Returns:
            父块列表（用于存储到 DocumentSegment），每个父块的 children 属性包含子块（用于向量检索）
        """
        from app.core.rag.extractor.clean_processor import CleanProcessor

        parent_chunks = []

        for doc in documents:
            # 1. 清洗
            if rule.pre_processing_rules:
                rules = [{"id": r.id, "enabled": r.enabled} for r in rule.pre_processing_rules]
            else:
                rules = None
            cleaned = CleanProcessor.clean(doc.page_content, rules)
            doc.page_content = cleaned

            # 表格必须作为原子内容保留；若继续按字符拆分会产生不完整的 <table>/<tr>，前端无法渲染。
            if doc.content_type == "table" or doc.page_content.lstrip().lower().startswith("<table"):
                parent_id = f"parent_{uuid.uuid4()}"
                parent = Document(
                    page_content=doc.page_content,
                    metadata={
                        **doc.metadata, "chunk_type": "parent",
                        "parent_id": parent_id, "doc_id": str(uuid.uuid4()),
                    },
                    content_type="table",
                )
                child = Document(
                    page_content=doc.page_content,
                    metadata={
                        **doc.metadata, "chunk_type": "child", "parent_id": parent_id,
                        "parent_content": doc.page_content, "doc_id": str(uuid.uuid4()),
                    },
                    content_type="table",
                )
                parent.children = [child]
                parent_chunks.append(parent)
                continue

            # 2. 切分父块
            seg = rule.segmentation
            parent_splitter = RecursiveCharacterSplitter(
                chunk_size=self.config.parent_chunk_size,
                chunk_overlap=self.config.parent_overlap,
                separators=[seg.separator, "\n\n", "\n", "。", ". ", " ", ""],
            )
            parents = parent_splitter.split_documents([doc])

            # 3. 每个父块切分为子块
            child_splitter = RecursiveCharacterSplitter(
                chunk_size=self.config.child_chunk_size,
                chunk_overlap=self.config.child_overlap,
                separators=[seg.separator, "\n\n", "\n", "。", ". ", " ", ""],
            )

            for parent in parents:
                parent_id = f"parent_{uuid.uuid4()}"
                parent.metadata["chunk_type"] = "parent"
                parent.metadata["parent_id"] = parent_id
                # 父块生成自己的 doc_id
                parent.metadata["doc_id"] = str(uuid.uuid4())

                children = child_splitter.split_documents([parent])
                child_docs = []
                for child in children:
                    child.metadata["chunk_type"] = "child"
                    child.metadata["parent_id"] = parent_id
                    child.metadata["parent_content"] = parent.page_content
                    child.metadata["doc_id"] = str(uuid.uuid4())
                    child_docs.append(child)

                # 子块挂载到父块的 children 属性（对标 Dify Document.children）
                parent.children = child_docs
                parent_chunks.append(parent)

        logger.info(
            "Transformed %d documents into %d parent chunks and %d child chunks",
            len(documents),
            len(parent_chunks),
            sum(len(p.children or []) for p in parent_chunks),
        )
        return parent_chunks

    async def load(
        self,
        knowledge_base_id: str,
        documents: list[Document],
        embeddings: list[list[float]] | None = None,
        **kwargs: Any,
    ) -> list[str]:
        """加载父块到存储，子块只向量化不存储 DocumentSegment。

        策略（对标 Dify）：
        1. 父块存入 DocumentSegment（用户可见、可编辑）
        2. 子块只建立向量索引（用于检索）
        3. 子块通过 parent_id 关联到父块
        4. 检索命中子块时返回对应的父块内容
        """
        doc_ids = []
        all_child_docs = []
        parent_doc_id_map: dict[str, list[Document]] = {}

        for doc in documents:
            if not doc.metadata.get("doc_id"):
                doc.metadata["doc_id"] = str(uuid.uuid4())
            if "doc_hash" not in doc.metadata:
                import hashlib
                doc.metadata["doc_hash"] = hashlib.md5(doc.page_content.encode()).hexdigest()

            doc.metadata["segment_id"] = doc.metadata["doc_id"]
            doc.metadata["document_id"] = doc.metadata.get("knowledge_document_id", doc.metadata.get("source", ""))
            doc.metadata["document_name"] = doc.metadata.get("source", "")

            doc_ids.append(doc.metadata["doc_id"])

            # 收集子块
            children = doc.children or []
            parent_doc_id_map[doc.metadata["doc_id"]] = children
            for child in children:
                if not child.metadata.get("doc_id"):
                    child.metadata["doc_id"] = str(uuid.uuid4())
                child.metadata["segment_id"] = child.metadata["doc_id"]
                child.metadata["document_id"] = doc.metadata.get(
            "knowledge_document_id", doc.metadata.get("source", "")
        )
                child.metadata["document_name"] = doc.metadata.get("source", "")
                all_child_docs.append(child)

        if not all_child_docs:
            logger.warning("No child chunks to vectorize for kb=%s", knowledge_base_id)
            return doc_ids

        # 只向量化子块（父块不建立向量索引，对标 Dify 设计）
        child_texts = [c.page_content for c in all_child_docs]
        if embeddings is None:
            child_embeddings = await self.embedding.embed_documents(child_texts)
        else:
            child_embeddings = embeddings

        valid_pairs = [(doc, embedding) for doc, embedding in zip(all_child_docs, child_embeddings) if embedding]
        skipped = len(all_child_docs) - len(valid_pairs)
        if skipped:
            logger.warning("Skipped %d child chunks with failed embeddings", skipped)
        if not valid_pairs:
            raise RuntimeError("所有子块的嵌入请求均失败，请检查嵌入模型服务。")
        all_child_docs = [doc for doc, _ in valid_pairs]
        child_embeddings = [embedding for _, embedding in valid_pairs]

        # 子块存储到向量库
        child_vector_ids = await self.vector_store.create(all_child_docs, child_embeddings)

        # 子块关键词索引（可选）
        if self.keyword_store:
            await self.keyword_store.add_texts(all_child_docs)

        logger.info(
            "Loaded %d parent chunks and %d child chunks (vectorized) to kb=%s",
            len(documents),
            len(all_child_docs),
            knowledge_base_id,
        )
        # 返回全部可清理的向量/块 ID；父块本身没有向量，调用方据 chunk_type 决定是否保存 vector_id。
        return doc_ids + child_vector_ids

    @staticmethod
    def retrieve_with_context(
        child_results: list[Document],
    ) -> list[Document]:
        """将子块检索结果转换为父块结果。

        策略（对标 Dify）：
        1. 按 parent_id 去重，保留分数最高的子块
        2. 返回父块内容（parent_content）
        3. 取子块最高分作为父块得分
        4. 子块详情附加到父块元数据中
        """
        parent_map: dict[str, Document] = {}
        parent_scores: dict[str, float] = {}
        parent_child_map: dict[str, list[dict]] = {}

        for doc in child_results:
            parent_id = (doc.metadata or {}).get("parent_id")
            if not parent_id:
                continue

            parent_content = (doc.metadata or {}).get("parent_content", doc.page_content)
            score = float((doc.metadata or {}).get("score", 0.0))

            # 记录子块详情
            if parent_id not in parent_child_map:
                parent_child_map[parent_id] = []
            parent_child_map[parent_id].append({
                "content": doc.page_content,
                "score": score,
                "doc_id": doc.metadata.get("doc_id", ""),
                "parent_id": parent_id,
            })

            if parent_id not in parent_map or score > parent_scores.get(parent_id, 0):
                parent_map[parent_id] = Document(
                    page_content=parent_content,
                    metadata={
                        **doc.metadata,
                        "content_type": "parent",
                        "score": score,
                        "retrieved_from": doc.page_content,
                    },
                )
                parent_scores[parent_id] = score

        # 追加子块详情到父块
        for parent_id, parent_doc in parent_map.items():
            children = parent_child_map.get(parent_id, [])
            if children:
                parent_doc.metadata["child_chunks"] = children
                parent_doc.metadata["score"] = max(c["score"] for c in children)

        return list(parent_map.values())
