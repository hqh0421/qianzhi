"""Deterministic offline metrics for Graph RAG retrieval outputs.

The evaluator intentionally scores retrieval evidence, not generated answer prose.
This makes it usable before an LLM answer benchmark is available.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import argparse
import json
from pathlib import Path
from typing import Any


def _retrieval_config(result: Mapping[str, Any]) -> Mapping[str, Any]:
    config = result.get("retrieval_config")
    return config if isinstance(config, Mapping) else {}


def _configured_segments(result: Mapping[str, Any], key: str) -> set[str]:
    values = _retrieval_config(result).get(key, [])
    if not isinstance(values, (list, tuple, set)):
        return set()
    return {str(item) for item in values if str(item).strip()}


def _vector_source_segments(result: Mapping[str, Any]) -> set[str]:
    segments = _configured_segments(result, "vector_source_segment_ids")
    for item in result.get("hit_results", []):
        if isinstance(item, Mapping) and item.get("segment_id"):
            segments.add(str(item["segment_id"]))
    for item in result.get("results", []):
        if not isinstance(item, Mapping):
            continue
        metadata = item.get("metadata")
        metadata = metadata if isinstance(metadata, Mapping) else {}
        segment_id = item.get("segment_id") or metadata.get("segment_id") or metadata.get("vector_id")
        if segment_id:
            segments.add(str(segment_id))
    return segments


def _citation_source_segments(result: Mapping[str, Any]) -> set[str]:
    segments = _configured_segments(result, "citation_source_segment_ids")
    for item in result.get("citations", []):
        if isinstance(item, Mapping):
            segment_id = item.get("segment_id") or item.get("source_segment_id")
            if segment_id:
                segments.add(str(segment_id))
    return segments


def _graph_source_segments(result: Mapping[str, Any]) -> set[str]:
    segments = _configured_segments(result, "graph_source_segment_ids")
    for item in result.get("graph_results", []):
        if isinstance(item, Mapping) and item.get("source_segment_id"):
            segments.add(str(item["source_segment_id"]))
    return segments


def _source_segments(result: Mapping[str, Any]) -> set[str]:
    return _vector_source_segments(result) | _citation_source_segments(result) | _graph_source_segments(result)


def vector_recall_at_k(expected_segments: Iterable[str], result: Mapping[str, Any]) -> float:
    expected = {str(item) for item in expected_segments}
    if not expected:
        return 1.0
    return len(expected & _vector_source_segments(result)) / len(expected)


def recall_at_k(expected_segments: Iterable[str], result: Mapping[str, Any]) -> float:
    expected = {str(item) for item in expected_segments}
    if not expected:
        return 1.0
    return len(expected & _source_segments(result)) / len(expected)


def citation_coverage(expected_segments: Iterable[str], result: Mapping[str, Any]) -> float:
    expected = {str(item) for item in expected_segments}
    if not expected:
        return 1.0
    return len(expected & _citation_source_segments(result)) / len(expected)


def graph_added_source_count(result: Mapping[str, Any]) -> int:
    return len(_source_segments(result) - _vector_source_segments(result))


def relation_fact_accuracy(expected_subjects: Iterable[str], result: Mapping[str, Any]) -> float:
    expected = {str(item).strip().lower() for item in expected_subjects if str(item).strip()}
    if not expected:
        return 1.0
    observed = {
        str(item.get(field, "")).strip().lower()
        for item in result.get("graph_results", [])
        for field in ("subject", "object")
        if item.get(field)
    }
    return len(expected & observed) / len(expected)


def _relation_key(item: Any) -> tuple[str, str, str] | None:
    if isinstance(item, Mapping):
        values = (item.get("subject"), item.get("predicate"), item.get("object"))
    elif isinstance(item, (list, tuple)) and len(item) >= 3:
        values = item[:3]
    else:
        return None
    normalized = tuple(str(value or "").strip().lower() for value in values)
    return normalized if all(normalized) else None


def relation_triple_accuracy(expected_relations: Iterable[Any], result: Mapping[str, Any]) -> float:
    """Score exact subject/predicate/object evidence when labels are available."""
    expected = {key for item in expected_relations if (key := _relation_key(item))}
    if not expected:
        return 1.0
    observed = {key for item in result.get("graph_results", []) if (key := _relation_key(item))}
    return len(expected & observed) / len(expected)


def _observed_number(result: Mapping[str, Any], *keys: str) -> float | None:
    config = _retrieval_config(result)
    usage = result.get("usage")
    usage = usage if isinstance(usage, Mapping) else {}
    for source in (result, config, usage):
        for key in keys:
            value = source.get(key)
            if isinstance(value, (int, float)):
                return float(value)
    return None


def _observed_bool(result: Mapping[str, Any], *keys: str) -> bool:
    config = _retrieval_config(result)
    for source in (result, config):
        for key in keys:
            value = source.get(key)
            if isinstance(value, bool):
                return value
    return False


def _observed_route(result: Mapping[str, Any]) -> str:
    config = _retrieval_config(result)
    return str(
        result.get("route")
        or result.get("retrieval_route")
        or config.get("graph_route")
        or config.get("retrieval_route")
        or ""
    )


def evaluate_case(case: Mapping[str, Any], result: Mapping[str, Any]) -> dict[str, Any]:
    expected_segments = case.get("expected_source_segments", [])
    expected_segment_count = len({str(item) for item in expected_segments})
    hybrid_recall = recall_at_k(expected_segments, result)
    vector_recall = vector_recall_at_k(expected_segments, result)
    observed_route = _observed_route(result)
    scored = {
        "id": case.get("id", ""),
        "route_correct": observed_route == case.get("expected_route"),
        "expected_segment_count": expected_segment_count,
        "recall_at_k": hybrid_recall,
        "hybrid_recall_at_k": hybrid_recall,
        "vector_recall_at_k": vector_recall,
        "retrieval_recall_lift": round(hybrid_recall - vector_recall, 4),
        "graph_added_source_count": graph_added_source_count(result),
        "citation_coverage": citation_coverage(expected_segments, result),
        "relation_fact_accuracy": relation_fact_accuracy(case.get("expected_subjects", []), result),
        "relation_triple_accuracy": relation_triple_accuracy(case.get("expected_relations", []), result),
        "graph_attempted": observed_route == "graph_relation",
        "graph_timed_out": _observed_bool(result, "graph_timed_out", "timed_out"),
        "context_truncated": _observed_bool(result, "context_truncated", "graph_context_truncated"),
    }
    observed_metrics = {
        "latency_ms": _observed_number(result, "latency_ms", "latencyMs"),
        "token_count": _observed_number(result, "token_count", "total_tokens", "totalTokens"),
        "graph_latency_ms": _observed_number(result, "graph_latency_ms", "graphLatencyMs"),
        "context_token_estimate": _observed_number(
            result,
            "context_token_estimate",
            "contextTokenEstimate",
            "graph_context_token_estimate",
        ),
    }
    scored.update({key: value for key, value in observed_metrics.items() if value is not None})
    return scored


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, round((len(ordered) - 1) * percentile))
    return round(ordered[index], 2)


def evaluate_dataset(
    cases: Iterable[Mapping[str, Any]],
    results: Mapping[str, Mapping[str, Any]] | Iterable[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate deterministic retrieval metrics for a labeled evaluation set.

    ``results`` may be keyed by case id or supplied in the same order as ``cases``.
    Missing results are reported instead of silently receiving a zero score.
    """
    case_items = list(cases)
    if isinstance(results, Mapping):
        result_by_id = {str(key): value for key, value in results.items()}
    else:
        result_by_id = {
            str(case.get("id", index)): result
            for index, (case, result) in enumerate(zip(case_items, results, strict=False))
        }

    scored: list[dict[str, Any]] = []
    missing_ids: list[str] = []
    for index, case in enumerate(case_items):
        case_id = str(case.get("id", index))
        result = result_by_id.get(case_id)
        if result is None:
            missing_ids.append(case_id)
            continue
        scored.append(evaluate_case(case, result))

    count = len(scored)

    def mean(items: list[dict[str, Any]], field: str) -> float:
        if not items:
            return 0.0
        return round(sum(float(item[field]) for item in items) / len(items), 4)

    evidence_cases = [item for item in scored if item["expected_segment_count"] > 0]
    graph_attempts = [item for item in scored if item["graph_attempted"]]
    timeout_count = sum(bool(item["graph_timed_out"]) for item in graph_attempts)
    truncated_count = sum(bool(item["context_truncated"]) for item in graph_attempts)
    latencies = [float(item["latency_ms"]) for item in scored if "latency_ms" in item]
    token_counts = [float(item["token_count"]) for item in scored if "token_count" in item]
    graph_latencies = [
        float(item["graph_latency_ms"])
        for item in graph_attempts
        if "graph_latency_ms" in item
    ]
    context_tokens = [
        float(item["context_token_estimate"])
        for item in graph_attempts
        if "context_token_estimate" in item
    ]
    graph_attempt_count = len(graph_attempts)
    return {
        "total_cases": len(case_items),
        "scored_cases": count,
        "missing_case_ids": missing_ids,
        "route_accuracy": round(
            sum(bool(item["route_correct"]) for item in scored) / count, 4
        ) if count else 0.0,
        "recall_at_k": mean(scored, "recall_at_k"),
        "evidence_lift_sample_count": len(evidence_cases),
        "vector_recall_at_k": mean(evidence_cases, "vector_recall_at_k"),
        "hybrid_recall_at_k": mean(evidence_cases, "hybrid_recall_at_k"),
        "retrieval_recall_lift": mean(evidence_cases, "retrieval_recall_lift"),
        "graph_added_source_count_avg": mean(evidence_cases, "graph_added_source_count"),
        "citation_coverage": mean(scored, "citation_coverage"),
        "relation_fact_accuracy": mean(scored, "relation_fact_accuracy"),
        "relation_triple_accuracy": mean(scored, "relation_triple_accuracy"),
        "latency_sample_count": len(latencies),
        "latency_ms_p50": _percentile(latencies, 0.50),
        "latency_ms_p95": _percentile(latencies, 0.95),
        "token_sample_count": len(token_counts),
        "token_count_avg": round(sum(token_counts) / len(token_counts), 2) if token_counts else None,
        "graph_attempt_count": graph_attempt_count,
        "graph_timeout_count": timeout_count,
        "graph_timeout_rate": (
            round(timeout_count / graph_attempt_count, 4) if graph_attempt_count else None
        ),
        "context_truncated_count": truncated_count,
        "context_truncation_rate": (
            round(truncated_count / graph_attempt_count, 4) if graph_attempt_count else None
        ),
        "graph_latency_sample_count": len(graph_latencies),
        "graph_latency_ms_p50": _percentile(graph_latencies, 0.50),
        "graph_latency_ms_p95": _percentile(graph_latencies, 0.95),
        "context_token_sample_count": len(context_tokens),
        "context_token_count_avg": (
            round(sum(context_tokens) / len(context_tokens), 2) if context_tokens else None
        ),
        "cases": scored,
    }


