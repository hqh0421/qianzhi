import asyncio

from app.services.graph_service import (
    GraphService,
    build_hybrid_context,
    estimate_context_tokens,
    extract_graph_candidates,
    fuse_graph_vector_evidence,
    graph_entity_key,
    graph_governance_status,
    merge_entity_alias,
    merge_graph_with_vector_hits,
    normalize_graph_name,
    orphan_source_reasons,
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
    assert normalize_graph_name("ＰｏｓｔｇｒｅＳＱＬ") == "PostgreSQL"
    assert graph_entity_key("PostgreSQL") == graph_entity_key("ｐｏｓｔｇｒｅｓｑｌ")


def test_explicit_temporal_marker_is_carried_by_graph_candidate():
    candidates = extract_graph_candidates(
        "[2025-01-01..2025-12-31] Qianzhi -- uses --> PostgreSQL"
    )
    assert candidates[0].valid_from.isoformat() == "2025-01-01T00:00:00+00:00"
    assert candidates[0].valid_to.isoformat() == "2025-12-31T00:00:00+00:00"


def test_natural_chinese_date_range_is_carried_by_graph_candidate():
    candidate = extract_graph_candidates(
        "2025年1月1日至2025年12月31日期间：千智 -- 使用 --> PostgreSQL"
    )[0]
    assert candidate.subject == "千智"
    assert candidate.valid_from.isoformat() == "2025-01-01T00:00:00+00:00"
    assert candidate.valid_to.isoformat() == "2026-01-01T00:00:00+00:00"


def test_natural_open_time_bounds_are_supported():
    candidates = extract_graph_candidates(
        "自2025-01-01起 Qianzhi -- uses --> PostgreSQL\n"
        "截至2025年12月31日 Qianzhi -- uses --> PgVector"
    )
    assert candidates[0].valid_from.isoformat() == "2025-01-01T00:00:00+00:00"
    assert candidates[0].valid_to is None
    assert candidates[1].valid_from is None
    assert candidates[1].valid_to.isoformat() == "2026-01-01T00:00:00+00:00"


def test_ambiguous_relative_time_is_not_inferred():
    candidate = extract_graph_candidates("Qianzhi -- 去年开始使用 --> PostgreSQL")[0]
    assert candidate.valid_from is None
    assert candidate.valid_to is None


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


def test_graph_search_request_accepts_as_of_alias():
    from app.schemas.knowledge import GraphSearchRequest

    request = GraphSearchRequest.model_validate(
        {"query": "PostgreSQL", "asOf": "2025-01-01T00:00:00Z"}
    )
    assert request.as_of.year == 2025


def test_graph_search_request_accepts_conflict_policy():
    from app.schemas.knowledge import GraphSearchRequest

    request = GraphSearchRequest.model_validate(
        {"query": "Qianzhi", "conflictPolicy": "prefer_latest"}
    )
    assert request.conflict_policy == "prefer_latest"


def test_hybrid_context_preserves_conflict_marker():
    context = build_hybrid_context(
        "Qianzhi 的部署平台是什么关系？",
        graph_results=[
            {"subject": "Qianzhi", "predicate": "部署于", "object": "PostgreSQL", "source_segment_id": "seg-1", "evidence_text": "e1", "conflict": True, "conflict_count": 2, "conflict_group": "cg-1"},
            {"subject": "Qianzhi", "predicate": "部署于", "object": "PgVector", "source_segment_id": "seg-2", "evidence_text": "e2", "conflict": True, "conflict_count": 2, "conflict_group": "cg-1"},
        ],
    )
    assert context["citations"][0]["conflict"] is True
    assert "冲突提示" in context["context"]


def test_conflict_rank_is_exposed_in_graph_schema():
    from app.schemas.knowledge import GraphSearchItem

    item = GraphSearchItem(
        subject="A",
        predicate="uses",
        object="B",
        source_document_id="doc-1",
        source_segment_id="seg-1",
        evidence_text="A uses B",
        conflict=True,
        conflict_count=2,
        conflict_group="group-1",
        conflict_rank=1,
    )
    assert item.conflict_rank == 1


def test_graph_search_item_exposes_entity_aliases():
    from app.schemas.knowledge import GraphSearchItem

    item = GraphSearchItem(
        subject="PostgreSQL",
        subject_aliases=["postgresql"],
        predicate="provides",
        object="PgVector",
        object_aliases=["pgvector"],
        source_document_id="doc-1",
        source_segment_id="seg-1",
        evidence_text="PostgreSQL provides PgVector",
    )
    assert item.subject_aliases == ["postgresql"]
    assert item.object_aliases == ["pgvector"]


def test_entity_alias_merge_preserves_metadata_and_deduplicates():
    metadata = merge_entity_alias(
        {"source": "explicit", "aliases": ["postgresql"]},
        "PostgreSQL",
        "POSTGRESQL",
    )
    assert metadata["source"] == "explicit"
    assert set(metadata["aliases"]) == {"postgresql", "POSTGRESQL"}


def test_graph_build_request_accepts_incremental_document_aliases():
    from app.schemas.knowledge import GraphBuildRequest

    request = GraphBuildRequest.model_validate(
        {"documentIds": ["doc-1"], "replaceExisting": True}
    )
    assert request.document_ids == ["doc-1"]
    assert request.replace_existing is True


def test_graph_rag_budget_aliases_are_exposed_by_request_contracts():
    from app.schemas.knowledge import GraphSearchRequest, RetrieveRequest

    graph_request = GraphSearchRequest.model_validate(
        {
            "query": "relationship between A and B",
            "maxNodes": 24,
            "timeoutMs": 900,
            "contextMaxTokens": 512,
        }
    )
    retrieve_request = RetrieveRequest.model_validate(
        {
            "query": "relationship between A and B",
            "graphMaxNodes": 24,
            "graphMaxResults": 12,
            "graphTimeoutMs": 900,
            "graphContextMaxTokens": 512,
        }
    )

    assert (graph_request.max_nodes, graph_request.timeout_ms, graph_request.context_max_tokens) == (24, 900, 512)
    assert (
        retrieve_request.graph_max_nodes,
        retrieve_request.graph_max_results,
        retrieve_request.graph_timeout_ms,
        retrieve_request.graph_context_max_tokens,
    ) == (24, 12, 900, 512)


def test_unified_retrieval_uses_independent_graph_result_budget():
    from pathlib import Path

    source = Path("app/services/knowledge_service.py").read_text(encoding="utf-8")

    assert "top_k=min(req.graph_max_results, req.graph_max_nodes)" in source
    assert '"graph_max_results": req.graph_max_results' in source

def test_hybrid_context_token_budget_keeps_citations_consistent():
    context = build_hybrid_context(
        "find documents",
        vector_hits=[
            {"segment_id": "seg-1", "content": "first segment " * 100, "score": 0.9},
            {"segment_id": "seg-2", "content": "second segment " * 100, "score": 0.8},
        ],
        max_tokens=40,
    )

    assert context["context_truncated"] is True
    assert context["context_token_estimate"] <= 40
    assert estimate_context_tokens(context["context"]) <= 40
    assert [item["segment_id"] for item in context["citations"]] == ["seg-1"]
    assert "[V1]" in context["context"]
    assert "seg-2" not in context["context"]

def test_graph_governance_health_degrades_on_stale_or_orphan_data():
    assert graph_governance_status(orphan_facts=0, stale_runs=0) == "healthy"
    assert graph_governance_status(orphan_facts=1, stale_runs=0) == "degraded"
    assert graph_governance_status(orphan_facts=0, stale_runs=1) == "degraded"


def test_failed_graph_build_run_is_auditable_and_sanitized():
    class FakeSession:
        def __init__(self):
            self.added = None

        def add(self, item):
            self.added = item

        async def flush(self):
            return None

    session = FakeSession()
    result = asyncio.run(
        GraphService().record_failed_build_run(
            session,
            workspace_id="ws-1",
            knowledge_base_id="kb-1",
            document_ids=["doc-2", "doc-1", "doc-1"],
            error="x" * 2500,
            failure_stage="scope_validation",
        )
    )

    assert result["status"] == "failed"
    assert result["source_document_ids"] == ["doc-1", "doc-2"]
    assert result["stats"] == {"failure_stage": "scope_validation"}
    assert len(result["error_message"]) == 2000
    assert session.added.workspace_id == "ws-1"


def test_graph_governance_response_exposes_recent_build_audit():
    from app.schemas.knowledge import GraphGovernanceResponse

    response = GraphGovernanceResponse.model_validate(
        {
            "status": "degraded",
            "facts": 3,
            "orphan_facts": 1,
            "stale_runs": 1,
            "run_counts": {"completed": 2, "failed": 1},
            "recent_runs": [
                {
                    "run_id": "gbr-1",
                    "status": "failed",
                    "extractor_version": "p0-explicit-v1",
                    "source_document_ids": ["doc-1"],
                    "stats": {"failure_stage": "build"},
                    "error_message": "failed",
                    "created_at": "2026-08-10T00:00:00Z",
                    "updated_at": "2026-08-10T00:00:01Z",
                }
            ],
        }
    )

    assert response.status == "degraded"
    assert response.recent_runs[0].run_id == "gbr-1"


def test_graph_version_migration_declares_snapshot_lineage_and_backfill():
    from pathlib import Path

    migration = Path(
        "migrations/versions/20260810_0044_add_graph_document_versions.py"
    ).read_text(encoding="utf-8")

    assert '"graph_document_versions"' in migration
    assert '"document_version_id"' in migration
    assert '"build_run_id"' in migration
    assert "uq_graph_document_version_active" in migration
    assert "legacy-backfill-v1" in migration
    assert "previous_version_id" in migration


def test_graph_version_and_rollback_response_contracts():
    from app.schemas.knowledge import (
        GraphDocumentVersionListResponse,
        GraphRollbackResponse,
    )

    versions = GraphDocumentVersionListResponse.model_validate(
        {
            "versions": [
                {
                    "version_id": "gdv-2",
                    "document_id": "doc-1",
                    "build_run_id": "gbr-2",
                    "previous_version_id": "gdv-1",
                    "version_number": 2,
                    "status": "active",
                    "fact_count": 3,
                    "created_at": "2026-08-10T00:00:00Z",
                    "updated_at": "2026-08-10T00:00:01Z",
                }
            ],
            "total": 1,
        }
    )
    rollback = GraphRollbackResponse.model_validate(
        {
            "run_id": "gbr-rollback",
            "document_id": "doc-1",
            "action": "rollback",
            "rolled_back_version_id": "gdv-2",
            "restored_version_id": "gdv-1",
            "disabled_facts": 3,
            "restored_facts": 2,
            "skipped_quarantined_facts": 1,
        }
    )

    assert versions.versions[0].previous_version_id == "gdv-1"
    assert rollback.action == "rollback"
    assert rollback.restored_version_id == "gdv-1"
    assert rollback.skipped_quarantined_facts == 1


def test_graph_fact_model_is_bound_to_document_version_and_build_run():
    from app.models.graph import GraphFact

    assert GraphFact.__table__.c.document_version_id.foreign_keys
    assert GraphFact.__table__.c.build_run_id.foreign_keys
    assert {
        item.name for item in GraphFact.__table__.indexes
    } >= {"idx_graph_facts_document_version", "idx_graph_facts_build_run"}

def test_orphan_source_reasons_are_stable_and_reviewable():
    assert orphan_source_reasons(document_exists=True, segment_exists=True) == []
    assert orphan_source_reasons(document_exists=False, segment_exists=True) == [
        "document_missing_or_disabled"
    ]
    assert orphan_source_reasons(document_exists=True, segment_exists=False) == [
        "segment_missing_disabled_or_mismatched"
    ]
    assert orphan_source_reasons(document_exists=False, segment_exists=False) == [
        "document_missing_or_disabled",
        "segment_missing_disabled_or_mismatched",
    ]


def test_graph_orphan_repair_contract_defaults_to_dry_run():
    from app.schemas.knowledge import GraphOrphanRepairRequest, GraphOrphanRepairResponse

    request = GraphOrphanRepairRequest.model_validate(
        {"limit": 25, "operatorReason": "nightly governance"}
    )
    response = GraphOrphanRepairResponse.model_validate(
        {
            "action": "preview",
            "dry_run": True,
            "candidates": 1,
            "remaining_orphan_facts": 1,
            "items": [
                {
                    "fact_id": "gf-1",
                    "source_document_id": "doc-missing",
                    "source_segment_id": "seg-missing",
                    "reasons": [
                        "document_missing_or_disabled",
                        "segment_missing_disabled_or_mismatched",
                    ],
                }
            ],
        }
    )

    assert request.dry_run is True
    assert request.operator_reason == "nightly governance"
    assert response.run_id is None
    assert response.quarantined_facts == 0


def test_graph_orphan_repair_quarantines_fact_and_records_audit_run():
    from app.models.graph import GraphFact

    fact = GraphFact(
        id="gf-orphan",
        workspace_id="ws-1",
        knowledge_base_id="kb-1",
        relation_id="gr-1",
        document_version_id=None,
        build_run_id=None,
        fact_key="orphan-key",
        source_document_id="doc-missing",
        source_segment_id="seg-missing",
        evidence_text="orphan evidence",
        metadata_json={"source": "test"},
        enabled=True,
    )

    class CandidateRows:
        def all(self):
            return [(fact, False, False)]

    class FakeSession:
        def __init__(self):
            self.execute_count = 0
            self.scalar_values = iter([1, 0])
            self.added = None
            self.flush_count = 0

        async def execute(self, _statement):
            self.execute_count += 1
            if self.execute_count == 2:
                return CandidateRows()
            return None

        async def scalar(self, _statement):
            return next(self.scalar_values)

        async def flush(self):
            self.flush_count += 1

        def add(self, item):
            self.added = item

    session = FakeSession()
    result = asyncio.run(
        GraphService().repair_orphan_facts(
            session,
            workspace_id="ws-1",
            knowledge_base_id="kb-1",
            dry_run=False,
            limit=10,
            operator_reason="source removed",
            actor_id="user-1",
        )
    )

    assert result["action"] == "quarantine"
    assert result["quarantined_facts"] == 1
    assert result["remaining_orphan_facts"] == 0
    assert fact.enabled is False
    repair = fact.metadata_json["governance_repairs"][0]
    assert repair["run_id"] == result["run_id"]
    assert repair["operator_reason"] == "source removed"
    assert repair["actor_id"] == "user-1"
    assert session.added.extractor_version == "governance-repair-v1"
    assert session.added.stats["fact_ids"] == ["gf-orphan"]
    assert session.added.stats["actor_id"] == "user-1"
    assert session.flush_count == 2
