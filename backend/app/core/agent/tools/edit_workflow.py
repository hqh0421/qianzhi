"""统一工作流编辑工具（完全对齐 Sim 的 edit_workflow 架构）。

对齐 Sim 的 engine.ts / operations.ts / builders.ts / lint.ts：
- 单工具 batch operations 模式
- 操作排序：delete → add → edit
- Deferred connections（前向引用延迟连线）
- Pending connections（跨批次前向引用持久化到 block.data）
- DAG 校验 + lint 报告
- 完整的 skipped items 机制
"""

from __future__ import annotations

import copy
import hashlib
import time
import uuid
from typing import Any

from pydantic import ConfigDict, BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.nodes import create_default_node_registry
from app.core.workflow import GraphPlanner, WorkflowValidationError
from app.libs.logging import get_logger
from app.schemas.model import BaseSchema
from app.services import workflow_service

logger = get_logger("agent.tools.edit_workflow")


# ── Schemas（对齐 Sim types.ts EditWorkflowOperation）──────────


class EditWorkflowOperation(BaseModel):
    """操作定义（对齐 Sim types.ts）。

    只用 snake_case，不生成 camelCase alias，避免 LLM 混淆。
    _coerce_operations 负责在校验前把 LLM 的非标格式转为 snake_case。
    """
    model_config = ConfigDict(populate_by_name=True)

    operation_type: str = Field(
        description="Type of operation to perform",
    )
    block_id: str = Field(
        description="Block ID for the operation. For add operations, this will be the desired ID for the new block.",
    )
    params: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Parameters for the operation (optional).\n"
            'For add: {"type": "llm", "name": "节点名称", "config": {"systemPrompt": "系统提示词"}}\n'
            'For edit: {"config": {"temperature": 0.5}} or {"connections": {"source": ["upstream_node_id"]}}\n'
            'connections.source = 单出口上游节点列表，边方向: source → 当前节点\n'
            '多出口节点请使用 {"true": ["condition_id"]} / {"false": [...]} / {"item": [...]} / {"done": [...]}，或 [{"block": "...", "sourceHandle": "true"}]\n'
            'condition 节点必须使用 config.ifElseConfig，并对齐 Dify IF_ELSE schema：{"_targetBranches":[{"id":"true","name":"IF"},{"id":"false","name":"ELSE"}],"logical_operator":"and","cases":[{"case_id":"true","logical_operator":"and","conditions":[{"id":"condition-1","variable_selector":["start","query"],"comparison_operator":"contains","value":"xxx"}]}]}\n'
            "For delete: omit params entirely (none needed)"
        ),
    )


class EditWorkflowInput(BaseSchema):
    workflow_id: str = Field(description="Workflow ID to edit.")
    operations: list[EditWorkflowOperation] = Field(
        description="Array of edit operations",
    )
    dry_run: bool = Field(
        default=False,
        alias="dryRun",
        description="If true, preview changes without actually applying them.",
    )

    @model_validator(mode="before")
    @classmethod
    def _coerce_ops_before_validate(cls, values: dict[str, Any]) -> dict[str, Any]:
        """pydantic 校验前自动解析 LLM 发送的非标 operations 格式。"""
        raw = values.get("operations")
        if raw is None:
            return values
        values["operations"] = _coerce_operations(raw)
        return values


