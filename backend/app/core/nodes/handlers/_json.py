"""JSON processing node handler."""

from __future__ import annotations

import json
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import resolve_path


class JsonNodeHandler(BaseNodeHandler):
    node_type = "json"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        operation = str(config.get("operation") or "parse").lower()
        raw_value = config.get("value")
        if raw_value in (None, ""):
            raw_value = self.upstream(context) or context.user_input

        try:
            result = self._run_operation(operation, raw_value, config)
        except ValueError as exc:
            return NodeExecutionResult(status="failed", output=str(exc), error=str(exc), inputs=context.inputs)

        output = self._stringify(result)
        return NodeExecutionResult(
            output=output,
            inputs=context.inputs,
            outputs={"result": result, "output": result, "operation": operation},
        )

    def _run_operation(self, operation: str, raw_value: Any, config: dict[str, Any]) -> Any:
        if operation in {"parse", "extract", "get", "set", "stringify"}:
            data = self._parse_json(raw_value)
        else:
            raise ValueError(f"JSON 节点不支持的操作：{operation}")

        if operation in {"parse"}:
            return data
        if operation == "stringify":
            return json.dumps(data, ensure_ascii=False)
        if operation in {"extract", "get"}:
            path = str(config.get("path") or "").strip()
            if not path:
                return data
            return resolve_path(data, path)
        if operation == "set":
            path = str(config.get("path") or "").strip()
            if not path:
                raise ValueError("JSON set 操作必须配置 path")
            return self._set_path(data, path, config.get("setValue"))
        return data

    def _parse_json(self, value: Any) -> Any:
        if isinstance(value, (dict, list, int, float, bool)) or value is None:
            return value
        if not isinstance(value, str) or not value.strip():
            return {}
        try:
            return json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON 解析失败：{exc.msg}") from exc

    def _set_path(self, data: Any, path: str, value: Any) -> Any:
        if not isinstance(data, dict):
            raise ValueError("JSON set 操作当前只支持对象")
        current = data
        parts = [part for part in path.split(".") if part]
        for part in parts[:-1]:
            next_value = current.get(part)
            if not isinstance(next_value, dict):
                next_value = {}
                current[part] = next_value
            current = next_value
        current[parts[-1]] = value
        return data

    def _stringify(self, value: Any) -> str:
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False, indent=2)
        return "" if value is None else str(value)
