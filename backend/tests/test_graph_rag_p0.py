from app.services.graph_service import (
    build_hybrid_context,
    extract_graph_candidates,
    fuse_graph_vector_evidence,
    merge_graph_with_vector_hits,
    normalize_graph_name,
    route_graph_query,
)


def test_p0_extracts_explicit_triples_with_normalized_names():
    candidates = extract_graph_candidates(
        " 千智  --  使用  -->  PostgreSQL 。\n"
        "PgVector -- stores --> embeddings\n"
        "普通文本不应被当作事实。"
    )

    assert [(item.subject, item.predicate, item.object) for item in candidates] == [
        ("千智", "使用", "PostgreSQL"),
        ("PgVector", "stores", "embeddings"),
    ]
    assert normalize_graph_name("  A   B，") == "A B"


def test_p0_graph_evidence_can_overlap_existing_pgvector_hits():
    graph_results = [
        {"source_segment_id": "seg-vector", "confidence": 1.0},
        {"source_segment_id": "seg-graph-only", "confidence": 0.9},
    ]
    merged = merge_graph_with_vector_hits(
        graph_results,
        [{"vector_id": "seg-vector", "score": 0.92}],
    )

    assert merged[0]["source_segment_id"] == "seg-vector"
    assert merged[0]["vector_overlap"] is True
    assert merged[1]["vector_overlap"] is False


def test_p0_migration_declares_postgres_graph_tables():
    from pathlib import Path

    migration = Path("migrations/versions/20260803_0032_add_graph_rag_p0.py").read_text(encoding="utf-8")
    for table in ("graph_entities", "graph_relations", "graph_facts", "graph_build_runs"):
        assert f'"{table}"' in migration
    assert "knowledge_base_id" in migration
    assert "source_segment_id" in migration


def test_p1_hybrid_request_contract_supports_vector_anchors_and_two_hops():
    from app.schemas.knowledge import GraphSearchRequest

    request = GraphSearchRequest.model_validate(
        {"query": "PostgreSQL", "vectorSegmentIds": ["seg-1"], "hops": 2}
    )
    assert request.vector_segment_ids == ["seg-1"]
    assert request.hops == 2


def test_p1_routes_relation_questions_explainably():
    assert route_graph_query("PostgreSQL 和 PgVector 的关系是什么？")["route"] == "graph_relation"
    assert route_graph_query("查找关于 PostgreSQL 的资料")["route"] == "vector_first"


def test_p1_merges_graph_and_vector_context_with_deduplicated_citations():
    context = build_hybrid_context(
        "PostgreSQL 和 PgVector 的关系？",
        graph_results=[
            {
                "subject": "PostgreSQL",
                "predicate": "provides",
                "object": "PgVector",
                "evidence_text": "PostgreSQL -- provides --> PgVector.",
                "source_segment_id": "seg-1",
                "source_document_id": "doc-1",
                "hop": 1,
                "confidence": 1.0,
            }
        ],
        vector_hits=[
            {"segment_id": "seg-1", "content": "PostgreSQL provides PgVector.", "score": 0.92},
            {"segment_id": "seg-2", "content": "Other context.", "score": 0.71},
        ],
    )

    assert context["route"] == "graph_relation"
    assert "PostgreSQL -- provides --> PgVector" in context["context"]
    assert len(context["citations"]) == 2
    assert {item["id"] for item in context["citations"]} == {"G1", "V2"}
    assert context["citations"][0]["source_type"] == "graph_fact+vector_segment"


def test_graph_vector_fusion_scores_shared_vector_evidence():
    fused = fuse_graph_vector_evidence(
        [
            {"source_segment_id": "seg-1", "confidence": 1.0},
            {"source_segment_id": "seg-2", "confidence": 0.9},
        ],
        [{"segment_id": "seg-1", "score": 0.95}],
    )
    assert fused[0]["source_segment_id"] == "seg-1"
    assert fused[0]["vector_score"] == 0.95
    assert fused[0]["graph_vector_score"] > fused[1]["graph_vector_score"]


def test_retrieve_request_accepts_graph_aliases():
    from app.schemas.knowledge import RetrieveRequest

    request = RetrieveRequest.model_validate(
        {"query": "PostgreSQL 和 PgVector 的关系是什么？", "graphEnabled": False, "graphHops": 2}
    )
    assert request.graph_enabled is False
    assert request.graph_hops == 2