# 扁平 schema 常量（对齐 Sim tool-catalog-v1.ts），供 build_openai_tool_schemas 使用
# pydantic 自动的 $defs + $ref 对 LLM 不友好，这里手动定义传给 LLM 的 schema
EDIT_WORKFLOW_FLAT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "operations": {
            "type": "array",
            "description": "Array of edit operations",
            "items": {
                "type": "object",
                "properties": {
                    "operation_type": {
                        "type": "string",
                        "description": "Type of operation to perform",
                        "enum": ["add", "edit", "delete"],
                    },
                    "block_id": {
                        "type": "string",
                        "description": "Block ID for the operation. For add operations, this will be the desired ID for the new block.",
                    },
                    "params": {
                        "type": ["object", "null"],
                        "description": (
                            "Parameters for the operation (optional).\n"
                            'For add: {"type": "llm", "name": "节点名称", "config": {"systemPrompt": "系统提示词"}}\n'
                            'For edit: {"config": {"temperature": 0.5}} or {"connections": {"source": ["upstream_node_id"]}}\n'
                            'connections.source = 单出口上游节点列表，边方向: source → 当前节点\n'
                            '多出口节点请使用 {"true": ["condition_id"]} / {"false": [...]} / {"item": [...]} / {"done": [...]}，或 [{"block": "...", "sourceHandle": "true"}]\n'
                            'condition 节点必须使用 config.ifElseConfig，并对齐 Dify IF_ELSE schema：{"_targetBranches":[{"id":"true","name":"IF"},{"id":"false","name":"ELSE"}],"logical_operator":"and","cases":[{"case_id":"true","logical_operator":"and","conditions":[{"id":"condition-1","variable_selector":["start","query"],"comparison_operator":"contains","value":"xxx"}]}]}\n'
                            "For delete: omit params entirely (none needed)"
                        ),
                    },
                },
                "required": ["operation_type", "block_id"],
            },
        },
        "workflowId": {
            "type": "string",
            "description": "Workflow ID to edit.",
        },
        "dryRun": {
            "type": "boolean",
            "description": "If true, preview changes without actually applying them. Defaults to false.",
            "default": False,
        },
    },
    "required": ["operations"],
}


# ── Skipped Item Types（对齐 Sim types.ts SkippedItemType）─────

DEFERRED_SKIPPED_TYPES = frozenset({"invalid_edge_target"})


def _is_deferred_skipped(item: dict[str, Any]) -> bool:
    return item.get("type") in DEFERRED_SKIPPED_TYPES


# ── Helpers ────────────────────────────────────────────────────


async def _load_workflow(session: AsyncSession | None, workflow_id: str) -> dict[str, Any]:
    workflow = await workflow_service.get_workflow_db(session, workflow_id) if session else workflow_service.get_workflow(workflow_id)
    if not workflow:
        raise ValueError(f"工作流 {workflow_id} 不存在")
    return copy.deepcopy(workflow)


async def _persist_workflow(session: AsyncSession | None, workflow: dict[str, Any]) -> dict[str, Any]:
    from app.core.workflow.autolayout import apply_autolayout_to_workflow
    workflow = apply_autolayout_to_workflow(workflow)
    if session:
        return await workflow_service.save_workflow_db(session, workflow)
    return workflow_service.save_workflow(workflow)


def _validate_node_type(node_type: str) -> dict[str, Any]:
    registry = create_default_node_registry()
    definition = registry.definition(node_type)
    if not definition or not definition.get("handlerAvailable"):
        raise ValueError(f"节点类型 {node_type} 当前不可用")
    return definition


def _node_id(workflow_id: str, node_type: str) -> str:
    ts = int(time.time() * 1000)
    nonce = uuid.uuid4().hex[:10]
    digest = hashlib.sha1(f"{workflow_id}:{node_type}:{ts}:{nonce}".encode("utf-8")).hexdigest()[:10]
    return f"{workflow_id}_{node_type}_{digest}"


def _edge_id(workflow_id: str, source: str, target: str, source_handle: str | None) -> str:
    payload = f"{workflow_id}:{source}:{target}:{source_handle or ''}"
    digest = hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]
    return f"e_{digest}"


def _find_node(workflow: dict[str, Any], node_id: str) -> dict[str, Any] | None:
    for node in workflow.get("nodes", []):
        if node.get("id") == node_id:
            return node
    return None


def _normalize_start_variables_config(config: dict[str, Any]) -> dict[str, Any]:
    variables = config.get("variables")
    if not isinstance(variables, list):
        return config

    normalized_variables: list[dict[str, Any]] = []
    changed = False
    for item in variables:
        if not isinstance(item, dict):
            normalized_variables.append(item)
            continue
        next_item = dict(item)
        if next_item.get("type") == "select" and isinstance(next_item.get("options"), list):
            raw_options = next_item["options"]
            compact_options: list[str] = []
            for option in raw_options:
                if isinstance(option, str):
                    compact_options.append(option)
                elif isinstance(option, dict):
                    value = option.get("value")
                    label = option.get("label")
                    if isinstance(value, str) and value.strip():
                        compact_options.append(value.strip())
                    elif isinstance(label, str) and label.strip():
                        compact_options.append(label.strip())
            if compact_options and compact_options != raw_options:
                next_item["options"] = compact_options
                changed = True
        normalized_variables.append(next_item)

    if changed:
        logger.info("Normalized start variables config: compacted select options to string array")
        return {**config, "variables": normalized_variables}
    return config


