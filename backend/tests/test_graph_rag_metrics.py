from evals.graph_rag_metrics import evaluate_dataset, evaluate_case, evaluate_quality_gates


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

def test_graph_rag_metrics_compare_hybrid_evidence_with_vector_baseline():
    case = {
        "id": "relation-1",
        "expected_route": "graph_relation",
        "expected_source_segments": ["seg-1", "seg-2"],
    }
    result = {
        "hit_results": [{"segment_id": "seg-1"}],
        "retrieval_config": {
            "graph_route": "graph_relation",
            "vector_source_segment_ids": ["seg-1"],
            "graph_source_segment_ids": ["seg-2"],
            "citation_source_segment_ids": ["seg-1", "seg-2"],
            "graph_latency_ms": 80,
            "graph_context_token_estimate": 320,
            "graph_timed_out": False,
            "graph_context_truncated": True,
        },
    }

    scored = evaluate_case(case, result)

    assert scored["vector_recall_at_k"] == 0.5
    assert scored["hybrid_recall_at_k"] == 1.0
    assert scored["retrieval_recall_lift"] == 0.5
    assert scored["graph_added_source_count"] == 1
    assert scored["graph_latency_ms"] == 80
    assert scored["context_token_estimate"] == 320
    assert scored["context_truncated"] is True


def test_graph_rag_metrics_aggregate_runtime_health_and_quality_gates():
    cases = [
        {
            "id": "case-1",
            "expected_route": "graph_relation",
            "expected_source_segments": ["seg-1", "seg-2"],
        },
        {
            "id": "case-2",
            "expected_route": "graph_relation",
            "expected_source_segments": ["seg-3"],
        },
    ]
    results = {
        "case-1": {
            "hit_results": [{"segment_id": "seg-1"}],
            "retrieval_config": {
                "graph_route": "graph_relation",
                "graph_source_segment_ids": ["seg-2"],
                "citation_source_segment_ids": ["seg-1", "seg-2"],
                "graph_latency_ms": 80,
                "graph_context_token_estimate": 320,
                "graph_timed_out": False,
                "graph_context_truncated": True,
            },
        },
        "case-2": {
            "hit_results": [{"segment_id": "seg-3"}],
            "retrieval_config": {
                "graph_route": "graph_relation",
                "citation_source_segment_ids": ["seg-3"],
                "graph_latency_ms": 120,
                "graph_context_token_estimate": 200,
                "graph_timed_out": True,
                "graph_context_truncated": False,
            },
        },
    }

    report = evaluate_dataset(cases, results)
    gates = evaluate_quality_gates(
        report,
        min_retrieval_recall_lift=0.2,
        max_graph_timeout_rate=0.5,
        max_graph_latency_p95_ms=120,
        max_context_token_avg=260,
    )

    assert report["vector_recall_at_k"] == 0.75
    assert report["hybrid_recall_at_k"] == 1.0
    assert report["retrieval_recall_lift"] == 0.25
    assert report["graph_timeout_rate"] == 0.5
    assert report["context_truncation_rate"] == 0.5
    assert report["graph_latency_ms_p95"] == 120
    assert report["context_token_count_avg"] == 260
    assert gates["passed"] is True


def test_graph_rag_quality_gate_fails_when_required_observation_is_missing():
    gates = evaluate_quality_gates(
        {"evidence_lift_sample_count": 0, "graph_timeout_rate": None},
        min_retrieval_recall_lift=0.0,
        max_graph_timeout_rate=0.1,
    )

    assert gates["passed"] is False
    assert all(item["observed"] is None for item in gates["checks"])
