"""操作处理器（对齐 Sim operations.ts）+ connect/disconnect/validate。"""

from __future__ import annotations

from typing import Any

from app.libs.logging import get_logger

from .builders import (
    _create_block_from_params,
    _create_validated_edge,
    _normalize_condition_config,
    _normalize_start_variables_config,
    _resolve_source_handle,
)
from .helpers import _find_node, _log_skipped, _validate_workflow_definition
from .validation import validate_inputs_for_block

logger = get_logger("agent.tools.edit_workflow.operations")


def _handle_add(
    workflow: dict[str, Any],
    op,
    ctx: dict[str, Any],
) -> None:
    """创建新节点（对齐 Sim handleAddOperation）。"""
    params = op.params or {}
    skipped = ctx["skipped_items"]
    validation_errors = ctx["validation_errors"]

    node = _create_block_from_params(op.block_id, params, skipped, validation_errors)
    if not node:
        return

    workflow.setdefault("nodes", []).append(node)

    # connections 延迟到 pass 2（对齐 Sim deferredConnections）
    connections = params.get("connections")
    if connections:
        ctx["deferred_connections"].append({
            "blockId": op.block_id,
            "connections": connections,
        })


def _handle_edit(
    workflow: dict[str, Any],
    op,
    ctx: dict[str, Any],
) -> None:
    """更新节点属性（对齐 Sim handleEditOperation）。"""
    params = op.params or {}
    skipped = ctx["skipped_items"]
    validation_errors = ctx["validation_errors"]

    node = _find_node(workflow, op.block_id)
    if not node:
        _log_skipped(skipped, {
            "type": "block_not_found",
            "operationType": "edit",
            "blockId": op.block_id,
            "reason": f"Block '{op.block_id}' does not exist and cannot be edited",
        })
        return

    # 更新基本属性
    if "name" in params:
        node["title"] = params["name"]
    if "type" in params:
        node["type"] = params["type"]
    if "description" in params:
        node["description"] = params["description"]
    if "position" in params:
        node["position"] = params["position"]
    if "enabled" in params:
        node["enabled"] = params["enabled"]

    # 更新 inputs/config → node config（兼容两种写法）
    inputs = params.get("inputs") or params.get("config")
    if inputs is not None:
        inputs = dict(inputs) if isinstance(inputs, dict) else {}
        inputs, input_errors = validate_inputs_for_block(str(node.get("type") or ""), inputs, op.block_id)
        validation_errors.extend(input_errors)
        if node.get("type") == "start" and isinstance(inputs, dict):
            inputs = _normalize_start_variables_config(inputs)
        merge = params.get("merge", True)
        if merge:
            node["config"] = {**(node.get("config") or {}), **inputs}
        else:
            node["config"] = inputs
        # condition 节点编辑后自动对齐 case_id 与 _targetBranches
        if node.get("type") == "condition":
            _normalize_condition_config(node.get("config") or {})

    # connections：替换该节点所有出边，延迟到 pass 2（对齐 Sim）
    connections = params.get("connections")
    if connections is not None:
        workflow["edges"] = [e for e in workflow.get("edges", []) if e.get("source") != op.block_id]
        # 清除 pending connections（对齐 Sim）
        node_data = node.get("data") or {}
        node_data.pop("pendingConnections", None)
        node["data"] = node_data
        ctx["deferred_connections"].append({
            "blockId": op.block_id,
            "connections": connections,
        })

    # removeEdges：按条件删除指定边（对齐 Sim）
    remove_edges = params.get("removeEdges")
    if remove_edges and isinstance(remove_edges, list):
        for rem in remove_edges:
            target_id = rem.get("targetBlockId")
            source_handle = rem.get("sourceHandle", "source")
            workflow["edges"] = [
                e for e in workflow.get("edges", [])
                if not (
                    e.get("source") == op.block_id
                    and e.get("target") == target_id
                    and e.get("sourceHandle") == source_handle
                )
            ]


def _handle_delete(
    workflow: dict[str, Any],
    op,
    ctx: dict[str, Any],
) -> None:
    """删除节点及其关联边（对齐 Sim handleDeleteOperation）。"""
    skipped = ctx["skipped_items"]
    node_id = op.block_id

    node = _find_node(workflow, node_id)
    if not node:
        _log_skipped(skipped, {
            "type": "block_not_found",
            "operationType": "delete",
            "blockId": node_id,
            "reason": f"Block '{node_id}' does not exist and cannot be deleted",
        })
        return

    workflow["nodes"] = [n for n in workflow.get("nodes", []) if n.get("id") != node_id]
    workflow["edges"] = [
        e for e in workflow.get("edges", [])
        if e.get("source") != node_id and e.get("target") != node_id
    ]


# ── Connect 操作（对齐 Sim connect operation）──────────────────