def _validate_workflow_definition(workflow: dict[str, Any]) -> None:
    registry = create_default_node_registry()
    planner = GraphPlanner(registry)
    planner.build_plan(workflow.get("nodes", []), workflow.get("edges", []))


def _log_skipped(skipped: list[dict[str, Any]], item: dict[str, Any]) -> None:
    """记录 skipped item（对齐 Sim types.ts logSkippedItem）。"""
    logger.warning("Skipped %s operation: %s", item.get("operationType"), item.get("reason"))
    skipped.append(item)


# ── Block Creation（对齐 Sim builders.ts createBlockFromParams）─


def _create_block_from_params(
    block_id: str,
    params: dict[str, Any],
    skipped: list[dict[str, Any]],
    validation_errors: list[dict[str, Any]],
) -> dict[str, Any]:
    """从 params 创建节点（对齐 Sim createBlockFromParams）。"""
    node_type = params.get("type")
    name = (params.get("name") or params.get("title") or "").strip()

    if not node_type:
        _log_skipped(skipped, {
            "type": "missing_required_params",
            "operationType": "add",
            "blockId": block_id,
            "reason": f"Missing required param 'type' for block '{block_id}'",
        })
        return {}

    if not name:
        _log_skipped(skipped, {
            "type": "missing_required_params",
            "operationType": "add",
            "blockId": block_id,
            "reason": f"Missing required param 'name' for block '{block_id}'",
        })
        return {}

    # 校验节点类型
    try:
        definition = _validate_node_type(node_type)
    except ValueError as exc:
        _log_skipped(skipped, {
            "type": "invalid_block_type",
            "operationType": "add",
            "blockId": block_id,
            "reason": f"Invalid node type '{node_type}' for block '{block_id}': {exc}",
        })
        return {}

    # 构建 config（兼容 inputs 和 config 两种写法）
    config = dict(params.get("inputs") or params.get("config") or {})
    if node_type == "start":
        config = _normalize_start_variables_config(config)

    node: dict[str, Any] = {
        "id": block_id,
        "type": node_type,
        "title": name,
        "description": params.get("description", ""),
        "config": config,
        "position": params.get("position") or {"x": 120, "y": 120},
        "enabled": params.get("enabled", True) if "enabled" in (params or {}) else True,
        "outputs": {},
        "data": {"category": definition.get("category", "")},
    }

    return node


# ── Handle Normalization（对齐 Sim builders.ts normalizeHandle）─


def _normalize_handle(raw_handle: str | None) -> str:
    """规范化 source handle（对齐 Sim normalizeHandle）。"""
    if not raw_handle:
        return "source"
    # "success" → "source"（Sim 约定）
    if raw_handle == "success":
        return "source"
    return raw_handle


def _node_output_handles(node: dict[str, Any]) -> list[str]:
    registry = create_default_node_registry()
    definition = registry.definition(str(node.get("type") or ""))
    if not definition:
        return []
    outputs = definition.get("outputs") or []
    handles: list[str] = []
    for item in outputs:
        if isinstance(item, dict):
            handle_id = str(item.get("id") or "").strip()
            if handle_id:
                handles.append(handle_id)
    return handles


def _resolve_source_handle(
    workflow: dict[str, Any],
    source_id: str,
    requested_handle: str | None,
) -> str:
    handle = _normalize_handle(requested_handle)
    source_node = _find_node(workflow, source_id)
    if not source_node:
        return handle

    available = _node_output_handles(source_node)
    if not available:
        return handle
    if handle in available:
        return handle
    if handle not in {"source", "success", "output"}:
        return handle
    if len(available) == 1:
        return available[0]

    used_count = sum(
        1
        for edge in workflow.get("edges", [])
        if edge.get("source") == source_id and edge.get("sourceHandle") in available
    )
    return available[min(used_count, len(available) - 1)]


# ── Edge Creation（对齐 Sim builders.ts createValidatedEdge）───


