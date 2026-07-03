"""Lint 检查和 Diff 工具（对齐 Sim lint.ts）。"""

from __future__ import annotations

import re
from typing import Any

from app.libs.logging import get_logger

logger = get_logger("agent.tools.edit_workflow.lint")


def _lint_workflow(workflow: dict[str, Any]) -> dict[str, Any]:
    """工作流 lint 检查（对齐 Sim lintEditedWorkflowState）。

    新增：校验 end 节点 outputs 中 {{xxx.output}} 引用的 xxx 是否为
    实际存在的节点 ID，防止 LLM 传入虚构名称导致运行时失败。
    """
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    node_ids = {n["id"] for n in nodes}

    incoming: dict[str, int] = {n["id"]: 0 for n in nodes}
    outgoing: dict[str, int] = {n["id"]: 0 for n in nodes}
    for edge in edges:
        src = edge.get("source")
        tgt = edge.get("target")
        if src in incoming:
            outgoing[src] = outgoing.get(src, 0) + 1
        if tgt in incoming:
            incoming[tgt] = incoming.get(tgt, 0) + 1

    # 孤儿节点（无入边的非入口节点）
    orphan_blocks = [
        {"blockId": n["id"], "blockName": n.get("title", ""), "blockType": n.get("type", "")}
        for n in nodes
        if n.get("type") not in ("start", "webhook") and incoming.get(n["id"], 0) == 0
    ]

    # 死路节点（无出边的非结束节点）
    dead_end_blocks = [
        {"blockId": n["id"], "blockName": n.get("title", ""), "blockType": n.get("type", "")}
        for n in nodes
        if n.get("type") != "end" and outgoing.get(n["id"], 0) == 0
    ]

    # 悬挂边
    dangling_edges = [
        {"edgeId": e.get("id", ""), "source": e.get("source", ""), "target": e.get("target", "")}
        for e in edges
        if e.get("source") not in node_ids or e.get("target") not in node_ids
    ]

    # end 节点 output 引用校验：{{xxx.output}} 中的 xxx 必须是实际节点 ID
    _output_ref_re = re.compile(r"\{\{([^{}.]+)\.output\}\}")
    invalid_references: list[dict[str, str]] = []
    for node in nodes:
        if node.get("type") != "end":
            continue
        outputs = (node.get("config") or {}).get("outputs") or []
        for out in outputs:
            value = str(out.get("value") or "")
            for match in _output_ref_re.finditer(value):
                ref_id = match.group(1)
                if ref_id not in node_ids:
                    invalid_references.append({
                        "nodeId": node["id"],
                        "reference": match.group(0),
                        "missingId": ref_id,
                    })

    has_issues = bool(orphan_blocks or dead_end_blocks or dangling_edges or invalid_references)

    return {
        "orphanBlocks": orphan_blocks,
        "deadEndBlocks": dead_end_blocks,
        "danglingEdges": dangling_edges,
        "invalidReferences": invalid_references,
        "hasIssues": has_issues,
    }


# ── Diff（对齐 Sim 返回值）─────────────────────────────────────


def _workflow_diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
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
