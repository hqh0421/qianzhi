import asyncio
import json
from pathlib import Path

from app.core.model.provider import ModelResponse
from app.models.graph import GraphExtractionCandidate
from app.models.knowledge import KnowledgeBase, KnowledgeDocument
from app.schemas.knowledge import (
    GraphCandidateDisambiguationResponse,
    GraphCandidateReviewRequest,
    GraphDisambiguationFeedbackRequest,
    GraphDisambiguationFeedbackResponse,
    GraphExtractionKnowledgeBaseConfig,
    GraphExtractionRetryRequest,
    GraphExtractionRunResponse,
)
from app.services.graph_extraction_service import (
    extract_segment_candidates_with_repair,
    parse_llm_graph_candidates,
    rank_entity_disambiguation_candidates,
    repair_graph_json_syntax,
    resolve_graph_extraction_policy,
    should_merge_review_alias,
)


def test_llm_extraction_policy_is_deny_by_default_and_supports_document_rollout():
    denied = resolve_graph_extraction_policy({}, {})
    assert denied["enabled"] is False

    kb_config = {
        "enabled": True,
        "defaultDocumentEnabled": False,
        "modelConfigId": "model-1",
        "maxInputTokens": 12000,
        "maxSegmentsPerRun": 900,
    }
    still_denied = resolve_graph_extraction_policy(kb_config, {})
    enabled = resolve_graph_extraction_policy(kb_config, {"enabled": True})

    assert still_denied["enabled"] is False
    assert enabled["enabled"] is True
    assert enabled["model_config_id"] == "model-1"
    assert enabled["max_input_tokens"] == 8000
    assert enabled["max_segments_per_run"] == 500


def test_knowledge_base_rollout_can_enable_all_documents_with_bounded_costs():
    policy = resolve_graph_extraction_policy(
        {
            "enabled": True,
            "default_document_enabled": True,
            "model_config_id": "model-1",
            "max_output_tokens": 64,
            "max_candidates_per_segment": 100,
        },
        {},
    )

    assert policy["enabled"] is True
    assert policy["max_output_tokens"] == 128
    assert policy["max_candidates_per_segment"] == 50


def test_llm_candidates_require_exact_source_evidence_and_preserve_raw_payload():
    source = "千智使用 PostgreSQL，并通过 PgVector 提供向量检索。"
    payload = {
        "candidates": [
            {
                "subject": "千智",
                "predicate": "使用",
                "object": "PostgreSQL",
                "subject_type": "product",
                "object_type": "database",
                "evidence": "千智使用 PostgreSQL",
                "confidence": 0.94,
            },
            {
                "subject": "千智",
                "predicate": "部署于",
                "object": "不存在的平台",
                "evidence": "这段证据并不在来源中",
                "confidence": 1.0,
            },
        ]
    }

    candidates, rejected = parse_llm_graph_candidates(
        json.dumps(payload, ensure_ascii=False),
        source_text=source,
        max_candidates=20,
    )

    assert len(candidates) == 1
    assert rejected == 1
    assert candidates[0].evidence_text == "千智使用 PostgreSQL"
    assert candidates[0].raw_payload["object_type"] == "database"


def test_llm_candidate_parser_accepts_json_fence_but_rejects_duplicates():
    fence = chr(96) * 3
    text = fence + "json\n" + json.dumps(
        {
            "candidates": [
                {
                    "subject": "A",
                    "predicate": "uses",
                    "object": "B",
                    "evidence": "A uses B",
                },
                {
                    "subject": "Ａ",
                    "predicate": "uses",
                    "object": "Ｂ",
                    "evidence": "A uses B",
                },
            ]
        }
    ) + "\n" + fence

    candidates, rejected = parse_llm_graph_candidates(
        text,
        source_text="A uses B",
        max_candidates=20,
    )

    assert len(candidates) == 1
    assert rejected == 1


def test_graph_extraction_contract_never_auto_materializes_llm_output():
    config = GraphExtractionKnowledgeBaseConfig.model_validate(
        {
            "enabled": True,
            "defaultDocumentEnabled": False,
            "modelConfigId": "model-1",
        }
    )
    response = GraphExtractionRunResponse.model_validate(
        {
            "run_id": "gbr-1",
            "status": "completed",
            "candidate_count": 2,
            "total_tokens": 300,
            "cost_cents": 1,
            "auto_materialized_facts": 0,
        }
    )
    review = GraphCandidateReviewRequest.model_validate(
        {
            "action": "accept",
            "canonicalSubject": "PostgreSQL",
            "canonicalPredicate": "provides",
            "canonicalObject": "PgVector",
        }
    )

    assert config.default_document_enabled is False
    assert response.auto_materialized_facts == 0
    assert review.canonical_object == "PgVector"
    assert review.confirm_subject_alias is False
    assert review.confirm_object_alias is False


