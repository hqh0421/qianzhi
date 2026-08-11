"""Governed LLM candidate extraction and review for Graph RAG."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Any, Callable, Mapping

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.model.openai_provider import create_provider
from app.models.graph import (
    GraphBuildRun,
    GraphDocumentVersion,
    GraphEntity,
    GraphExtractionCandidate,
    GraphFact,
    GraphRelation,
)
from app.models.knowledge import DocumentSegment, KnowledgeBase, KnowledgeDocument
from app.models.model_config import ModelConfig
from app.services.graph_service import (
    _hash_key,
    graph_entity_key,
    merge_entity_alias,
    normalize_graph_name,
)


@dataclass(frozen=True)
class ParsedGraphCandidate:
    subject: str
    predicate: str
    object: str
    subject_type: str
    object_type: str
    evidence_text: str
    confidence: float
    raw_payload: dict[str, Any]


@dataclass(frozen=True)
class SegmentExtractionResult:
    candidates: tuple[ParsedGraphCandidate, ...]
    rejected_count: int
    attempt_count: int
    input_tokens: int
    output_tokens: int
    cost_cents: int
    raw_outputs: tuple[str, ...]
    errors: tuple[str, ...]
    repaired: bool
    repair_strategy: str
    succeeded: bool


def _config_value(config: Mapping[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if key in config:
            return config[key]
    return default


def resolve_graph_extraction_policy(
    knowledge_base_config: Mapping[str, Any] | None,
    document_config: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Resolve deny-by-default knowledge-base and document rollout settings."""
    kb = knowledge_base_config if isinstance(knowledge_base_config, Mapping) else {}
    doc = document_config if isinstance(document_config, Mapping) else {}
    kb_enabled = bool(_config_value(kb, "enabled", default=False))
    default_document_enabled = bool(
        _config_value(kb, "default_document_enabled", "defaultDocumentEnabled", default=False)
    )
    document_override = _config_value(doc, "enabled", default=None)
    document_enabled = (
        bool(document_override) if isinstance(document_override, bool) else default_document_enabled
    )
    model_config_id = str(
        _config_value(doc, "model_config_id", "modelConfigId", default="")
        or _config_value(kb, "model_config_id", "modelConfigId", default="")
    ).strip()

    def bounded(
        doc_keys: tuple[str, str],
        kb_keys: tuple[str, str],
        default: int,
        minimum: int,
        maximum: int,
    ) -> int:
        value = _config_value(doc, *doc_keys, default=0) or _config_value(
            kb, *kb_keys, default=default
        )
        return max(minimum, min(int(value), maximum))

    return {
        "enabled": kb_enabled and document_enabled,
        "kb_enabled": kb_enabled,
        "document_enabled": document_enabled,
        "model_config_id": model_config_id,
        "max_input_tokens": bounded(
            ("max_input_tokens", "maxInputTokens"),
            ("max_input_tokens", "maxInputTokens"),
            4000,
            256,
            8000,
        ),
        "max_output_tokens": bounded(
            ("max_output_tokens", "maxOutputTokens"),
            ("max_output_tokens", "maxOutputTokens"),
            1000,
            128,
            4000,
        ),
        "max_candidates_per_segment": bounded(
            ("max_candidates_per_segment", "maxCandidatesPerSegment"),
            ("max_candidates_per_segment", "maxCandidatesPerSegment"),
            20,
            1,
            50,
        ),
        "max_json_repair_attempts": bounded(
            ("max_json_repair_attempts", "maxJsonRepairAttempts"),
            ("max_json_repair_attempts", "maxJsonRepairAttempts"),
            0,
            0,
            2,
        ),
        "max_segments_per_run": max(
            1,
            min(
                int(_config_value(kb, "max_segments_per_run", "maxSegmentsPerRun", default=100)),
                500,
            ),
        ),
    }


def _extract_json_payload(text: str) -> Any:
    value = (text or "").strip()
    fence = chr(96) * 3
    if value.startswith(fence):
        lines = value.splitlines()[1:]
        if lines and lines[-1].strip() == fence:
            lines = lines[:-1]
        value = "\n".join(lines).strip()
    return json.loads(value)


def parse_llm_graph_candidates(
    text: str,
    *,
    source_text: str,
    max_candidates: int,
) -> tuple[list[ParsedGraphCandidate], int]:
    """Reject malformed, duplicate, or source-free model candidates."""
    payload = _extract_json_payload(text)
    values = payload.get("candidates", []) if isinstance(payload, Mapping) else payload
    if not isinstance(values, list):
        raise ValueError("LLM graph extraction output must contain a candidates array.")

    candidates: list[ParsedGraphCandidate] = []
    rejected = 0
    seen: set[tuple[str, str, str, str]] = set()
    for raw in values[: max(1, min(int(max_candidates), 50))]:
        if not isinstance(raw, Mapping):
            rejected += 1
            continue
        subject = normalize_graph_name(str(raw.get("subject", "")))[:300]
        predicate = normalize_graph_name(str(raw.get("predicate", "")))[:160]
        object_name = normalize_graph_name(str(raw.get("object", "")))[:300]
        evidence = str(raw.get("evidence", raw.get("evidence_text", ""))).strip()
        if not subject or not predicate or not object_name or not evidence or evidence not in source_text:
            rejected += 1
            continue
        key = (graph_entity_key(subject), predicate.casefold(), graph_entity_key(object_name), evidence)
        if key in seen:
            rejected += 1
            continue
        seen.add(key)
        try:
            confidence = max(0.0, min(float(raw.get("confidence", 0.0)), 1.0))
        except (TypeError, ValueError):
            confidence = 0.0
        candidates.append(
            ParsedGraphCandidate(
                subject=subject,
                predicate=predicate,
                object=object_name,
                subject_type=normalize_graph_name(str(raw.get("subject_type", "unknown")))[:80] or "unknown",
                object_type=normalize_graph_name(str(raw.get("object_type", "unknown")))[:80] or "unknown",
                evidence_text=evidence,
                confidence=confidence,
                raw_payload=dict(raw),
            )
        )
    return candidates, rejected


