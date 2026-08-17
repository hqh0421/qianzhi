"""知识图谱 P0/P1 构建和只读检索服务。

P0 使用显式三元组标记验证数据库与引用闭环，不调用 LLM。生产抽取器以后可替换
``extract_graph_candidates``，但必须继续输出带 segment 来源的候选关系。
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from sqlalchemy import case, delete, exists, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.graph import GraphBuildRun, GraphDocumentVersion, GraphEntity, GraphFact, GraphRelation
from app.models.knowledge import DocumentSegment, KnowledgeDocument

TRIPLE_PATTERN = re.compile(
    r"^\s*(?:\[(?P<valid_from>\d{4}-\d{2}-\d{2})?(?:\.\.(?P<valid_to>\d{4}-\d{2}-\d{2})?)?\]\s*)?"
    r"(?P<subject>[^\-\n]{1,120}?)\s*--\s*(?P<predicate>[^\-\n]{1,120}?)\s*-->\s*(?P<object>[^\.\n]{1,160})\s*\.?\s*$",
    re.MULTILINE,
)

DATE_TOKEN_PATTERN = r"\d{4}(?:-\d{1,2}-\d{1,2}|年\d{1,2}月\d{1,2}日)"
NATURAL_TIME_PREFIX_PATTERN = re.compile(
    rf"^\s*(?:"
    rf"自\s*(?P<range_from>{DATE_TOKEN_PATTERN})\s*(?:起\s*)?(?:至|到)\s*(?P<range_to>{DATE_TOKEN_PATTERN})\s*(?:止)?"
    rf"|(?P<plain_from>{DATE_TOKEN_PATTERN})\s*(?:至|到)\s*(?P<plain_to>{DATE_TOKEN_PATTERN})\s*(?:期间)?"
    rf"|自\s*(?P<open_from>{DATE_TOKEN_PATTERN})\s*起?"
    rf"|截至\s*(?P<open_to>{DATE_TOKEN_PATTERN})"
    rf")\s*[：:,，]?\s*"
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


def _parse_natural_date(value: str | None, *, end_exclusive: bool = False) -> datetime | None:
    """解析受控的 ISO/中文绝对日期；结束日期转换为右开区间。"""
    if not value:
        return None
    normalized = value.replace("年", "-").replace("月", "-").replace("日", "")
    parsed = datetime.strptime(normalized, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return parsed + timedelta(days=1) if end_exclusive else parsed


def _extract_natural_time_prefix(line: str) -> tuple[str, datetime | None, datetime | None]:
    """提取行首确定性自然语言时间，返回去除前缀后的三元组文本。"""
    match = NATURAL_TIME_PREFIX_PATTERN.match(line or "")
    if not match:
        return line, None, None
    valid_from = _parse_natural_date(
        match.group("range_from") or match.group("plain_from") or match.group("open_from")
    )
    valid_to = _parse_natural_date(
        match.group("range_to") or match.group("plain_to") or match.group("open_to"),
        end_exclusive=True,
    )
    return line[match.end():], valid_from, valid_to


def normalize_graph_name(value: str) -> str:
    """规范化实体/关系名称，避免同一段落的空白差异制造重复节点。"""
    normalized = unicodedata.normalize("NFKC", value or "")
    return re.sub(r"\s+", " ", normalized.strip()).strip(" ,，。;；")


def graph_entity_key(value: str) -> str:
    """生成不区分大小写和全/半角差异的实体解析键。"""
    return normalize_graph_name(value).casefold()


def merge_entity_alias(metadata: dict[str, Any] | None, canonical_name: str, observed_name: str) -> dict[str, Any]:
    """把实体变体合并进元数据，同时保留其他扩展字段。"""
    merged = dict(metadata or {})
    if observed_name == canonical_name:
        return merged
    aliases = {str(item) for item in merged.get("aliases") or [] if str(item)}
    aliases.add(observed_name)
    merged["aliases"] = sorted(aliases, key=lambda item: (item.casefold(), item))
    return merged


def extract_graph_candidates(text: str) -> list[GraphCandidate]:
    """从 P0 显式标记中提取候选三元组。

    约定格式：``主体 -- 关系 --> 客体``，一行一个事实。显式格式便于离线验证，
    避免在没有抽取模型评测集时把 LLM 幻觉误认为图谱能力。
    """
    candidates: list[GraphCandidate] = []
    for raw_line in (text or "").splitlines():
        triple_text, natural_from, natural_to = _extract_natural_time_prefix(raw_line)
        match = TRIPLE_PATTERN.fullmatch(triple_text)
        if not match:
            continue
        subject = normalize_graph_name(match.group("subject"))
        predicate = normalize_graph_name(match.group("predicate"))
        object_name = normalize_graph_name(match.group("object"))
        if subject and predicate and object_name:
            evidence = raw_line.strip()
            candidates.append(
                GraphCandidate(
                    subject,
                    predicate,
                    object_name,
                    evidence,
                    natural_from or _parse_date_marker(match.group("valid_from")),
                    natural_to or _parse_date_marker(match.group("valid_to")),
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
    raw = "\x1f".join(graph_entity_key(part) for part in parts)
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


def estimate_context_tokens(text: str) -> int:
    """Estimate context tokens without coupling retrieval to a model tokenizer."""
    cjk_count = len(re.findall(r"[\u3400-\u9fff]", text or ""))
    other_count = len(re.sub(r"[\s\u3400-\u9fff]", "", text or ""))
    return cjk_count + (other_count + 3) // 4


def _truncate_to_token_budget(text: str, max_tokens: int) -> str:
    if not text or max_tokens <= 0:
        return ""
    if estimate_context_tokens(text) <= max_tokens:
        return text
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if estimate_context_tokens(text[:middle]) <= max_tokens:
            low = middle
        else:
            high = middle - 1
    return text[:low].rstrip()


def build_hybrid_context(
    query: str,
    *,
    graph_results: Iterable[dict[str, Any]] = (),
    vector_hits: Iterable[dict[str, Any]] = (),
    max_chars: int = 8000,
    max_tokens: int = 2000,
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

    max_chars = max(1, int(max_chars))
    max_tokens = max(1, int(max_tokens))
    separator = "\n\n---\n\n"
    separator_tokens = estimate_context_tokens(separator)
    context_parts: list[str] = []
    included_citation_ids: set[str] = set()
    total_chars = 0
    total_tokens = 0
    context_truncated = False
    for block in blocks:
        separator_chars = len(separator) if context_parts else 0
        separator_token_cost = separator_tokens if context_parts else 0
        remaining_chars = max_chars - total_chars - separator_chars
        remaining_tokens = max_tokens - total_tokens - separator_token_cost
        if remaining_chars <= 0 or remaining_tokens <= 0:
            context_truncated = True
            break
        block_part = _truncate_to_token_budget(block[:remaining_chars], remaining_tokens)
        if not block_part:
            context_truncated = True
            break
        context_parts.append(block_part)
        citation_match = re.match(r"\[([^\]]+)\]", block)
        if citation_match:
            included_citation_ids.add(citation_match.group(1))
        total_chars += separator_chars + len(block_part)
        total_tokens += separator_token_cost + estimate_context_tokens(block_part)
        if block_part != block:
            context_truncated = True
            break
    context = separator.join(context_parts)
    included_citations = [item for item in citations if item["id"] in included_citation_ids]
    return {
        "query": query,
        "route": route["route"],
        "route_confidence": route["confidence"],
        "route_reasons": route["reasons"],
        "context": context,
        "citations": included_citations,
        "graph_result_count": len(graph_items),
        "vector_result_count": len(vector_items),
        "context_truncated": context_truncated,
        "context_token_estimate": estimate_context_tokens(context),
        "context_budget_tokens": max_tokens,
    }

def graph_governance_status(*, orphan_facts: int, stale_runs: int) -> str:
    """Return a stable health label for Graph RAG production governance."""
    if orphan_facts > 0 or stale_runs > 0:
        return "degraded"
    return "healthy"


def orphan_source_reasons(*, document_exists: bool, segment_exists: bool) -> list[str]:
    """Return stable audit reasons for a fact whose source is no longer usable."""
    reasons: list[str] = []
    if not document_exists:
        reasons.append("document_missing_or_disabled")
    if not segment_exists:
        reasons.append("segment_missing_disabled_or_mismatched")
    return reasons


def _orphan_source_checks(*, workspace_id: str, knowledge_base_id: str):
    document_exists = exists(
        select(KnowledgeDocument.id).where(
            KnowledgeDocument.id == GraphFact.source_document_id,
            KnowledgeDocument.workspace_id == workspace_id,
            KnowledgeDocument.knowledge_base_id == knowledge_base_id,
            KnowledgeDocument.enabled.is_(True),
        )
    )
    segment_exists = exists(
        select(DocumentSegment.id).where(
            DocumentSegment.id == GraphFact.source_segment_id,
            DocumentSegment.document_id == GraphFact.source_document_id,
            DocumentSegment.workspace_id == workspace_id,
            DocumentSegment.knowledge_base_id == knowledge_base_id,
            DocumentSegment.enabled.is_(True),
        )
    )
    return document_exists, segment_exists


class GraphService:
    """图谱构建和受权限范围约束的只读查询。"""


    @staticmethod
    def _build_run_to_dict(run: GraphBuildRun) -> dict[str, Any]:
        return {
            "run_id": run.id,
            "status": run.status,
            "extractor_version": run.extractor_version,
            "source_document_ids": list(run.source_document_ids or []),
            "stats": dict(run.stats or {}),
            "error_message": run.error_message or "",
            "created_at": run.created_at,
            "updated_at": run.updated_at,
        }

    async def reconcile_stale_build_runs(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        stale_after_minutes: int = 30,
    ) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=max(1, stale_after_minutes))
        result = await session.execute(
            update(GraphBuildRun)
            .where(
                GraphBuildRun.workspace_id == workspace_id,
                GraphBuildRun.knowledge_base_id == knowledge_base_id,
                GraphBuildRun.status == "running",
                GraphBuildRun.created_at < cutoff,
            )
            .values(
                status="failed",
                error_message="Build run exceeded the stale threshold and was reconciled automatically.",
            )
        )
        return int(result.rowcount or 0)

    async def record_failed_build_run(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        document_ids: Iterable[str] = (),
        error: str,
        failure_stage: str = "build",
        extractor_version: str = "p0-explicit-v1",
    ) -> dict[str, Any]:
        run = GraphBuildRun(
            id=f"gbr_{uuid.uuid4().hex}",
            workspace_id=workspace_id,
            knowledge_base_id=knowledge_base_id,
            extractor_version=extractor_version,
            status="failed",
            source_document_ids=sorted({str(item).strip() for item in document_ids if str(item).strip()}),
            stats={"failure_stage": failure_stage},
            error_message=str(error)[:2000],
        )
        session.add(run)
        await session.flush()
        return self._build_run_to_dict(run)

    async def get_governance_status(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        stale_after_minutes: int = 30,
        recent_limit: int = 10,
    ) -> dict[str, Any]:
        run_scope = (
            GraphBuildRun.workspace_id == workspace_id,
            GraphBuildRun.knowledge_base_id == knowledge_base_id,
        )
        run_count_rows = (
            await session.execute(
                select(GraphBuildRun.status, func.count(GraphBuildRun.id))
                .where(*run_scope)
                .group_by(GraphBuildRun.status)
            )
        ).all()
        run_counts = {str(status): int(count) for status, count in run_count_rows}
        stale_cutoff = datetime.now(timezone.utc) - timedelta(minutes=max(1, stale_after_minutes))
        stale_runs = int(
            await session.scalar(
                select(func.count(GraphBuildRun.id)).where(
                    *run_scope,
                    GraphBuildRun.status == "running",
                    GraphBuildRun.created_at < stale_cutoff,
                )
            )
            or 0
        )
        document_exists, segment_exists = _orphan_source_checks(
            workspace_id=workspace_id,
            knowledge_base_id=knowledge_base_id,
        )
        fact_scope = (
            GraphFact.workspace_id == workspace_id,
            GraphFact.knowledge_base_id == knowledge_base_id,
            GraphFact.enabled.is_(True),
        )
        orphan_facts = int(
            await session.scalar(
                select(func.count(GraphFact.id)).where(*fact_scope, or_(~document_exists, ~segment_exists))
            )
            or 0
        )
        counts = {}
        for name, model in (("entities", GraphEntity), ("relations", GraphRelation), ("facts", GraphFact)):
            counts[name] = int(
                await session.scalar(
                    select(func.count(model.id)).where(
                        model.workspace_id == workspace_id,
                        model.knowledge_base_id == knowledge_base_id,
                        model.enabled.is_(True),
                    )
                )
                or 0
            )
        recent_runs = list(
            (
                await session.scalars(
                    select(GraphBuildRun)
                    .where(*run_scope)
                    .order_by(GraphBuildRun.created_at.desc())
                    .limit(max(1, min(int(recent_limit), 50)))
                )
            ).all()
        )
        last_completed_at = await session.scalar(
            select(func.max(GraphBuildRun.updated_at)).where(*run_scope, GraphBuildRun.status == "completed")
        )
        return {
            "status": graph_governance_status(orphan_facts=orphan_facts, stale_runs=stale_runs),
            **counts,
            "orphan_facts": orphan_facts,
            "stale_runs": stale_runs,
            "run_counts": run_counts,
            "last_completed_at": last_completed_at,
            "recent_runs": [self._build_run_to_dict(run) for run in recent_runs],
        }
    async def repair_orphan_facts(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        dry_run: bool = True,
        limit: int = 100,
        operator_reason: str = "",
        actor_id: str = "",
    ) -> dict[str, Any]:
        """Preview or quarantine active facts whose source can no longer be trusted.

        Quarantine is deliberately non-destructive: facts are disabled and retain a
        bounded repair history in metadata. A completed GraphBuildRun records the
        operator action; dry runs do not mutate the database or create audit rows.
        """
        safe_limit = max(1, min(int(limit), 500))
        if not dry_run:
            await session.execute(
                select(func.pg_advisory_xact_lock(func.hashtextextended(
                    f"graph-build:{workspace_id}:{knowledge_base_id}", 0
                )))
            )

        document_exists, segment_exists = _orphan_source_checks(
            workspace_id=workspace_id,
            knowledge_base_id=knowledge_base_id,
        )
        total_orphans = int(
            await session.scalar(
                select(func.count(GraphFact.id)).where(
                    GraphFact.workspace_id == workspace_id,
                    GraphFact.knowledge_base_id == knowledge_base_id,
                    GraphFact.enabled.is_(True),
                    or_(~document_exists, ~segment_exists),
                )
            )
            or 0
        )
        candidate_rows = (
            await session.execute(
                select(
                    GraphFact,
                    document_exists.label("document_exists"),
                    segment_exists.label("segment_exists"),
                )
                .where(
                    GraphFact.workspace_id == workspace_id,
                    GraphFact.knowledge_base_id == knowledge_base_id,
                    GraphFact.enabled.is_(True),
                    or_(~document_exists, ~segment_exists),
                )
                .order_by(GraphFact.created_at, GraphFact.id)
                .limit(safe_limit)
            )
        ).all()

        items: list[dict[str, Any]] = []
        reason_counts: dict[str, int] = {}
        for fact, has_document, has_segment in candidate_rows:
            reasons = orphan_source_reasons(
                document_exists=bool(has_document),
                segment_exists=bool(has_segment),
            )
            for reason in reasons:
                reason_counts[reason] = reason_counts.get(reason, 0) + 1
            items.append(
                {
                    "fact_id": fact.id,
                    "source_document_id": fact.source_document_id,
                    "source_segment_id": fact.source_segment_id,
                    "reasons": reasons,
                }
            )

        if dry_run:
            return {
                "run_id": None,
                "action": "preview",
                "dry_run": True,
                "candidates": len(items),
                "quarantined_facts": 0,
                "remaining_orphan_facts": total_orphans,
                "items": items,
            }

        repaired_at = datetime.now(timezone.utc)
        repair_run_id = f"gbr_{uuid.uuid4().hex}"
        for (fact, _, _), item in zip(candidate_rows, items, strict=True):
            metadata = dict(fact.metadata_json or {})
            history = list(metadata.get("governance_repairs") or [])
            history.append(
                {
                    "run_id": repair_run_id,
                    "action": "quarantine_orphan_fact",
                    "reasons": item["reasons"],
                    "operator_reason": operator_reason.strip(),
                    "actor_id": actor_id.strip(),
                    "previous_enabled": True,
                    "repaired_at": repaired_at.isoformat(),
                }
            )
            metadata["governance_repairs"] = history[-20:]
            fact.metadata_json = metadata
            fact.enabled = False

        await session.flush()
        remaining_orphans = int(
            await session.scalar(
                select(func.count(GraphFact.id)).where(
                    GraphFact.workspace_id == workspace_id,
                    GraphFact.knowledge_base_id == knowledge_base_id,
                    GraphFact.enabled.is_(True),
                    or_(~document_exists, ~segment_exists),
                )
            )
            or 0
        )
        run = GraphBuildRun(
            id=repair_run_id,
            workspace_id=workspace_id,
            knowledge_base_id=knowledge_base_id,
            extractor_version="governance-repair-v1",
            status="completed",
            source_document_ids=sorted({item["source_document_id"] for item in items}),
            stats={
                "action": "quarantine_orphan_facts",
                "candidate_count": len(items),
                "quarantined_fact_count": len(items),
                "remaining_orphan_fact_count": remaining_orphans,
                "reason_counts": reason_counts,
                "fact_ids": [item["fact_id"] for item in items],
                "operator_reason": operator_reason.strip(),
                "actor_id": actor_id.strip(),
            },
            error_message="",
        )
        session.add(run)
        await session.flush()
        return {
            "run_id": repair_run_id,
            "action": "quarantine",
            "dry_run": False,
            "candidates": len(items),
            "quarantined_facts": len(items),
            "remaining_orphan_facts": remaining_orphans,
            "items": items,
        }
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
        requested_document_ids = {str(item).strip() for item in document_ids if str(item).strip()}
        await session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(
                f"graph-build:{workspace_id}:{knowledge_base_id}", 0
            )))
        )
        document_query = select(KnowledgeDocument.id).where(
            KnowledgeDocument.workspace_id == workspace_id,
            KnowledgeDocument.knowledge_base_id == knowledge_base_id,
            KnowledgeDocument.enabled.is_(True),
        )
        if requested_document_ids:
            document_query = document_query.where(KnowledgeDocument.id.in_(requested_document_ids))
        visible_document_ids = set((await session.scalars(document_query)).all())
        if requested_document_ids and visible_document_ids != requested_document_ids:
            raise ValueError("One or more graph build documents are unavailable in the current scope.")
        target_document_ids = requested_document_ids or visible_document_ids

        stale_runs_reconciled = await self.reconcile_stale_build_runs(
            session, workspace_id=workspace_id, knowledge_base_id=knowledge_base_id
        )
        run_id = f"gbr_{uuid.uuid4().hex}"
        run = GraphBuildRun(
            id=run_id,
            workspace_id=workspace_id,
            knowledge_base_id=knowledge_base_id,
            extractor_version=extractor_version,
            status="running",
            source_document_ids=sorted(target_document_ids),
        )
        session.add(run)
        await session.flush()

        segments = list(
            (
                await session.execute(
                    select(DocumentSegment).where(
                        DocumentSegment.workspace_id == workspace_id,
                        DocumentSegment.knowledge_base_id == knowledge_base_id,
                        DocumentSegment.enabled.is_(True),
                        DocumentSegment.document_id.in_(target_document_ids or {"__no_document__"}),
                        exists(
                            select(KnowledgeDocument.id).where(
                                KnowledgeDocument.id == DocumentSegment.document_id,
                                KnowledgeDocument.workspace_id == workspace_id,
                                KnowledgeDocument.knowledge_base_id == knowledge_base_id,
                                KnowledgeDocument.enabled.is_(True),
                            )
                        ),
                    )
                )
            ).scalars().all()
        )
        now = datetime.now(timezone.utc)
        replaced_facts = 0
        document_versions: dict[str, GraphDocumentVersion] = {}

        for document_id in sorted(target_document_ids):
            current = await session.scalar(
                select(GraphDocumentVersion)
                .where(
                    GraphDocumentVersion.workspace_id == workspace_id,
                    GraphDocumentVersion.knowledge_base_id == knowledge_base_id,
                    GraphDocumentVersion.document_id == document_id,
                    GraphDocumentVersion.status == "active",
                )
                .with_for_update()
            )
            if not replace_existing and current is not None:
                document_versions[document_id] = current
                continue
            max_version = int(
                await session.scalar(
                    select(func.coalesce(func.max(GraphDocumentVersion.version_number), 0)).where(
                        GraphDocumentVersion.workspace_id == workspace_id,
                        GraphDocumentVersion.knowledge_base_id == knowledge_base_id,
                        GraphDocumentVersion.document_id == document_id,
                    )
                )
                or 0
            )
            if current is not None:
                current.status = "superseded"
                current.superseded_at = now
            if replace_existing:
                disabled = await session.execute(
                    update(GraphFact)
                    .where(
                        GraphFact.workspace_id == workspace_id,
                        GraphFact.knowledge_base_id == knowledge_base_id,
                        GraphFact.source_document_id == document_id,
                        GraphFact.enabled.is_(True),
                    )
                    .values(enabled=False)
                )
                replaced_facts += int(disabled.rowcount or 0)
            await session.flush()
            version = GraphDocumentVersion(
                id=f"gdv_{uuid.uuid4().hex}",
                workspace_id=workspace_id,
                knowledge_base_id=knowledge_base_id,
                document_id=document_id,
                build_run_id=run_id,
                previous_version_id=current.id if current else None,
                version_number=max_version + 1,
                status="active",
                activated_at=now,
                metadata_json={"extractor_version": extractor_version, "replace_existing": replace_existing},
            )
            session.add(version)
            document_versions[document_id] = version
            await session.flush()
            if not replace_existing and current is None:
                await session.execute(
                    update(GraphFact)
                    .where(
                        GraphFact.workspace_id == workspace_id,
                        GraphFact.knowledge_base_id == knowledge_base_id,
                        GraphFact.source_document_id == document_id,
                        GraphFact.document_version_id.is_(None),
                    )
                    .values(document_version_id=version.id, build_run_id=run_id)
                )

        entity_cache: dict[tuple[str, str], GraphEntity] = {}
        relation_cache: dict[str, GraphRelation] = {}
        counts = {
            "segments": len(segments), "candidates": 0, "entities": 0,
            "relations": 0, "facts": 0,
            "document_versions": len(document_versions) if replace_existing else sum(
                1 for version in document_versions.values() if version.build_run_id == run_id
            ),
            "stale_runs_reconciled": stale_runs_reconciled,
        }

        async def get_entity(name: str) -> GraphEntity:
            key = (graph_entity_key(name), "unknown")
            if key in entity_cache:
                cached = entity_cache[key]
                if name != cached.canonical_name:
                    cached.metadata_json = merge_entity_alias(cached.metadata_json, cached.canonical_name, name)
                cached.mention_count += 1
                return cached
            existing = await session.scalar(
                select(GraphEntity).where(
                    GraphEntity.workspace_id == workspace_id,
                    GraphEntity.knowledge_base_id == knowledge_base_id,
                    func.lower(GraphEntity.canonical_name) == name.lower(),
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
            elif name != existing.canonical_name:
                existing.metadata_json = merge_entity_alias(existing.metadata_json, existing.canonical_name, name)
            entity.mention_count += 1
            entity_cache[key] = entity
            await session.flush()
            return entity

        for segment in segments:
            document_version = document_versions[segment.document_id]
            for candidate in extract_graph_candidates(segment.content):
                counts["candidates"] += 1
                subject = await get_entity(candidate.subject)
                object_entity = await get_entity(candidate.object)
                relation_key = _hash_key(
                    workspace_id, knowledge_base_id, candidate.subject, candidate.predicate, candidate.object
                )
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
                existing_fact = await session.scalar(
                    select(GraphFact.id).where(
                        GraphFact.workspace_id == workspace_id,
                        GraphFact.knowledge_base_id == knowledge_base_id,
                        GraphFact.document_version_id == document_version.id,
                        GraphFact.relation_id == relation.id,
                        GraphFact.source_segment_id == segment.id,
                        GraphFact.evidence_text == candidate.evidence_text,
                    )
                )
                if existing_fact:
                    continue
                session.add(
                    GraphFact(
                        id=f"gf_{uuid.uuid4().hex}",
                        workspace_id=workspace_id,
                        knowledge_base_id=knowledge_base_id,
                        relation_id=relation.id,
                        document_version_id=document_version.id,
                        build_run_id=run_id,
                        fact_key=_hash_key(relation_key, segment.id, candidate.evidence_text, document_version.id),
                        source_document_id=segment.document_id,
                        source_segment_id=segment.id,
                        evidence_text=candidate.evidence_text,
                        valid_from=candidate.valid_from,
                        valid_to=candidate.valid_to,
                    )
                )
                counts["facts"] += 1

        await session.flush()
        version_ids: list[str] = []
        for version in document_versions.values():
            version.fact_count = int(
                await session.scalar(
                    select(func.count(GraphFact.id)).where(GraphFact.document_version_id == version.id)
                )
                or 0
            )
            version_ids.append(version.id)
        run.status = "completed"
        counts["replaced_facts"] = replaced_facts
        counts["version_ids"] = sorted(version_ids)
        run.stats = counts
        await session.flush()
        return {"run_id": run_id, "status": run.status, **counts}

    @staticmethod
    def _document_version_to_dict(version: GraphDocumentVersion) -> dict[str, Any]:
        return {
            "version_id": version.id,
            "document_id": version.document_id,
            "build_run_id": version.build_run_id,
            "previous_version_id": version.previous_version_id,
            "version_number": version.version_number,
            "status": version.status,
            "fact_count": version.fact_count,
            "activated_at": version.activated_at,
            "superseded_at": version.superseded_at,
            "rolled_back_at": version.rolled_back_at,
            "metadata": version.metadata_json or {},
            "created_at": version.created_at,
            "updated_at": version.updated_at,
        }

    async def list_document_versions(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        document_id: str | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        filters = [
            GraphDocumentVersion.workspace_id == workspace_id,
            GraphDocumentVersion.knowledge_base_id == knowledge_base_id,
        ]
        if document_id:
            filters.append(GraphDocumentVersion.document_id == document_id)
        total = int(await session.scalar(select(func.count(GraphDocumentVersion.id)).where(*filters)) or 0)
        versions = list(
            (
                await session.scalars(
                    select(GraphDocumentVersion)
                    .where(*filters)
                    .order_by(GraphDocumentVersion.document_id, GraphDocumentVersion.version_number.desc())
                    .limit(max(1, min(limit, 500)))
                )
            ).all()
        )
        return {"versions": [self._document_version_to_dict(item) for item in versions], "total": total}

    async def rollback_document_version(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        version_id: str,
    ) -> dict[str, Any]:
        await session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(
                f"graph-build:{workspace_id}:{knowledge_base_id}", 0
            )))
        )
        current = await session.scalar(
            select(GraphDocumentVersion)
            .where(
                GraphDocumentVersion.id == version_id,
                GraphDocumentVersion.workspace_id == workspace_id,
                GraphDocumentVersion.knowledge_base_id == knowledge_base_id,
            )
            .with_for_update()
        )
        if current is None:
            raise ValueError("Graph document version not found in the current scope.")
        if current.status != "active":
            raise ValueError("Only the active graph document version can be rolled back.")

        now = datetime.now(timezone.utc)
        disabled = await session.execute(
            update(GraphFact)
            .where(GraphFact.document_version_id == current.id, GraphFact.enabled.is_(True))
            .values(enabled=False)
        )
        current.status = "rolled_back"
        current.rolled_back_at = now
        await session.flush()

        restored: GraphDocumentVersion | None = None
        restored_count = 0
        skipped_quarantined_count = 0
        if current.previous_version_id:
            restored = await session.scalar(
                select(GraphDocumentVersion)
                .where(
                    GraphDocumentVersion.id == current.previous_version_id,
                    GraphDocumentVersion.workspace_id == workspace_id,
                    GraphDocumentVersion.knowledge_base_id == knowledge_base_id,
                    GraphDocumentVersion.document_id == current.document_id,
                )
                .with_for_update()
            )
            if restored is None:
                raise ValueError("Previous graph document version is unavailable.")
            restored.status = "active"
            restored.activated_at = now
            restored.superseded_at = None
            restored.rolled_back_at = None
            quarantined = GraphFact.metadata_json.op("?")("governance_repairs")
            skipped_quarantined_count = int(
                await session.scalar(
                    select(func.count(GraphFact.id)).where(
                        GraphFact.document_version_id == restored.id,
                        quarantined,
                    )
                )
                or 0
            )
            enabled = await session.execute(
                update(GraphFact)
                .where(
                    GraphFact.document_version_id == restored.id,
                    ~quarantined,
                )
                .values(enabled=True)
            )
            restored_count = int(enabled.rowcount or 0)

        rollback_run_id = f"gbr_{uuid.uuid4().hex}"
        stats = {
            "action": "rollback",
            "rolled_back_version_id": current.id,
            "restored_version_id": restored.id if restored else None,
            "disabled_facts": int(disabled.rowcount or 0),
            "restored_facts": restored_count,
            "skipped_quarantined_facts": skipped_quarantined_count,
        }
        session.add(
            GraphBuildRun(
                id=rollback_run_id,
                workspace_id=workspace_id,
                knowledge_base_id=knowledge_base_id,
                extractor_version="rollback-v1",
                status="completed",
                source_document_ids=[current.document_id],
                stats=stats,
            )
        )
        await session.flush()
        return {"run_id": rollback_run_id, "document_id": current.document_id, **stats}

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
        version_result = await session.execute(
            delete(GraphDocumentVersion).where(
                GraphDocumentVersion.workspace_id == workspace_id,
                GraphDocumentVersion.knowledge_base_id == knowledge_base_id,
                GraphDocumentVersion.document_id == document_id,
            )
        )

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
            "versions": int(version_result.rowcount or 0),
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
        max_nodes: int = 50,
    ) -> list[dict[str, Any]]:
        """用 PgVector 命中分段驱动图谱一/两跳扩展。

        ``vector_segment_ids`` 应来自现有 `PgVectorStore` 返回的 `vector_id` 或
        `segment_id`。P1 不复制向量，只用这些来源 ID 做图谱证据锚点；查询结果继续
        按 workspace/knowledge_base 过滤，最多扩展两跳。
        """
        terms = [normalize_graph_name(item) for item in re.findall(r"[\w\u4e00-\u9fff]+", query or "") if item.strip()]
        terms = list(dict.fromkeys(term for term in terms if len(term) >= 2))
        vector_ids = {str(item).strip() for item in vector_segment_ids if str(item).strip()}
        if vector_ids:
            authorized_vector_ids = set(
                (
                    await session.scalars(
                        select(DocumentSegment.id).where(
                            DocumentSegment.id.in_(vector_ids),
                            DocumentSegment.workspace_id == workspace_id,
                            DocumentSegment.knowledge_base_id == knowledge_base_id,
                            DocumentSegment.enabled.is_(True),
                            exists(
                                select(KnowledgeDocument.id).where(
                                    KnowledgeDocument.id == DocumentSegment.document_id,
                                    KnowledgeDocument.workspace_id == workspace_id,
                                    KnowledgeDocument.knowledge_base_id == knowledge_base_id,
                                    KnowledgeDocument.enabled.is_(True),
                                )
                            ),
                        )
                    )
                ).all()
            )
            vector_ids &= authorized_vector_ids
        if not terms and not vector_ids:
            return []
        hops = max(1, min(int(hops), 2))
        max_nodes = max(2, min(int(max_nodes), 500))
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
            exists(
                select(KnowledgeDocument.id).where(
                    KnowledgeDocument.id == GraphFact.source_document_id,
                    KnowledgeDocument.workspace_id == workspace_id,
                    KnowledgeDocument.knowledge_base_id == knowledge_base_id,
                    KnowledgeDocument.enabled.is_(True),
                )
            ),
            exists(
                select(DocumentSegment.id).where(
                    DocumentSegment.id == GraphFact.source_segment_id,
                    DocumentSegment.document_id == GraphFact.source_document_id,
                    DocumentSegment.workspace_id == workspace_id,
                    DocumentSegment.knowledge_base_id == knowledge_base_id,
                    DocumentSegment.enabled.is_(True),
                )
            ),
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
        async def select_entity_ids(*, fuzzy: bool) -> list[Any]:
            name_filter = (
                or_(
                    *(
                        GraphEntity.canonical_name.ilike(f"%{term}%")
                        for term in terms
                    )
                )
                if fuzzy
                else GraphEntity.canonical_name.in_(terms)
            )
            return list(
                (
                    await session.scalars(
                        select(GraphEntity.id)
                        .where(
                            GraphEntity.workspace_id == workspace_id,
                            GraphEntity.knowledge_base_id == knowledge_base_id,
                            GraphEntity.enabled.is_(True),
                            name_filter,
                        )
                        .order_by(GraphEntity.id)
                        .limit(max_nodes * 4)
                    )
                ).all()
            )

        async def select_relation_ids(
            entity_ids: list[Any], *, fuzzy: bool
        ) -> list[Any]:
            predicate_filter = (
                or_(
                    *(
                        GraphRelation.predicate.ilike(f"%{term}%")
                        for term in terms
                    )
                )
                if fuzzy
                else GraphRelation.predicate.in_(terms)
            )
            relation_match_clauses = [predicate_filter]
            if entity_ids:
                relation_match_clauses.append(
                    or_(
                        GraphRelation.subject_entity_id.in_(entity_ids),
                        GraphRelation.object_entity_id.in_(entity_ids),
                    )
                )
            return list(
                (
                    await session.scalars(
                        select(GraphRelation.id)
                        .where(
                            GraphRelation.workspace_id == workspace_id,
                            GraphRelation.knowledge_base_id == knowledge_base_id,
                            GraphRelation.enabled.is_(True),
                            or_(*relation_match_clauses),
                        )
                        .order_by(GraphRelation.id)
                        .limit(max_nodes * 4)
                    )
                ).all()
            )

        direct_relation_ids: list[Any] = []
        if terms:
            matched_entity_ids = await select_entity_ids(fuzzy=False)
            direct_relation_ids = await select_relation_ids(
                matched_entity_ids, fuzzy=False
            )
            if not direct_relation_ids:
                matched_entity_ids = await select_entity_ids(fuzzy=True)
                direct_relation_ids = await select_relation_ids(
                    matched_entity_ids, fuzzy=True
                )

        candidate_fact_scope = (
            GraphFact.workspace_id == workspace_id,
            GraphFact.knowledge_base_id == knowledge_base_id,
            GraphFact.enabled.is_(True),
            exists(
                select(KnowledgeDocument.id).where(
                    KnowledgeDocument.id == GraphFact.source_document_id,
                    KnowledgeDocument.workspace_id == workspace_id,
                    KnowledgeDocument.knowledge_base_id == knowledge_base_id,
                    KnowledgeDocument.enabled.is_(True),
                )
            ),
            exists(
                select(DocumentSegment.id).where(
                    DocumentSegment.id == GraphFact.source_segment_id,
                    DocumentSegment.document_id == GraphFact.source_document_id,
                    DocumentSegment.workspace_id == workspace_id,
                    DocumentSegment.knowledge_base_id == knowledge_base_id,
                    DocumentSegment.enabled.is_(True),
                )
            ),
            or_(GraphFact.valid_from.is_(None), GraphFact.valid_from <= effective_as_of),
            or_(GraphFact.valid_to.is_(None), GraphFact.valid_to > effective_as_of),
        )
        candidate_fact_ids: list[Any] = []
        seen_candidate_fact_ids: set[Any] = set()

        async def append_candidate_fact_ids(
            filter_clause: Any,
            *order_columns: Any,
            stage: str,
        ) -> None:
            selected_ids = (
                await session.scalars(
                    select(GraphFact.id)
                    .where(*candidate_fact_scope, filter_clause)
                    .order_by(*order_columns)
                    .limit(max_nodes * 4)
                    .execution_options(graph_query_stage=stage)
                )
            ).all()
            for fact_id in selected_ids:
                if fact_id in seen_candidate_fact_ids:
                    continue
                seen_candidate_fact_ids.add(fact_id)
                candidate_fact_ids.append(fact_id)

        if vector_ids:
            await append_candidate_fact_ids(
                GraphFact.source_segment_id.in_(vector_ids),
                GraphFact.source_segment_id,
                GraphFact.id,
                stage="select_vector_fact_ids",
            )
        if direct_relation_ids:
            await append_candidate_fact_ids(
                GraphFact.relation_id.in_(direct_relation_ids),
                GraphFact.relation_id,
                GraphFact.id,
                stage="select_relation_fact_ids",
            )
        if not candidate_fact_ids:
            return []

        vector_match = (
            GraphFact.source_segment_id.in_(vector_ids) if vector_ids else None
        )
        seed_order = (
            [case((vector_match, 0), else_=1), GraphFact.id]
            if vector_match is not None
            else [GraphFact.id]
        )
        stmt = (
            select(GraphFact, GraphRelation, subject_entity, object_entity)
            .join(GraphRelation, GraphFact.relation_id == GraphRelation.id)
            .join(subject_entity, GraphRelation.subject_entity_id == subject_entity.id)
            .join(object_entity, GraphRelation.object_entity_id == object_entity.id)
            .where(*scope, GraphFact.id.in_(candidate_fact_ids))
            .order_by(*seed_order)
            .limit(max_nodes * 4)
            .execution_options(graph_query_stage="hydrate_seed_facts")
        )
        candidate_rows = list((await session.execute(stmt)).all())
        rows = []
        entity_ids: set[Any] = set()
        for row in candidate_rows:
            _, _, subject, object_entity_row = row
            row_entity_ids = {subject.id, object_entity_row.id}
            if len(entity_ids | row_entity_ids) > max_nodes:
                continue
            rows.append(row)
            entity_ids.update(row_entity_ids)
        seen_fact_ids = {fact.id for fact, _, _, _ in rows}
        collected = [self._row_to_result(fact, relation, subject, object_entity, hop=1, vector_ids=vector_ids) for fact, relation, subject, object_entity in rows]

        if hops == 2 and entity_ids:
            expansion_relation_stmt = (
                select(GraphRelation.id)
                .where(
                    GraphRelation.workspace_id == workspace_id,
                    GraphRelation.knowledge_base_id == knowledge_base_id,
                    GraphRelation.enabled.is_(True),
                    or_(
                        GraphRelation.subject_entity_id.in_(entity_ids),
                        GraphRelation.object_entity_id.in_(entity_ids),
                    ),
                )
                .order_by(GraphRelation.id)
                .limit(max_nodes * 4)
            )
            expansion_relation_ids = list(
                (await session.scalars(expansion_relation_stmt)).all()
            )
            expansion_fact_ids = (
                list(
                    (
                        await session.scalars(
                            select(GraphFact.id)
                            .where(
                                *candidate_fact_scope,
                                GraphFact.relation_id.in_(expansion_relation_ids),
                            )
                            .order_by(GraphFact.relation_id, GraphFact.id)
                            .limit(max_nodes * 4)
                            .execution_options(
                                graph_query_stage="select_expansion_fact_ids"
                            )
                        )
                    ).all()
                )
                if expansion_relation_ids
                else []
            )
            expansion_stmt = (
                select(GraphFact, GraphRelation, subject_entity, object_entity)
                .join(GraphRelation, GraphFact.relation_id == GraphRelation.id)
                .join(subject_entity, GraphRelation.subject_entity_id == subject_entity.id)
                .join(object_entity, GraphRelation.object_entity_id == object_entity.id)
                .where(
                    *scope,
                    GraphFact.id.in_(expansion_fact_ids),
                )
                .order_by(GraphFact.id)
                .limit(max_nodes * 4)
                .execution_options(graph_query_stage="hydrate_expanded_facts")
            )
            expanded_rows = (
                (await session.execute(expansion_stmt)).all()
                if expansion_fact_ids
                else []
            )
            for fact, relation, subject, object_entity in expanded_rows:
                if fact.id in seen_fact_ids:
                    continue
                expanded_entity_ids = {subject.id, object_entity.id}
                if len(entity_ids | expanded_entity_ids) > max_nodes:
                    continue
                entity_ids.update(expanded_entity_ids)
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
            "subject_aliases": list((subject.metadata_json or {}).get("aliases") or []),
            "predicate": relation.predicate,
            "object": object_entity.canonical_name,
            "object_aliases": list((object_entity.metadata_json or {}).get("aliases") or []),
            "confidence": relation.confidence,
            "vector_score": 0.0,
            "graph_vector_score": float(relation.confidence or 0.0),
            "source_document_id": fact.source_document_id,
            "source_segment_id": fact.source_segment_id,
            "evidence_text": fact.evidence_text,
            "valid_from": fact.valid_from,
            "valid_to": fact.valid_to,
            "hop": hop,
            "vector_overlap": fact.source_segment_id in vector_ids,
            "conflict_rank": 0,
        }
