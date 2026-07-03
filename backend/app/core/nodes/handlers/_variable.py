"""Variable / VarAgg / ParamExtract 节点处理器。"""

from __future__ import annotations

import json
import re
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import parse_execution_output


class VariableNodeHandler(BaseNodeHandler):
    node_type = "variable"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        variable_name = config.get("variableName") or config.get("name") or "value"
        value = config.get("value", self.upstream(context) or context.user_input)
        context.variables[str(variable_name)] = value
        return NodeExecutionResult(
            output=f"{context.node['title']}：变量 {variable_name} 已更新为 {value}",
            inputs=context.inputs,
            outputs={"name": str(variable_name), "value": value, "output": value},
        )


class VarAggNodeHandler(BaseNodeHandler):
    node_type = "var-agg"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        include_raw = bool(config.get("includeRaw", True))
        aggregated: dict[str, Any] = {}
        for node_id, output in context.step_outputs.items():
            aggregated[node_id] = parse_execution_output(output) if include_raw else output
        output = json.dumps(aggregated, ensure_ascii=False, indent=2)
        return NodeExecutionResult(
            output=output,
            inputs=context.inputs,
            outputs={"result": aggregated, "output": aggregated, "count": len(aggregated)},
        )


class ParamExtractNodeHandler(BaseNodeHandler):
    node_type = "param-extract"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        parameters = config.get("parameters") or config.get("schema") or []
        text = str(config.get("text") or self.upstream(context) or context.user_input or "")
        if isinstance(parameters, str):
            try:
                parameters = json.loads(parameters)
            except json.JSONDecodeError:
                parameters = []
        if not isinstance(parameters, list) or not parameters:
            message = "参数提取节点必须配置 parameters。"
            return NodeExecutionResult(status="failed", output=message, error=message, inputs=context.inputs)

        extracted: dict[str, Any] = {}
        missing: list[str] = []
        for item in parameters:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or item.get("id") or "").strip()
            if not name:
                continue
            value = self._extract_value(text, item)
            if value in (None, "") and item.get("required"):
                missing.append(name)
            extracted[name] = value
        if missing:
            message = f"参数提取失败，缺少必填参数：{', '.join(missing)}"
            return NodeExecutionResult(
                status="failed",
                output=message,
                inputs=context.inputs,
                outputs={"params": extracted, "missing": missing},
                error=message,
            )
        return NodeExecutionResult(
            output=json.dumps(extracted, ensure_ascii=False, indent=2),
            inputs=context.inputs,
            outputs={"params": extracted, "output": extracted},
        )

    def _extract_value(self, text: str, item: dict[str, Any]) -> Any:
        pattern = item.get("pattern") or item.get("regex")
        if pattern:
            try:
                match = re.search(str(pattern), text, re.IGNORECASE | re.MULTILINE)
                if match:
                    value = match.group(1) if match.groups() else match.group(0)
                    return self._coerce_value(value, item.get("type"))
            except re.error:
                return None
        name = str(item.get("name") or item.get("id") or "")
        label = re.escape(name)
        match = re.search(rf"{label}\s*[:：=]\s*([^\n,，;；]+)", text, re.IGNORECASE)
        if match:
            return self._coerce_value(match.group(1).strip(), item.get("type"))
        return item.get("default")

    def _coerce_value(self, value: Any, value_type: Any) -> Any:
        normalized_type = str(value_type or "string").lower()
        if normalized_type in {"number", "float"}:
            try:
                return float(value)
            except (TypeError, ValueError):
                return value
        if normalized_type in {"integer", "int"}:
            try:
                return int(value)
            except (TypeError, ValueError):
                return value
        if normalized_type in {"boolean", "bool"}:
            return str(value).strip().lower() in {"1", "true", "yes", "是", "启用"}
        return value