def build_graph_extraction_prompt(content: str, max_candidates: int) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "Extract factual entity relationships from the supplied source. "
                "Return strict JSON with a candidates array. Each item must contain "
                "subject, predicate, object, subject_type, object_type, evidence, and confidence. "
                "Evidence must be an exact contiguous quote from the source. "
                "Do not infer unsupported facts and do not include Markdown."
            ),
        },
        {
            "role": "user",
            "content": f"Maximum candidates: {max_candidates}\nSource:\n{content}",
        },
    ]


_GRAPH_JSON_STRING_FIELDS = (
    "subject",
    "predicate",
    "object",
    "subject_type",
    "object_type",
    "evidence",
    "evidence_text",
)


def repair_graph_json_syntax(text: str) -> str:
    """Conservatively repair missing separators without changing field values."""
    repaired = text or ""
    fields = "|".join(re.escape(field) for field in _GRAPH_JSON_STRING_FIELDS)
    missing_quoted_value = re.compile(
        rf'("(?P<key>{fields})"\s*)(?!:)(?P<value>[^,\}}\]\s"][^"]*)'
        rf'(?P<closing>"(?=\s*[,}}]))'
    )
    repaired = missing_quoted_value.sub(
        lambda match: (
            f'{match.group(1)}:"{match.group("value")}{match.group("closing")}'
        ),
        repaired,
    )
    repaired = re.sub(r'("confidence"\s*)(?=-?\d)', r"\1:", repaired)
    repaired = re.sub(
        rf'("(?P<key>{fields})"\s*)(?=[\{{\[])',
        r"\1:",
        repaired,
    )
    return repaired


def build_graph_json_repair_prompt(
    malformed_output: str,
    max_candidates: int,
    parser_error: str = "",
) -> list[dict[str, str]]:
    """Ask the same model to repair syntax only, without adding facts."""
    bounded_output = (malformed_output or "")[:20000]
    return [
        {
            "role": "system",
            "content": (
                "Repair only the JSON syntax and shape of the supplied graph extraction output. "
                "Return strict JSON with a candidates array and no Markdown. "
                "Do not add, remove, reinterpret, or enrich facts. Preserve every field value "
                "from the supplied output where possible."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Maximum candidates: {max(1, min(int(max_candidates), 50))}\n"
                f"JSON parser error: {parser_error[:500]}\n"
                f"Malformed output:\n{bounded_output}"
            ),
        },
    ]


async def extract_segment_candidates_with_repair(
    provider: Any,
    *,
    model: str,
    source_text: str,
    max_candidates: int,
    max_output_tokens: int,
    max_json_repair_attempts: int,
) -> SegmentExtractionResult:
    """Extract one segment and perform only explicitly budgeted JSON repair calls."""
    raw_outputs: list[str] = []
    errors: list[str] = []
    input_tokens = output_tokens = cost_cents = 0
    invocation_count = 0
    max_repairs = max(0, min(int(max_json_repair_attempts), 2))

    for attempt_index in range(max_repairs + 1):
        messages = (
            build_graph_extraction_prompt(source_text, max_candidates)
            if attempt_index == 0
            else build_graph_json_repair_prompt(
                raw_outputs[-1],
                max_candidates,
                errors[-1] if errors else "",
            )
        )
        invocation_count += 1
        try:
            response = await provider.chat_completion(
                model=model,
                messages=messages,
                temperature=0.0,
                max_tokens=max_output_tokens,
                response_format={"type": "json_object"},
            )
        except Exception as exc:
            errors.append(f"provider_error: {str(exc)[:260]}")
            break

        input_tokens += int(response.input_tokens or 0)
        output_tokens += int(response.output_tokens or 0)
        cost_cents += int(response.cost_cents or 0)
        raw_outputs.append((response.text or "")[:20000])
        try:
            parsed, rejected = parse_llm_graph_candidates(
                response.text,
                source_text=source_text,
                max_candidates=max_candidates,
            )
            return SegmentExtractionResult(
                candidates=tuple(parsed),
                rejected_count=rejected,
                attempt_count=invocation_count,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_cents=cost_cents,
                raw_outputs=tuple(raw_outputs),
                errors=tuple(errors),
                repaired=attempt_index > 0,
                repair_strategy="llm-json-repair" if attempt_index > 0 else "",
                succeeded=True,
            )
        except (json.JSONDecodeError, ValueError) as exc:
            errors.append(f"parse_error: {str(exc)[:260]}")
            if attempt_index == 0 and max_repairs > 0:
                locally_repaired = repair_graph_json_syntax(response.text)
                if locally_repaired != response.text:
                    try:
                        parsed, rejected = parse_llm_graph_candidates(
                            locally_repaired,
                            source_text=source_text,
                            max_candidates=max_candidates,
                        )
                        return SegmentExtractionResult(
                            candidates=tuple(parsed),
                            rejected_count=rejected,
                            attempt_count=invocation_count,
                            input_tokens=input_tokens,
                            output_tokens=output_tokens,
                            cost_cents=cost_cents,
                            raw_outputs=tuple(raw_outputs),
                            errors=tuple(errors),
                            repaired=True,
                            repair_strategy="deterministic-json-syntax",
                            succeeded=True,
                        )
                    except (json.JSONDecodeError, ValueError) as repair_exc:
                        errors.append(
                            f"local_repair_error: {str(repair_exc)[:260]}"
                        )

    return SegmentExtractionResult(
        candidates=(),
        rejected_count=0,
        attempt_count=invocation_count,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_cents=cost_cents,
        raw_outputs=tuple(raw_outputs),
        errors=tuple(errors),
        repaired=False,
        repair_strategy="",
        succeeded=False,
    )


