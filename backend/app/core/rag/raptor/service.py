"""RAPTOR 服务 - 递归摘要树构建。

RAPTOR (Recursive Abstractive Processing for Tree-Organized Retrieval) 是一种
为长文档构建层次化摘要索引的技术。

工作原理：
1. 将文档切分为多个文本块
2. 对文本块进行向量化
3. 使用降维 (UMAP) + 聚类 (GMM/AHC) 将相似文本块分组
4. 对每个聚类生成摘要
5. 递归处理摘要，构建多层摘要树
6. 检索时同时搜索原始块和摘要层

参考：RAGFlow RecursiveAbstractiveProcessing4TreeOrganizedRetrieval
"""

import asyncio
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from app.libs.logging import get_logger

logger = get_logger("rag.raptor")


@dataclass
class RaptorConfig:
    """RAPTOR 配置。"""
    max_cluster: int = 64           # 最大聚类数
    max_token: int = 512            # 摘要最大 token 数
    threshold: float = 0.1          # 聚类阈值（GMM 软聚类）
    max_errors: int = 3             # 最大容错数
    random_seed: int = 42           # 随机种子
    clustering_method: str = "gmm"  # 聚类方法：gmm / ahc


@dataclass
class RaptorLayer:
    """RAPTOR 层级信息。"""
    layer_index: int                # 层级索引（0=原始层）
    start_idx: int                  # 在结果列表中的起始位置
    end_idx: int                    # 在结果列表中的结束位置
    chunk_count: int                # 该层生成的摘要数量


@dataclass
class RaptorResult:
    """RAPTOR 处理结果。"""
    chunks: list[tuple[str, list[float]]]  # (内容, 向量) 列表
    layers: list[RaptorLayer]       # 层级信息
    total_chunks: int               # 总块数（含原始+摘要）
    summary_count: int              # 摘要数量


