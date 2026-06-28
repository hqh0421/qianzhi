"""QA 索引处理器 - 问答对专用索引。

参考 RAGFlow qa.py 设计，支持：
1. 从 CSV/Excel 导入 Q&A 对
2. 问答对拆分（问题+答案独立索引）
3. 问答对联合检索
4. 问题变体扩展
"""

import uuid
from typing import Any

from app.core.rag.embedding.base import BaseEmbedding
from app.core.rag.entities.document import Document
from app.core.rag.entities.processing_config import ProcessingRule
from app.core.rag.index_processor.base import BaseIndexProcessor
from app.core.rag.keyword.base import BaseKeywordStore
from app.core.rag.vector_store.base import BaseVectorStore
from app.libs.logging import get_logger

logger = get_logger("rag.index_processor.qa")


class QAIndexProcessor(BaseIndexProcessor):
    """问答对索引处理器。

    将问答对索引为：
    - 问题作为主要检索入口
    - 答案作为检索结果
    - 支持问题变体和答案摘要索引
    """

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
        """提取问答对。

        支持 CSV/Excel 格式：
        - 列名：question/answer/variants（可选）
        """
        import re

        ext = re.search(r"\.(\w+)$", file_path)
        if not ext:
            raise ValueError(f"Unsupported file format: {file_path}")

        ext_type = ext.group(1).lower()

        if ext_type == "csv":
            return await self._extract_csv(file_path)
        elif ext_type in ("xlsx", "xls"):
            return await self._extract_excel(file_path)
        else:
            raise ValueError(f"Unsupported file format for QA: {ext_type}")

    async def _extract_csv(self, file_path: str) -> list[Document]:
        """从 CSV 提取问答对。"""
        import csv

        documents = []
        with open(file_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                doc = self._build_qa_document(row)
                if doc:
                    documents.append(doc)

        logger.info("Extracted %d QA pairs from CSV", len(documents))
        return documents

    async def _extract_excel(self, file_path: str) -> list[Document]:
        """从 Excel 提取问答对。"""
        try:
            import pandas as pd
        except ImportError:
            raise ImportError("pandas is required for Excel QA extraction")

        df = pd.read_excel(file_path)
        documents = []
        for _, row in df.iterrows():
            doc = self._build_qa_document(row.to_dict())
            if doc:
                documents.append(doc)

        logger.info("Extracted %d QA pairs from Excel", len(documents))
        return documents

    def _build_qa_document(self, row: dict) -> Document | None:
        """从行数据构建问答文档。

        期望的列名：
        - question / q / 问题
        - answer / a / 答案
        - variants / 变体（可选）
        """
        # 查找问题和答案
        question = (
            row.get("question") or row.get("q") or
            row.get("问题") or row.get("Q") or ""
        )
        answer = (
            row.get("answer") or row.get("a") or
            row.get("答案") or row.get("A") or ""
        )

        if not str(question).strip() or not str(answer).strip():
            return None

        # 查找变体
        variants = (
            row.get("variants") or row.get("变体") or
            row.get("related_questions") or ""
        )

        doc_id = str(uuid.uuid4())
        metadata = {
            "doc_id": doc_id,
            "doc_type": "qa",
            "question": str(question).strip(),
            "answer": str(answer).strip(),
            "variants": [v.strip() for v in str(variants).split(",") if v.strip()],
        }

        # 使用问题作为主要索引内容（用于检索匹配）
        index_content = str(question).strip()
        if variants:
            # 将变体也加入索引内容
            variant_list = [v.strip() for v in str(variants).split(",") if v.strip()]
            if variant_list:
                index_content = f"{index_content} {' '.join(variant_list)}"

        return Document(
            page_content=index_content,
            metadata=metadata,
        )

    async def transform(
        self,
        documents: list[Document],
        rule: ProcessingRule,
    ) -> list[Document]:
        """转换问答对。

        QA 模式不需要切分，直接使用原始问答对。
        可以应用清洗规则。
        """
        # 应用清洗规则
        from app.core.rag.extractor.clean_processor import CleanProcessor

        processed = []
        for doc in documents:
            if rule.pre_processing_rules:
                rules = [{"id": r.id, "enabled": r.enabled} for r in rule.pre_processing_rules]
            else:
                rules = None

            cleaned = CleanProcessor.clean(doc.page_content, rules)
            doc.page_content = cleaned
            processed.append(doc)

        logger.info("Transformed %d QA pairs", len(processed))
        return processed

    async def load(
        self,
        knowledge_base_id: str,
        documents: list[Document],
        embeddings: list[list[float]] | None = None,
        **kwargs: Any,
    ) -> list[str]:
        """加载问答对到存储。

        索引策略：
        1. 使用问题（+变体）作为检索入口
        2. 答案存储在 metadata 中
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

        # 存储
        await self.vector_store.create(documents, embeddings)

        if self.keyword_store:
            await self.keyword_store.add_texts(documents)

        logger.info("Loaded %d QA pairs to knowledge base %s", len(documents), knowledge_base_id)
        return doc_ids

    async def build_qa_answer_document(self, qa_doc: Document) -> Document:
        """构建答案文档（用于检索后返回给用户）。

        将问题+答案格式化为完整的回答。
        """
        question = qa_doc.metadata.get("question", "")
        answer = qa_doc.metadata.get("answer", "")

        return Document(
            page_content=answer,
            metadata={
                **qa_doc.metadata,
                "answer": answer,
                "question": question,
                "display_content": f"Q: {question}\nA: {answer}",
            },
        )

    async def search_with_answer(
        self,
        query: str,
        top_k: int = 5,
    ) -> list[Document]:
        """检索并返回格式化答案。

        先检索匹配的问答对，然后返回格式化的答案文档。
        """
        from app.core.rag.entities.retrieval_config import RetrievalConfig, RetrievalMethod

        config = RetrievalConfig(
            retrieval_method=RetrievalMethod.SEMANTIC,
            top_k=top_k,
        )

        # 这里假设 vector_store 可以直接搜索
        # 实际使用时需要通过 RetrievalService
        results = await self.vector_store.search(query, top_k=top_k)

        # 转换为答案文档
        answer_docs = []
        for doc in results:
            answer_doc = await self.build_qa_answer_document(doc)
            answer_docs.append(answer_doc)

        return answer_docs
