"""Rollback-only PostgreSQL Graph RAG traversal benchmark."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import statistics
import time
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import insert, text

from app.db.session_factory import configure, get_engine, session_factory
from app.models.graph import GraphEntity, GraphFact, GraphRelation
from app.models.knowledge import DocumentSegment, KnowledgeBase, KnowledgeDocument
from app.services.graph_service import GraphService


def _statement_stage(statement: Any, operation: str) -> str:
    get_options = getattr(statement, "get_execution_options", None)
    if callable(get_options):
        tagged_stage = get_options().get("graph_query_stage")
        if tagged_stage:
            return str(tagged_stage)
    rendered = str(statement).lower()
    if "document_segments" in rendered and "graph_facts" not in rendered:
        return "authorize_vector_segments"
    if "graph_entities" in rendered and "graph_relations" not in rendered:
        return "select_seed_entities"
    if "graph_relations" in rendered and "graph_facts" not in rendered:
        if "subject_entity_id" in rendered or "object_entity_id" in rendered:
            return "select_relation_candidates"
        return "select_relations"
    if "graph_facts" in rendered:
        if "graph_relations" in rendered:
            if "case when" in rendered:
                return "hydrate_seed_facts"
            return "hydrate_expanded_facts"
        if "source_segment_id" in rendered:
            return "select_vector_fact_ids"
        if "relation_id" in rendered:
            return "select_relation_fact_ids"
        return "select_facts"
    return operation


class _ProfiledSession:
    """Record GraphService database stages without changing production APIs."""

    def __init__(self, session: Any, samples: list[dict[str, Any]]) -> None:
        self._session = session
        self._samples = samples

    def __getattr__(self, name: str) -> Any:
        return getattr(self._session, name)

    async def _measure(
        self,
        operation: str,
        statement: Any,
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        started = time.perf_counter()
        completed = False
        try:
            result = await getattr(self._session, operation)(
                statement, *args, **kwargs
            )
            completed = True
            return result
        finally:
            self._samples.append(
                {
                    "stage": _statement_stage(statement, operation),
                    "latency_ms": round(
                        (time.perf_counter() - started) * 1000, 3
                    ),
                    "completed": completed,
                }
            )

    async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> Any:
        return await self._measure("execute", statement, *args, **kwargs)

    async def scalars(self, statement: Any, *args: Any, **kwargs: Any) -> Any:
        return await self._measure("scalars", statement, *args, **kwargs)


def summarize_stage_samples(samples: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for sample in samples:
        grouped.setdefault(str(sample["stage"]), []).append(sample)
    return {
        stage: {
            "count": len(items),
            "completed": sum(bool(item["completed"]) for item in items),
            "latency_ms_mean": round(
                statistics.fmean(float(item["latency_ms"]) for item in items), 3
            ),
            "latency_ms_p95": percentile(
                [float(item["latency_ms"]) for item in items], 0.95
            ),
            "latency_ms_max": round(
                max(float(item["latency_ms"]) for item in items), 3
            ),
        }
        for stage, items in grouped.items()
    }

def percentile(values: list[float], ratio: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, round((len(ordered) - 1) * ratio))
    return round(ordered[index], 3)


def evaluate_benchmark_gate(
    report: dict[str, Any],
    *,
    max_p95_ms: float,
    max_timeout_rate: float = 0.0,
) -> dict[str, Any]:
    p95 = report.get("latency_ms_p95")
    timeout_rate = report.get("timeout_rate")
    result_count_min = report.get("result_count_min")
    checks = [
        {
            "name": "latency_ms_p95",
            "observed": p95,
            "operator": "<=",
            "threshold": max_p95_ms,
            "passed": isinstance(p95, (int, float)) and p95 <= max_p95_ms,
        },
        {
            "name": "timeout_rate",
            "observed": timeout_rate,
            "operator": "<=",
            "threshold": max_timeout_rate,
            "passed": (
                isinstance(timeout_rate, (int, float))
                and timeout_rate <= max_timeout_rate
            ),
        },
        {
            "name": "result_count_min",
            "observed": result_count_min,
            "operator": ">",
            "threshold": 0,
            "passed": isinstance(result_count_min, int) and result_count_min > 0,
        },
    ]
    return {"passed": all(item["passed"] for item in checks), "checks": checks}


def build_fixture_rows(
    workspace_id: str,
    fact_count: int,
    *,
    run_token: str | None = None,
) -> dict[str, Any]:
    bounded_count = max(10, min(int(fact_count), 50_000))
    token = (run_token or uuid.uuid4().hex[:12]).lower()
    knowledge_base_id = f"kb_graph_bench_{token}"
    document_id = f"doc_graph_bench_{token}"
    hub_entity_id = f"ge_bench_hub_{token}"
    segment_ids = [f"seg_bench_{token}_{index}" for index in range(bounded_count)]

    knowledge_base = {
        "id": knowledge_base_id,
        "workspace_id": workspace_id,
        "name": f"Graph benchmark {token}",
        "description": "Rollback-only synthetic Graph RAG benchmark fixture.",
        "embedding_model": "",
        "embedding_provider": "",
        "embedding_dimension": None,
        "parser_id": "benchmark",
        "retrieval_config": {},
        "graph_extraction_config": {},
        "indexing_technique": "economy",
        "enabled": True,
        "created_by": None,
        "resource_scope": "team",
    }
    document = {
        "id": document_id,
        "knowledge_base_id": knowledge_base_id,
        "workspace_id": workspace_id,
        "name": f"graph-benchmark-{token}.md",
        "content": "",
        "file_id": None,
        "path": "",
        "source_type": "manual",
        "status": "completed",
        "word_count": bounded_count * 5,
        "token_count": bounded_count * 8,
        "error_message": "",
        "graph_extraction_config": {},
        "enabled": True,
    }
    segments = []
    entities = [
        {
            "id": hub_entity_id,
            "workspace_id": workspace_id,
            "knowledge_base_id": knowledge_base_id,
            "canonical_name": "BenchmarkHub",
            "entity_type": "benchmark",
            "description": "Synthetic high-degree benchmark hub.",
            "metadata_json": {"benchmark": True, "aliases": []},
            "mention_count": bounded_count,
            "enabled": True,
        }
    ]
    relations = []
    facts = []
    for index, segment_id in enumerate(segment_ids):
        object_entity_id = f"ge_bench_{token}_{index}"
        relation_id = f"gr_bench_{token}_{index}"
        object_name = f"BenchmarkNode{index}"
        evidence = f"BenchmarkHub relates_to {object_name}"
        relation_key = hashlib.sha256(
            f"{knowledge_base_id}:{relation_id}".encode()
        ).hexdigest()
        fact_key = hashlib.sha256(
            f"{knowledge_base_id}:{segment_id}:{relation_id}".encode()
        ).hexdigest()
        segments.append(
            {
                "id": segment_id,
                "knowledge_base_id": knowledge_base_id,
                "document_id": document_id,
                "workspace_id": workspace_id,
                "content": evidence,
                "content_type": "text",
                "token_count": 8,
                "keywords": ["BenchmarkHub", object_name],
                "vector_id": "",
                "hit_count": 0,
                "score": None,
                "enabled": True,
                "position": index,
                "block_type": "chunk",
                "parent_id": "",
                "start_position": index * 32,
            }
        )
        entities.append(
            {
                "id": object_entity_id,
                "workspace_id": workspace_id,
                "knowledge_base_id": knowledge_base_id,
                "canonical_name": object_name,
                "entity_type": "benchmark",
                "description": "",
                "metadata_json": {"benchmark": True, "aliases": []},
                "mention_count": 1,
                "enabled": True,
            }
        )
        relations.append(
            {
                "id": relation_id,
                "workspace_id": workspace_id,
                "knowledge_base_id": knowledge_base_id,
                "relation_key": relation_key,
                "subject_entity_id": hub_entity_id,
                "predicate": "relates_to",
                "object_entity_id": object_entity_id,
                "confidence": 1.0,
                "metadata_json": {"benchmark": True},
                "enabled": True,
            }
        )
        facts.append(
            {
                "id": f"gf_bench_{token}_{index}",
                "workspace_id": workspace_id,
                "knowledge_base_id": knowledge_base_id,
                "relation_id": relation_id,
                "document_version_id": None,
                "build_run_id": None,
                "fact_key": fact_key,
                "source_document_id": document_id,
                "source_segment_id": segment_id,
                "evidence_text": evidence,
                "valid_from": None,
                "valid_to": None,
                "metadata_json": {"benchmark": True},
                "enabled": True,
            }
        )
    return {
        "knowledge_base": knowledge_base,
        "document": document,
        "segments": segments,
        "entities": entities,
        "relations": relations,
        "facts": facts,
        "anchor_segment_id": segment_ids[0],
        "fact_count": bounded_count,
    }


async def _bulk_insert(session: Any, model: Any, rows: list[dict[str, Any]]) -> None:
    for offset in range(0, len(rows), 1000):
        await session.execute(insert(model), rows[offset : offset + 1000])


async def run_benchmark(
    *,
    workspace_id: str,
    fact_count: int,
    iterations: int,
    warmup_iterations: int,
    hops: int,
    top_k: int,
    max_nodes: int,
    timeout_ms: int,
    max_p95_ms: float,
) -> dict[str, Any]:
    fixture = build_fixture_rows(workspace_id, fact_count)
    service = GraphService()
    iterations = max(1, min(int(iterations), 500))
    warmup_iterations = max(0, min(int(warmup_iterations), 50))
    timeout_ms = max(50, min(int(timeout_ms), 30_000))
    latencies: list[float] = []
    result_counts: list[int] = []
    timeout_count = 0
    warmup_completed = 0
    warmup_timeout_count = 0
    stage_samples: list[dict[str, Any]] = []
    insert_started = time.perf_counter()

    async with session_factory.create_session() as session:
        try:
            workspace_exists = bool(
                await session.scalar(
                    text("select exists(select 1 from workspaces where id = :workspace_id)"),
                    {"workspace_id": workspace_id},
                )
            )
            if not workspace_exists:
                raise ValueError("Benchmark workspace does not exist.")

            await session.execute(
                insert(KnowledgeBase),
                [fixture["knowledge_base"]],
            )
            await session.execute(
                insert(KnowledgeDocument),
                [fixture["document"]],
            )
            await _bulk_insert(session, DocumentSegment, fixture["segments"])
            await _bulk_insert(session, GraphEntity, fixture["entities"])
            await _bulk_insert(session, GraphRelation, fixture["relations"])
            await _bulk_insert(session, GraphFact, fixture["facts"])
            fixture_insert_ms = round((time.perf_counter() - insert_started) * 1000, 3)

            async def execute_once() -> int:
                results = await service.search_hybrid(
                    _ProfiledSession(session, stage_samples),
                    workspace_id=workspace_id,
                    knowledge_base_id=fixture["knowledge_base"]["id"],
                    query="BenchmarkHub relationship",
                    vector_segment_ids=[fixture["anchor_segment_id"]],
                    top_k=max(1, min(int(top_k), 100)),
                    hops=max(1, min(int(hops), 2)),
                    max_nodes=max(2, min(int(max_nodes), 500)),
                )
                return len(results)

            for _ in range(warmup_iterations):
                try:
                    async with asyncio.timeout(timeout_ms / 1000):
                        await execute_once()
                except TimeoutError:
                    timeout_count += 1
                    warmup_timeout_count += 1
                    break
                warmup_completed += 1

            if not warmup_timeout_count:
                for _ in range(iterations):
                    started = time.perf_counter()
                    try:
                        async with asyncio.timeout(timeout_ms / 1000):
                            result_count = await execute_once()
                    except TimeoutError:
                        timeout_count += 1
                        break
                    latencies.append((time.perf_counter() - started) * 1000)
                    result_counts.append(result_count)

            report = {
                "workspace_id": workspace_id,
                "fixture_fact_count": fixture["fact_count"],
                "fixture_entity_count": len(fixture["entities"]),
                "fixture_insert_ms": fixture_insert_ms,
                "iterations_requested": iterations,
                "iterations_completed": len(latencies),
                "warmup_iterations": warmup_iterations,
                "warmup_completed": warmup_completed,
                "warmup_timeout_count": warmup_timeout_count,
                "hops": max(1, min(int(hops), 2)),
                "top_k": max(1, min(int(top_k), 100)),
                "max_nodes": max(2, min(int(max_nodes), 500)),
                "timeout_ms": timeout_ms,
                "timeout_count": timeout_count,
                "timeout_rate": round(
                    timeout_count / max(1, len(latencies) + timeout_count), 4
                ),
                "latency_ms_min": round(min(latencies), 3) if latencies else None,
                "latency_ms_mean": (
                    round(statistics.fmean(latencies), 3) if latencies else None
                ),
                "latency_ms_p50": percentile(latencies, 0.50),
                "latency_ms_p95": percentile(latencies, 0.95),
                "latency_ms_max": round(max(latencies), 3) if latencies else None,
                "result_count_min": min(result_counts) if result_counts else 0,
                "result_count_max": max(result_counts) if result_counts else 0,
                "database_stages": summarize_stage_samples(stage_samples),
                "transaction_rolled_back": False,
            }
            report["quality_gates"] = evaluate_benchmark_gate(
                report,
                max_p95_ms=max_p95_ms,
            )
        finally:
            await session.rollback()

    report["transaction_rolled_back"] = True
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Benchmark PostgreSQL Graph RAG traversal in a rolled-back transaction"
    )
    parser.add_argument("--workspace-id", default="default")
    parser.add_argument("--fact-count", type=int, default=1000)
    parser.add_argument("--iterations", type=int, default=30)
    parser.add_argument("--warmup-iterations", type=int, default=5)
    parser.add_argument("--hops", type=int, default=2, choices=(1, 2))
    parser.add_argument("--top-k", type=int, default=20)
    parser.add_argument("--max-nodes", type=int, default=50)
    parser.add_argument("--timeout-ms", type=int, default=1500)
    parser.add_argument("--max-p95-ms", type=float, default=1000.0)
    parser.add_argument("--output-path", type=Path)
    args = parser.parse_args()

    async def run_and_dispose() -> dict[str, Any]:
        configure()
        try:
            return await run_benchmark(
                workspace_id=args.workspace_id,
                fact_count=args.fact_count,
                iterations=args.iterations,
                warmup_iterations=args.warmup_iterations,
                hops=args.hops,
                top_k=args.top_k,
                max_nodes=args.max_nodes,
                timeout_ms=args.timeout_ms,
                max_p95_ms=args.max_p95_ms,
            )
        finally:
            await get_engine().dispose()

    report = asyncio.run(run_and_dispose())

    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output_path is not None:
        args.output_path.parent.mkdir(parents=True, exist_ok=True)
        args.output_path.write_text(rendered, encoding="utf-8")
    print(rendered)
    return 0 if report["quality_gates"]["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