def evaluate_quality_gates(
    report: Mapping[str, Any],
    *,
    min_retrieval_recall_lift: float | None = None,
    max_graph_timeout_rate: float | None = None,
    max_graph_latency_p95_ms: float | None = None,
    max_context_token_avg: float | None = None,
) -> dict[str, Any]:
    """Evaluate CI gates without treating missing observations as passing."""
    checks: list[dict[str, Any]] = []

    def add_check(name: str, observed: Any, threshold: float | None, *, minimum: bool) -> None:
        if threshold is None:
            return
        numeric = float(observed) if isinstance(observed, (int, float)) else None
        passed = numeric is not None and (
            numeric >= threshold if minimum else numeric <= threshold
        )
        checks.append(
            {
                "name": name,
                "observed": numeric,
                "threshold": threshold,
                "operator": ">=" if minimum else "<=",
                "passed": passed,
            }
        )

    add_check(
        "retrieval_recall_lift",
        report.get("retrieval_recall_lift")
        if report.get("evidence_lift_sample_count")
        else None,
        min_retrieval_recall_lift,
        minimum=True,
    )
    add_check(
        "graph_timeout_rate",
        report.get("graph_timeout_rate"),
        max_graph_timeout_rate,
        minimum=False,
    )
    add_check(
        "graph_latency_ms_p95",
        report.get("graph_latency_ms_p95"),
        max_graph_latency_p95_ms,
        minimum=False,
    )
    add_check(
        "context_token_count_avg",
        report.get("context_token_count_avg"),
        max_context_token_avg,
        minimum=False,
    )
    return {"passed": all(item["passed"] for item in checks), "checks": checks}