def _create_validated_edge(
    workflow: dict[str, Any],
    source_id: str,
    target_id: str,
    source_handle: str,
    target_handle: str,
    skipped: list[dict[str, Any]],
) -> bool:
    """创建边并校验（对齐 Sim createValidatedEdge）。"""
    node_ids = {n["id"] for n in workflow.get("nodes", [])}

    if source_id not in node_ids:
        _log_skipped(skipped, {
            "type": "invalid_edge_source",
            "operationType": "add_edge",
            "blockId": source_id,
            "reason": f"Edge source '{source_id}' does not exist",
        })
        return False

    if target_id not in node_ids:
        # 前向引用：记录为 pending，不报错（对齐 Sim deferred connections）
        return False

    # 检查重复边
    for edge in workflow.get("edges", []):
        if (edge.get("source") == source_id and edge.get("sourceHandle") == source_handle
                and edge.get("target") == target_id and edge.get("targetHandle") == target_handle):
            return True  # 已存在，跳过

    edge = {
        "id": _edge_id(workflow["id"], source_id, target_id, source_handle),
        "source": source_id,
        "sourceHandle": source_handle,
        "target": target_id,
        "targetHandle": target_handle,
    }
    workflow.setdefault("edges", []).append(edge)
    return True


# ── Add Connections As Edges（对齐 Sim builders.ts）────────────


def _add_connections_as_edges(
    workflow: dict[str, Any],
    block_id: str,
    connections: dict[str, Any],
    skipped: list[dict[str, Any]],
) -> None:
    """将 connections 参数转换为边。

    connections 语义：key 是上游 sourceHandle，value 是上游节点列表。
    例：{"source": ["start"]} 表示 edge: start(source) → block_id。
    例：{"true": ["condition_1"]} 表示 edge: condition_1(true) → block_id。
    """
    for raw_handle, targets in connections.items():
        if targets is None:
            continue

        target_list: list[Any] = []
        if isinstance(targets, str):
            target_list = [targets]
        elif isinstance(targets, dict):
            target_list = [targets]
        elif isinstance(targets, list):
            target_list = targets
        else:
            continue

        for target in target_list:
            explicit_source_handle = None
            if isinstance(target, str):
                upstream_id = target
            elif isinstance(target, dict) and target.get("block"):
                upstream_id = target["block"]
                explicit_source_handle = target.get("sourceHandle")
            else:
                continue

            requested_handle = explicit_source_handle or raw_handle
            source_handle = _resolve_source_handle(workflow, upstream_id, requested_handle)
            _create_validated_edge(workflow, upstream_id, block_id, source_handle, "target", skipped)


# ── Operation Handlers（对齐 Sim operations.ts）────────────────


