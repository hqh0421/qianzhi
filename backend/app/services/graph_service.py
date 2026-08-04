"""知识图谱 P0/P1 构建和只读检索服务。

P0 使用显式三元组标记验证数据库与引用闭环，不调用 LLM。生产抽取器以后可替换
``extract_graph_candidates``，但必须继续输出带 segment 来源的候选关系。
"""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable

from sqlalchemy import delete, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.graph import GraphBuildRun, GraphEntity, GraphFact, GraphRelation
from app.models.knowledge import DocumentSegment

TRIPLE_PATTERN = re.compile(
    r"^\s*(?:\[(?P<valid_from>\d{4}-\d{2}-\d{2})?(?:\.\.(?P<valid_to>\d{4}-\d{2}-\d{2})?)?\]\s*)?"
    r"(?P<subject>[^\-\n]{1,120}?)\s*--\s*(?P<predicate>[^\-\n]{1,120}?)\s*-->\s*(?P<object>[^\.\n]{1,160})\s*\.?\s*$",
    re.MULTILINE,
)

RELATION_QUERY_CUES = frozenset(
    {
        "关系",
        "关联",
        "依赖",
        "连接",
        "之间",
        "使用了",
        "基于",
        "提供给",
        "由谁",
        "负责",
        "提供",
        "related",
        "relationship",
        "relation",
        "depends on",
        "connected",
        "between",
        "uses",
        "provides",
    }
)


@dataclass(frozen=True)
class GraphCandidate:
    subject: str
    predicate: str
    object: str
    evidence_text: str
    valid_from: datetime | None = None
    valid_to: datetime | None = None


def _parse_date_marker(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)


def normalize_graph_name(value: str) -> str:
    """规范化实体/关系名称，避免同一段落的空白差异制造重复节点。"""
    return re.sub(r"\s+", " ", value.strip()).strip(" ,，。;；")


def extract_graph_candidates(text: str) -> list[GraphCandidate]:
    """从 P0 显式标记中提取候选三元组。

    约定格式：``主体 -- 关系 --> 客体``，一行一个事实。显式格式便于离线验证，
    避免在没有抽取模型评测集时把 LLM 幻觉误认为图谱能力。
    """
    candidates: list[GraphCandidate] = []
    for match in TRIPLE_PATTERN.finditer(text or ""):
        subject = normalize_graph_name(match.group("subject"))
        predicate = normalize_graph_name(match.group("predicate"))
        object_name = normalize_graph_name(match.group("object"))
        if subject and predicate and object_name:
            evidence = match.group(0).strip()
            candidates.append(
                GraphCandidate(
                    subject,
                    predicate,
                    object_name,
                    evidence,
                    _parse_date_marker(match.group("valid_from")),
                    _parse_date_marker(match.group("valid_to")),
                )
            )
    return candidates


def route_graph_query(query: str) -> dict[str, Any]:
    """确定性判断是否优先走关系图谱增强。

    P1 先使用可解释规则，不让模型自行改变检索路由。正式接入 Agent 时，路由结果应
    写入查询日志并作为 GraphRetriever 的显式输入。
    """
    normalized = re.sub(r"\s+", " ", (query or "").strip()).lower()
    matched = sorted(cue for cue in RELATION_QUERY_CUES if cue in normalized)
    if matched:
        return {"route": "graph_relation", "confidence": 0.9, "reasons": matched}
    return {"route": "vector_first", "confidence": 0.8, "reasons": ["未命中关系问题词"]}


