"""节点/边构建器和 handle 规范化（对齐 Sim builders.ts）。"""

from __future__ import annotations

import hashlib
from typing import Any

from app.core.nodes import create_default_node_registry
from app.libs.logging import get_logger

from .helpers import (
    _edge_id,
    _find_node,
    _log_skipped,
    _normalize_start_variables_config,
    _validate_node_type,
)
from .validation import (
    validate_data_bindings,
    validate_inputs_for_block,
    validate_source_handle_for_block,
    validate_target_handle,
)

logger = get_logger("agent.tools.edit_workflow.builders")


# ── Condition Config Normalization ──────────────────────────────


def _normalize_condition_config(config: dict[str, Any]) -> None:
    """自动对齐 condition 节点的 case_id 与 _targetBranches ID。

    LLM 生成 cases 时经常使用 "true"/"false" 等默认 case_id，
    而 _targetBranches 可能使用自定义 ID（如 "consult"/"complaint"）。
    此函数按位置映射自动修正，确保 edge sourceHandle 能匹配。
    """
    if_else_config = config.get("ifElseConfig")
    if not isinstance(if_else_config, dict):
        return

    target_branches = if_else_config.get("_targetBranches")
    if not isinstance(target_branches, list) or not target_branches:
        return

    # 提取 _targetBranches 的 ID 列表
    branch_ids: list[str] = []
    for branch in target_branches:
        if isinstance(branch, dict):
            bid = str(branch.get("id") or "").strip()
            if bid:
                branch_ids.append(bid)
    if not branch_ids:
        return

    cases = if_else_config.get("cases")
    if not isinstance(cases, list) or not cases:
        return

    branch_id_set = set(branch_ids)
    # 检查是否有 case_id 不在 _targetBranches 中（需要对齐）
    needs_alignment = False
    for case in cases:
        if isinstance(case, dict):
            cid = str(case.get("case_id") or "").strip()
            if cid and cid not in branch_id_set:
                needs_alignment = True
                break

    if not needs_alignment:
        return

    # 按位置映射：第 N 个 case 对应第 N 个 branch
    # 最后一个 branch 是 ELSE 兜底分支
    for i, case in enumerate(cases):
        if not isinstance(case, dict):
            continue
        old_id = str(case.get("case_id") or "").strip()
        if old_id in branch_id_set:
            continue  # 已经对齐，跳过
        # 按位置映射
        if i < len(branch_ids):
            case["case_id"] = branch_ids[i]
        elif i == len(branch_ids) - 1:
            # 多余的 case 映射到最后一个分支（ELSE）
            case["case_id"] = branch_ids[-1]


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

    # 类型别名映射：前端 registry 只注册了 gmail，没有 email
    _TYPE_ALIASES = {"email": "gmail"}
    if node_type in _TYPE_ALIASES:
        node_type = _TYPE_ALIASES[node_type]
        params = {**params, "type": node_type}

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

    # 构建 config（兼容 inputs 和 config 两种写法），并按 Sim validateInputsForBlock 过滤无效字段
    raw_config = dict(params.get("inputs") or params.get("config") or {})
    config, input_errors = validate_inputs_for_block(node_type, raw_config, block_id)
    validation_errors.extend(input_errors)
    if node_type == "start":
        config = _normalize_start_variables_config(config)
    if node_type == "condition":
        _normalize_condition_config(config)

    data_bindings: list[dict[str, str]] = []
    if "dataBindings" in params:
        data_bindings, binding_errors = validate_data_bindings(params.get("dataBindings"), block_id)
        validation_errors.extend(binding_errors)

    node: dict[str, Any] = {
        "id": block_id,
        "type": node_type,
        "title": name,
        "description": params.get("description", ""),
        "config": config,
        # 模型不拥有布局；固定初始坐标随后由 targeted autolayout 覆盖。
        "position": {"x": 120, "y": 120},
        "enabled": params.get("enabled", True) if "enabled" in (params or {}) else True,
        "outputs": {},
        "data": {"category": definition.get("category", "")},
    }
    if "dataBindings" in params:
        node["dataBindings"] = data_bindings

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
    """获取节点的输出端口列表。

    优先从节点的动态配置（如 condition 的 _targetBranches）读取，
    否则从 registry 静态定义读取。
    """
    node_type = str(node.get("type") or "")
    config = node.get("config") or {}

    # 对于 condition 节点，优先从 _targetBranches 读取动态分支
    if node_type == "condition":
        if_else_config = config.get("ifElseConfig") or {}
        target_branches = if_else_config.get("_targetBranches") or []
        if target_branches:
            handles = []
            for branch in target_branches:
                if isinstance(branch, dict):
                    branch_id = str(branch.get("id") or "").strip()
                    if branch_id:
                        handles.append(branch_id)
            if handles:
                return handles

    # 从 registry 获取静态定义
    registry = create_default_node_registry()
    definition = registry.definition(node_type)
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

    if target_id not in node_ids:
        pending_source = _find_node(workflow, source_id)
        if pending_source:
            node_data = pending_source.get("data") or {}
            pending = node_data.get("pendingConnections") or {}
            handle_items = pending.setdefault(source_handle, [])
            target_ref = {"target": target_id, "targetHandle": target_handle}
            if target_ref not in handle_items:
                handle_items.append(target_ref)
            node_data["pendingConnections"] = pending
            pending_source["data"] = node_data

        _log_skipped(skipped, {
            "type": "invalid_edge_target",
            "operationType": "add_edge",
            "blockId": source_id,
            "reason": (
                f"Edge from '{source_id}' to '{target_id}' deferred until the target block "
                f"'{target_id}' exists"
            ),
            "details": {
                "sourceHandle": source_handle,
                "targetHandle": target_handle,
                "targetId": target_id,
            },
        })
        return False

    if source_id not in node_ids:
        _log_skipped(skipped, {
            "type": "invalid_edge_source",
            "operationType": "add_edge",
            "blockId": source_id,
            "reason": f"Edge source '{source_id}' does not exist",
            "details": {
                "sourceHandle": source_handle,
                "targetHandle": target_handle,
                "targetId": target_id,
            },
        })
        return False

    source_node = _find_node(workflow, source_id)
    source_type = str(source_node.get("type") or "") if source_node else ""
    source_validation = validate_source_handle_for_block(source_handle, source_type, source_node or {})
    if not source_validation.get("valid"):
        _log_skipped(skipped, {
            "type": "invalid_source_handle",
            "operationType": "add_edge",
            "blockId": source_id,
            "reason": source_validation.get("error") or f"Invalid source handle '{source_handle}'",
            "details": {
                "sourceHandle": source_handle,
                "targetHandle": target_handle,
                "targetId": target_id,
            },
        })
        return False

    target_validation = validate_target_handle(target_handle)
    if not target_validation.get("valid"):
        _log_skipped(skipped, {
            "type": "invalid_target_handle",
            "operationType": "add_edge",
            "blockId": source_id,
            "reason": target_validation.get("error") or f"Invalid target handle '{target_handle}'",
            "details": {
                "sourceHandle": source_handle,
                "targetHandle": target_handle,
                "targetId": target_id,
            },
        })
        return False

    final_source_handle = source_validation.get("normalizedHandle") or source_handle

    # 检查重复边
    for edge in workflow.get("edges", []):
        if (edge.get("source") == source_id and edge.get("sourceHandle") == final_source_handle
                and edge.get("target") == target_id and edge.get("targetHandle") == target_handle):
            return True  # 已存在，跳过

    edge = {
        "id": _edge_id(
            workflow["id"],
            source_id,
            target_id,
            final_source_handle,
            target_handle,
        ),
        "source": source_id,
        "sourceHandle": final_source_handle,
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

    connections 语义对齐 Sim：key 是当前 block 的 sourceHandle，value 是下游目标节点列表。
    例：block_id="start", {"source": ["llm_1"]} 表示 edge: start(source) → llm_1。
    例：block_id="condition_1", {"true": ["yes_node"]} 表示 edge: condition_1(true) → yes_node。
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
            target_handle = "target"
            if isinstance(target, str):
                target_id = target
            elif isinstance(target, dict) and target.get("block"):
                target_id = target["block"]
                target_handle = target.get("handle") or target.get("targetHandle") or "target"
            else:
                continue

            source_handle = _resolve_source_handle(workflow, block_id, raw_handle)
            _create_validated_edge(workflow, block_id, target_id, source_handle, target_handle, skipped)


# ── ID Normalization（对齐 Sim builders.ts normalizeBlockIdsInOperations）──


def _is_node_type(value: str) -> bool:
    """检查字符串是否是已注册的节点类型名称。"""
    registry = create_default_node_registry()
    return registry.definition(value) is not None


def _normalize_block_ids(
    operations: list,
    workflow_id: str,
    existing_node_ids: set[str] | None = None,
) -> tuple[list, dict[str, str]]:
    """将 LLM 生成的非标准 ID 转换为内部 ID。

    映射必须是幂等的：同一个 workflow 中相同的模型侧别名在重试或后续
    edit_workflow 调用里始终得到相同内部 ID，避免 dry-run 重试生成重复节点。
    """
    id_mapping: dict[str, str] = {}
    existing_node_ids = existing_node_ids or set()

    for op in operations:
        block_id = op.block_id
        if not block_id or _is_uuid(block_id) or block_id in existing_node_ids or block_id in {"start", "end"}:
            continue
        # Preserve the legacy shorthand where the block ID equals its node type.
        if op.operation_type == "add" and _is_node_type(block_id):
            continue
        # Existing generated IDs are already canonical even though they are not UUIDs.
        if block_id.startswith(f"{workflow_id}_block_"):
            continue
        digest = hashlib.sha1(f"{workflow_id}:block-alias:{block_id}".encode("utf-8")).hexdigest()[:10]
        id_mapping[block_id] = f"{workflow_id}_block_{digest}"

    if not id_mapping:
        return operations, id_mapping

    for op in operations:
        if op.block_id in id_mapping:
            op.block_id = id_mapping[op.block_id]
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
        if isinstance(value, dict):
            _update_refs_in_dict(value, mapping)
        elif isinstance(value, list):
            for i, item in enumerate(value):
                if isinstance(item, dict):
                    _update_refs_in_dict(item, mapping)
                elif isinstance(item, list):
                    value[i] = _update_refs_in_list(item, mapping)
                elif isinstance(item, str):
                    value[i] = _replace_ref_string(item, mapping)
        elif isinstance(value, str):
            d[key] = _replace_ref_string(value, mapping)


def _update_refs_in_list(values: list[Any], mapping: dict[str, str]) -> list[Any]:
    for i, item in enumerate(values):
        if isinstance(item, dict):
            _update_refs_in_dict(item, mapping)
        elif isinstance(item, list):
            values[i] = _update_refs_in_list(item, mapping)
        elif isinstance(item, str):
            values[i] = _replace_ref_string(item, mapping)
    return values


def _replace_ref_string(value: str, mapping: dict[str, str]) -> str:
    if value in mapping:
        return mapping[value]
    # Variable references are embedded in prompts, e.g. {alias.output}
    # or {{alias.output}}. Replace only the node-id prefix.
    updated = value
    for old_id, new_id in mapping.items():
        updated = updated.replace(f"{{{old_id}.", f"{{{new_id}.")
    return updated
