from pathlib import Path

from evals.benchmark_graph_postgres import (
    build_fixture_rows,
    evaluate_benchmark_gate,
    percentile,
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
