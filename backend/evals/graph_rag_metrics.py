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


def _source_segments(result: Mapping[str, Any]) -> set[str]:
    segments = {
        str(item.get("segment_id") or item.get("source_segment_id"))
        for item in result.get("citations", [])
        if item.get("segment_id") or item.get("source_segment_id")
    }
    segments.update(
        str(item.get("source_segment_id"))
        for item in result.get("graph_results", [])
        if item.get("source_segment_id")
    )
    segments.update(
        str((item.get("metadata") or {}).get("segment_id") or (item.get("metadata") or {}).get("vector_id"))
        for item in result.get("results", [])
        if (item.get("metadata") or {}).get("segment_id") or (item.get("metadata") or {}).get("vector_id")
    )
    return segments


def recall_at_k(expected_segments: Iterable[str], result: Mapping[str, Any]) -> float:
    expected = {str(item) for item in expected_segments}
    if not expected:
        return 1.0
    return len(expected & _source_segments(result)) / len(expected)


def citation_coverage(expected_segments: Iterable[str], result: Mapping[str, Any]) -> float:
    expected = {str(item) for item in expected_segments}
    if not expected:
        return 1.0
    cited = {
        str(item.get("segment_id") or item.get("source_segment_id"))
        for item in result.get("citations", [])
        if item.get("segment_id") or item.get("source_segment_id")
    }
    return len(expected & cited) / len(expected)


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
    for key in keys:
        value = result.get(key)
        if isinstance(value, (int, float)):
            return float(value)
    usage = result.get("usage")
    if isinstance(usage, Mapping):
        for key in keys:
            value = usage.get(key)
            if isinstance(value, (int, float)):
                return float(value)
    return None


def evaluate_case(case: Mapping[str, Any], result: Mapping[str, Any]) -> dict[str, Any]:
    scored = {
        "id": case.get("id", ""),
        "route_correct": result.get("route") == case.get("expected_route")
        or result.get("retrieval_route") == case.get("expected_route"),
        "recall_at_k": recall_at_k(case.get("expected_source_segments", []), result),
        "citation_coverage": citation_coverage(case.get("expected_source_segments", []), result),
        "relation_fact_accuracy": relation_fact_accuracy(case.get("expected_subjects", []), result),
        "relation_triple_accuracy": relation_triple_accuracy(case.get("expected_relations", []), result),
    }
    latency = _observed_number(result, "latency_ms", "latencyMs")
    tokens = _observed_number(result, "token_count", "total_tokens", "totalTokens")
    if latency is not None:
        scored["latency_ms"] = latency
    if tokens is not None:
        scored["token_count"] = tokens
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
    mean = lambda field: round(
        sum(float(item[field]) for item in scored) / count, 4
    ) if count else 0.0
    latencies = [float(item["latency_ms"]) for item in scored if "latency_ms" in item]
    token_counts = [float(item["token_count"]) for item in scored if "token_count" in item]
    return {
        "total_cases": len(case_items),
        "scored_cases": count,
        "missing_case_ids": missing_ids,
        "route_accuracy": round(
            sum(bool(item["route_correct"]) for item in scored) / count, 4
        ) if count else 0.0,
        "recall_at_k": mean("recall_at_k"),
        "citation_coverage": mean("citation_coverage"),
        "relation_fact_accuracy": mean("relation_fact_accuracy"),
        "relation_triple_accuracy": mean("relation_triple_accuracy"),
        "latency_sample_count": len(latencies),
        "latency_ms_p50": _percentile(latencies, 0.50),
        "latency_ms_p95": _percentile(latencies, 0.95),
        "token_sample_count": len(token_counts),
        "token_count_avg": round(sum(token_counts) / len(token_counts), 2) if token_counts else None,
        "cases": scored,
    }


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
        or not any(key in item for key in ("route", "retrieval_route", "citations", "graph_results"))
        for item in result_items
    ):
        raise ValueError("results file contains no Graph RAG retrieval output fields")
    return evaluate_dataset(cases, results)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Graph RAG retrieval evidence")
    parser.add_argument("eval_path", type=Path)
    parser.add_argument("results_path", type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate_files(args.eval_path, args.results_path), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
