"""Core workflow lint checks and diff helpers."""

from __future__ import annotations

import re
from typing import Any

from app.core.nodes.catalog import FALLIBLE_NODE_TYPES
from app.core.workflow.edges import workflow_edge_key

_TEMPLATE_REF_RE = re.compile(r"\{\{\s*([A-Za-z0-9_-]+)\.([A-Za-z0-9_-]+)(?:\.[^}]*)?\s*\}\}")
_EXTERNAL_REF_NAMESPACES = {"env", "global", "globals", "variable", "variables", "workflow"}
_SELECTOR_KEYS = {
    "variable_selector",
    "variableSelector",
    "source_selector",
    "sourceSelector",
    "input_selector",
    "inputSelector",
}


def lint_workflow(workflow: dict[str, Any]) -> dict[str, Any]:
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    node_ids = {n["id"] for n in nodes if n.get("id")}

    incoming: dict[str, int] = {n["id"]: 0 for n in nodes if n.get("id")}
    outgoing: dict[str, int] = {n["id"]: 0 for n in nodes if n.get("id")}
    for edge in edges:
        src = edge.get("source")
        tgt = edge.get("target")
        if src in incoming:
            outgoing[src] = outgoing.get(src, 0) + 1
        if tgt in incoming:
            incoming[tgt] = incoming.get(tgt, 0) + 1

    orphan_blocks = [
        {"blockId": n["id"], "blockName": n.get("title", ""), "blockType": n.get("type", "")}
        for n in nodes
        if n.get("id")
        and n.get("type") not in ("start", "webhook")
        and incoming.get(n["id"], 0) == 0
    ]

    dead_end_blocks = [
        {"blockId": n["id"], "blockName": n.get("title", ""), "blockType": n.get("type", "")}
        for n in nodes
        if n.get("id") and n.get("type") != "end" and outgoing.get(n["id"], 0) == 0
    ]

    dangling_edges = [
        {"edgeId": e.get("id", ""), "source": e.get("source", ""), "target": e.get("target", "")}
        for e in edges
        if e.get("source") not in node_ids or e.get("target") not in node_ids
    ]

    invalid_references = _find_invalid_references(nodes, edges, node_ids)
    redundant_edges = _find_redundant_edges(edges, node_ids)
    nodes_without_error_branch = _find_nodes_without_error_branch(nodes, edges)
    unconnected_branches = _find_unconnected_branches(nodes, edges)

    return {
        "orphanBlocks": orphan_blocks,
        "deadEndBlocks": dead_end_blocks,
        "danglingEdges": dangling_edges,
        "invalidReferences": invalid_references,
        "redundantEdges": redundant_edges,
        "nodesWithoutErrorBranch": nodes_without_error_branch,
        "unconnectedBranches": unconnected_branches,
        "hasIssues": bool(
            orphan_blocks
            or dead_end_blocks
            or dangling_edges
            or invalid_references
            or redundant_edges
        ),
    }


