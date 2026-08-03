from evals.graph_rag_metrics import evaluate_dataset, evaluate_case


def test_graph_rag_metrics_score_retrieval_evidence():
    case = {
        "id": "case-1",
        "expected_route": "graph_relation",
        "expected_source_segments": ["seg-1", "seg-2"],
        "expected_subjects": ["A", "B"],
        "expected_relations": [{"subject": "A", "predicate": "uses", "object": "B"}],
    }
    result = {
        "retrieval_route": "graph_relation",
        "graph_results": [
            {"subject": "A", "predicate": "uses", "object": "B", "source_segment_id": "seg-1"}
        ],
        "citations": [{"segment_id": "seg-1"}],
        "latency_ms": 42,
        "token_count": 120,
    }
    scored = evaluate_case(case, result)
    assert scored["route_correct"] is True
    assert scored["recall_at_k"] == 0.5
    assert scored["citation_coverage"] == 0.5
    assert scored["relation_triple_accuracy"] == 1.0


def test_graph_rag_metrics_report_missing_cases_without_zero_scoring():
    report = evaluate_dataset(
        [
            {"id": "case-1", "expected_route": "vector_first"},
            {"id": "case-2", "expected_route": "graph_relation"},
        ],
        {"case-1": {"retrieval_route": "vector_first", "citations": [], "graph_results": []}},
    )
    assert report["scored_cases"] == 1
    assert report["missing_case_ids"] == ["case-2"]
    assert report["route_accuracy"] == 1.0


def test_graph_rag_metrics_reads_segment_ids_from_vector_results():
    case = {"id": "vector-1", "expected_route": "vector_first", "expected_source_segments": ["seg-9"]}
    result = {
        "retrieval_route": "vector_first",
        "results": [{"metadata": {"segment_id": "seg-9"}}],
        "citations": [],
        "graph_results": [],
    }
    scored = evaluate_case(case, result)
    assert scored["recall_at_k"] == 1.0
    assert scored["citation_coverage"] == 0.0
