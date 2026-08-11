"""Built-in Copilot node catalog.

对齐 tool catalog：把 built-in node definitions 标准化后输出给 API、copilot、后续校验层共用。
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.core.nodes.catalog import get_node_definition, list_node_definitions
from app.core.nodes.registry import NodeRegistry


def _clone_port(port: dict[str, Any]) -> dict[str, Any]:
    cloned = {
        "id": str(port.get("id") or ""),
        "title": str(port.get("title") or port.get("id") or ""),
    }
    if port.get("valueType") is not None:
        cloned["valueType"] = str(port.get("valueType") or "any")
    return cloned


def _clone_sub_block(field: dict[str, Any]) -> dict[str, Any]:
    copied = {
        "id": str(field.get("id") or ""),
        "title": str(field.get("title") or field.get("id") or ""),
        "type": str(field.get("type") or "any"),
        "required": bool(field.get("required")),
    }
    if "defaultValue" in field:
        copied["defaultValue"] = deepcopy(field.get("defaultValue"))
    if field.get("placeholder") is not None:
        copied["placeholder"] = str(field.get("placeholder"))
    if field.get("options") is not None:
        copied["options"] = list(field.get("options") or [])
    if field.get("helper") is not None:
        copied["helper"] = str(field.get("helper"))
    if field.get("condition") is not None:
        copied["condition"] = deepcopy(field.get("condition"))
    return copied


def build_node_schema(definition: dict[str, Any], *, handler_available: bool) -> dict[str, Any]:
    return {
        "type": str(definition.get("type") or ""),
        "name": str(definition.get("name") or ""),
        "description": str(definition.get("description") or ""),
        "category": str(definition.get("category") or ""),
        "nodeCategory": str(definition.get("nodeCategory") or "blocks"),
        "priority": str(definition.get("priority") or "P9"),
        "inputs": [_clone_port(item) for item in definition.get("inputs") or []],
        "outputs": [_clone_port(item) for item in definition.get("outputs") or []],
        "runtimeInputs": [_clone_port(item) for item in definition.get("runtimeInputs") or []],
        "flow": deepcopy(definition.get("flow") or {}),
        "subBlocks": [_clone_sub_block(item) for item in definition.get("subBlocks") or []],
        "handlerAvailable": handler_available,
    }


def get_node_schema(node_type: str, registry: NodeRegistry) -> dict[str, Any] | None:
    definition = get_node_definition(node_type)
    if not definition:
        return None
    return build_node_schema(definition, handler_available=registry.has(node_type))


def build_exposed_node_catalog(registry: NodeRegistry) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    for definition in list_node_definitions():
        node_type = str(definition.get("type") or "")
        nodes.append(build_node_schema(definition, handler_available=registry.has(node_type)))
    return sorted(
        nodes,
        key=lambda item: (
            str(item.get("priority") or "P9"),
            str(item.get("category") or ""),
            str(item.get("name") or ""),
        ),
    )