def _find_nodes_without_error_branch(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """诊断项（非阻断）：可失败节点是否缺少 error 出边。

    缺少 error 分支是合法状态，仅提示该节点失败时会直接终止分支、不会被接住。
    """
    error_sources = {
        str(edge.get("source") or "")
        for edge in edges
        if edge.get("sourceHandle") == "error"
    }
    return [
        {"blockId": n["id"], "blockName": n.get("title", ""), "blockType": n.get("type", "")}
        for n in nodes
        if n.get("id") and n.get("type") in FALLIBLE_NODE_TYPES and n["id"] not in error_sources
    ]


def _find_unconnected_branches(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """诊断项（非阻断）：分类器/路由器已声明但未连线的分支。

    与 GraphPlanner 的动态端口来源一致：classifier 按 categories 的 id（无 id 用 name），
    router 按 routes 的 ``router-{id}``。未连线的分支不会阻断保存，但运行时永远不会被选中。
    """
    import json

    # source node id -> set of declared branch handles that have an outgoing edge
    wired: dict[str, set[str]] = {}
    for edge in edges:
        handle = edge.get("sourceHandle")
        if handle:
            wired.setdefault(str(edge.get("source") or ""), set()).add(str(handle))

    missing: list[dict[str, str]] = []
    for node in nodes:
        node_id = str(node.get("id") or "")
        node_type = node.get("type")
        config = node.get("config") or {}
        if node_type == "classifier":
            categories = config.get("categories")
            if categories is None:
                categories = config.get("classes") or []
            if isinstance(categories, str):
                try:
                    categories = json.loads(categories)
                except ValueError:
                    categories = []
            if not isinstance(categories, list):
                continue
            wired_handles = wired.get(node_id, set())
            for raw in categories:
                if not isinstance(raw, dict):
                    continue
                handle = str(raw.get("id") or raw.get("name") or raw.get("label") or "").strip()
                if handle and handle not in wired_handles:
                    missing.append({
                        "blockId": node_id,
                        "blockName": node.get("title", ""),
                        "blockType": "classifier",
                        "branch": handle,
                    })
        elif node_type == "router":
            routes = config.get("routes")
            if isinstance(routes, str):
                try:
                    routes = json.loads(routes)
                except ValueError:
                    routes = []
            if not isinstance(routes, list):
                continue
            wired_handles = wired.get(node_id, set())
            for raw in routes:
                if not isinstance(raw, dict):
                    continue
                route_id = str(raw.get("id") or "").strip()
                handle = f"router-{route_id}" if route_id else ""
                if handle and handle not in wired_handles:
                    missing.append({
                        "blockId": node_id,
                        "blockName": node.get("title", ""),
                        "blockType": "router",
                        "branch": handle,
                    })
    return missing


def workflow_diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    before_nodes = {node["id"]: node for node in before.get("nodes", [])}
    after_nodes = {node["id"]: node for node in after.get("nodes", [])}
    before_edges = {edge["id"]: edge for edge in before.get("edges", [])}
    after_edges = {edge["id"]: edge for edge in after.get("edges", [])}
    return {
        "workflowId": after.get("id") or before.get("id"),
        "addedNodes": [node for node_id, node in after_nodes.items() if node_id not in before_nodes],
        "updatedNodes": [
            {"before": before_nodes[node_id], "after": node}
            for node_id, node in after_nodes.items()
            if node_id in before_nodes and before_nodes[node_id] != node
        ],
        "removedNodeIds": [node_id for node_id in before_nodes if node_id not in after_nodes],
        "addedEdges": [edge for edge_id, edge in after_edges.items() if edge_id not in before_edges],
        "updatedEdges": [
            {"before": before_edges[edge_id], "after": edge}
            for edge_id, edge in after_edges.items()
            if edge_id in before_edges and before_edges[edge_id] != edge
        ],
        "removedEdgeIds": [edge_id for edge_id in before_edges if edge_id not in after_edges],
    }


def _find_invalid_references(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    node_ids: set[str],
) -> list[dict[str, str]]:
    upstream_by_node = _build_upstream_reachability(nodes, edges, node_ids)
    invalid: list[dict[str, str]] = []

    for node in nodes:
        node_id = str(node.get("id") or "")
        if not node_id:
            continue
        for reference in _iter_template_references(node.get("config", {})):
            ref_node_id = reference["nodeId"]
            if ref_node_id in _EXTERNAL_REF_NAMESPACES:
                continue
            if ref_node_id not in node_ids:
                invalid.append({
                    "nodeId": node_id,
                    "reference": reference["reference"],
                    "missingId": ref_node_id,
                    "reason": "referenced node does not exist",
                })
                continue
            if ref_node_id == node_id:
                invalid.append({
                    "nodeId": node_id,
                    "reference": reference["reference"],
                    "missingId": "",
                    "reason": "node cannot reference its own output",
                })
                continue
            if node.get("type") not in ("start", "webhook") and ref_node_id not in upstream_by_node.get(node_id, set()):
                invalid.append({
                    "nodeId": node_id,
                    "reference": reference["reference"],
                    "missingId": ref_node_id,
                    "reason": "referenced node is not upstream of this node",
                })
    return invalid


def _iter_template_references(value: Any) -> list[dict[str, str]]:
    refs: list[dict[str, str]] = []
    if isinstance(value, str):
        for match in _TEMPLATE_REF_RE.finditer(value):
            refs.append({
                "reference": match.group(0),
                "nodeId": match.group(1),
                "port": match.group(2),
            })
        return refs
    if isinstance(value, list):
        for item in value:
            refs.extend(_iter_template_references(item))
        return refs
    if isinstance(value, dict):
        for key, item in value.items():
            if key in _SELECTOR_KEYS and isinstance(item, list) and len(item) >= 2:
                node_id, port = item[0], item[1]
                if isinstance(node_id, str) and isinstance(port, str):
                    refs.append({
                        "reference": ".".join(str(part) for part in item[:2]),
                        "nodeId": node_id,
                        "port": port,
                    })
            refs.extend(_iter_template_references(item))
    return refs


def _build_upstream_reachability(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    node_ids: set[str],
) -> dict[str, set[str]]:
    incoming: dict[str, list[str]] = {str(node.get("id")): [] for node in nodes if node.get("id") in node_ids}
    for edge in edges:
        source = edge.get("source")
        target = edge.get("target")
        if source in node_ids and target in node_ids:
            incoming.setdefault(str(target), []).append(str(source))

    result: dict[str, set[str]] = {}
    for node_id in node_ids:
        visited: set[str] = set()
        stack = list(incoming.get(str(node_id), []))
        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            stack.extend(incoming.get(current, []))
        result[str(node_id)] = visited
    return result


def _find_redundant_edges(edges: list[dict[str, Any]], node_ids: set[str]) -> list[dict[str, str]]:
    adjacency: dict[str, list[tuple[str, int, str, str]]] = {node_id: [] for node_id in node_ids}
    for edge_index, edge in enumerate(edges):
        source = edge.get("source")
        target = edge.get("target")
        if source in node_ids and target in node_ids:
            edge_key = workflow_edge_key(edge)
            adjacency.setdefault(str(source), []).append((
                str(target),
                edge_index,
                edge_key[1],
                edge_key[3],
            ))

    redundant: list[dict[str, str]] = []
    for edge_index, edge in enumerate(edges):
        edge_id = str(edge.get("id") or "")
        source = edge.get("source")
        target = edge.get("target")
        if source not in node_ids or target not in node_ids:
            continue
        edge_key = workflow_edge_key(edge)
        source_handle = edge_key[1]
        target_handle = edge_key[3]
        if _has_alternate_path(
            str(source),
            str(target),
            edge_index,
            source_handle,
            target_handle,
            adjacency,
        ):
            redundant.append({
                "edgeId": edge_id,
                "source": str(source),
                "target": str(target),
                "sourceHandle": source_handle,
                "targetHandle": target_handle,
                "reason": "source already reaches target through another path",
            })
    return redundant


def _has_alternate_path(
    source: str,
    target: str,
    ignored_edge_index: int,
    required_source_handle: str,
    required_target_handle: str,
    adjacency: dict[str, list[tuple[str, int, str, str]]],
) -> bool:
    # A parallel direct edge is not an alternate path. A real bypass must use
    # at least one intermediate node and preserve the selected source branch
    # and target input handle of the edge being evaluated.
    stack: list[tuple[str, int]] = [(source, 0)]
    visited: set[str] = set()
    while stack:
        current, depth = stack.pop()
        if current in visited:
            continue
        visited.add(current)
        for next_node, edge_index, source_handle, target_handle in adjacency.get(current, []):
            if edge_index == ignored_edge_index:
                continue
            if current == source and source_handle != required_source_handle:
                continue
            next_depth = depth + 1
            if next_node == target:
                if next_depth >= 2 and target_handle == required_target_handle:
                    return True
                continue
            if next_node not in visited:
                stack.append((next_node, next_depth))
    return False