class RaptorService:
    """RAPTOR 递归摘要树服务。

    使用 LLM 生成文档摘要，递归构建层次化索引树。
    """

    # 默认摘要提示词
    DEFAULT_SUMMARY_PROMPT = """Please summarize the following text passages into a concise summary.
The summary should capture the key information and main themes while being coherent and readable.

Text passages:
{cluster_content}

Summary:"""

    def __init__(
        self,
        embedding_fn: Callable,       # 向量化函数: list[str] -> list[list[float]]
        llm_fn: Callable,             # LLM 函数: str -> str
        config: RaptorConfig | None = None,
    ):
        """初始化 RAPTOR 服务。

        Args:
            embedding_fn: 向量化函数，接收文本列表返回向量列表
            llm_fn: LLM 摘要生成函数，接收文本返回摘要
            config: RAPTOR 配置
        """
        self.embedding_fn = embedding_fn
        self.llm_fn = llm_fn
        self.config = config or RaptorConfig()
        self._error_count = 0

    async def process(
        self,
        chunks: list[str],
    ) -> RaptorResult:
        """执行 RAPTOR 递归摘要。

        Args:
            chunks: 原始文本块列表

        Returns:
            RAPTOR 处理结果，包含原始块+摘要+层级信息
        """
        if not chunks:
            return RaptorResult(
                chunks=[],
                layers=[],
                total_chunks=0,
                summary_count=0,
            )

        # 向量化原始块
        logger.info("RAPTOR: embedding %d chunks", len(chunks))
        embeddings = await self._embed_chunks(chunks)
        if not embeddings:
            logger.warning("RAPTOR: embedding failed, returning original chunks")
            return RaptorResult(
                chunks=list(zip(chunks, [[] for _ in chunks])),
                layers=[RaptorLayer(layer_index=0, start_idx=0, end_idx=len(chunks), chunk_count=len(chunks))],
                total_chunks=len(chunks),
                summary_count=0,
            )

        # 构建结果列表：先放入原始块
        all_chunks: list[tuple[str, list[float]]] = list(zip(chunks, embeddings))
        layers = [RaptorLayer(layer_index=0, start_idx=0, end_idx=len(chunks), chunk_count=len(chunks))]

        # 递归生成摘要层
        start_idx = len(chunks)
        end_idx = len(chunks)
        layer_index = 1

        while end_idx - start_idx > 1:
            # 获取当前层的向量
            current_embeddings = [emb for _, emb in all_chunks[start_idx:end_idx]]

            if len(current_embeddings) == 2:
                # 只有2个，直接合并
                merged = await self._summarize_texts(
                    [all_chunks[start_idx][0], all_chunks[start_idx + 1][0]]
                )
                if merged:
                    all_chunks.append(merged)
                    layers.append(RaptorLayer(
                        layer_index=layer_index,
                        start_idx=end_idx,
                        end_idx=len(all_chunks),
                        chunk_count=1,
                    ))
                    logger.info("RAPTOR: layer %d produced 1 summary", layer_index)
                else:
                    logger.warning("RAPTOR: layer %d produced no summaries, stopping", layer_index)
                    break
            else:
                # 聚类 + 摘要
                cluster_indices = await self._cluster_embeddings(current_embeddings)
                if not cluster_indices:
                    logger.warning("RAPTOR: clustering returned empty, stopping")
                    break

                # 并行处理各聚类
                summaries = await self._process_clusters(
                    cluster_indices,
                    [c[0] for c in all_chunks[start_idx:end_idx]],
                )

                if summaries:
                    for summary in summaries:
                        all_chunks.append(summary)
                    layers.append(RaptorLayer(
                        layer_index=layer_index,
                        start_idx=end_idx,
                        end_idx=len(all_chunks),
                        chunk_count=len(summaries),
                    ))
                    logger.info(
                        "RAPTOR: layer %d: %d clusters -> %d summaries",
                        layer_index,
                        len(cluster_indices),
                        len(summaries),
                    )
                else:
                    logger.warning("RAPTOR: layer %d produced no summaries, stopping", layer_index)
                    break

            start_idx = end_idx
            end_idx = len(all_chunks)
            layer_index += 1

        return RaptorResult(
            chunks=all_chunks,
            layers=layers,
            total_chunks=len(all_chunks),
            summary_count=len(all_chunks) - len(chunks),
        )

    async def _embed_chunks(self, texts: list[str]) -> list[list[float]]:
        """批量向量化文本块。"""
        try:
            embeddings = self.embedding_fn(texts)
            if asyncio.iscoroutine(embeddings):
                embeddings = await embeddings
            return embeddings or []
        except Exception as e:
            logger.error("RAPTOR: embedding failed: %s", e)
            return []

    async def _cluster_embeddings(
        self,
        embeddings: list[list[float]],
    ) -> dict[int, list[int]]:
        """对向量进行聚类，返回 {cluster_id: [chunk_indices]}。

        使用 sklearn 的聚类算法（GMM 或 AHC）。
        """
        try:
            from sklearn.cluster import AgglomerativeClustering, KMeans
        except ImportError:
            logger.warning("RAPTOR: sklearn not available, using simple clustering")
            return {0: list(range(len(embeddings)))}

        emb_array = np.array(embeddings)
        n_samples = len(embeddings)

        if n_samples <= 2:
            return {0: list(range(n_samples))}

        # 计算聚类数
        max_clusters = min(self.config.max_cluster, n_samples - 1)
        n_clusters = max(2, min(max_clusters, int(n_samples ** 0.5) + 1))

        try:
            if self.config.clustering_method == "ahc":
                # 层次聚类
                clustering = AgglomerativeClustering(
                    n_clusters=n_clusters,
                    linkage="ward",
                )
                labels = clustering.fit_predict(emb_array)
            else:
                # K-Means 聚类（比 GMM 更稳定）
                clustering = KMeans(
                    n_clusters=n_clusters,
                    random_state=self.config.random_seed,
                    n_init=10,
                )
                labels = clustering.fit_predict(emb_array)

            # 构建聚类映射
            cluster_map: dict[int, list[int]] = {}
            for i, label in enumerate(labels):
                cluster_map.setdefault(int(label), []).append(i)

            logger.info("RAPTOR: clustered %d chunks into %d groups", n_samples, len(cluster_map))
            return cluster_map

        except Exception as e:
            logger.warning("RAPTOR: clustering failed, using fallback: %s", e)
            return {0: list(range(n_samples))}

    async def _summarize_texts(self, texts: list[str]) -> tuple[str, list[float]] | None:
        """对一组文本生成摘要。

        Returns:
            (摘要文本, 摘要向量) 或 None（失败时）
        """
        if not texts:
            return None

        # 截断每个文本避免超出 LLM 上下文窗口
        max_chunk_len = 500
        truncated = [t[:max_chunk_len] if len(t) > max_chunk_len else t for t in texts]
        cluster_content = "\n\n".join(truncated)

        prompt = self.config.prompt if hasattr(self.config, 'prompt') else self.DEFAULT_SUMMARY_PROMPT
        prompt_text = prompt.format(cluster_content=cluster_content)

        try:
            summary = self.llm_fn(prompt_text)
            if asyncio.iscoroutine(summary):
                summary = await summary

            if not summary or len(summary.strip()) < 10:
                logger.warning("RAPTOR: summary too short, skipping")
                return None

            # 向量化摘要
            emb = self.embedding_fn([summary])
            if asyncio.iscoroutine(emb):
                emb = await emb
            if not emb or not emb[0]:
                logger.warning("RAPTOR: summary embedding failed")
                return None

            self._error_count = 0  # 重置错误计数
            return (summary, emb[0])

        except Exception as e:
            self._error_count += 1
            logger.warning("RAPTOR: summarization failed (%d/%d errors): %s",
                          self._error_count, self.config.max_errors, e)
            if self._error_count >= self.config.max_errors:
                logger.error("RAPTOR: aborting due to max errors")
            return None

    async def _process_clusters(
        self,
        cluster_map: dict[int, list[int]],
        chunk_texts: list[str],
    ) -> list[tuple[str, list[float]]]:
        """并行处理所有聚类，生成摘要。"""
        tasks = []
        for cluster_id, indices in cluster_map.items():
            texts = [chunk_texts[i] for i in indices]
            tasks.append(self._summarize_texts(texts))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        summaries = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.warning("RAPTOR: cluster %d failed: %s", i, result)
            elif result is not None:
                summaries.append(result)

        return summaries
