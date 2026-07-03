"""List processing node handler."""

from __future__ import annotations

import json
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler


class ListNodeHandler(BaseNodeHandler):
    node_type = "list"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        operation = str(config.get("operation") or "normalize").lower()
        items = self._coerce_list(config.get("items") or config.get("value") or self.upstream(context) or context.user_input)

        try:
            result = self._run_operation(operation, items, config)
        except ValueError as exc:
            return NodeExecutionResult(status="failed", output=str(exc), error=str(exc), inputs=context.inputs)

        output = json.dumps(result, ensure_ascii=False, indent=2) if isinstance(result, (list, dict)) else str(result)
        return NodeExecutionResult(
            output=output,
            inputs=context.inputs,
            outputs={"items": items, "result": result, "output": result, "count": len(items), "operation": operation},
        )

    def _run_operation(self, operation: str, items: list[Any], config: dict[str, Any]) -> Any:
        if operation in {"normalize", "parse"}:
            return items
        if operation == "length":
            return len(items)
        if operation == "first":
            return items[0] if items else None
        if operation == "last":
            return items[-1] if items else None
        if operation == "join":
            separator = str(config.get("separator") if config.get("separator") is not None else "\n")
            return separator.join(str(item) for item in items)
        if operation == "slice":
            start = self._int_or_none(config.get("start")) or 0
            end = self._int_or_none(config.get("end"))
            return items[start:end]
        if operation == "filter_empty":
            return [item for item in items if item not in (None, "", [], {})]
        raise ValueError(f"列表节点不支持的操作：{operation}")

    def _coerce_list(self, value: Any) -> list[Any]:
        if isinstance(value, list):
            return value
        if value in (None, ""):
            return []
        if isinstance(value, str):
            stripped = value.strip()
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return parsed
                return [parsed]
            except json.JSONDecodeError:
                return [line.strip() for line in stripped.splitlines() if line.strip()]
        return [value]

    def _int_or_none(self, value: Any) -> int | None:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
