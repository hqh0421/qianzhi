"""增强校验层（千智自增，Sim 无对应）。"""

from __future__ import annotations

import json
from typing import Any

from app.core.nodes import create_default_node_registry
from app.libs.logging import get_logger

from .helpers import _find_node

logger = get_logger("agent.tools.edit_workflow.validation")


def _field_error(block_id: str, block_type: str, field: str, value: Any, error: str) -> dict[str, Any]:
    return {
        "blockId": block_id,
        "blockType": block_type,
        "field": field,
        "value": value,
        "error": error,
        "reason": error,
    }


def _is_string_field(field_type: str) -> bool:
    return field_type in {
        "input",
        "textarea",
        "select",
        "dropdown",
        "variable",
        "model-select",
        "knowledge-base-selector",
    }


def _is_list_of_message_dicts(value: Any) -> bool:
    if not isinstance(value, list):
        return False
    for item in value:
        if not isinstance(item, dict):
            return False
        if not isinstance(item.get("role"), str):
            return False
        if not isinstance(item.get("content"), str):
            return False
    return True


def _is_list_of_named_dicts(value: Any) -> bool:
    if not isinstance(value, list):
        return False
    for item in value:
        if isinstance(item, str):
            continue
        if not isinstance(item, dict):
            return False
        if not isinstance(item.get("name") or item.get("skillId") or item.get("id"), str):
            return False
    return True


def _is_valid_for_field_type(field_type: str | None, value: Any) -> bool:
    if field_type is None:
        return True
    if _is_string_field(field_type):
        return isinstance(value, str)
    if field_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if field_type in {"boolean", "switch"}:
        return isinstance(value, bool)
    if field_type in {"variables", "end-outputs", "list"}:
        return isinstance(value, list)
    if field_type in {"json", "condition-builder"}:
        return isinstance(value, (dict, list, str))
    if field_type == "code":
        return isinstance(value, (str, dict, list))
    if field_type == "tool-selector":
        return _is_list_of_named_dicts(value)
    if field_type == "skill-selector":
        return _is_list_of_named_dicts(value)
    if field_type == "messages-input":
        return _is_list_of_message_dicts(value)
    return True