def evaluate_files(eval_path: str | Path, results_path: str | Path) -> dict[str, Any]:
    """Load a labeled eval set and a captured retrieval-result file.

    The result file must be either an ``{case_id: result}`` mapping or a list
    in the same order as the eval cases. Missing cases remain explicitly
    listed in the report and are not converted into zero-valued metrics.
    """
    cases = json.loads(Path(eval_path).read_text(encoding="utf-8"))
    results = json.loads(Path(results_path).read_text(encoding="utf-8"))
    if not isinstance(cases, list):
        raise ValueError("evaluation file must contain a JSON array")
    if not isinstance(results, (dict, list)):
        raise ValueError("results file must contain a JSON object or array")
    result_items = results.values() if isinstance(results, dict) else results
    if any(
        not isinstance(item, Mapping)
        or not any(key in item for key in ("route", "retrieval_route", "citations", "graph_results", "hit_results", "retrieval_config"))
        for item in result_items
    ):
        raise ValueError("results file contains no Graph RAG retrieval output fields")
    return evaluate_dataset(cases, results)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Graph RAG retrieval evidence")
    parser.add_argument("eval_path", type=Path)
    parser.add_argument("results_path", type=Path)
    parser.add_argument("--min-retrieval-recall-lift", type=float)
    parser.add_argument("--max-graph-timeout-rate", type=float)
    parser.add_argument("--max-graph-latency-p95-ms", type=float)
    parser.add_argument("--max-context-token-avg", type=float)
    args = parser.parse_args()
    report = evaluate_files(args.eval_path, args.results_path)
    quality_gates = evaluate_quality_gates(
        report,
        min_retrieval_recall_lift=args.min_retrieval_recall_lift,
        max_graph_timeout_rate=args.max_graph_timeout_rate,
        max_graph_latency_p95_ms=args.max_graph_latency_p95_ms,
        max_context_token_avg=args.max_context_token_avg,
    )
    if quality_gates["checks"]:
        report["quality_gates"] = quality_gates
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if quality_gates["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