def test_graph_extraction_schema_preserves_candidate_and_scope_configuration():
    assert "graph_extraction_config" in KnowledgeBase.__table__.c
    assert "graph_extraction_config" in KnowledgeDocument.__table__.c
    assert GraphExtractionCandidate.__table__.c.raw_payload.nullable is False
    assert GraphExtractionCandidate.__table__.c.review_metadata.nullable is False
    assert {
        index.name for index in GraphExtractionCandidate.__table__.indexes
    } >= {
        "idx_graph_extraction_candidates_scope",
        "idx_graph_extraction_candidates_source",
    }


def test_graph_extraction_migration_and_init_sql_are_synchronized():
    migration = Path(
        "migrations/versions/20260811_0046_add_graph_extraction_candidates.py"
    ).read_text(encoding="utf-8")
    comment_migration = Path(
        "migrations/versions/20260811_0047_comment_graph_candidate_timestamps.py"
    ).read_text(encoding="utf-8")
    init_sql = Path(
        "../dist/qianzhi-stack-latest/volumes/db/init.sql"
    ).read_text(encoding="utf-8")

    for text in (migration, init_sql):
        assert "graph_extraction_candidates" in text
        assert "graph_extraction_config" in text
        assert "review_metadata" in text
    assert "20260810_0045" in migration
    assert "20260811_0046" in comment_migration
    assert 'comment="创建时间"' in comment_migration
    assert 'comment="更新时间"' in comment_migration
    assert "COMMENT ON TABLE graph_extraction_candidates" in init_sql
    assert "COMMENT ON COLUMN graph_extraction_candidates.created_at" in init_sql
    assert "COMMENT ON COLUMN graph_extraction_candidates.updated_at" in init_sql


def test_graph_service_revalidates_caller_supplied_vector_anchors():
    source = Path("app/services/graph_service.py").read_text(encoding="utf-8")
    assert "authorized_vector_ids" in source
    assert "DocumentSegment.workspace_id == workspace_id" in source
    assert "DocumentSegment.knowledge_base_id == knowledge_base_id" in source
    assert "vector_ids &= authorized_vector_ids" in source

def test_candidate_review_refreshes_server_updated_timestamp_before_serialization():
    source = Path("app/services/graph_extraction_service.py").read_text(encoding="utf-8")
    flush_position = source.index("await session.flush()", source.index("async def review_candidate"))
    refresh_position = source.index("await session.refresh(candidate)", flush_position)
    serialize_position = source.index('"candidate": self._candidate_to_dict(candidate)', refresh_position)

    assert flush_position < refresh_position < serialize_position

def test_review_alias_merge_requires_equivalence_or_explicit_confirmation():
    assert should_merge_review_alias("PostgreSQL", "ＰｏｓｔｇｒｅＳＱＬ") is True
    assert should_merge_review_alias("千智", "Dify") is False
    assert should_merge_review_alias("千智", "Dify", confirmed=True) is True

def test_json_repair_is_default_off_and_hard_bounded():
    default_policy = resolve_graph_extraction_policy(
        {
            "enabled": True,
            "defaultDocumentEnabled": True,
            "modelConfigId": "model-1",
        },
        {},
    )
    bounded_policy = resolve_graph_extraction_policy(
        {
            "enabled": True,
            "defaultDocumentEnabled": True,
            "modelConfigId": "model-1",
            "maxJsonRepairAttempts": 99,
        },
        {},
    )

    assert default_policy["max_json_repair_attempts"] == 0
    assert bounded_policy["max_json_repair_attempts"] == 2


def test_segment_extraction_repairs_malformed_json_with_accounted_usage():
    source = "千智使用 PostgreSQL。"
    valid = json.dumps(
        {
            "candidates": [
                {
                    "subject": "千智",
                    "predicate": "使用",
                    "object": "PostgreSQL",
                    "evidence": "千智使用 PostgreSQL",
                    "confidence": 0.9,
                }
            ]
        },
        ensure_ascii=False,
    )

    class Provider:
        def __init__(self):
            self.calls = 0
            self.messages = []

        async def chat_completion(self, **kwargs):
            self.calls += 1
            self.messages.append(kwargs["messages"])
            return ModelResponse(
                text='{"candidates": [' if self.calls == 1 else valid,
                input_tokens=10 * self.calls,
                output_tokens=5 * self.calls,
                cost_cents=self.calls,
            )

    provider = Provider()
    result = asyncio.run(
        extract_segment_candidates_with_repair(
            provider,
            model="local-test",
            source_text=source,
            max_candidates=4,
            max_output_tokens=256,
            max_json_repair_attempts=1,
        )
    )

    assert result.succeeded is True
    assert result.repaired is True
    assert result.repair_strategy == "llm-json-repair"
    assert result.attempt_count == 2
    assert result.input_tokens == 30
    assert result.output_tokens == 15
    assert result.cost_cents == 3
    assert len(result.candidates) == 1
    assert result.errors and result.errors[0].startswith("parse_error:")
    assert len(result.raw_outputs) == 2
    assert "Repair only the JSON syntax" in provider.messages[1][0]["content"]
    assert "JSON parser error: parse_error:" in provider.messages[1][1]["content"]


