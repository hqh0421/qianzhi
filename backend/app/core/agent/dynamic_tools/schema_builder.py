from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, create_model


class DynamicToolBaseInput(BaseModel):
    model_config = ConfigDict(extra="allow")


TYPE_MAP: dict[str, tuple[Any, Any]] = {
    "string": (str, ...),
    "number": (float, ...),
    "integer": (int, ...),
    "boolean": (bool, ...),
    "object": (dict[str, Any], ...),
    "array": (list[Any], ...),
}


def build_input_model(tool_name: str, input_schema: dict[str, Any]) -> type[BaseModel]:
    properties = input_schema.get("properties") or {}
    required = set(input_schema.get("required") or [])
    field_definitions: dict[str, tuple[Any, Any]] = {}
    for field_name, field_schema in properties.items():
        schema = field_schema if isinstance(field_schema, dict) else {}
        declared_type = str(schema.get("type") or "string")
        py_type, required_marker = TYPE_MAP.get(declared_type, (Any, ...))
        default = required_marker if field_name in required else schema.get("default", None)
        field_definitions[field_name] = (
            py_type if field_name in required else py_type | None,
            Field(default=default, description=str(schema.get("description") or "")),
        )
    if not field_definitions:
        return create_model(f"{tool_name.title().replace('_', '')}Input", __base__=DynamicToolBaseInput)
    return create_model(
        f"{tool_name.title().replace('_', '')}Input",
        __base__=DynamicToolBaseInput,
        **field_definitions,
    )
