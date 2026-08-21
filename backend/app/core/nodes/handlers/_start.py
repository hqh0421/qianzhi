"""Start / Webhook 节点处理器。"""

from __future__ import annotations

import json
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import start_variable_key


class StartNodeHandler(BaseNodeHandler):
    """简化版 Start，用于 mock / 测试。"""
    node_type = "start"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        starter_variables = config.get("variables", [])
        result: dict[str, Any] = {}
        if isinstance(starter_variables, list):
            for item in starter_variables:
                if isinstance(item, dict):
                    var_id = start_variable_key(item)
                    if not var_id:
                        continue
                    value = context.user_input or item.get("default", item.get("defaultValue", ""))
                    context.variables[var_id] = value
                    result[var_id] = value
        output = json.dumps(result, ensure_ascii=False) if result else context.user_input
        return NodeExecutionResult(output=output)


class WebhookNodeHandler(StartNodeHandler):
    node_type = "webhook"


class PatchedStartNodeHandler(BaseNodeHandler):
    """生产版 Start：支持必填校验、默认值回退、displayInputs。"""
    node_type = "start"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.config(context)
        starter_variables = config.get("variables", [])
        variable_items = (
            [item for item in starter_variables if isinstance(item, dict) and start_variable_key(item)]
            if isinstance(starter_variables, list)
            else []
        )
        result: dict[str, Any] = {}
        raw_user_input = (context.user_input or "").strip()
        allow_raw_input_fallback = len(variable_items) == 1 and bool(raw_user_input)
        missing_required_labels: list[str] = []

        for item in variable_items:
            var_id = start_variable_key(item)
            current_value = context.variables.get(var_id)
            default_value = item.get("default", item.get("defaultValue", ""))
            if current_value not in (None, ""):
                value = current_value
            elif default_value not in (None, ""):
                value = default_value
            elif allow_raw_input_fallback:
                value = context.user_input
            else:
                value = ""

            context.variables[var_id] = value
            result[var_id] = value

            if item.get("required") and value in (None, ""):
                missing_required_labels.append(str(item.get("label") or var_id))

        if missing_required_labels:
            message = f"开始节点缺少必填输入：{', '.join(missing_required_labels)}。请先在输入数据中填写后再执行。"
            return NodeExecutionResult(
                status="failed",
                output=message,
                error=message,
                inputs={"displayInputs": self._display_inputs(result)},
                outputs={"missingRequiredInputs": missing_required_labels},
            )

        output = json.dumps(result, ensure_ascii=False) if result else context.user_input
        return NodeExecutionResult(
            output=output,
            inputs={"displayInputs": self._display_inputs(result)},
            outputs={"output": output, **result} if result else {"output": output},
        )

    def _display_inputs(self, result: dict[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in result.items() if value not in (None, "")}


class PatchedWebhookNodeHandler(PatchedStartNodeHandler):
    node_type = "webhook"
