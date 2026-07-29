"""Deterministic workflow edge identity and normalization helpers."""

from __future__ import annotations

from typing import Any


def workflow_edge_key(edge: dict[str, Any]) -> tuple[str, str, str, str]:
    """Return the semantic identity used by Sim-compatible edge creation."""
    source_handle = str(edge.get("sourceHandle") or "source")
    if source_handle == "success":
        source_handle = "source"
    return (
        str(edge.get("source") or ""),
        source_handle,
        str(edge.get("target") or ""),
        str(edge.get("targetHandle") or "target"),
    )


def deduplicate_workflow_edges(workflow: dict[str, Any]) -> list[dict[str, Any]]:
    """Remove exact semantic duplicates while preserving the first edge."""
    edges = workflow.get("edges")
    if not isinstance(edges, list):
        return []

    seen: set[tuple[str, str, str, str]] = set()
    normalized: list[Any] = []
    removed: list[dict[str, Any]] = []

    for edge in edges:
        if not isinstance(edge, dict):
            normalized.append(edge)
            continue
        key = workflow_edge_key(edge)
        if key in seen:
            removed.append(edge)
            continue
        seen.add(key)
        normalized.append(edge)

    if removed:
        workflow["edges"] = normalized
    return removed