def test_segment_extraction_does_not_repair_without_explicit_budget():
    class Provider:
        def __init__(self):
            self.calls = 0

        async def chat_completion(self, **kwargs):
            self.calls += 1
            return ModelResponse(
                text='{"candidates": [',
                input_tokens=7,
                output_tokens=3,
                cost_cents=1,
            )

    provider = Provider()
    result = asyncio.run(
        extract_segment_candidates_with_repair(
            provider,
            model="local-test",
            source_text="A uses B",
            max_candidates=4,
            max_output_tokens=256,
            max_json_repair_attempts=0,
        )
    )

    assert provider.calls == 1
    assert result.succeeded is False
    assert result.attempt_count == 1
    assert result.input_tokens == 7
    assert result.cost_cents == 1


def test_failed_segment_retry_contract_uses_server_recorded_run_only():
    request = GraphExtractionRetryRequest.model_validate({"reason": "repair malformed JSON"})
    service_source = Path("app/services/graph_extraction_service.py").read_text(encoding="utf-8")
    api_source = Path("app/api/v1/knowledge.py").read_text(encoding="utf-8")

    assert request.reason == "repair malformed JSON"
    assert "failed_run.stats" in service_source
    assert "failed_segment_ids" in service_source
    assert "segment_ids=failed_segment_ids" in service_source
    assert '"/{kb_id}/graph/extraction/runs/{run_id}/retry"' in api_source

def test_entity_disambiguation_ranks_equivalence_but_never_auto_merges_semantics():
    entities = [
        {
            "id": "ge-postgres",
            "canonical_name": "PostgreSQL",
            "entity_type": "database",
            "description": "关系数据库与 PgVector 扩展",
            "metadata_json": {"aliases": ["Postgres"]},
            "mention_count": 8,
        },
        {
            "id": "ge-pgvector",
            "canonical_name": "PgVector",
            "entity_type": "extension",
            "description": "PostgreSQL 向量检索扩展",
            "metadata_json": {"aliases": []},
            "mention_count": 5,
        },
        {
            "id": "ge-qianzhi",
            "canonical_name": "千智",
            "entity_type": "product",
            "description": "智能体工作台",
            "metadata_json": {"aliases": []},
            "mention_count": 20,
        },
    ]

    equivalent = rank_entity_disambiguation_candidates(
        "ＰｏｓｔｇｒｅＳＱＬ",
        candidate_type="database",
        evidence_text="千智使用 PostgreSQL 和 PgVector。",
        entities=entities,
    )
    alias_match = rank_entity_disambiguation_candidates(
        "Postgres",
        candidate_type="database",
        evidence_text="Postgres 提供关系数据库能力。",
        entities=entities,
    )

    assert equivalent[0]["entity_id"] == "ge-postgres"
    assert equivalent[0]["safe_auto_merge"] is True
    assert "canonical_equivalent" in equivalent[0]["reasons"]
    assert alias_match[0]["entity_id"] == "ge-postgres"
    assert alias_match[0]["safe_auto_merge"] is False
    assert "confirmed_alias_match" in alias_match[0]["reasons"]
    assert all(item["entity_id"] != "ge-qianzhi" for item in equivalent)


def test_disambiguation_contract_is_read_only_and_scoped():
    response = GraphCandidateDisambiguationResponse.model_validate(
        {
            "candidate_id": "gec-1",
            "subject_suggestions": [
                {
                    "entity_id": "ge-1",
                    "canonical_name": "PostgreSQL",
                    "score": 1,
                    "safe_auto_merge": True,
                }
            ],
            "automatic_merge_performed": False,
        }
    )
    service_source = Path("app/services/graph_extraction_service.py").read_text(encoding="utf-8")
    api_source = Path("app/api/v1/knowledge.py").read_text(encoding="utf-8")

    assert response.automatic_merge_performed is False
    assert response.subject_suggestions[0].safe_auto_merge is True
    assert "GraphEntity.workspace_id == workspace_id" in service_source
    assert "GraphEntity.knowledge_base_id == knowledge_base_id" in service_source
    assert "GraphEntity.enabled.is_(True)" in service_source
    assert '"/{kb_id}/graph/extraction/candidates/{candidate_id}/disambiguation"' in api_source
    assert "Depends(require_workspace_capability(\"knowledge.read\"))" in api_source