def _graph_text_bigrams(value: str) -> set[str]:
    normalized = "".join(normalize_graph_name(value).casefold().split())
    if not normalized:
        return set()
    if len(normalized) == 1:
        return {normalized}
    return {normalized[index : index + 2] for index in range(len(normalized) - 1)}


def rank_entity_disambiguation_candidates(
    candidate_name: str,
    *,
    candidate_type: str,
    evidence_text: str,
    entities: list[Any],
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Rank scoped entity suggestions without authorizing an automatic semantic merge."""
    normalized_candidate = normalize_graph_name(candidate_name)
    candidate_key = normalized_candidate.casefold()
    candidate_type_key = normalize_graph_name(candidate_type or "unknown").casefold()
    evidence_bigrams = _graph_text_bigrams(evidence_text)
    ranked: list[dict[str, Any]] = []

    for entity in entities[:1000]:
        if isinstance(entity, Mapping):
            entity_id = str(entity.get("id", ""))
            canonical_name = str(entity.get("canonical_name", ""))
            entity_type = str(entity.get("entity_type", "unknown") or "unknown")
            metadata = entity.get("metadata_json") or {}
            description = str(entity.get("description", "") or "")
            mention_count = int(entity.get("mention_count", 0) or 0)
        else:
            entity_id = str(getattr(entity, "id", ""))
            canonical_name = str(getattr(entity, "canonical_name", ""))
            entity_type = str(getattr(entity, "entity_type", "unknown") or "unknown")
            metadata = getattr(entity, "metadata_json", {}) or {}
            description = str(getattr(entity, "description", "") or "")
            mention_count = int(getattr(entity, "mention_count", 0) or 0)
        aliases = [
            normalize_graph_name(str(alias))
            for alias in (metadata.get("aliases") or [])
            if normalize_graph_name(str(alias))
        ]
        canonical_key = normalize_graph_name(canonical_name).casefold()
        alias_keys = {alias.casefold() for alias in aliases}
        type_matches = entity_type.casefold() in {candidate_type_key, "unknown"} or (
            candidate_type_key == "unknown"
        )
        canonical_equivalent = bool(candidate_key and candidate_key == canonical_key)
        alias_equivalent = bool(candidate_key and candidate_key in alias_keys)
        name_similarity = SequenceMatcher(None, candidate_key, canonical_key).ratio()
        context_text = " ".join([canonical_name, description, *aliases])
        context_bigrams = _graph_text_bigrams(context_text)
        context_overlap = (
            len(evidence_bigrams & context_bigrams) / max(1, min(len(evidence_bigrams), len(context_bigrams)))
            if evidence_bigrams and context_bigrams
            else 0.0
        )
        score = 0.65 * name_similarity + 0.25 * context_overlap + 0.10 * float(type_matches)
        reasons: list[str] = []
        if canonical_equivalent:
            score = 1.0 if type_matches else 0.9
            reasons.append("canonical_equivalent")
        elif alias_equivalent:
            score = max(score, 0.95 if type_matches else 0.85)
            reasons.append("confirmed_alias_match")
        else:
            if name_similarity >= 0.6:
                reasons.append("name_similarity")
            if context_overlap >= 0.15:
                reasons.append("evidence_context_overlap")
        if type_matches:
            reasons.append("entity_type_compatible")
        else:
            reasons.append("entity_type_mismatch")
        if score < 0.45:
            continue
        ranked.append(
            {
                "entity_id": entity_id,
                "canonical_name": canonical_name,
                "entity_type": entity_type,
                "aliases": aliases,
                "score": round(min(score, 1.0), 4),
                "reasons": reasons,
                "safe_auto_merge": canonical_equivalent and type_matches,
                "mention_count": mention_count,
            }
        )

    ranked.sort(
        key=lambda item: (
            not item["safe_auto_merge"],
            -float(item["score"]),
            -int(item["mention_count"]),
            str(item["canonical_name"]).casefold(),
            str(item["entity_id"]),
        )
    )
    return ranked[: max(1, min(int(limit), 20))]


def should_merge_review_alias(
    canonical_name: str,
    original_name: str,
    *,
    confirmed: bool = False,
) -> bool:
    """Merge a reviewed raw value as an alias only when explicitly safe."""
    if confirmed:
        return True
    return normalize_graph_name(canonical_name).casefold() == normalize_graph_name(
        original_name
    ).casefold()

class GraphExtractionService:
    """LLM candidate extraction and explicit candidate review."""

    def __init__(self, provider_factory: Callable[..., Any] = create_provider):
        self._provider_factory = provider_factory

    @staticmethod
    def _candidate_to_dict(candidate: GraphExtractionCandidate) -> dict[str, Any]:
        return {
            "candidate_id": candidate.id,
            "build_run_id": candidate.build_run_id,
            "source_document_id": candidate.source_document_id,
            "source_segment_id": candidate.source_segment_id,
            "subject": candidate.subject,
            "predicate": candidate.predicate,
            "object": candidate.object,
            "subject_type": candidate.subject_type,
            "object_type": candidate.object_type,
            "evidence_text": candidate.evidence_text,
            "confidence": candidate.confidence,
            "status": candidate.status,
            "extractor_version": candidate.extractor_version,
            "raw_payload": candidate.raw_payload or {},
            "review_metadata": candidate.review_metadata or {},
            "reviewed_by": candidate.reviewed_by,
            "reviewed_at": candidate.reviewed_at,
            "accepted_fact_id": candidate.accepted_fact_id,
            "created_at": candidate.created_at,
            "updated_at": candidate.updated_at,
        }

    async def extract_candidates(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        document_ids: list[str],
        actor_id: str,
        segment_ids: set[str] | None = None,
        retry_of_run_id: str | None = None,
        retry_reason: str = "",
    ) -> dict[str, Any]:
        await session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(
                f"graph-extract:{workspace_id}:{knowledge_base_id}", 0
            )))
        )
        knowledge_base = await session.scalar(
            select(KnowledgeBase).where(
                KnowledgeBase.id == knowledge_base_id,
                KnowledgeBase.workspace_id == workspace_id,
                KnowledgeBase.enabled.is_(True),
            )
        )
        if knowledge_base is None:
            raise ValueError("Knowledge base not found in the current workspace.")

        requested = {str(item).strip() for item in document_ids if str(item).strip()}
        document_query = select(KnowledgeDocument).where(
            KnowledgeDocument.workspace_id == workspace_id,
            KnowledgeDocument.knowledge_base_id == knowledge_base_id,
            KnowledgeDocument.enabled.is_(True),
        )
        if requested:
            document_query = document_query.where(KnowledgeDocument.id.in_(requested))
        documents = list((await session.scalars(document_query)).all())
        found = {document.id for document in documents}
        if requested and found != requested:
            raise ValueError("One or more extraction documents are unavailable in the current scope.")

        policies = {
            document.id: resolve_graph_extraction_policy(
                knowledge_base.graph_extraction_config,
                document.graph_extraction_config,
            )
            for document in documents
        }
        eligible = [document for document in documents if policies[document.id]["enabled"]]
        skipped = sorted(found - {document.id for document in eligible})
        if not eligible:
            raise ValueError("LLM graph extraction is not enabled for any selected document.")
        if any(not policies[document.id]["model_config_id"] for document in eligible):
            raise ValueError("Every enabled extraction document must resolve an LLM modelConfigId.")

        model_ids = {policies[document.id]["model_config_id"] for document in eligible}
        model_configs = {
            str(config.id): config
            for config in (
                await session.scalars(
                    select(ModelConfig).where(
                        ModelConfig.workspace_id == workspace_id,
                        ModelConfig.model_type == "llm",
                        ModelConfig.enabled.is_(True),
                        ModelConfig.id.in_(model_ids),
                    )
                )
            ).all()
        }
        if set(model_configs) != model_ids:
            raise ValueError("One or more configured LLM models are unavailable in the current workspace.")
        if any(
            config.provider_id == "mock" or not config.api_key.strip()
            for config in model_configs.values()
        ):
            raise ValueError("Graph extraction requires a configured non-mock LLM credential.")

        run_id = f"gbr_{uuid.uuid4().hex}"
        run = GraphBuildRun(
            id=run_id,
            workspace_id=workspace_id,
            knowledge_base_id=knowledge_base_id,
            extractor_version="llm-candidate-v1",
            status="running",
            source_document_ids=sorted(document.id for document in eligible),
            stats={
                "actor_id": actor_id,
                "skipped_document_ids": skipped,
                "retry_of_run_id": retry_of_run_id,
                "retry_reason": retry_reason.strip(),
            },
        )
        session.add(run)
        await session.flush()

        providers: dict[str, Any] = {}
        candidate_count = rejected_count = input_tokens = output_tokens = cost_cents = 0
        repair_attempt_count = repaired_segment_count = 0
        failed_segments: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        observed_segment_ids: set[str] = set()
        try:
            for document in eligible:
                policy = policies[document.id]
                config = model_configs[policy["model_config_id"]]
                provider = providers.get(str(config.id))
                if provider is None:
                    provider = self._provider_factory(
                        config.provider_id,
                        config.base_url,
                        config.api_key,
                        is_full_url=getattr(config, "is_full_url", False),
                    )
                    providers[str(config.id)] = provider
                segment_query = select(DocumentSegment).where(
                    DocumentSegment.workspace_id == workspace_id,
                    DocumentSegment.knowledge_base_id == knowledge_base_id,
                    DocumentSegment.document_id == document.id,
                    DocumentSegment.enabled.is_(True),
                )
                if segment_ids is not None:
                    segment_query = segment_query.where(DocumentSegment.id.in_(segment_ids))
                segments = list(
                    (
                        await session.scalars(
                            segment_query
                            .order_by(DocumentSegment.position, DocumentSegment.id)
                            .limit(policy["max_segments_per_run"])
                        )
                    ).all()
                )
                for segment in segments:
                    observed_segment_ids.add(segment.id)
                    source = (segment.content or "")[: policy["max_input_tokens"] * 4]
                    extraction = await extract_segment_candidates_with_repair(
                        provider,
                        model=config.model,
                        source_text=source,
                        max_candidates=policy["max_candidates_per_segment"],
                        max_output_tokens=policy["max_output_tokens"],
                        max_json_repair_attempts=policy["max_json_repair_attempts"],
                    )
                    input_tokens += extraction.input_tokens
                    output_tokens += extraction.output_tokens
                    cost_cents += extraction.cost_cents
                    rejected_count += extraction.rejected_count
                    repair_attempt_count += max(0, extraction.attempt_count - 1)
                    repaired_segment_count += int(extraction.repaired)
                    if not extraction.succeeded:
                        failed_segments.append(
                            {
                                "segment_id": segment.id,
                                "document_id": document.id,
                                "error": (
                                    extraction.errors[-1]
                                    if extraction.errors
                                    else "LLM extraction returned no parseable output."
                                ),
                                "errors": list(extraction.errors),
                                "raw_outputs": list(extraction.raw_outputs),
                                "attempt_count": extraction.attempt_count,
                                "retryable": bool(extraction.raw_outputs),
                            }
                        )
                        continue
                    for item in extraction.candidates:
                        candidate_key = _hash_key(
                            segment.id,
                            item.subject,
                            item.predicate,
                            item.object,
                            item.evidence_text,
                        )
                        if candidate_key in seen_keys:
                            rejected_count += 1
                            continue
                        seen_keys.add(candidate_key)
                        session.add(
                            GraphExtractionCandidate(
                                id=f"gec_{uuid.uuid4().hex}",
                                workspace_id=workspace_id,
                                knowledge_base_id=knowledge_base_id,
                                build_run_id=run_id,
                                candidate_key=candidate_key,
                                source_document_id=document.id,
                                source_segment_id=segment.id,
                                subject=item.subject,
                                predicate=item.predicate,
                                object=item.object,
                                subject_type=item.subject_type,
                                object_type=item.object_type,
                                evidence_text=item.evidence_text,
                                confidence=item.confidence,
                                status="pending",
                                extractor_version=(
                                    f"llm-candidate-v1:{config.provider_id}/{config.model}"
                                )[:100],
                                raw_payload={
                                    "candidate": item.raw_payload,
                                    "model_config_id": str(config.id),
                                    "provider_id": config.provider_id,
                                    "model": config.model,
                                    "extraction_attempts": {
                                        "attempt_count": extraction.attempt_count,
                                        "repaired": extraction.repaired,
                                        "repair_strategy": extraction.repair_strategy,
                                        "errors": list(extraction.errors),
                                        "raw_outputs": list(extraction.raw_outputs),
                                    },
                                },
                            )
                        )
                        candidate_count += 1
            if segment_ids is not None:
                for missing_segment_id in sorted(segment_ids - observed_segment_ids):
                    failed_segments.append(
                        {
                            "segment_id": missing_segment_id,
                            "document_id": "",
                            "error": "Retry source segment is unavailable in the current scope.",
                            "errors": ["source_unavailable"],
                            "attempt_count": 0,
                            "retryable": False,
                        }
                    )
            run.status = "failed" if failed_segments and candidate_count == 0 else "completed"
            run.error_message = (
                "All selected segments failed LLM extraction."
                if run.status == "failed"
                else ""
            )
            run.stats = {
                "action": "llm_candidate_extraction",
                "actor_id": actor_id,
                "candidate_count": candidate_count,
                "rejected_output_count": rejected_count,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": input_tokens + output_tokens,
                "cost_cents": cost_cents,
                "failed_segment_count": len(failed_segments),
                "failed_segments": failed_segments[:50],
                "repair_attempt_count": repair_attempt_count,
                "repaired_segment_count": repaired_segment_count,
                "retry_of_run_id": retry_of_run_id,
                "retry_reason": retry_reason.strip(),
                "skipped_document_ids": skipped,
                "auto_materialized_facts": 0,
            }
            await session.flush()
        finally:
            for provider in providers.values():
                http_client = getattr(provider, "http_client", None)
                if http_client is not None:
                    try:
                        await http_client.aclose()
                    except Exception:
                        pass

        return {"run_id": run_id, "status": run.status, **run.stats}

    async def retry_failed_segments(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        failed_run_id: str,
        actor_id: str,
        reason: str,
    ) -> dict[str, Any]:
        """Replay only server-recorded failed segments after scope revalidation."""
        failed_run = await session.scalar(
            select(GraphBuildRun).where(
                GraphBuildRun.id == failed_run_id,
                GraphBuildRun.workspace_id == workspace_id,
                GraphBuildRun.knowledge_base_id == knowledge_base_id,
            )
        )
        if failed_run is None:
            raise ValueError("Graph extraction run not found in the current scope.")
        if not str(failed_run.extractor_version or "").startswith("llm-candidate-v1"):
            raise ValueError("Only LLM candidate extraction runs can be retried.")

        failed_entries = (failed_run.stats or {}).get("failed_segments") or []
        failed_segment_ids = {
            str(item.get("segment_id", "")).strip()
            for item in failed_entries
            if isinstance(item, Mapping) and str(item.get("segment_id", "")).strip()
        }
        if not failed_segment_ids:
            raise ValueError("The selected extraction run has no failed segments to retry.")
        return await self.extract_candidates(
            session,
            workspace_id=workspace_id,
            knowledge_base_id=knowledge_base_id,
            document_ids=list(failed_run.source_document_ids or []),
            actor_id=actor_id,
            segment_ids=failed_segment_ids,
            retry_of_run_id=failed_run.id,
            retry_reason=reason,
        )

    async def list_candidates(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        status: str | None,
        document_id: str | None,
        limit: int,
    ) -> dict[str, Any]:
        filters = [
            GraphExtractionCandidate.workspace_id == workspace_id,
            GraphExtractionCandidate.knowledge_base_id == knowledge_base_id,
        ]
        if status:
            filters.append(GraphExtractionCandidate.status == status)
        if document_id:
            filters.append(GraphExtractionCandidate.source_document_id == document_id)
        total = int(
            await session.scalar(
                select(func.count(GraphExtractionCandidate.id)).where(*filters)
            )
            or 0
        )
        candidates = list(
            (
                await session.scalars(
                    select(GraphExtractionCandidate)
                    .where(*filters)
                    .order_by(GraphExtractionCandidate.created_at.desc())
                    .limit(max(1, min(int(limit), 500)))
                )
            ).all()
        )
        return {
            "candidates": [self._candidate_to_dict(item) for item in candidates],
            "total": total,
        }

    async def suggest_candidate_entities(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        candidate_id: str,
        limit: int,
    ) -> dict[str, Any]:
        """Return bounded, read-only entity suggestions in the candidate scope."""
        candidate = await session.scalar(
            select(GraphExtractionCandidate).where(
                GraphExtractionCandidate.id == candidate_id,
                GraphExtractionCandidate.workspace_id == workspace_id,
                GraphExtractionCandidate.knowledge_base_id == knowledge_base_id,
            )
        )
        if candidate is None:
            raise ValueError("Graph extraction candidate not found in the current scope.")
        entities = list(
            (
                await session.scalars(
                    select(GraphEntity)
                    .where(
                        GraphEntity.workspace_id == workspace_id,
                        GraphEntity.knowledge_base_id == knowledge_base_id,
                        GraphEntity.enabled.is_(True),
                    )
                    .order_by(
                        GraphEntity.mention_count.desc(),
                        GraphEntity.canonical_name,
                        GraphEntity.id,
                    )
                    .limit(1000)
                )
            ).all()
        )
        suggestion_limit = max(1, min(int(limit), 20))
        feedback_history = list(
            (candidate.review_metadata or {}).get("disambiguation_feedback") or []
        )

        def annotate_feedback(
            suggestions: list[dict[str, Any]],
            side: str,
        ) -> list[dict[str, Any]]:
            latest_by_entity: dict[str, Mapping[str, Any]] = {}
            for feedback in reversed(feedback_history):
                if not isinstance(feedback, Mapping) or feedback.get("side") != side:
                    continue
                entity_id = str(feedback.get("suggested_entity_id") or "")
                if entity_id and entity_id not in latest_by_entity:
                    latest_by_entity[entity_id] = feedback
            annotated: list[dict[str, Any]] = []
            for suggestion in suggestions:
                feedback = latest_by_entity.get(str(suggestion.get("entity_id") or ""))
                annotated.append(
                    {
                        **suggestion,
                        "feedback_decision": (
                            str(feedback.get("decision")) if feedback else None
                        ),
                        "feedback_reason": (
                            str(feedback.get("reason") or "") if feedback else ""
                        ),
                    }
                )
            return annotated

        subject_suggestions = rank_entity_disambiguation_candidates(
            candidate.subject,
            candidate_type=candidate.subject_type,
            evidence_text=candidate.evidence_text,
            entities=entities,
            limit=suggestion_limit,
        )
        object_suggestions = rank_entity_disambiguation_candidates(
            candidate.object,
            candidate_type=candidate.object_type,
            evidence_text=candidate.evidence_text,
            entities=entities,
            limit=suggestion_limit,
        )
        return {
            "candidate_id": candidate.id,
            "subject_suggestions": annotate_feedback(
                subject_suggestions,
                "subject",
            ),
            "object_suggestions": annotate_feedback(
                object_suggestions,
                "object",
            ),
            "automatic_merge_performed": False,
        }

    async def record_disambiguation_feedback(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        candidate_id: str,
        side: str,
        suggested_entity_id: str,
        decision: str,
        reason: str,
        actor_id: str,
    ) -> dict[str, Any]:
        """Audit human suggestion feedback without changing aliases or facts."""
        if side not in {"subject", "object"}:
            raise ValueError("Disambiguation feedback side must be subject or object.")
        if decision not in {"relevant", "not_relevant", "unsure"}:
            raise ValueError(
                "Disambiguation feedback decision must be relevant, not_relevant, or unsure."
            )
        candidate = await session.scalar(
            select(GraphExtractionCandidate)
            .where(
                GraphExtractionCandidate.id == candidate_id,
                GraphExtractionCandidate.workspace_id == workspace_id,
                GraphExtractionCandidate.knowledge_base_id == knowledge_base_id,
            )
            .with_for_update()
        )
        if candidate is None:
            raise ValueError("Graph extraction candidate not found in the current scope.")
        entity = await session.scalar(
            select(GraphEntity).where(
                GraphEntity.id == suggested_entity_id,
                GraphEntity.workspace_id == workspace_id,
                GraphEntity.knowledge_base_id == knowledge_base_id,
                GraphEntity.enabled.is_(True),
            )
        )
        if entity is None:
            raise ValueError("Suggested graph entity not found in the current scope.")

        now = datetime.now(timezone.utc)
        run_id = f"gbr_{uuid.uuid4().hex}"
        feedback = {
            "feedback_id": f"gdf_{uuid.uuid4().hex}",
            "candidate_id": candidate.id,
            "side": side,
            "candidate_value": (
                candidate.subject if side == "subject" else candidate.object
            ),
            "suggested_entity_id": entity.id,
            "suggested_canonical_name": entity.canonical_name,
            "suggested_entity_type": entity.entity_type,
            "decision": decision,
            "reason": reason.strip(),
            "actor_id": actor_id,
            "recorded_at": now.isoformat(),
            "automatic_merge_performed": False,
        }
        metadata = dict(candidate.review_metadata or {})
        feedback_history = [
            item
            for item in (metadata.get("disambiguation_feedback") or [])
            if isinstance(item, Mapping)
        ]
        feedback_history.append(feedback)
        metadata["disambiguation_feedback"] = feedback_history[-50:]
        candidate.review_metadata = metadata
        session.add(
            GraphBuildRun(
                id=run_id,
                workspace_id=workspace_id,
                knowledge_base_id=knowledge_base_id,
                extractor_version="entity-disambiguation-feedback-v1",
                status="completed",
                source_document_ids=[candidate.source_document_id],
                stats={
                    "action": "entity_disambiguation_feedback",
                    **feedback,
                },
            )
        )
        await session.flush()
        await session.refresh(candidate)
        return {
            "run_id": run_id,
            "candidate_id": candidate.id,
            "feedback": feedback,
            "feedback_count": len(metadata["disambiguation_feedback"]),
            "automatic_merge_performed": False,
        }

    async def review_candidate(
        self,
        session: AsyncSession,
        *,
        workspace_id: str,
        knowledge_base_id: str,
        candidate_id: str,
        action: str,
        actor_id: str,
        reason: str,
        canonical_subject: str | None,
        canonical_predicate: str | None,
        canonical_object: str | None,
        confirm_subject_alias: bool = False,
        confirm_object_alias: bool = False,
    ) -> dict[str, Any]:
        await session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(
                f"graph-build:{workspace_id}:{knowledge_base_id}", 0
            )))
        )
        candidate = await session.scalar(
            select(GraphExtractionCandidate)
            .where(
                GraphExtractionCandidate.id == candidate_id,
                GraphExtractionCandidate.workspace_id == workspace_id,
                GraphExtractionCandidate.knowledge_base_id == knowledge_base_id,
            )
            .with_for_update()
        )
        if candidate is None:
            raise ValueError("Graph extraction candidate not found in the current scope.")
        if candidate.status != "pending":
            raise ValueError("Only pending graph extraction candidates can be reviewed.")
        if action not in {"accept", "reject"}:
            raise ValueError("Review action must be accept or reject.")

        now = datetime.now(timezone.utc)
        review_run_id = f"gbr_{uuid.uuid4().hex}"
        review_stats: dict[str, Any] = {
            "action": f"candidate_{action}",
            "candidate_id": candidate.id,
            "actor_id": actor_id,
            "reason": reason.strip(),
        }
        review_run = GraphBuildRun(
            id=review_run_id,
            workspace_id=workspace_id,
            knowledge_base_id=knowledge_base_id,
            extractor_version="candidate-review-v1",
            status="completed",
            source_document_ids=[candidate.source_document_id],
            stats=review_stats,
        )
        session.add(review_run)

        accepted_fact_id: str | None = None
        if action == "accept":
            source_segment = await session.scalar(
                select(DocumentSegment).where(
                    DocumentSegment.id == candidate.source_segment_id,
                    DocumentSegment.document_id == candidate.source_document_id,
                    DocumentSegment.workspace_id == workspace_id,
                    DocumentSegment.knowledge_base_id == knowledge_base_id,
                    DocumentSegment.enabled.is_(True),
                )
            )
            source_document = await session.scalar(
                select(KnowledgeDocument.id).where(
                    KnowledgeDocument.id == candidate.source_document_id,
                    KnowledgeDocument.workspace_id == workspace_id,
                    KnowledgeDocument.knowledge_base_id == knowledge_base_id,
                    KnowledgeDocument.enabled.is_(True),
                )
            )
            if source_segment is None or source_document is None:
                raise ValueError("Candidate source is no longer available for acceptance.")
            if candidate.evidence_text not in (source_segment.content or ""):
                raise ValueError("Candidate evidence is no longer present in the source segment.")

            subject_name = normalize_graph_name(canonical_subject or candidate.subject)
            predicate = normalize_graph_name(canonical_predicate or candidate.predicate)
            object_name = normalize_graph_name(canonical_object or candidate.object)
            if not subject_name or not predicate or not object_name:
                raise ValueError("Reviewed subject, predicate, and object must be non-empty.")

            async def get_entity(
                name: str,
                entity_type: str,
                original_name: str,
                *,
                alias_confirmed: bool,
            ) -> GraphEntity:
                entity = await session.scalar(
                    select(GraphEntity).where(
                        GraphEntity.workspace_id == workspace_id,
                        GraphEntity.knowledge_base_id == knowledge_base_id,
                        func.lower(GraphEntity.canonical_name) == name.lower(),
                        GraphEntity.entity_type == (entity_type or "unknown"),
                    )
                )
                if entity is None:
                    entity = GraphEntity(
                        id=f"ge_{uuid.uuid4().hex}",
                        workspace_id=workspace_id,
                        knowledge_base_id=knowledge_base_id,
                        canonical_name=name,
                        entity_type=entity_type or "unknown",
                        mention_count=0,
                        metadata_json={"source": "llm-reviewed-candidate", "aliases": []},
                    )
                    session.add(entity)
                    await session.flush()
                if should_merge_review_alias(
                    entity.canonical_name,
                    original_name,
                    confirmed=alias_confirmed,
                ):
                    entity.metadata_json = merge_entity_alias(
                        entity.metadata_json,
                        entity.canonical_name,
                        original_name,
                    )
                entity.enabled = True
                entity.mention_count += 1
                return entity

            subject_entity = await get_entity(
                subject_name,
                candidate.subject_type,
                candidate.subject,
                alias_confirmed=confirm_subject_alias,
            )
            object_entity = await get_entity(
                object_name,
                candidate.object_type,
                candidate.object,
                alias_confirmed=confirm_object_alias,
            )
            relation_key = _hash_key(
                workspace_id,
                knowledge_base_id,
                subject_name,
                predicate,
                object_name,
            )
            relation = await session.scalar(
                select(GraphRelation).where(
                    GraphRelation.workspace_id == workspace_id,
                    GraphRelation.knowledge_base_id == knowledge_base_id,
                    GraphRelation.relation_key == relation_key,
                )
            )
            if relation is None:
                relation = GraphRelation(
                    id=f"gr_{uuid.uuid4().hex}",
                    workspace_id=workspace_id,
                    knowledge_base_id=knowledge_base_id,
                    relation_key=relation_key,
                    subject_entity_id=subject_entity.id,
                    predicate=predicate,
                    object_entity_id=object_entity.id,
                    confidence=candidate.confidence,
                    metadata_json={
                        "source": "llm-reviewed-candidate",
                        "candidate_ids": [candidate.id],
                    },
                )
                session.add(relation)
                await session.flush()
            else:
                relation_metadata = dict(relation.metadata_json or {})
                candidate_ids = list(relation_metadata.get("candidate_ids") or [])
                if candidate.id not in candidate_ids:
                    candidate_ids.append(candidate.id)
                relation_metadata["candidate_ids"] = candidate_ids[-100:]
                relation.metadata_json = relation_metadata
                relation.enabled = True

            version = await session.scalar(
                select(GraphDocumentVersion)
                .where(
                    GraphDocumentVersion.workspace_id == workspace_id,
                    GraphDocumentVersion.knowledge_base_id == knowledge_base_id,
                    GraphDocumentVersion.document_id == candidate.source_document_id,
                    GraphDocumentVersion.status == "active",
                )
                .with_for_update()
            )
            if version is None:
                max_version = int(
                    await session.scalar(
                        select(
                            func.coalesce(
                                func.max(GraphDocumentVersion.version_number), 0
                            )
                        ).where(
                            GraphDocumentVersion.workspace_id == workspace_id,
                            GraphDocumentVersion.knowledge_base_id == knowledge_base_id,
                            GraphDocumentVersion.document_id == candidate.source_document_id,
                        )
                    )
                    or 0
                )
                version = GraphDocumentVersion(
                    id=f"gdv_{uuid.uuid4().hex}",
                    workspace_id=workspace_id,
                    knowledge_base_id=knowledge_base_id,
                    document_id=candidate.source_document_id,
                    build_run_id=review_run_id,
                    version_number=max_version + 1,
                    status="active",
                    activated_at=now,
                    metadata_json={"source": "llm-reviewed-candidate"},
                )
                session.add(version)
                await session.flush()

            fact_key = _hash_key(
                relation_key,
                candidate.source_segment_id,
                candidate.evidence_text,
                version.id,
            )
            fact = await session.scalar(
                select(GraphFact).where(
                    GraphFact.workspace_id == workspace_id,
                    GraphFact.knowledge_base_id == knowledge_base_id,
                    GraphFact.fact_key == fact_key,
                )
            )
            if fact is None:
                fact = GraphFact(
                    id=f"gf_{uuid.uuid4().hex}",
                    workspace_id=workspace_id,
                    knowledge_base_id=knowledge_base_id,
                    relation_id=relation.id,
                    document_version_id=version.id,
                    build_run_id=review_run_id,
                    fact_key=fact_key,
                    source_document_id=candidate.source_document_id,
                    source_segment_id=candidate.source_segment_id,
                    evidence_text=candidate.evidence_text,
                    metadata_json={
                        "source": "llm-reviewed-candidate",
                        "candidate_id": candidate.id,
                        "original_subject": candidate.subject,
                        "original_predicate": candidate.predicate,
                        "original_object": candidate.object,
                        "reviewed_by": actor_id,
                    },
                    enabled=True,
                )
                session.add(fact)
                await session.flush()
            accepted_fact_id = fact.id
            version.fact_count = int(
                await session.scalar(
                    select(func.count(GraphFact.id)).where(
                        GraphFact.document_version_id == version.id
                    )
                )
                or 0
            )
            conflicting_fact_count = int(
                await session.scalar(
                    select(func.count(GraphFact.id))
                    .join(GraphRelation, GraphFact.relation_id == GraphRelation.id)
                    .where(
                        GraphFact.workspace_id == workspace_id,
                        GraphFact.knowledge_base_id == knowledge_base_id,
                        GraphFact.enabled.is_(True),
                        GraphRelation.subject_entity_id == subject_entity.id,
                        GraphRelation.predicate == predicate,
                        GraphRelation.object_entity_id != object_entity.id,
                    )
                )
                or 0
            )
            review_stats.update(
                {
                    "accepted_fact_id": accepted_fact_id,
                    "canonical_subject": subject_name,
                    "canonical_predicate": predicate,
                    "canonical_object": object_name,
                    "conflicting_fact_count": conflicting_fact_count,
                }
            )

        candidate.status = "accepted" if action == "accept" else "rejected"
        candidate.reviewed_by = actor_id
        candidate.reviewed_at = now
        candidate.accepted_fact_id = accepted_fact_id
        candidate.review_metadata = {
            **dict(candidate.review_metadata or {}),
            "action": action,
            "reason": reason.strip(),
            "actor_id": actor_id,
            "review_run_id": review_run_id,
            "canonical_subject": canonical_subject or candidate.subject,
            "canonical_predicate": canonical_predicate or candidate.predicate,
            "canonical_object": canonical_object or candidate.object,
            "subject_alias_confirmed": confirm_subject_alias,
            "object_alias_confirmed": confirm_object_alias,
            "reviewed_at": now.isoformat(),
            "conflicting_fact_count": review_stats.get("conflicting_fact_count", 0),
        }
        review_run.stats = review_stats
        await session.flush()
        await session.refresh(candidate)
        return {
            "run_id": review_run_id,
            "candidate": self._candidate_to_dict(candidate),
            "accepted_fact_id": accepted_fact_id,
            "conflicting_fact_count": review_stats.get("conflicting_fact_count", 0),
        }
