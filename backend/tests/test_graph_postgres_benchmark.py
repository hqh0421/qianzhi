from pathlib import Path

from evals.benchmark_graph_postgres import (
    build_fixture_rows,
    evaluate_benchmark_gate,
    percentile,
    summarize_stage_samples,
)


def test_graph_benchmark_fixture_is_scoped_and_hard_bounded():
    fixture = build_fixture_rows("workspace-a", 3, run_token="fixed")

    assert fixture["fact_count"] == 10
    assert len(fixture["segments"]) == 10
    assert len(fixture["entities"]) == 11
    assert len(fixture["relations"]) == 10
    assert len(fixture["facts"]) == 10
    assert fixture["knowledge_base"]["workspace_id"] == "workspace-a"
    assert all(item["workspace_id"] == "workspace-a" for item in fixture["entities"])
    assert all(
        item["knowledge_base_id"] == fixture["knowledge_base"]["id"]
        for item in fixture["facts"]
    )
    assert all(
        item["source_document_id"] == fixture["document"]["id"]
        for item in fixture["facts"]
    )


def test_graph_benchmark_percentiles_and_quality_gate_are_deterministic():
    report = {
        "latency_ms_p95": percentile([1.0, 2.0, 3.0, 4.0], 0.95),
        "timeout_rate": 0.0,
        "result_count_min": 20,
    }

    passing = evaluate_benchmark_gate(report, max_p95_ms=10)
    failing = evaluate_benchmark_gate(report, max_p95_ms=2)

    assert report["latency_ms_p95"] == 4.0
    assert passing["passed"] is True
    assert failing["passed"] is False
    assert failing["checks"][0]["name"] == "latency_ms_p95"


def test_graph_benchmark_is_rollback_only_and_has_no_commit_path():
    source = Path("evals/benchmark_graph_postgres.py").read_text(encoding="utf-8")

    assert "await session.rollback()" in source
    assert "transaction_rolled_back" in source
    assert "session.commit(" not in source
    assert "await get_engine().dispose()" in source
    assert "asyncio.run(get_engine().dispose())" not in source
    assert "50_000" in source
    assert "--max-p95-ms" in source

def test_graph_benchmark_stage_summary_keeps_completed_and_cancelled_samples():
    summary = summarize_stage_samples(
        [
            {"stage": "hydrate_seed_facts", "latency_ms": 10.0, "completed": True},
            {"stage": "hydrate_seed_facts", "latency_ms": 30.0, "completed": False},
            {"stage": "select_relation_fact_ids", "latency_ms": 2.0, "completed": True},
        ]
    )

    assert summary["hydrate_seed_facts"] == {
        "count": 2,
        "completed": 1,
        "latency_ms_mean": 20.0,
        "latency_ms_p95": 30.0,
        "latency_ms_max": 30.0,
    }
    assert summary["select_relation_fact_ids"]["latency_ms_p95"] == 2.0


def test_graph_search_prefetches_bounded_fact_ids_before_hydration():
    source = Path("app/services/graph_service.py").read_text(encoding="utf-8")

    assert "candidate_fact_ids" in source
    assert "append_candidate_fact_ids" in source
    assert "GraphFact.id.in_(candidate_fact_ids)" in source
    assert "GraphFact.id.in_(expansion_fact_ids)" in source

    candidate_scope = source.split("candidate_fact_scope =", 1)[1].split(
        "candidate_fact_ids:", 1
    )[0]
    assert "KnowledgeDocument.id == GraphFact.source_document_id" in candidate_scope
    assert "KnowledgeDocument.enabled.is_(True)" in candidate_scope
    assert "DocumentSegment.id == GraphFact.source_segment_id" in candidate_scope
    assert "DocumentSegment.document_id == GraphFact.source_document_id" in candidate_scope
    assert "DocumentSegment.enabled.is_(True)" in candidate_scope