def test_deterministic_json_repair_only_restores_known_field_syntax():
    malformed = (
        '[{"subject":"AI Agent 赛道","predicate":"年增长率",'
        '"object">80%","subject_type":"赛道","object_type":"增长率",'
        '"evidence":"年增长率 >80%","confidence":0.9}]'
    )

    repaired = repair_graph_json_syntax(malformed)
    candidates, rejected = parse_llm_graph_candidates(
        repaired,
        source_text="AI Agent 赛道年增长率 >80%。",
        max_candidates=4,
    )

    assert '"object":">80%"' in repaired
    assert len(candidates) == 1
    assert rejected == 0
    assert candidates[0].object == ">80%"
    assert candidates[0].evidence_text == "年增长率 >80%"

def test_deterministic_repair_avoids_a_second_model_call():
    malformed = (
        '[{"subject":"AI Agent 赛道","predicate":"年增长率",'
        '"object">80%","subject_type":"赛道","object_type":"增长率",'
        '"evidence":"年增长率 >80%","confidence":0.9}]'
    )

    class Provider:
        def __init__(self):
            self.calls = 0

        async def chat_completion(self, **kwargs):
            self.calls += 1
            return ModelResponse(
                text=malformed,
                input_tokens=11,
                output_tokens=9,
                cost_cents=2,
            )

    provider = Provider()
    result = asyncio.run(
        extract_segment_candidates_with_repair(
            provider,
            model="local-test",
            source_text="AI Agent 赛道年增长率 >80%。",
            max_candidates=4,
            max_output_tokens=256,
            max_json_repair_attempts=1,
        )
    )

    assert provider.calls == 1
    assert result.succeeded is True
    assert result.repaired is True
    assert result.repair_strategy == "deterministic-json-syntax"
    assert result.attempt_count == 1
    assert result.input_tokens == 11
    assert result.cost_cents == 2

def test_disambiguation_feedback_is_audited_without_automatic_merge():
    request = GraphDisambiguationFeedbackRequest.model_validate(
        {
            "side": "subject",
            "suggestedEntityId": "ge-postgresql",
            "decision": "not_relevant",
            "reason": "同名但语义不一致",
        }
    )
    response = GraphDisambiguationFeedbackResponse.model_validate(
        {
            "run_id": "gbr-feedback",
            "candidate_id": "gec-1",
            "feedback": {
                "suggested_entity_id": "ge-postgresql",
                "decision": "not_relevant",
                "automatic_merge_performed": False,
            },
            "feedback_count": 1,
            "automatic_merge_performed": False,
        }
    )
    service_source = Path("app/services/graph_extraction_service.py").read_text(
        encoding="utf-8"
    )
    api_source = Path("app/api/v1/knowledge.py").read_text(encoding="utf-8")

    assert request.suggested_entity_id == "ge-postgresql"
    assert response.automatic_merge_performed is False
    assert "entity-disambiguation-feedback-v1" in service_source
    assert '"disambiguation_feedback"' in service_source
    assert "GraphEntity.workspace_id == workspace_id" in service_source
    assert "GraphEntity.knowledge_base_id == knowledge_base_id" in service_source
    assert (
        '"/{kb_id}/graph/extraction/candidates/{candidate_id}/disambiguation/feedback"'
        in api_source
    )
    assert 'Depends(require_workspace_capability("knowledge.edit"))' in api_source
    assert "Depends(require_csrf_token)" in api_source


def test_disambiguation_suggestion_can_expose_latest_feedback_without_merging():
    response = GraphCandidateDisambiguationResponse.model_validate(
        {
            "candidate_id": "gec-1",
            "subject_suggestions": [
                {
                    "entity_id": "ge-1",
                    "canonical_name": "PostgreSQL",
                    "score": 0.9,
                    "safe_auto_merge": False,
                    "feedback_decision": "relevant",
                    "feedback_reason": "人工确认简称",
                }
            ],
            "automatic_merge_performed": False,
        }
    )

    suggestion = response.subject_suggestions[0]
    assert suggestion.feedback_decision == "relevant"
    assert suggestion.feedback_reason == "人工确认简称"
    assert suggestion.safe_auto_merge is False
    assert response.automatic_merge_performed is False
