import json
from pathlib import Path

from app.services.graph_service import route_graph_query


def test_graph_rag_p1_eval_set_has_route_coverage_and_is_deterministic():
    path = Path("evals/graph_rag_p1_eval.json")
    cases = json.loads(path.read_text(encoding="utf-8"))
    assert len(cases) >= 8
    assert {case["expected_route"] for case in cases} == {"graph_relation", "vector_first"}
    for case in cases:
        assert route_graph_query(case["query"])["route"] == case["expected_route"]
        assert case["expected_source_segments"] == sorted(case["expected_source_segments"])