def _handle_connect(
    workflow: dict[str, Any],
    op,
    ctx: dict[str, Any],
) -> None:
    """显式创建一条边（对齐 Sim connect operation）。

    params:
    - source: str - 源节点 ID
    - target: str - 目标节点 ID
    - sourceHandle: str - 源节点出口 handle（默认 "source"）
    - targetHandle: str - 目标节点入口 handle（默认 "target"）
    """
    params = op.params or {}
    skipped = ctx["skipped_items"]

    source_id = params.get("source") or params.get("sourceNodeId")
    target_id = params.get("target") or params.get("targetNodeId")

    if not source_id or not target_id:
        _log_skipped(skipped, {
            "type": "missing_required_params",
            "operationType": "connect",
            "blockId": op.block_id,
            "reason": "connect operation requires 'source' and 'target' in params",
        })
        return

    source_handle = _resolve_source_handle(
        workflow,
        source_id,
        params.get("sourceHandle"),
    )
    target_handle = params.get("targetHandle") or "target"

    _create_validated_edge(workflow, source_id, target_id, source_handle, target_handle, skipped)
    logger.info("connect: %s(%s) -> %s(%s)", source_id, source_handle, target_id, target_handle)


# ── Disconnect 操作（对齐 Sim disconnect operation）────────────


def _handle_disconnect(
    workflow: dict[str, Any],
    op,
    ctx: dict[str, Any],
) -> None:
    """显式删除一条边（对齐 Sim disconnect operation）。

    params:
    - source: str - 源节点 ID
    - target: str - 目标节点 ID
    - sourceHandle: str - 源节点出口 handle（可选，不指定则删除所有匹配的边）
    """
    params = op.params or {}
    skipped = ctx["skipped_items"]

    source_id = params.get("source") or params.get("sourceNodeId")
    target_id = params.get("target") or params.get("targetNodeId")

    if not source_id or not target_id:
        _log_skipped(skipped, {
            "type": "missing_required_params",
            "operationType": "disconnect",
            "blockId": op.block_id,
            "reason": "disconnect operation requires 'source' and 'target' in params",
        })
        return

    source_handle = params.get("sourceHandle")
    before_count = len(workflow.get("edges", []))

    def _matches(edge: dict) -> bool:
        if edge.get("source") != source_id or edge.get("target") != target_id:
            return False
        if source_handle and edge.get("sourceHandle") != source_handle:
            return False
        return True

    workflow["edges"] = [e for e in workflow.get("edges", []) if not _matches(e)]
    removed = before_count - len(workflow["edges"])

    if removed == 0:
        _log_skipped(skipped, {
            "type": "edge_not_found",
            "operationType": "disconnect",
            "blockId": op.block_id,
            "reason": f"No edge found from '{source_id}' to '{target_id}'"
                      + (f" with sourceHandle '{source_handle}'" if source_handle else ""),
        })
    else:
        logger.info("disconnect: removed %d edge(s) from %s to %s", removed, source_id, target_id)


# ── Validate 操作（对齐 Sim validate operation）────────────────


def _handle_validate(
    workflow: dict[str, Any],
    op,
    ctx: dict[str, Any],
) -> None:
    """显式校验工作流（对齐 Sim validate operation）。

    不修改工作流，只运行 DAG 校验并将结果记录到 validation_errors。
    让 LLM 可以主动触发校验而不编辑。
    """
    from app.core.workflow import WorkflowValidationError

    try:
        _validate_workflow_definition(workflow)
        logger.info("validate: workflow %s passed validation", workflow.get("id", ""))
    except WorkflowValidationError as exc:
        logger.warning("validate: workflow %s failed: %s", workflow.get("id", ""), exc)
        ctx["validation_errors"].append({
            "blockId": "",
            "error": str(exc),
            "type": "validate_operation",
        })


# ── Subflow 操作 ───────────────────────────────────────────────