def _handle_add(
    workflow: dict[str, Any],
    op: EditWorkflowOperation,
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
    op: EditWorkflowOperation,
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
        if node.get("type") == "start" and isinstance(inputs, dict):
            inputs = _normalize_start_variables_config(inputs)
        merge = params.get("merge", True)
        if merge:
            node["config"] = {**(node.get("config") or {}), **inputs}
        else:
            node["config"] = inputs

    # connections：替换该节点所有入边，延迟到 pass 2
    connections = params.get("connections")
    if connections is not None:
        # connections.source 里的节点是上游，所以删的是 target == block_id 的边（入边）
        workflow["edges"] = [e for e in workflow.get("edges", []) if e.get("target") != op.block_id]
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
    op: EditWorkflowOperation,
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


# ── Operation Ordering（对齐 Sim engine.ts orderOperations）────


def _order_operations(operations: list[EditWorkflowOperation]) -> list[EditWorkflowOperation]:
    """操作排序：delete → add → edit（对齐 Sim orderOperations）。"""
    deletes = [op for op in operations if op.operation_type == "delete"]
    adds = [op for op in operations if op.operation_type == "add"]
    edits = [op for op in operations if op.operation_type == "edit"]
    return deletes + adds + edits


# ── ID Normalization（对齐 Sim builders.ts normalizeBlockIdsInOperations）──


def _is_node_type(value: str) -> bool:
    """检查字符串是否是已注册的节点类型名称。"""
    registry = create_default_node_registry()
    return registry.definition(value) is not None


def _normalize_block_ids(
    operations: list[EditWorkflowOperation],
    workflow_id: str,
) -> tuple[list[EditWorkflowOperation], dict[str, str]]:
    """将 LLM 生成的非标准 ID 转换为内部 ID。

    注意：如果 block_id 本身是已注册的节点类型名称（如 "translate"、"llm"），
    说明 LLM 把节点类型误当作 block_id，此时不做归一化，避免将 params.type
    也替换为 UUID 导致节点类型校验失败。
    """
    id_mapping: dict[str, str] = {}

    for op in operations:
        if op.operation_type == "add" and op.block_id and not _is_uuid(op.block_id):
            # LLM 可能把节点类型名当作 block_id（如 "translate"），此时不应归一化
            if _is_node_type(op.block_id):
                continue
            new_id = _node_id(workflow_id, "block")
            id_mapping[op.block_id] = new_id
            op.block_id = new_id

    if not id_mapping:
        return operations, id_mapping

    for op in operations:
        if op.params:
            _update_refs_in_dict(op.params, id_mapping)

    return operations, id_mapping


_UUID_PART_LENGTHS = (8, 4, 4, 4, 12)


def _is_uuid(value: str) -> bool:
    if not value or not isinstance(value, str):
        return False
    parts = value.split("-")
    return len(parts) == 5 and all(len(p) == _UUID_PART_LENGTHS[i] for i, p in enumerate(parts))


def _update_refs_in_dict(d: dict[str, Any], mapping: dict[str, str]) -> None:
    for key, value in d.items():
        if isinstance(value, str) and value in mapping:
            d[key] = mapping[value]
        elif isinstance(value, dict):
            _update_refs_in_dict(value, mapping)
        elif isinstance(value, list):
            for i, item in enumerate(value):
                if isinstance(item, str) and item in mapping:
                    value[i] = mapping[item]
                elif isinstance(item, dict):
                    _update_refs_in_dict(item, mapping)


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


# ── Lint（对齐 Sim lint.ts lintEditedWorkflowState）────────────


def _lint_workflow(workflow: dict[str, Any]) -> dict[str, Any]:
    """工作流 lint 检查（对齐 Sim lintEditedWorkflowState）。

    新增：校验 end 节点 outputs 中 {{xxx.output}} 引用的 xxx 是否为
    实际存在的节点 ID，防止 LLM 传入虚构名称导致运行时失败。
    """
    import re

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
    # 匹配 {{nodeId.output}} 但不匹配 {{start.varName}} 等变量引用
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


# ── Main Engine（对齐 Sim engine.ts applyOperationsToWorkflowState）──


OPERATION_HANDLERS: dict[str, Any] = {
    "delete": _handle_delete,
    "add": _handle_add,
    "edit": _handle_edit,
}


def _apply_operations(
    workflow: dict[str, Any],
    operations: list[EditWorkflowOperation],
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

    # Pass 4：DAG 校验（软警告：记录错误但不阻断，让 LLM 在下一步自我修正）
    try:
        _validate_workflow_definition(workflow)
    except WorkflowValidationError as exc:
        logger.warning("DAG validation failed (non-blocking): %s", exc)
        ctx["validation_errors"].append({
            "blockId": "",
            "error": str(exc),
        })

    # Pass 5：Lint
    lint = _lint_workflow(workflow)

    diff = _workflow_diff(before, workflow)

    return {
        "workflow": workflow,
        "diff": diff,
        "lint": lint,
        "skipped": ctx["skipped_items"],
        "validationErrors": ctx["validation_errors"],
    }


# ── Tool Executor ──────────────────────────────────────────────


def _lenient_json_loads(text: str) -> Any:
    """容错 JSON 解析，处理 mimo 等弱模型输出的格式瑕疵。

    策略：
    1. 直接 json.loads
    2. 去掉尾部逗号重试
    3. 逐字符补全未闭合的括号/引号重试
    """
    import json as _json

    # 1. 直接解析
    try:
        result = _json.loads(text)
        logger.debug("_lenient_json_loads: direct parse OK")
        return result
    except (ValueError, TypeError) as e:
        logger.debug("_lenient_json_loads: direct parse failed: %s", e)

    # 2. 去掉尾部逗号（数组/对象最后一个元素后的逗号）
    import re
    fixed = re.sub(r',\s*([}\]])', r'\1', text)
    try:
        result = _json.loads(fixed)
        logger.debug("_lenient_json_loads: trailing-comma fix OK")
        return result
    except (ValueError, TypeError):
        pass

    def _close_fragment(fragment: str) -> Any:
        stack = []
        in_string = False
        escape_next = False
        for ch in fragment:
            if escape_next:
                escape_next = False
                continue
            if ch == '\\' and in_string:
                escape_next = True
                continue
            if ch == '"' and not escape_next:
                in_string = not in_string
                continue
            if not in_string:
                if ch in ('{', '['):
                    stack.append(ch)
                elif ch == '}' and stack and stack[-1] == '{':
                    stack.pop()
                elif ch == ']' and stack and stack[-1] == '[':
                    stack.pop()

        suffix = ''
        if in_string:
            suffix += '"'
        for bracket in reversed(stack):
            suffix += '}' if bracket == '{' else ']'
        attempt = fragment + suffix
        return _json.loads(attempt), suffix

    # 3. 逐字符补全未闭合的括号和引号
    stack = []
    in_string = False
    escape_next = False
    for ch in text:
        if escape_next:
            escape_next = False
            continue
        if ch == '\\' and in_string:
            escape_next = True
            continue
        if ch == '"' and not escape_next:
            in_string = not in_string
            continue
        if not in_string:
            if ch in ('{', '['):
                stack.append(ch)
            elif ch == '}' and stack and stack[-1] == '{':
                stack.pop()
            elif ch == ']' and stack and stack[-1] == '[':
                stack.pop()

    suffix = ('"' if in_string else '') + ''.join('}' if bracket == '{' else ']' for bracket in reversed(stack))
    if suffix:
        try:
            result, added_suffix = _close_fragment(text)
            logger.warning("_lenient_json_loads: bracket-fix OK, added suffix=%r", added_suffix)
            return result
        except (ValueError, TypeError):
            pass

    # 4. 针对尾部损坏/截断：回退到报错位置前最后一个安全分隔符，再补全括号
    try:
        _json.loads(text)
    except _json.JSONDecodeError as exc:
        if exc.pos and exc.pos < len(text):
            prefix = text[:exc.pos]
            candidates: list[str] = []
            for sep in [',', '{', '[']:
                idx = prefix.rfind(sep)
                if idx > 0:
                    candidate = prefix[:idx]
                    candidate = candidate.rstrip(', \r\n\t')
                    if candidate:
                        candidates.append(candidate)
            for candidate in candidates:
                try:
                    result, added_suffix = _close_fragment(candidate)
                    logger.warning(
                        "_lenient_json_loads: truncation-recovery OK, errorPos=%d trimmedChars=%d added suffix=%r",
                        exc.pos,
                        len(text) - len(candidate),
                        added_suffix,
                    )
                    return result
                except (ValueError, TypeError):
                    continue

    logger.warning("_lenient_json_loads: all attempts failed, input=%s", repr(text)[:300])
    return text  # 返回原始字符串，让上层处理


def _coerce_operations(raw: Any) -> list[dict[str, Any]]:
    """兼容解析 LLM 发送的非标 operations 格式。

    使用统一别名表，一次性覆盖主流 LLM 的字段名变体（camelCase、
    缩写、同义词等），无需逐模型适配。

    已覆盖模型族：OpenAI / Qwen / DeepSeek / Gemini / Claude / mimo 等
    """
    logger.debug("_coerce_operations input: type=%s, repr=%s", type(raw).__name__, repr(raw)[:500])
    if isinstance(raw, str):
        raw = _lenient_json_loads(raw)

    if isinstance(raw, dict):
        if "operations" in raw:
            raw = raw["operations"]
        elif "ops" in raw:
            raw = raw["ops"]
        else:
            raw = [raw]

    if not isinstance(raw, list):
        return []

    # ── 统一别名表 ──
    # key = 规范字段名, value = 按优先级排列的别名列表（不含规范名自身）
    _OP_ALIASES: dict[str, list[str]] = {
        "operation_type": ["op", "operationType", "operation_type"],
        "block_id":       ["id", "nodeId", "blockId", "block_id"],
    }
    _PARAM_ALIASES: dict[str, list[str]] = {
        "type":        ["nodeType"],
        "name":        ["title"],
        "config":      ["config", "inputs"],
        "description": ["description"],
        "connections": ["connections"],
        "position":    ["position"],
    }
    # 规范操作类型值的映射（LLM 可能传各种缩写）
    _OP_TYPE_VALUES: dict[str, str] = {
        "create": "add",
        "insert": "add",
        "update": "edit",
        "modify": "edit",
        "remove": "delete",
    }

    def _pick(d: dict, canonical: str, aliases: list[str]) -> None:
        """从 d 中找到 canonical 或任一 alias 的值，写入 canonical 并删除所有别名。"""
        if canonical in d:
            return
        for alias in aliases:
            if alias in d:
                d[canonical] = d.pop(alias)
                # 删除其余别名（避免残留）
                for other in aliases:
                    if other != alias and other in d:
                        d.pop(other)
                return

    result: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        op = dict(item)  # shallow copy

        # ── 顶层字段标准化 ──
        _pick(op, "operation_type", _OP_ALIASES["operation_type"])
        _pick(op, "block_id", _OP_ALIASES["block_id"])

        # 规范化操作类型值（add/edit/delete）
        if "operation_type" in op:
            op["operation_type"] = _OP_TYPE_VALUES.get(op["operation_type"], op["operation_type"])

        # ── 扁平字段 → params ──
        params = op.pop("params", None) or {}

        # config / inputs 作为顶层字段时，提取到 params["config"]
        # 注意：LLM 可能把节点配置直接放在顶层而非 params 内
        for alias in ["config", "inputs"]:
            if alias in op:
                if "config" not in params:
                    params["config"] = op.pop(alias)
                else:
                    op.pop(alias, None)

        # 其他 params 别名
        for canonical, aliases in _PARAM_ALIASES.items():
            if canonical == "config":
                continue  # 已处理
            if canonical in params:
                # params 里已有规范名，跳过
                for alias in aliases:
                    op.pop(alias, None)
                continue
            for alias in aliases:
                if alias in op:
                    params[canonical] = op.pop(alias)
                    # 删除其余别名
                    for other in aliases:
                        if other != alias and other in op:
                            op.pop(other)
                    break

        if params:
            op["params"] = params

        # ── 清理无关字段，只保留规范字段 ──
        for key in list(op.keys()):
            if key not in ("operation_type", "block_id", "params"):
                op.pop(key, None)

        result.append(op)

    return result


async def _edit_workflow_executor(
    payload: dict[str, Any],
    session: AsyncSession | None,
) -> AgentToolExecutionResult:
    workflow_id = payload["workflow_id"]
    operations_raw = payload.get("operations") or []
    dry_run = payload.get("dry_run", False)

    if not operations_raw:
        raise ValueError("operations are required and must be an array")

    workflow = await _load_workflow(session, workflow_id)

    # model_validator 已完成 coerce，这里直接校验每个 operation
    operations = [EditWorkflowOperation.model_validate(op) for op in operations_raw]

    # 规范化 block ID（对齐 Sim normalizeBlockIdsInOperations）
    operations, id_mapping = _normalize_block_ids(operations, workflow_id)
    if id_mapping:
        logger.info("Normalized block IDs: %s", id_mapping)

    result = _apply_operations(workflow, operations)

    # 持久化（仅在非 dryRun 模式）
    if not dry_run:
        await _persist_workflow(session, result["workflow"])
    else:
        logger.info("dryRun mode: skipping persist for workflow=%s", workflow_id)

    wf = result["workflow"]
    lint = result["lint"]
    skipped = result["skipped"]
    validation_errors = result["validationErrors"]

    # 构建 lint 消息（对齐 Sim formatWorkflowLintMessage）
    lint_message = None
    if lint["hasIssues"]:
        parts = []
        if lint["orphanBlocks"]:
            names = ", ".join(f'"{b["blockName"] or b["blockId"]}"' for b in lint["orphanBlocks"])
            parts.append(f"无入边的节点：{names}")
        if lint["deadEndBlocks"]:
            names = ", ".join(f'"{b["blockName"] or b["blockId"]}"' for b in lint["deadEndBlocks"])
            parts.append(f"无出边的节点：{names}")
        if lint["danglingEdges"]:
            refs = ", ".join(f'{e["source"]}→{e["target"]}' for e in lint["danglingEdges"])
            parts.append(f"悬挂边：{refs}")
        if lint.get("invalidReferences"):
            refs = ", ".join(f'{r["reference"]}（节点 {r["missingId"]} 不存在）' for r in lint["invalidReferences"])
            parts.append(f"无效的输出引用：{refs}。请使用实际的节点 ID，例如 {{{{nodeId.output}}}}")
        lint_message = f"工作流存在问题，请修复：{'; '.join(parts)}"

    # 分离 genuinely skipped vs deferred（对齐 Sim）
    genuine_skipped = [s for s in skipped if not _is_deferred_skipped(s)]
    deferred_items = [s for s in skipped if _is_deferred_skipped(s)]

    # 分离 DAG 校验错误和输入校验错误
    dag_errors = [e for e in validation_errors if not e.get("blockId")]
    input_error_items = [e for e in validation_errors if e.get("blockId")]

    # 构建输入校验错误消息
    input_errors = None
    input_message = None
    if input_error_items:
        input_errors = [f'Block "{e["blockId"]}": {e["error"]}' for e in input_error_items]
        input_message = f"{len(input_errors)} 个输入因校验错误被拒绝。工作流已用有效输入更新。错误：{'; '.join(input_errors)}"

    # 构建 DAG 校验错误消息
    dag_errors_list = None
    dag_message = None
    if dag_errors:
        dag_errors_list = [e["error"] for e in dag_errors]
        dag_message = "工作流连接存在问题：" + "; ".join(dag_errors_list) + "。请在下一步修复节点连线。"

    # 构建 skipped 消息
    skipped_message = None
    if genuine_skipped:
        skipped_message = f"{len(genuine_skipped)} 个操作被跳过（未应用）。详情：{'; '.join(s['reason'] for s in genuine_skipped)}"

    # 构建 deferred 消息（对齐 Sim deferredMessage）
    deferred_message = None
    if deferred_items:
        deferred_message = (
            f"{len(deferred_items)} 条边因目标节点尚不存在而被延迟。"
            "这不是错误，不需要修复：引擎会在目标节点存在后自动连线。"
            f"详情：{'; '.join(d['reason'] for d in deferred_items)}"
        )

    logger.info(
        "edit_workflow completed: workflow=%s nodes=%d edges=%d operations=%d lint=%s skipped=%d dryRun=%s",
        workflow_id,
        len(wf.get("nodes", [])),
        len(wf.get("edges", [])),
        len(operations),
        lint["hasIssues"],
        len(genuine_skipped),
        dry_run,
    )

    result_data: dict[str, Any] = {
        "workflowId": workflow_id,
        "operations": len(operations),
        "nodeCount": len(wf.get("nodes", [])),
        "edgeCount": len(wf.get("edges", [])),
        "lint": lint,
        "dryRun": dry_run,
    }
    if lint_message:
        result_data["lintMessage"] = lint_message
    if input_errors:
        result_data["inputValidationErrors"] = input_errors
        result_data["inputValidationMessage"] = input_message
    if dag_errors_list:
        result_data["dagValidationErrors"] = dag_errors_list
        result_data["dagValidationMessage"] = dag_message
    if genuine_skipped:
        result_data["skippedItems"] = genuine_skipped
        result_data["skippedItemsMessage"] = skipped_message
    if deferred_items:
        result_data["deferredConnections"] = deferred_items
        result_data["deferredMessage"] = deferred_message

    if dry_run:
        summary_text = f"[预览] 将执行 {len(operations)} 个操作，工作流将包含 {len(wf.get('nodes', []))} 个节点、{len(wf.get('edges', []))} 条连线（未实际执行）"
    else:
        summary_text = f"已执行 {len(operations)} 个操作，工作流包含 {len(wf.get('nodes', []))} 个节点、{len(wf.get('edges', []))} 条连线"
    if dag_message:
        summary_text += f"。⚠ {dag_message}"

    return AgentToolExecutionResult(
        ok=True,
        summary=summary_text,
        data=result_data,
        workflow_diff=result["diff"],
    )


# ── Registration ───────────────────────────────────────────────


def register_edit_workflow_tool(registry: AgentToolRegistry) -> None:
    registry.register(
        AgentToolDefinition(
            name="edit_workflow",
            title="编辑工作流",
            description=(
                "通过批量操作编辑工作流。支持的操作类型：\n"
                "- add：新增节点，可通过 connections 参数自动连线\n"
                "- edit：更新节点配置/名称/类型/位置，可通过 connections 替换出边\n"
                "- delete：删除节点及关联连线\n"
                "操作按 delete→add→edit 顺序执行，连线延迟到所有节点创建后处理。"
            ),
            category="workflow",
            input_model=EditWorkflowInput,
            executor=_edit_workflow_executor,
        )
    )
