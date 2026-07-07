"""增强校验层（千智自增，Sim 无对应）。"""

from __future__ import annotations

from typing import Any

from app.core.nodes import create_default_node_registry
from app.libs.logging import get_logger

from .helpers import _find_node

logger = get_logger("agent.tools.edit_workflow.validation")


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


def _validate_node_config(
    node_type: str,
    config: dict[str, Any],
    block_id: str,
) -> list[dict[str, Any]]:
    """验证节点配置是否符合类型定义。

    检查：
    1. 必填字段是否存在
    2. 字段类型是否匹配（基础检查）
    """
    errors: list[dict[str, Any]] = []
    registry = create_default_node_registry()
    definition = registry.definition(node_type)

    if not definition:
        return errors

    # 获取 subBlocks 定义（字段定义）
    sub_blocks = definition.get("subBlocks", [])
    if not sub_blocks:
        return errors

    for field_def in sub_blocks:
        field_id = field_def.get("id")
        is_required = field_def.get("required", False)
        field_type = field_def.get("type")

        if not field_id:
            continue

        # 检查必填字段
        if is_required and field_id not in config:
            errors.append({
                "type": "missing_required_field",
                "blockId": block_id,
                "fieldId": field_id,
                "fieldType": field_type,
                "reason": f"Required field '{field_id}' is missing in block '{block_id}'",
            })

        # 基础类型检查
        if field_id in config and config[field_id] is not None:
            value = config[field_id]
            if not _is_valid_for_field_type(field_type, value):
                errors.append({
                    "type": "invalid_field_type",
                    "blockId": block_id,
                    "fieldId": field_id,
                    "expectedType": field_type,
                    "actualType": type(value).__name__,
                    "reason": f"Field '{field_id}' in block '{block_id}' has invalid type",
                })

    return errors


def _validate_operations_before_apply(
    operations: list,
    workflow: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """操作预验证，返回 (conflicts, validation_errors)。

    在应用操作之前检测潜在问题，让 LLM 有机会修正。
    """
    # 1. 检测操作冲突
    conflicts = _detect_operation_conflicts(operations, workflow)

    # 2. 验证 add/edit 操作的节点配置
    validation_errors: list[dict[str, Any]] = []
    for op in operations:
        if op.operation_type == "add":
            params = op.params or {}
            node_type = params.get("type")
            if node_type:
                config = dict(params.get("inputs") or params.get("config") or {})
                errors = _validate_node_config(node_type, config, op.block_id)
                validation_errors.extend(errors)

        elif op.operation_type == "edit":
            params = op.params or {}
            # 对于 edit，获取当前节点类型
            existing_node = _find_node(workflow, op.block_id)
            if existing_node:
                node_type = existing_node.get("type", "")
                # 合并现有配置和更新配置
                current_config = dict(existing_node.get("config") or {})
                update_config = dict(params.get("inputs") or params.get("config") or {})
                merged_config = {**current_config, **update_config}
                errors = _validate_node_config(node_type, merged_config, op.block_id)
                validation_errors.extend(errors)

    return conflicts, validation_errors
