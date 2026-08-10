"""Variable / VarAgg / ParamExtract 节点处理器。"""

from __future__ import annotations

import json
import re
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.handlers._router import RouterNodeHandler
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
        selectors = config.get("variables") or []
        values: list[Any] = []
        if isinstance(selectors, list) and selectors:
            for selector in selectors:
                path = str(selector.get("value") or selector.get("selector") or "") if isinstance(selector, dict) else str(selector)
                node_id, _, field = path.partition(".")
                parsed = parse_execution_output(context.step_outputs.get(node_id, ""))
                if field and isinstance(parsed, dict):
                    values.append(parsed.get(field))
                else:
                    values.append(parsed)
        else:
            values = [parse_execution_output(output) for output in context.step_outputs.values()]
        mode = str(config.get("mode") or "first_non_empty")
        result = values if mode == "collect" else next((value for value in values if value not in (None, "", [], {})), None)
        output = json.dumps(result, ensure_ascii=False, indent=2)
        return NodeExecutionResult(
            output=output,
            inputs=context.inputs,
            outputs={"result": result, "output": result, "items": values, "count": len(values), "mode": mode},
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

        extracted = await self._extract_with_model(text, parameters, config, context)
        if extracted is None:
            extracted = self._extract_with_rules(text, parameters)
        missing = [
            str(item.get("name") or item.get("id"))
            for item in parameters
            if isinstance(item, dict)
            and item.get("required")
            and extracted.get(str(item.get("name") or item.get("id"))) in (None, "")
        ]
        if missing:
            message = f"参数提取失败，缺少必填参数：{', '.join(missing)}"
            return NodeExecutionResult(
                status="failed", output=message, inputs=context.inputs,
                outputs={"params": extracted, "missing": missing}, error=message,
            )
        return NodeExecutionResult(
            output=json.dumps(extracted, ensure_ascii=False, indent=2),
            inputs=context.inputs, outputs={"params": extracted, "output": extracted},
        )

    def _extract_with_rules(self, text: str, parameters: list[Any]) -> dict[str, Any]:
        extracted: dict[str, Any] = {}
        for item in parameters:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or item.get("id") or "").strip()
            if not name:
                continue
            value = self._extract_value(text, item)
            extracted[name] = value
        return extracted

    async def _extract_with_model(
        self, text: str, parameters: list[Any], config: dict[str, Any], context: NodeExecutionContext,
    ) -> dict[str, Any] | None:
        router = RouterNodeHandler()
        model_config = await router._resolve_model(config, context)
        if not model_config or model_config.provider_id == "mock" or not model_config.api_key.strip():
            return None
        fields = [item for item in parameters if isinstance(item, dict) and (item.get("name") or item.get("id"))]
        prompt = "从用户文本提取参数，只返回一个 JSON 对象，不要 Markdown。"
        if config.get("instruction"):
            prompt += f"\n补充指令：{config['instruction']}"
        prompt += "\n字段定义：" + json.dumps(fields, ensure_ascii=False)
        from app.core.model.openai_provider import create_provider

        provider = create_provider(
            model_config.provider_id, model_config.base_url, model_config.api_key,
            is_full_url=getattr(model_config, "is_full_url", False),
        )
        try:
            response = await provider.chat_completion(
                model=router._resolve_model_name(config, model_config, context.model_config),
                messages=[{"role": "system", "content": prompt}, {"role": "user", "content": text}],
                temperature=float(config.get("temperature") or 0.1), max_tokens=512,
            )
            raw = response.text.strip()
            if raw.startswith("```"):
                raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE)
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                return None
            result: dict[str, Any] = {}
            for item in fields:
                name = str(item.get("name") or item.get("id"))
                result[name] = self._coerce_value(parsed.get(name, item.get("default")), item.get("type"))
            return result
        except Exception:
            return None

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