def _handle_insert_into_subflow(
    workflow: dict[str, Any],
    op,
    ctx: dict[str, Any],
) -> None:
    """将指定节点插入到 subflow 块中。

    参数：
    - nodeIds: list[str] - 要插入的节点 ID 列表
    - subflowBlockId: str - 目标 subflow 块的 ID

    如果 subflowBlockId 不存在，则创建一个新的 subflow 块。
    """
    params = op.params or {}
    node_ids = params.get("nodeIds", [])
    subflow_block_id = params.get("subflowBlockId")

    if not node_ids:
        raise ValueError("insert_into_subflow operation requires 'nodeIds' in params")
    if not subflow_block_id:
        raise ValueError("insert_into_subflow operation requires 'subflowBlockId' in params")

    skipped = ctx["skipped_items"]

    # 查找或创建 subflow 块
    subflow_node = _find_node(workflow, subflow_block_id)
    if not subflow_node:
        subflow_node = {
            "id": subflow_block_id,
            "type": "subflow",
            "data": {"block_id": subflow_block_id, "nodes": []},
            "position": ctx.get("next_position", {"x": 400, "y": 400}),
        }
        workflow.setdefault("nodes", []).append(subflow_node)
        ctx["next_position"] = {"x": subflow_node["position"]["x"] + 300, "y": subflow_node["position"]["y"]}

    # 确保 subflow 节点有 nodes 字段
    if "data" not in subflow_node:
        subflow_node["data"] = {}
    if "nodes" not in subflow_node["data"]:
        subflow_node["data"]["nodes"] = []

    subflow_nodes = subflow_node["data"]["nodes"]

    # 收集要移动的节点
    nodes_to_move = []
    for node_id in node_ids:
        node = _find_node(workflow, node_id)
        if not node:
            _log_skipped(skipped, {
                "type": "block_not_found",
                "operationType": "insert_into_subflow",
                "blockId": node_id,
                "reason": f"Block '{node_id}' not found",
            })
            continue

        # 不能将 subflow 块插入另一个 subflow（避免嵌套）
        if node.get("type") == "subflow":
            _log_skipped(skipped, {
                "type": "invalid_operation",
                "operationType": "insert_into_subflow",
                "blockId": node_id,
                "reason": f"Cannot insert subflow block '{node_id}' into another subflow",
            })
            continue

        nodes_to_move.append(node)

    if not nodes_to_move:
        return

    # 从主 workflow 中移除这些节点
    node_ids_to_remove = {n.get("id") for n in nodes_to_move}
    workflow["nodes"] = [n for n in workflow.get("nodes", []) if n.get("id") not in node_ids_to_remove]

    # 将这些节点添加到 subflow 中
    for node in nodes_to_move:
        if not any(n.get("id") == node.get("id") for n in subflow_nodes):
            subflow_nodes.append(node)

    # 处理边
    edges_to_keep_in_subflow = []
    edges_to_keep_in_main = []

    for edge in workflow.get("edges", []):
        source_in_subflow = edge.get("source") in node_ids_to_remove
        target_in_subflow = edge.get("target") in node_ids_to_remove

        if source_in_subflow and target_in_subflow:
            edges_to_keep_in_subflow.append(edge)
        elif not source_in_subflow and not target_in_subflow:
            edges_to_keep_in_main.append(edge)
        else:
            _log_skipped(skipped, {
                "type": "edge_cross_boundary",
                "operationType": "insert_into_subflow",
                "blockId": edge.get("source"),
                "reason": f"Edge {edge.get('source')} -> {edge.get('target')} crosses subflow boundary and will be removed",
            })

    workflow["edges"] = edges_to_keep_in_main

    if "edges" not in subflow_node.get("data", {}):
        subflow_node.setdefault("data", {})["edges"] = []
    subflow_node["data"]["edges"].extend(edges_to_keep_in_subflow)


def _handle_extract_from_subflow(
    workflow: dict[str, Any],
    op,
    ctx: dict[str, Any],
) -> None:
    """从 subflow 块中提取所有节点回到主 workflow。

    参数：
    - subflowBlockId: str - 要提取的 subflow 块 ID
    """
    params = op.params or {}
    subflow_block_id = params.get("subflowBlockId")

    if not subflow_block_id:
        raise ValueError("extract_from_subflow operation requires 'subflowBlockId' in params")

    skipped = ctx["skipped_items"]

    subflow_node = _find_node(workflow, subflow_block_id)
    if not subflow_node:
        _log_skipped(skipped, {
            "type": "block_not_found",
            "operationType": "extract_from_subflow",
            "blockId": subflow_block_id,
            "reason": f"Subflow block {subflow_block_id} not found",
        })
        return

    subflow_nodes = subflow_node.get("data", {}).get("nodes", [])
    subflow_edges = subflow_node.get("data", {}).get("edges", [])

    if not subflow_nodes:
        _log_skipped(skipped, {
            "type": "subflow_empty",
            "operationType": "extract_from_subflow",
            "blockId": subflow_block_id,
            "reason": f"Subflow block {subflow_block_id} has no nodes to extract",
        })
        workflow["nodes"] = [n for n in workflow.get("nodes", []) if n.get("id") != subflow_block_id]
        return

    node_ids_moved = {n.get("id") for n in subflow_nodes}
    for node in subflow_nodes:
        if not any(n.get("id") == node.get("id") for n in workflow.get("nodes", [])):
            workflow.setdefault("nodes", []).append(node)

    for edge in subflow_edges:
        if not any(
            e.get("source") == edge.get("source") and e.get("target") == edge.get("target")
            for e in workflow.get("edges", [])
        ):
            workflow.setdefault("edges", []).append(edge)

    # 处理跨越边界的边
    existing_edges = workflow.get("edges", [])
    for edge in existing_edges:
        source_in_moved = edge.get("source") in node_ids_moved
        target_in_moved = edge.get("target") in node_ids_moved
        # 如果一端在移动的节点中，一端不在，这条边已经在主 workflow 中，保留

    # 删除 subflow 块
    workflow["nodes"] = [n for n in workflow.get("nodes", []) if n.get("id") != subflow_block_id]

    logger.info(
        "Extracted %d nodes and %d edges from subflow %s",
        len(subflow_nodes),
        len(subflow_edges),
        subflow_block_id,
    )