def _hash_key(*parts: str) -> str:
    raw = "\x1f".join(normalize_graph_name(part).lower() for part in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def merge_graph_with_vector_hits(graph_results: Iterable[dict[str, Any]], vector_hits: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """把图事实与现有 PgVector 命中合并，标记证据是否来自向量召回。

    该函数不执行向量查询，避免复制 `PgVectorStore`；调用方把 `rag_vectors` 返回的
    `vector_id`/`segment_id` 传入即可。图事实仍保留自己的来源 segment。
    """
    vector_ids = {
        str(hit.get("vector_id") or hit.get("segment_id"))
        for hit in vector_hits
        if hit.get("vector_id") or hit.get("segment_id")
    }
    merged = []
    for item in graph_results:
        source_segment_id = str(item.get("source_segment_id") or "")
        merged.append({**item, "vector_overlap": source_segment_id in vector_ids})
    return sorted(merged, key=lambda item: (not item["vector_overlap"], -float(item.get("confidence") or 0)))


def fuse_graph_vector_evidence(
    graph_results: Iterable[dict[str, Any]],
    vector_hits: Iterable[dict[str, Any]],
    *,
    graph_weight: float = 0.4,
    vector_weight: float = 0.6,
) -> list[dict[str, Any]]:
    """为图事实计算可解释的图向量融合分数。

    当前不复制 embedding：PgVector 提供文本相似度，图事实提供结构化置信度，
    两者通过来源 segment 对齐。该层为后续独立 graph embedding 保留兼容接口。
    """
    if graph_weight < 0 or vector_weight < 0 or graph_weight + vector_weight <= 0:
        raise ValueError("graph_weight and vector_weight must be non-negative and not both zero")
    total = graph_weight + vector_weight
    graph_weight, vector_weight = graph_weight / total, vector_weight / total
    vector_scores = {
        str(item.get("vector_id") or item.get("segment_id")): float(item.get("score") or 0.0)
        for item in vector_hits
        if item.get("vector_id") or item.get("segment_id")
    }
    fused = []
    for item in graph_results:
        segment_id = str(item.get("source_segment_id") or "")
        vector_score = vector_scores.get(segment_id, 0.0)
        graph_score = float(item.get("confidence") or 0.0)
        fused.append(
            {
                **item,
                "vector_score": vector_score,
                "graph_vector_score": round(graph_weight * graph_score + vector_weight * vector_score, 6),
            }
        )
    return sorted(fused, key=lambda item: (-float(item["graph_vector_score"]), item.get("source_segment_id", "")))


def build_hybrid_context(
    query: str,
    *,
    graph_results: Iterable[dict[str, Any]] = (),
    vector_hits: Iterable[dict[str, Any]] = (),
    max_chars: int = 8000,
) -> dict[str, Any]:
    """把图事实和 PgVector 文本命中合并成带引用的 LLM 上下文。

    `vector_hits` 采用现有检索结果的松散字典格式，兼容 `content`、`page_content`、
    `segment_id`、`vector_id`、`document_id`、`document_name` 和 `score` 字段。
    函数只负责格式化，不信任输入中的工作区；调用方必须先完成知识库权限过滤。
    """
    route = route_graph_query(query)
    citations: list[dict[str, Any]] = []
    blocks: list[str] = []
    seen_sources: set[tuple[str, str]] = set()
    citation_by_segment: dict[str, dict[str, Any]] = {}
    graph_items = fuse_graph_vector_evidence(graph_results, vector_hits)
    vector_items = list(vector_hits)

    for index, item in enumerate(graph_items, 1):
        segment_id = str(item.get("source_segment_id") or "")
        source_key = ("graph", segment_id or f"graph-{index}")
        if source_key in seen_sources:
            continue
        seen_sources.add(source_key)
        citation_id = f"G{len(citations) + 1}"
        fact_text = f"{item.get('subject', '')} -- {item.get('predicate', '')} --> {item.get('object', '')}"
        conflict_note = "\n冲突提示：同一主体和关系存在多个客体，请结合来源和时间判断。" if item.get("conflict") else ""
        blocks.append(
            f"[{citation_id}] 图谱事实（第 {item.get('hop', 1)} 跳）\n"
            f"{fact_text}\n"
            f"证据：{item.get('evidence_text', '')}\n"
            f"来源分段：{segment_id}{conflict_note}"
        )
        citation = {
                "id": citation_id,
                "source_type": "graph_fact",
                "segment_id": segment_id,
                "document_id": str(item.get("source_document_id") or ""),
                "document_name": str(item.get("document_name") or ""),
                "score": float(item.get("graph_vector_score") or item.get("confidence") or 0.0),
                "graph_score": float(item.get("confidence") or 0.0),
                "vector_score": float(item.get("vector_score") or 0.0),
                "hop": int(item.get("hop") or 1),
                "vector_overlap": bool(item.get("vector_overlap")),
                "conflict": bool(item.get("conflict")),
                "conflict_count": int(item.get("conflict_count") or 0),
                "conflict_group": str(item.get("conflict_group") or ""),
                "conflict_rank": int(item.get("conflict_rank") or 0),
            }
        citations.append(citation)
        if segment_id:
            citation_by_segment[segment_id] = citation

    for item in vector_items:
        segment_id = str(item.get("segment_id") or item.get("vector_id") or "")
        source_key = ("vector", segment_id)
        if source_key in seen_sources:
            continue
        seen_sources.add(source_key)
        existing_citation = citation_by_segment.get(segment_id) if segment_id else None
        citation_id = existing_citation["id"] if existing_citation else f"V{len(citations) + 1}"
        content = str(item.get("content") or item.get("page_content") or "")
        blocks.append(
            f"[{citation_id}] 文本片段\n"
            f"{content}\n"
            f"来源分段：{segment_id}"
        )
        if existing_citation:
            existing_citation["source_type"] = "graph_fact+vector_segment"
            existing_citation["vector_overlap"] = True
            continue
        citation = {
                "id": citation_id,
                "source_type": "vector_segment",
                "segment_id": segment_id,
                "document_id": str(item.get("document_id") or ""),
                "document_name": str(item.get("document_name") or item.get("source") or ""),
                "score": float(item.get("score") or 0.0),
                "hop": 0,
                "vector_overlap": True,
            }
        citations.append(citation)
        if segment_id:
            citation_by_segment[segment_id] = citation

    context_parts = []
    total_chars = 0
    for block in blocks:
        if total_chars + len(block) > max_chars:
            remaining = max_chars - total_chars
            if remaining > 80:
                context_parts.append(block[: remaining - 3] + "...")
            break
        context_parts.append(block)
        total_chars += len(block)
    return {
        "query": query,
        "route": route["route"],
        "route_confidence": route["confidence"],
        "route_reasons": route["reasons"],
        "context": "\n\n---\n\n".join(context_parts),
        "citations": citations,
        "graph_result_count": len(graph_items),
        "vector_result_count": len(vector_items),
    }


class GraphService:
    """图谱构建和受权限范围约束的只读查询。"""

    async def build_for_knowledge_base(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        extractor_version: str = "p0-explicit-v1",
        document_ids: Iterable[str] = (),
        replace_existing: bool = True,
    ) -> dict[str, Any]:
        run_id = f"gbr_{uuid.uuid4().hex}"
        run = GraphBuildRun(
            id=run_id,
            workspace_id=workspace_id,
            knowledge_base_id=knowledge_base_id,
            extractor_version=extractor_version,
            status="running",
        )
        session.add(run)
        await session.flush()

        result = await session.execute(
            select(DocumentSegment).where(
                DocumentSegment.workspace_id == workspace_id,
                DocumentSegment.knowledge_base_id == knowledge_base_id,
                DocumentSegment.enabled.is_(True),
            )
        )
        segments = list(result.scalars().all())
        requested_document_ids = {str(item).strip() for item in document_ids if str(item).strip()}
        if requested_document_ids:
            segments = [segment for segment in segments if segment.document_id in requested_document_ids]
        target_document_ids = {segment.document_id for segment in segments}
        replaced_facts = 0
        if replace_existing:
            for document_id in target_document_ids:
                cleanup = await self.delete_for_document(
                    session,
                    workspace_id=workspace_id,
                    knowledge_base_id=knowledge_base_id,
                    document_id=document_id,
                )
                replaced_facts += cleanup["facts"]
        entity_cache: dict[tuple[str, str], GraphEntity] = {}
        relation_cache: dict[str, GraphRelation] = {}
        document_ids: set[str] = set()
        counts = {"segments": len(segments), "candidates": 0, "entities": 0, "relations": 0, "facts": 0}

        async def get_entity(name: str) -> GraphEntity:
            key = (name.lower(), "unknown")
            if key in entity_cache:
                entity_cache[key].mention_count += 1
                return entity_cache[key]
            existing = await session.scalar(
                select(GraphEntity).where(
                    GraphEntity.workspace_id == workspace_id,
                    GraphEntity.knowledge_base_id == knowledge_base_id,
                    GraphEntity.canonical_name == name,
                    GraphEntity.entity_type == "unknown",
                )
            )
            entity = existing or GraphEntity(
                id=f"ge_{uuid.uuid4().hex}",
                workspace_id=workspace_id,
                knowledge_base_id=knowledge_base_id,
                canonical_name=name,
                entity_type="unknown",
                mention_count=0,
            )
            if existing is None:
                session.add(entity)
                counts["entities"] += 1
            entity.mention_count += 1
            entity_cache[key] = entity
            await session.flush()
            return entity

        for segment in segments:
            document_ids.add(segment.document_id)
            for candidate in extract_graph_candidates(segment.content):
                counts["candidates"] += 1
                subject = await get_entity(candidate.subject)
                object_entity = await get_entity(candidate.object)
                relation_key = _hash_key(workspace_id, knowledge_base_id, candidate.subject, candidate.predicate, candidate.object)
                relation = relation_cache.get(relation_key)
                if relation is None:
                    relation = await session.scalar(
                        select(GraphRelation).where(
                            GraphRelation.workspace_id == workspace_id,
                            GraphRelation.knowledge_base_id == knowledge_base_id,
                            GraphRelation.relation_key == relation_key,
                        )
                    )
                if relation is None:
                    relation = GraphRelation(
                        id=f"gr_{uuid.uuid4().hex}",
                        workspace_id=workspace_id,
                        knowledge_base_id=knowledge_base_id,
                        relation_key=relation_key,
                        subject_entity_id=subject.id,
                        predicate=candidate.predicate,
                        object_entity_id=object_entity.id,
                        confidence=1.0,
                    )
                    session.add(relation)
                    counts["relations"] += 1
                    await session.flush()
                relation_cache[relation_key] = relation
                fact_key = _hash_key(relation_key, segment.id, candidate.evidence_text)
                exists = await session.scalar(
                    select(GraphFact.id).where(
                        GraphFact.workspace_id == workspace_id,
                        GraphFact.knowledge_base_id == knowledge_base_id,
                        GraphFact.fact_key == fact_key,
                    )
                )
                if exists:
                    continue
                session.add(
                    GraphFact(
                        id=f"gf_{uuid.uuid4().hex}",
                        workspace_id=workspace_id,
                        knowledge_base_id=knowledge_base_id,
                        relation_id=relation.id,
                        fact_key=fact_key,
                        source_document_id=segment.document_id,
                        source_segment_id=segment.id,
                        evidence_text=candidate.evidence_text,
                        valid_from=candidate.valid_from,
                        valid_to=candidate.valid_to,
                    )
                )
                counts["facts"] += 1

        run.status = "completed"
        run.source_document_ids = sorted(document_ids)
        counts["replaced_facts"] = replaced_facts
        run.stats = counts
        await session.flush()
        return {"run_id": run_id, "status": run.status, **counts}

    async def delete_for_document(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        document_id: str,
    ) -> dict[str, int]:
        """删除文档对应的图事实，并回收不再被事实引用的关系和实体。

        图事实没有直接依赖 ``document_segments`` 的外键，因此文档删除必须显式清理，
        否则后续 Graph RAG 仍可能引用已删除文档。所有删除都再次限定工作区/知识库。
        """
        fact_scope = (
            GraphFact.workspace_id == workspace_id,
            GraphFact.knowledge_base_id == knowledge_base_id,
            GraphFact.source_document_id == document_id,
        )
        relation_result = await session.execute(select(GraphFact.relation_id).where(*fact_scope))
        relation_ids = {row[0] for row in relation_result if row[0]}
        fact_result = await session.execute(delete(GraphFact).where(*fact_scope))

        relation_scope = (
            GraphRelation.workspace_id == workspace_id,
            GraphRelation.knowledge_base_id == knowledge_base_id,
            GraphRelation.id.in_(relation_ids or {"__no_relation__"}),
            ~exists(select(GraphFact.id).where(GraphFact.relation_id == GraphRelation.id)),
        )
        relation_result = await session.execute(delete(GraphRelation).where(*relation_scope))

        entity_scope = (
            GraphEntity.workspace_id == workspace_id,
            GraphEntity.knowledge_base_id == knowledge_base_id,
            ~exists(
                select(GraphRelation.id).where(
                    or_(
                        GraphRelation.subject_entity_id == GraphEntity.id,
                        GraphRelation.object_entity_id == GraphEntity.id,
                    )
                )
            ),
        )
        entity_result = await session.execute(delete(GraphEntity).where(*entity_scope))
        return {
            "facts": int(fact_result.rowcount or 0),
            "relations": int(relation_result.rowcount or 0),
            "entities": int(entity_result.rowcount or 0),
        }

    async def search(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        query: str,
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        return await self.search_hybrid(
            session,
            workspace_id=workspace_id,
            knowledge_base_id=knowledge_base_id,
            query=query,
            top_k=top_k,
            hops=1,
        )

    async def search_hybrid(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        query: str,
        vector_segment_ids: Iterable[str] = (),
        top_k: int = 10,
        hops: int = 1,
        as_of: datetime | None = None,
        conflict_policy: str = "all",
    ) -> list[dict[str, Any]]:
        """用 PgVector 命中分段驱动图谱一/两跳扩展。

        ``vector_segment_ids`` 应来自现有 `PgVectorStore` 返回的 `vector_id` 或
        `segment_id`。P1 不复制向量，只用这些来源 ID 做图谱证据锚点；查询结果继续
        按 workspace/knowledge_base 过滤，最多扩展两跳。
        """
        terms = [normalize_graph_name(item) for item in re.findall(r"[\w\u4e00-\u9fff]+", query or "") if item.strip()]
        terms = list(dict.fromkeys(term for term in terms if len(term) >= 2))
        vector_ids = {str(item).strip() for item in vector_segment_ids if str(item).strip()}
        if not terms and not vector_ids:
            return []
        hops = max(1, min(int(hops), 2))
        if conflict_policy not in {"all", "prefer_vector", "prefer_latest"}:
            raise ValueError("conflict_policy must be all, prefer_vector, or prefer_latest")

        from sqlalchemy.orm import aliased

        subject_entity = aliased(GraphEntity)
        object_entity = aliased(GraphEntity)
        scope = (
            GraphFact.workspace_id == workspace_id,
            GraphFact.knowledge_base_id == knowledge_base_id,
            GraphFact.enabled.is_(True),
            GraphRelation.workspace_id == workspace_id,
            GraphRelation.knowledge_base_id == knowledge_base_id,
            GraphRelation.enabled.is_(True),
            subject_entity.workspace_id == workspace_id,
            subject_entity.knowledge_base_id == knowledge_base_id,
            object_entity.workspace_id == workspace_id,
            object_entity.knowledge_base_id == knowledge_base_id,
        )
        effective_as_of = as_of or datetime.now(timezone.utc)
        scope += (
            or_(GraphFact.valid_from.is_(None), GraphFact.valid_from <= effective_as_of),
            or_(GraphFact.valid_to.is_(None), GraphFact.valid_to > effective_as_of),
        )
        match_clauses = [
            or_(
                subject_entity.canonical_name.ilike(f"%{term}%"),
                object_entity.canonical_name.ilike(f"%{term}%"),
                GraphRelation.predicate.ilike(f"%{term}%"),
            )
            for term in terms
        ]
        direct_match = or_(*match_clauses) if match_clauses else None
        vector_match = GraphFact.source_segment_id.in_(vector_ids) if vector_ids else None
        seed_filters = [direct_match, vector_match]
        seed_filters = [item for item in seed_filters if item is not None]
        stmt = (
            select(GraphFact, GraphRelation, subject_entity, object_entity)
            .join(GraphRelation, GraphFact.relation_id == GraphRelation.id)
            .join(subject_entity, GraphRelation.subject_entity_id == subject_entity.id)
            .join(object_entity, GraphRelation.object_entity_id == object_entity.id)
            .where(*scope, or_(*seed_filters))
        )
        rows = list((await session.execute(stmt)).all())
        seen_fact_ids = {fact.id for fact, _, _, _ in rows}
        entity_ids = {entity.id for _, relation, subject, object_entity in rows for entity in (subject, object_entity)}
        collected = [self._row_to_result(fact, relation, subject, object_entity, hop=1, vector_ids=vector_ids) for fact, relation, subject, object_entity in rows]

        if hops == 2 and entity_ids:
            expansion_stmt = (
                select(GraphFact, GraphRelation, subject_entity, object_entity)
                .join(GraphRelation, GraphFact.relation_id == GraphRelation.id)
                .join(subject_entity, GraphRelation.subject_entity_id == subject_entity.id)
                .join(object_entity, GraphRelation.object_entity_id == object_entity.id)
                .where(
                    *scope,
                    or_(GraphRelation.subject_entity_id.in_(entity_ids), GraphRelation.object_entity_id.in_(entity_ids)),
                )
            )
            expanded_rows = (await session.execute(expansion_stmt)).all()
            for fact, relation, subject, object_entity in expanded_rows:
                if fact.id in seen_fact_ids:
                    continue
                seen_fact_ids.add(fact.id)
                collected.append(self._row_to_result(fact, relation, subject, object_entity, hop=2, vector_ids=vector_ids))

        collected.sort(
            key=lambda item: (
                not item["vector_overlap"],
                item["hop"],
                -float(item.get("confidence") or 0),
                item["source_segment_id"],
            )
        )
        conflict_groups: dict[tuple[str, str], set[str]] = {}
        for item in collected:
            conflict_groups.setdefault(
                (item["subject"].casefold(), item["predicate"].casefold()),
                set(),
            ).add(item["object"].casefold())
        for item in collected:
            key = (item["subject"].casefold(), item["predicate"].casefold())
            object_count = len(conflict_groups[key])
            item["conflict"] = object_count > 1
            item["conflict_count"] = object_count if object_count > 1 else 0
            item["conflict_group"] = _hash_key(
                workspace_id,
                knowledge_base_id,
                "conflict",
                item["subject"],
                item["predicate"],
            ) if object_count > 1 else ""
        for key, object_names in conflict_groups.items():
            if len(object_names) <= 1:
                continue
            group_items = [
                item for item in collected
                if (item["subject"].casefold(), item["predicate"].casefold()) == key
            ]
            group_items.sort(
                key=lambda item: (
                    not item["vector_overlap"],
                    -float(item.get("confidence") or 0),
                    -(item.get("valid_from").timestamp() if item.get("valid_from") else 0),
                    item["source_segment_id"],
                )
            )
            for rank, item in enumerate(group_items, 1):
                item["conflict_rank"] = rank
        if conflict_policy != "all":
            selected: list[dict[str, Any]] = []
            selected_groups: set[tuple[str, str]] = set()
            for item in collected:
                group_key = (item["subject"].casefold(), item["predicate"].casefold())
                if not item.get("conflict"):
                    selected.append(item)
                    continue
                if group_key in selected_groups:
                    continue
                group_items = [candidate for candidate in collected if (
                    candidate["subject"].casefold(), candidate["predicate"].casefold()
                ) == group_key]
                if conflict_policy == "prefer_latest":
                    group_items.sort(
                        key=lambda candidate: (
                            -(candidate.get("valid_from").timestamp() if candidate.get("valid_from") else 0),
                            -float(candidate.get("confidence") or 0),
                            candidate["source_segment_id"],
                        )
                    )
                selected.append(group_items[0])
                selected_groups.add(group_key)
            collected = selected
        return collected[:top_k]

    @staticmethod
    def _row_to_result(
        fact: GraphFact,
        relation: GraphRelation,
        subject: GraphEntity,
        object_entity: GraphEntity,
        *,
        hop: int,
        vector_ids: set[str],
    ) -> dict[str, Any]:
        return {
            "kind": "graph_fact",
            "subject": subject.canonical_name,
            "predicate": relation.predicate,
            "object": object_entity.canonical_name,
            "confidence": relation.confidence,
            "source_document_id": fact.source_document_id,
            "source_segment_id": fact.source_segment_id,
            "evidence_text": fact.evidence_text,
            "valid_from": fact.valid_from,
            "valid_to": fact.valid_to,
            "hop": hop,
            "vector_overlap": fact.source_segment_id in vector_ids,
            "conflict_rank": 0,
        }
