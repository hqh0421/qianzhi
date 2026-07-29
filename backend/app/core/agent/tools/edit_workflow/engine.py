"""核心引擎（对齐 Sim engine.ts applyOperationsToWorkflowState）。"""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from app.core.workflow import WorkflowValidationError
from app.core.workflow.autolayout import apply_targeted_autolayout
from app.core.workflow.edges import deduplicate_workflow_edges
from app.libs.logging import get_logger

from .builders import _add_connections_as_edges, _create_validated_edge
from .helpers import _find_node, _validate_workflow_definition
from .lint import _lint_workflow, _workflow_diff
from .operations import (
    _handle_add,
    _handle_delete,
    _handle_edit,
    _handle_extract_from_subflow,
    _handle_insert_into_subflow,
)
from .validation import _validate_operations_before_apply

logger = get_logger("agent.tools.edit_workflow.engine")


# ── Operation Handlers Map ─────────────────────────────────────

OPERATION_HANDLERS: dict[str, Callable] = {
    "delete": _handle_delete,
    "add": _handle_add,
    "edit": _handle_edit,
    "insert_into_subflow": _handle_insert_into_subflow,
    "extract_from_subflow": _handle_extract_from_subflow,
}


def _order_operations(operations: list) -> list:
    """操作排序：delete → extract → add → edit → insert（对齐 Sim 工具协议）。"""
    deletes = [op for op in operations if op.operation_type == "delete"]
    extracts = [op for op in operations if op.operation_type == "extract_from_subflow"]
    adds = [op for op in operations if op.operation_type == "add"]
    edits = [op for op in operations if op.operation_type == "edit"]
    inserts = [op for op in operations if op.operation_type == "insert_into_subflow"]
    return deletes + extracts + adds + edits + inserts


# ── Pending Connections（对齐 Sim engine.ts resolvePendingConnections）──


def _resolve_pending_connections(workflow: dict[str, Any], skipped: list[dict[str, Any]]) -> None:
    """解析持久化的 pending connections（对齐 Sim resolvePendingConnections）。"""
    node_ids = {n["id"] for n in workflow.get("nodes", [])}

    for node in workflow.get("nodes", []):
        node_data = node.get("data") or {}
        pending = node_data.get("pendingConnections")
        if not pending:
            continue

        node_id = node["id"]
        remaining: dict[str, list[dict[str, Any]]] = {}

        for handle, targets in pending.items():
            still_pending: list[dict[str, Any]] = []
            for target_ref in targets:
                target_id = target_ref.get("target") if isinstance(target_ref, dict) else target_ref
                target_handle = target_ref.get("targetHandle", "target") if isinstance(target_ref, dict) else "target"

                if target_id in node_ids:
                    _create_validated_edge(workflow, node_id, target_id, handle, target_handle, skipped)
                else:
                    still_pending.append(target_ref)

            if still_pending:
                remaining[handle] = still_pending

        if remaining:
            node_data["pendingConnections"] = remaining
        else:
            node_data.pop("pendingConnections", None)
        node["data"] = node_data


# ── Main Engine ────────────────────────────────────────────────


def _apply_operations(
    workflow: dict[str, Any],
    operations: list,
) -> dict[str, Any]:
    """应用操作到工作流状态（对齐 Sim applyOperationsToWorkflowState）。"""
    before = copy.deepcopy(workflow)

    ctx: dict[str, Any] = {
        "deferred_connections": [],
        "skipped_items": [],
        "validation_errors": [],
    }

    ordered = _order_operations(operations)

    logger.info(
        "Applying operations: workflow=%s total=%d types=%s",
        workflow.get("id", ""),
        len(ordered),
        {op.operation_type: sum(1 for o in ordered if o.operation_type == op.operation_type) for op in ordered},
    )

    # Pass 0：增强校验层 - 预验证操作
    conflicts, pre_validation_errors = _validate_operations_before_apply(ordered, workflow)
    if conflicts:
        logger.warning("Operation conflicts detected: %s", conflicts)
        for conflict in conflicts:
            ctx["validation_errors"].append({
                "blockId": conflict.get("blockId", ""),
                "error": conflict.get("reason", ""),
                "type": conflict.get("type", "conflict"),
            })
    if pre_validation_errors:
        logger.warning("Pre-validation errors: %d issues", len(pre_validation_errors))
        for err in pre_validation_errors:
            ctx["validation_errors"].append({
                "blockId": err.get("blockId", ""),
                "error": err.get("reason", ""),
                "type": err.get("type", "validation"),
            })

    # Pass 1：执行所有操作
    for op in ordered:
        handler = OPERATION_HANDLERS.get(op.operation_type)
        if not handler:
            raise ValueError(f"未知操作类型：{op.operation_type}")
        handler(workflow, op, ctx)

    # Pass 2：处理 deferred connections（对齐 Sim addConnectionsAsEdges）
    if ctx["deferred_connections"]:
        for item in ctx["deferred_connections"]:
            block_id = item["blockId"]
            node = _find_node(workflow, block_id)
            if not node:
                continue
            _add_connections_as_edges(workflow, block_id, item["connections"], ctx["skipped_items"])

    # Pass 3：resolve pending connections（对齐 Sim resolvePendingConnections）
    _resolve_pending_connections(workflow, ctx["skipped_items"])

    # Sim-compatible semantic identity is source/handle/target/handle. Repair
    # repeated model declarations deterministically before validation and lint.
    removed_duplicate_edges = deduplicate_workflow_edges(workflow)
    if removed_duplicate_edges:
        logger.info(
            "Normalized duplicate workflow edges: workflow=%s removedEdgeIds=%s",
            workflow.get("id", ""),
            [edge.get("id") for edge in removed_duplicate_edges],
        )

    # Pass 4：DAG/schema 校验由代码固定执行，不向模型暴露 validate 操作
    try:
        _validate_workflow_definition(workflow)
    except WorkflowValidationError as exc:
        logger.warning("DAG validation failed (non-blocking): %s", exc)
        ctx["validation_errors"].append({
            "blockId": "",
            "error": str(exc),
        })

    # Pass 5：保存前 targeted autolayout（对齐 Sim edit_workflow 保存链路）
    workflow = apply_targeted_autolayout(before, workflow)

    # Pass 6：Lint
    lint = _lint_workflow(workflow)

    diff = _workflow_diff(before, workflow)

    return {
        "workflow": workflow,
        "diff": diff,
        "lint": lint,
        "skipped": ctx["skipped_items"],
        "validationErrors": ctx["validation_errors"],
        "operationConflicts": conflicts,
    }
