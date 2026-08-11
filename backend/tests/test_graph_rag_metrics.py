from evals.graph_rag_metrics import evaluate_case, evaluate_dataset, evaluate_quality_gates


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

def test_graph_rag_metrics_score_human_labeled_answer_quality():
    case = {
        "id": "answer-1",
        "expected_route": "graph_relation",
        "expected_answers": ["PostgreSQL 提供 PgVector"],
        "expected_answer_keywords": ["PostgreSQL", "PgVector", "提供"],
    }
    result = {
        "retrieval_route": "graph_relation",
        "answer": "PostgreSQL 提供 PgVector。",
        "citations": [],
        "graph_results": [],
    }

    scored = evaluate_case(case, result)

    assert scored["answer_labeled"] is True
    assert scored["answer_exact_match"] == 1.0
    assert scored["answer_keyword_accuracy"] == 1.0


def test_graph_rag_metrics_aggregate_only_human_labeled_answers():
    cases = [
        {
            "id": "labeled",
            "expected_route": "vector_first",
            "expected_answer_keywords": ["PostgreSQL", "向量"],
        },
        {"id": "unlabeled", "expected_route": "vector_first"},
    ]
    results = {
        "labeled": {
            "retrieval_route": "vector_first",
            "answer": "PostgreSQL 支持向量检索",
        },
        "unlabeled": {
            "retrieval_route": "vector_first",
            "answer": "任意答案不应进入人工标签指标",
        },
    }

    report = evaluate_dataset(cases, results)

    assert report["answer_labeled_sample_count"] == 1
    assert report["answer_keyword_sample_count"] == 1
    assert report["answer_keyword_accuracy"] == 1.0


def test_answer_quality_gate_fails_without_human_labels():
    missing = evaluate_quality_gates(
        {"answer_keyword_sample_count": 0, "answer_keyword_accuracy": None},
        min_answer_keyword_accuracy=0.8,
    )
    observed = evaluate_quality_gates(
        {"answer_keyword_sample_count": 2, "answer_keyword_accuracy": 0.75},
        min_answer_keyword_accuracy=0.8,
    )

    assert missing["passed"] is False
    assert missing["checks"][0]["observed"] is None
    assert observed["passed"] is False
    assert observed["checks"][0]["observed"] == 0.75

def test_real_retrieval_capture_uses_budgeted_graph_request_contract():
    from evals.capture_graph_rag_results import build_retrieve_request

    request = build_retrieve_request(
        {
            "query": "A 和 B 的关系是什么？",
            "top_k": 8,
            "graph_hops": 2,
            "graph_max_nodes": 24,
            "graph_max_results": 12,
            "graph_timeout_ms": 900,
            "graph_context_max_tokens": 512,
        }
    )

    assert request.top_k == 8
    assert request.graph_hops == 2
    assert request.graph_max_nodes == 24
    assert request.graph_max_results == 12
    assert request.graph_timeout_ms == 900
    assert request.graph_context_max_tokens == 512


def test_graph_rag_metrics_aggregate_cost_and_gate_missing_observations():
    report = evaluate_dataset(
        [{"id": "cost-1", "expected_route": "vector_first"}],
        {
            "cost-1": {
                "retrieval_route": "vector_first",
                "citations": [],
                "graph_results": [],
                "usage": {"cost_cents": 1.25},
            }
        },
    )

    assert report["cost_sample_count"] == 1
    assert report["cost_cents_avg"] == 1.25
    assert evaluate_quality_gates(report, max_cost_cents_avg=1.5)["passed"] is True
    assert evaluate_quality_gates(
        {"cost_sample_count": 0, "cost_cents_avg": None},
        max_cost_cents_avg=1.5,
    )["passed"] is False

def test_real_capture_supports_vector_override_and_answer_usage():
    import asyncio

    from app.core.model.provider import ModelResponse
    from evals.capture_graph_rag_results import capture_dataset

    class Response:
        def model_dump(self, mode="json"):
            assert mode == "json"
            return {
                "query": "千智是什么？",
                "results": [
                    {
                        "content": "千智是智能体工作台。",
                        "metadata": {"segment_id": "seg-real"},
                    }
                ],
                "context": "",
                "citations": [],
                "graph_results": [],
                "retrieval_route": "vector_first",
            }

    class Service:
        def __init__(self):
            self.requests = []

        async def retrieve(self, knowledge_base_id, workspace_id, request):
            self.requests.append((knowledge_base_id, workspace_id, request))
            return Response()

    class Provider:
        async def chat_completion(self, **kwargs):
            assert "[V1] 千智是智能体工作台。" in kwargs["messages"][1]["content"]
            return ModelResponse(
                text="千智是智能体工作台。",
                input_tokens=20,
                output_tokens=8,
                cost_cents=0,
            )

    service = Service()
    results = asyncio.run(
        capture_dataset(
            [
                {
                    "id": "real-1",
                    "workspace_id": "workspace-real",
                    "knowledge_base_id": "kb-real",
                    "query": "千智是什么？",
                }
            ],
            default_workspace_id="default",
            service=service,
            graph_enabled_override=False,
            answer_provider=Provider(),
            answer_model="qwen-local",
        )
    )

    payload = results["real-1"]
    assert service.requests[0][2].graph_enabled is False
    assert payload["answer"] == "千智是智能体工作台。"
    assert payload["token_count"] == 28
    assert payload["cost_cents"] == 0
    assert payload["end_to_end_latency_ms"] >= payload["latency_ms"]
    assert payload["capture"]["answer_generation_included"] is True
    assert payload["capture"]["answer_model"] == "qwen-local"

def test_graph_rag_metrics_aggregate_end_to_end_latency_and_quality_gates():
    cases = [
        {
            "id": "relation-latency",
            "expected_route": "graph_relation",
            "expected_source_segments": ["seg-1"],
            "expected_subjects": ["千智"],
            "expected_relations": [
                {"subject": "千智", "predicate": "定位", "object": "智能体工作台"}
            ],
        }
    ]
    results = {
        "relation-latency": {
            "retrieval_route": "graph_relation",
            "graph_results": [
                {
                    "subject": "千智",
                    "predicate": "定位",
                    "object": "智能体工作台",
                    "source_segment_id": "seg-1",
                }
            ],
            "citations": [{"segment_id": "seg-1"}],
            "latency_ms": 80,
            "answer_latency_ms": 420,
        }
    }

    scored = evaluate_case(cases[0], results["relation-latency"])
    report = evaluate_dataset(cases, results)
    gates = evaluate_quality_gates(
        report,
        max_end_to_end_latency_p95_ms=600,
        min_citation_coverage=1.0,
        min_relation_fact_accuracy=1.0,
        min_relation_triple_accuracy=1.0,
    )

    assert scored["end_to_end_latency_ms"] == 500
    assert report["answer_latency_ms_p95"] == 420
    assert report["end_to_end_latency_ms_p95"] == 500
    assert gates["passed"] is True


def test_graph_rag_quality_gates_fail_when_new_observations_are_missing():
    gates = evaluate_quality_gates(
        {
            "scored_cases": 0,
            "end_to_end_latency_sample_count": 0,
            "end_to_end_latency_ms_p95": None,
        },
        max_end_to_end_latency_p95_ms=1000,
        min_citation_coverage=0.8,
        min_relation_fact_accuracy=0.8,
        min_relation_triple_accuracy=0.8,
    )

    assert gates["passed"] is False
    assert all(check["observed"] is None for check in gates["checks"])