def validate_inputs_for_block(
    block_type: str,
    inputs: dict[str, Any],
    block_id: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Validate and filter config inputs for a block, matching Sim's tool behavior.

    Unknown fields and type-invalid values are rejected from the returned config
    and surfaced as validation errors. UI-only conditional visibility is ignored:
    any field declared in the node catalog is accepted.
    """
    registry = create_default_node_registry()
    definition = registry.definition(block_type)
    if not definition:
        logger.warning("Unknown block type: %s, skipping input validation", block_type)
        return inputs, []

    sub_blocks = definition.get("subBlocks") or []
    field_defs = {
        str(field.get("id")): field
        for field in sub_blocks
        if isinstance(field, dict) and field.get("id")
    }

    valid_inputs: dict[str, Any] = {}
    errors: list[dict[str, Any]] = []
    for key, value in (inputs or {}).items():
        field_def = field_defs.get(str(key))
        if not field_def:
            if block_type in {"loop", "parallel"}:
                valid_inputs[key] = value
                continue
            errors.append(_field_error(
                block_id,
                block_type,
                str(key),
                value,
                f'Unknown input field "{key}" for block type "{block_type}"',
            ))
            continue

        field_type = field_def.get("type")
        if _is_valid_for_field_type(field_type, value):
            valid_inputs[key] = value
            continue

        errors.append(_field_error(
            block_id,
            block_type,
            str(key),
            value,
            f'Field "{key}" in block "{block_id}" has invalid type for "{field_type}"',
        ))

    return valid_inputs, errors


def validate_data_bindings(value: Any, block_id: str) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    """Normalize the data-flow contract accepted by the Copilot edit protocol.

    Graph-level source existence, reachability and output-schema checks remain
    the responsibility of GraphPlanner after all batch operations are applied.
    """
    if not isinstance(value, list):
        return [], [_field_error(block_id, "", "dataBindings", value, "dataBindings must be an array")]

    valid_bindings: list[dict[str, str]] = []
    errors: list[dict[str, Any]] = []
    for index, item in enumerate(value):
        field = f"dataBindings[{index}]"
        if not isinstance(item, dict):
            errors.append(_field_error(block_id, "", field, item, "Data binding must be an object"))
            continue
        source_node_id = str(item.get("sourceNodeId") or "").strip()
        source_output = str(item.get("sourceOutput") or "output").strip()
        target_field = str(item.get("targetField") or "").strip()
        if not source_node_id or not target_field:
            errors.append(_field_error(
                block_id,
                "",
                field,
                item,
                "Data binding requires sourceNodeId and targetField",
            ))
            continue
        binding = {
            "sourceNodeId": source_node_id,
            "sourceOutput": source_output or "output",
            "targetField": target_field,
        }
        target_type = str(item.get("targetType") or "").strip().lower()
        if target_type:
            if target_type not in {"string", "number", "boolean", "object", "array", "file", "any"}:
                errors.append(_field_error(block_id, "", f"{field}.targetType", target_type, "Unsupported targetType"))
                continue
            binding["targetType"] = target_type
        valid_bindings.append(binding)
    return valid_bindings, errors


def _condition_branch_ids_from_config(config: dict[str, Any]) -> list[str]:
    if_else_config = config.get("ifElseConfig")
    if not isinstance(if_else_config, dict):
        return []
    branches = if_else_config.get("_targetBranches") or []
    result: list[str] = []
    if isinstance(branches, list):
        for branch in branches:
            if isinstance(branch, dict) and branch.get("id"):
                result.append(str(branch["id"]))
    return result


def _router_branch_ids_from_config(config: dict[str, Any]) -> list[str]:
    routes = config.get("routes")
    if isinstance(routes, str):
        try:
            routes = json.loads(routes)
        except ValueError:
            return []
    result: list[str] = []
    if isinstance(routes, list):
        for route in routes:
            if isinstance(route, dict) and route.get("id"):
                result.append(str(route["id"]))
    return result


def validate_condition_handle(source_handle: str, block_id: str, config: dict[str, Any]) -> dict[str, Any]:
    branch_ids = _condition_branch_ids_from_config(config)
    if not branch_ids:
        if source_handle in {"true", "false"}:
            return {"valid": True, "normalizedHandle": source_handle}
        return {"valid": False, "error": f'Invalid condition handle "{source_handle}" - no branches defined'}

    handle_to_normalized: dict[str, str] = {}
    for index, branch_id in enumerate(branch_ids):
        normalized = branch_id
        handle_to_normalized[branch_id] = normalized
        if index == 0:
            handle_to_normalized["if"] = normalized
            handle_to_normalized["true"] = normalized
            handle_to_normalized[f"condition-{block_id}-if"] = normalized
        elif index == len(branch_ids) - 1:
            handle_to_normalized["else"] = normalized
            handle_to_normalized["false"] = normalized
            handle_to_normalized[f"condition-{block_id}-else"] = normalized
        else:
            simple = f"else-if-{index - 1}"
            handle_to_normalized[simple] = normalized
            handle_to_normalized[f"condition-{block_id}-{simple}"] = normalized

    normalized = handle_to_normalized.get(source_handle)
    if normalized:
        return {"valid": True, "normalizedHandle": normalized}
    return {
        "valid": False,
        "error": f'Invalid condition handle "{source_handle}". Valid handles: {", ".join(branch_ids)}',
    }


def validate_router_handle(source_handle: str, block_id: str, config: dict[str, Any]) -> dict[str, Any]:
    route_ids = _router_branch_ids_from_config(config)
    if not route_ids:
        if source_handle == "source":
            return {"valid": True}
        return {"valid": False, "error": f'Invalid router handle "{source_handle}" - no routes defined'}

    handle_to_normalized: dict[str, str] = {}
    prefix = f"router-{block_id}-"
    for index, route_id in enumerate(route_ids):
        normalized = f"router-{route_id}"
        handle_to_normalized[normalized] = normalized
        handle_to_normalized[f"route-{index}"] = normalized
        handle_to_normalized[f"{prefix}route-{index + 1}"] = normalized

    normalized = handle_to_normalized.get(source_handle)
    if normalized:
        return {"valid": True, "normalizedHandle": normalized}
    return {
        "valid": False,
        "error": f'Invalid router handle "{source_handle}". Valid handles: {", ".join(f"route-{i}" for i in range(len(route_ids)))}',
    }


def _classifier_branch_ids_from_config(config: dict[str, Any]) -> list[str]:
    """读取分类器声明的分类分支 id（id 优先，name 回退），与 GraphPlanner 保持一致。"""
    categories = config.get("categories")
    if isinstance(categories, str):
        try:
            categories = json.loads(categories)
        except ValueError:
            return []
    if categories is None:
        categories = config.get("classes") or []
    result: list[str] = []
    if isinstance(categories, list):
        for raw in categories:
            if isinstance(raw, dict):
                handle = str(raw.get("id") or raw.get("name") or raw.get("label") or "").strip()
                if handle:
                    result.append(handle)
    return result


def validate_classifier_handle(source_handle: str, block_id: str, config: dict[str, Any]) -> dict[str, Any]:
    branch_ids = _classifier_branch_ids_from_config(config)
    if not branch_ids:
        if source_handle == "source":
            return {"valid": True}
        return {"valid": False, "error": f'Invalid classifier handle "{source_handle}" - no categories defined'}
    if source_handle in branch_ids:
        return {"valid": True, "normalizedHandle": source_handle}
    return {
        "valid": False,
        "error": f'Invalid classifier handle "{source_handle}". Valid handles: {", ".join(branch_ids)}',
    }



def validate_source_handle_for_block(
    source_handle: str,
    source_block_type: str,
    source_block: dict[str, Any],
) -> dict[str, Any]:
    if source_handle == "error":
        return {"valid": True}

    config = source_block.get("config") or {}
    if source_block_type == "loop":
        if source_handle in {"loop-start-source", "loop-end-source", "item", "done"}:
            return {"valid": True}
        return {"valid": False, "error": f'Invalid source handle "{source_handle}" for loop block'}
    if source_block_type == "parallel":
        if source_handle in {"parallel-start-source", "parallel-end-source", "source", "output"}:
            return {"valid": True}
        return {"valid": False, "error": f'Invalid source handle "{source_handle}" for parallel block'}
    if source_block_type == "condition":
        return validate_condition_handle(source_handle, str(source_block.get("id") or ""), config)
    if source_block_type == "classifier":
        # 已声明 categories 时按分类 id 校验；未声明时退化为通用数据输出校验。
        if _classifier_branch_ids_from_config(config):
            return validate_classifier_handle(source_handle, str(source_block.get("id") or ""), config)
    if source_block_type == "router":
        # 已声明 routes 时按 router-{route_id} 校验；未声明时接受 source 或 router- 前缀（直通）。
        if _router_branch_ids_from_config(config):
            return validate_router_handle(source_handle, str(source_block.get("id") or ""), config)
        if source_handle == "source" or source_handle.startswith("router-"):
            return {"valid": True}
        return {"valid": False, "error": f'Invalid source handle "{source_handle}" for router block'}
    if source_block_type == "router_v2":
        return validate_router_handle(source_handle, str(source_block.get("id") or ""), config)

    available = {
        str(item.get("id"))
        for item in (create_default_node_registry().definition(source_block_type) or {}).get("outputs", [])
        if isinstance(item, dict) and item.get("id")
    }
    if not available:
        return {"valid": True}
    if source_handle in available:
        return {"valid": True}
    if source_handle in {"source", "success"} and len(available) == 1:
        return {"valid": True, "normalizedHandle": next(iter(available))}
    return {
        "valid": False,
        "error": f'Invalid source handle "{source_handle}" for {source_block_type} block. Valid handles: {", ".join(sorted(available))}',
    }


def validate_target_handle(target_handle: str) -> dict[str, Any]:
    if target_handle == "target":
        return {"valid": True}
    return {"valid": False, "error": f'Invalid target handle "{target_handle}". Expected "target"'}


def _detect_operation_conflicts(
    operations: list,
    workflow: dict[str, Any],
) -> list[dict[str, Any]]:
    """检测操作之间的冲突。

    冲突类型：
    1. 同一 block 被 add 和 delete 同时操作
    2. 同一 block 被 edit 和 delete 同时操作
    3. 同一 block 被多次 add（重复创建）
    4. 删除不存在的 block
    5. 编辑不存在的 block
    """
    conflicts: list[dict[str, Any]] = []
    existing_node_ids = {n.get("id") for n in workflow.get("nodes", [])}

    # 按 block_id 分组操作
    ops_by_block: dict[str, list] = {}
    for op in operations:
        if op.block_id:
            ops_by_block.setdefault(op.block_id, []).append(op)

    for block_id, ops in ops_by_block.items():
        op_types = {op.operation_type for op in ops}

        # 冲突 1: add + delete 同一 block
        if "add" in op_types and "delete" in op_types:
            conflicts.append({
                "type": "conflicting_operations",
                "blockId": block_id,
                "operations": list(op_types),
                "reason": f"Block '{block_id}' has both 'add' and 'delete' operations",
            })

        # 冲突 2: edit + delete 同一 block
        if "edit" in op_types and "delete" in op_types:
            conflicts.append({
                "type": "conflicting_operations",
                "blockId": block_id,
                "operations": list(op_types),
                "reason": f"Block '{block_id}' has both 'edit' and 'delete' operations",
            })

        # 冲突 3: 多次 add 同一 block
        add_count = sum(1 for op in ops if op.operation_type == "add")
        if add_count > 1:
            conflicts.append({
                "type": "duplicate_add",
                "blockId": block_id,
                "count": add_count,
                "reason": f"Block '{block_id}' has {add_count} 'add' operations",
            })

        # 冲突 4: 删除不存在的 block（仅当没有 add 操作时）
        if "delete" in op_types and "add" not in op_types and block_id not in existing_node_ids:
            conflicts.append({
                "type": "delete_nonexistent",
                "blockId": block_id,
                "reason": f"Cannot delete block '{block_id}': does not exist",
            })

        # 冲突 5: 编辑不存在的 block（仅当没有 add 操作时）
        if "edit" in op_types and "add" not in op_types and block_id not in existing_node_ids:
            conflicts.append({
                "type": "edit_nonexistent",
                "blockId": block_id,
                "reason": f"Cannot edit block '{block_id}': does not exist",
            })

    return conflicts


def _validate_operations_before_apply(
    operations: list,
    workflow: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """操作预验证，返回 (conflicts, validation_errors)。

    在应用操作之前检测潜在问题，让 LLM 有机会修正。
    """
    # 1. 检测操作冲突
    conflicts = _detect_operation_conflicts(operations, workflow)

    # Config input validation is applied inside add/edit handlers so invalid
    # fields can be filtered from the actual workflow state, matching Sim.
    return conflicts, []
