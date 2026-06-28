"""多知识库检索服务。

支持同时检索多个知识库，合并并去重结果。
检索策略：
1. 并行检索各知识库
2. 全局重排和去重
3. 按来源打散结果
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field

from app.core.rag.data_post_processor import DataPostProcessor
from app.core.rag.embedding.base import BaseEmbedding
from app.core.rag.entities.document import Document
from app.core.rag.entities.retrieval_config import RetrievalConfig
from app.core.rag.keyword.base import BaseKeywordStore
from app.core.rag.vector_store.base import BaseVectorStore
from app.libs.logging import get_logger

logger = get_logger("rag.multi_kb_retrieval")


@dataclass
class MultiKBRetrievalConfig:
    """多知识库检索配置。"""

    knowledge_base_ids: list[str] = field(default_factory=list)
    weights: dict[str, float] = field(default_factory=dict)
    retrieval_config: RetrievalConfig | None = None
    max_results_per_kb: int = 20
    total_top_k: int = 10
    reorder_enabled: bool = True
    dedup_enabled: bool = True


@dataclass
class RetrievalSource:
    """检索来源信息。"""

    knowledge_base_id: str
    name: str = ""
    result_count: int = 0


@dataclass
class MultiKBResult:
    """多知识库检索结果。"""

    documents: list[Document] = field(default_factory=list)
    sources: list[RetrievalSource] = field(default_factory=list)
    total_count: int = 0
    query: str = ""


class MultiKBRetrievalService:
    """多知识库检索服务。

    并行检索多个知识库，合并结果并全局去重重排。
    """

    def __init__(
        self,
        embedding: BaseEmbedding,
        get_vector_store: Callable,
        get_keyword_store: Callable | None = None,
    ):
        """初始化多知识库检索服务。

        Args:
            embedding: 嵌入模型
            get_vector_store: 获取向量存储的函数 (kb_id) -> BaseVectorStore
            get_keyword_store: 获取关键词存储的函数 (kb_id) -> BaseKeywordStore | None
        """
        self.embedding = embedding
        self.get_vector_store = get_vector_store
        self.get_keyword_store = get_keyword_store

    async def retrieve(
        self,
        config: MultiKBRetrievalConfig,
    ) -> MultiKBResult:
        """检索多个知识库。

        Args:
            config: 多知识库检索配置

        Returns:
            多知识库检索结果
        """
        if not config.knowledge_base_ids:
            return MultiKBResult()

        retrieval_config = config.retrieval_config or RetrievalConfig()

        # 1. 并行检索各知识库
        tasks = []
        for kb_id in config.knowledge_base_ids:
            task = self._retrieve_single_kb(
                kb_id=kb_id,
                query=retrieval_config.query or "",
                max_results=config.max_results_per_kb,
                retrieval_config=retrieval_config,
            )
            tasks.append((kb_id, task))

        # 2. 收集结果
        kb_results: dict[str, list[Document]] = {}
        for kb_id, task in tasks:
            try:
                docs = await task
                kb_results[kb_id] = docs
            except Exception as e:
                logger.warning("Failed to retrieve from knowledge base %s: %s", kb_id, e)
                kb_results[kb_id] = []

        # 3. 合并所有结果
        all_docs: list[Document] = []
        sources: list[RetrievalSource] = []

        for kb_id, docs in kb_results.items():
            # 标记来源
            for doc in docs:
                if doc.metadata:
                    doc.metadata["source_kb_id"] = kb_id
            all_docs.extend(docs)
            sources.append(RetrievalSource(
                knowledge_base_id=kb_id,
                result_count=len(docs),
            ))

        # 4. 去重
        if config.dedup_enabled:
            all_docs = self._deduplicate(all_docs)

        # 5. 重排
        if config.reorder_enabled:
            all_docs = self._reorder_by_source(all_docs)

        # 6. 截断
        all_docs = all_docs[:config.total_top_k]

        return MultiKBResult(
            documents=all_docs,
            sources=sources,
            total_count=len(all_docs),
            query=retrieval_config.query or "",
        )

    async def _retrieve_single_kb(
        self,
        kb_id: str,
        query: str,
        max_results: int,
        retrieval_config: RetrievalConfig,
    ) -> list[Document]:
        """检索单个知识库。"""
        vector_store = self.get_vector_store(kb_id)
        if not vector_store:
            return []

        # 语义检索
        from app.core.rag.retrieval.retrieval_service import RetrievalService

        keyword_store = None
        if self.get_keyword_store:
            keyword_store = self.get_keyword_store(kb_id)

        service = RetrievalService(
            vector_store=vector_store,
            keyword_store=keyword_store,
            embedding=self.embedding,
        )

        return await service.retrieve(query, retrieval_config)

    @staticmethod
    def _deduplicate(documents: list[Document]) -> list[Document]:
        """跨知识库文档去重。

        基于 doc_id 和内容 hash 去重。
        """
        if not documents:
            return documents

        chosen: dict[str, Document] = {}
        order: list[str] = []

        for doc in documents:
            doc_id = (doc.metadata or {}).get("doc_id")
            kb_id = (doc.metadata or {}).get("source_kb_id", "")

            if doc_id:
                key = f"doc:{kb_id}:{doc_id}"
            else:
                key = f"content:{hash(doc.page_content)}"

            if key not in chosen:
                chosen[key] = doc
                order.append(key)
            else:
                # 保留分数更高的
                new_score = float((doc.metadata or {}).get("score", 0.0))
                old_score = float((chosen[key].metadata or {}).get("score", 0.0))
                if new_score > old_score:
                    chosen[key] = doc

        return [chosen[k] for k in order]

    @staticmethod
    def _reorder_by_source(documents: list[Document]) -> list[Document]:
        """按来源打散结果。

        避免连续返回来自同一知识库的结果。
        """
        if not documents:
            return documents

        groups: dict[str, list[Document]] = {}
        for doc in documents:
            source = (doc.metadata or {}).get("source_kb_id", "unknown")
            if source not in groups:
                groups[source] = []
            groups[source].append(doc)

        # 轮询取结果
        result = []
        sources = list(groups.keys())
        max_len = max(len(v) for v in groups.values()) if groups else 0

        for i in range(max_len):
            for source in sources:
                if i < len(groups[source]):
                    result.append(groups[source][i])

        return result

    async def retrieve_with_routing(
        self,
        query: str,
        kb_configs: list[dict],
        total_top_k: int = 10,
    ) -> MultiKBResult:
        """智能路由检索。

        根据查询内容自动选择相关知识库。

        Args:
            query: 查询文本
            kb_configs: 知识库配置列表 [{"id": str, "weight": float, "tags": list}]
            total_top_k: 总返回数量

        Returns:
            多知识库检索结果
        """
        # 根据查询匹配知识库（简单标签匹配）
        selected_kbs = []
        weights = {}

        for kb_cfg in kb_configs:
            kb_id = kb_cfg.get("id", "")
            weight = kb_cfg.get("weight", 1.0)
            tags = kb_cfg.get("tags", [])

            # 简单匹配：查询中包含标签则选中
            if not tags or any(tag.lower() in query.lower() for tag in tags):
                selected_kbs.append(kb_id)
                weights[kb_id] = weight

        if not selected_kbs:
            # 没有匹配则使用所有知识库
            selected_kbs = [cfg.get("id", "") for cfg in kb_configs]
            weights = {cfg.get("id", ""): cfg.get("weight", 1.0) for cfg in kb_configs}

        config = MultiKBRetrievalConfig(
            knowledge_base_ids=selected_kbs,
            weights=weights,
            total_top_k=total_top_k,
        )
        config.retrieval_config = RetrievalConfig(query=query)

        return await self.retrieve(config)
