"""节点执行工具函数。"""

from __future__ import annotations

import json
import re
import time
from typing import Any


def get_upstream_output(node_id: str, step_outputs: dict[str, str], edges: list[dict]) -> str:
    """获取节点所有上游输出。"""
    upstream_ids = [edge["source"] for edge in edges if edge.get("target") == node_id]
    return "\n\n".join(filter(None, [step_outputs.get(source_id, "") for source_id in upstream_ids]))


def get_upstream_node_ids(node_id: str, edges: list[dict]) -> list[str]:
    return [str(edge["source"]) for edge in edges if edge.get("target") == node_id and edge.get("source")]


def parse_execution_output(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except Exception:
        return value


def render_template_value(
    value: Any,
    user_input: str,
    step_outputs: dict[str, str],
    variables: dict[str, Any],
    prev_output: str = "",
) -> Any:
    if isinstance(value, str):
        return render_template(value, user_input, step_outputs, variables, prev_output=prev_output)
    if isinstance(value, list):
        return [render_template_value(item, user_input, step_outputs, variables, prev_output) for item in value]
    if isinstance(value, dict):
        return {
            str(key): render_template_value(item, user_input, step_outputs, variables, prev_output)
            for key, item in value.items()
        }
    return value


def build_node_inputs(
    node: dict[str, Any],
    workflow: dict[str, Any],
    user_input: str,
    step_outputs: dict[str, str],
    variables: dict[str, Any],
) -> dict[str, Any]:
    edges = workflow.get("edges", []) or []
    config = node.get("config", {}) or {}
    upstream_node_ids = get_upstream_node_ids(str(node.get("id") or ""), edges)
    upstream_output = get_upstream_output(str(node.get("id") or ""), step_outputs, edges)
    upstream_outputs = {
        node_id: {
            "raw": step_outputs.get(node_id, ""),
            "parsed": parse_execution_output(step_outputs.get(node_id, "")),
        }
        for node_id in upstream_node_ids
    }
    port_inputs: dict[str, Any] = {}
    for edge in edges:
        if edge.get("target") != node.get("id"):
            continue
        port_id = str(edge.get("targetHandle") or "input")
        source_id = str(edge.get("source") or "")
        raw_value = step_outputs.get(source_id, "")
        parsed_value = parse_execution_output(raw_value)
        if port_id not in port_inputs:
            port_inputs[port_id] = parsed_value
            continue
        existing = port_inputs[port_id]
        if not isinstance(existing, list):
            existing = [existing]
        existing.append(parsed_value)
        port_inputs[port_id] = existing

    resolved_config = render_template_value(config, user_input, step_outputs, variables, upstream_output)
    use_upstream_input = coerce_bool(config.get("useUpstreamInput"), True)
    effective_upstream_output = upstream_output if use_upstream_input else ""
    effective_ports = port_inputs if use_upstream_input else {}
    primary_input = effective_upstream_output if upstream_node_ids and use_upstream_input else ""
    display_inputs = build_display_inputs(resolved_config, effective_upstream_output, effective_ports)
    inputs: dict[str, Any] = {
        "nodeId": node.get("id"),
        "nodeType": node.get("type"),
        "nodeTitle": node.get("title", ""),
        "config": config,
        "resolvedConfig": resolved_config,
        "userInput": user_input,
        "input": primary_input,
        "upstreamOutput": effective_upstream_output,
        "upstreamOutputs": upstream_outputs if use_upstream_input else {},
        "upstreamNodeIds": upstream_node_ids,
        "ports": effective_ports,
        "variables": dict(variables),
        "displayInputs": display_inputs,
    }
    inputs.update(effective_ports)
    return inputs


def coerce_bool(value: Any, default: bool) -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in {"1", "true", "yes", "on", "enabled"}
    return bool(value)


def build_display_inputs(
    resolved_config: Any,
    upstream_output: str,
    port_inputs: dict[str, Any],
) -> dict[str, Any]:
    display: dict[str, Any] = {}
    if isinstance(resolved_config, dict):
        for key, value in resolved_config.items():
            if key in {"useUpstreamInput"}:
                continue
            if not has_display_value(value):
                continue
            display[key] = value
    if upstream_output:
        display["input"] = upstream_output
    for key, value in port_inputs.items():
        if not has_display_value(value):
            continue
        display[key] = value
    return display


def has_display_value(value: Any) -> bool:
    if value in (None, ""):
        return False
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def render_template(
    template: object,
    user_input: str,
    step_outputs: dict[str, str],
    variables: dict[str, Any],
    *,
    prev_output: str = "",
) -> str:
    if not isinstance(template, str):
        return "" if template is None else str(template)

    context: dict[str, Any] = {
        "input": user_input,
        "query": user_input,
        "prev": {"output": prev_output},
        **variables,
    }
    for node_id, output in step_outputs.items():
        node_context: dict[str, Any] = {"output": output}
        if isinstance(output, str):
            try:
                parsed_output = json.loads(output)
            except Exception:
                parsed_output = None
            if isinstance(parsed_output, dict):
                node_context.update(parsed_output)
        context[node_id] = node_context

    def replace(match: re.Match[str]) -> str:
        path = match.group(1).strip()
        value = resolve_path(context, path)
        return "" if value is None else str(value)

    return re.sub(r"\{\{\s*([^}]+)\s*\}\}", replace, template)


def resolve_path(data: object, path: str) -> object:
    current = data
    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        else:
            current = getattr(current, part, None)
        if current is None:
            return None
    return current


def evaluate_condition(
    config: dict,
    user_input: str,
    step_outputs: dict[str, str],
    variables: dict[str, Any],
) -> bool:
    conditions = config.get("conditions")
    if isinstance(conditions, list) and conditions:
        results = []
        for item in conditions:
            if not isinstance(item, dict):
                continue
            variable_name = item.get("variable") or item.get("left")
            left = render_template("{{" + str(variable_name) + "}}", user_input, step_outputs, variables) if variable_name else ""
            right = render_template(item.get("value", ""), user_input, step_outputs, variables)
            operator = str(item.get("operator", "equals"))
            results.append(compare_values(left, right, operator))
        if not results:
            return False
        return all(results) if str(config.get("logicalOperator", "AND")).upper() == "AND" else any(results)

    expression = config.get("condition") or config.get("expression")
    rendered = render_template(expression or "", user_input, step_outputs, variables).strip()
    return evaluate_simple_expression(rendered)


def compare_values(left: str, right: str, operator: str) -> bool:
    if operator == "equals":
        return left == right
    if operator == "not_equals":
        return left != right
    if operator == "contains":
        return right in left
    if operator == "is_empty":
        return not left.strip()
    if operator == "is_not_empty":
        return bool(left.strip())
    if operator in {"greater_than", "less_than"}:
        try:
            left_num = float(left)
            right_num = float(right)
        except ValueError:
            return False
        return left_num > right_num if operator == "greater_than" else left_num < right_num
    return False


def evaluate_simple_expression(expression: str) -> bool:
    lowered = expression.lower()
    if lowered in {"true", "yes", "1"}:
        return True
    if lowered in {"false", "no", "0", ""}:
        return False

    match = re.match(r"^(.*?)\s*(==|!=|>=|<=|>|<)\s*(.*?)$", expression)
    if not match:
        return bool(expression)

    left, operator, right = [part.strip().strip("'\"") for part in match.groups()]
    if operator == "==":
        return left == right
    if operator == "!=":
        return left != right
    try:
        left_num = float(left)
        right_num = float(right)
    except ValueError:
        return False
    if operator == ">":
        return left_num > right_num
    if operator == "<":
        return left_num < right_num
    if operator == ">=":
        return left_num >= right_num
    return left_num <= right_num


def parse_list_count(value: str) -> int:
    try:
        parsed = json.loads(value)
        if isinstance(parsed, list):
            return len(parsed)
    except Exception:
        pass
    return 0 if not value.strip() else 1


def utc_now(format_string: str = "%Y-%m-%d %H:%M:%S") -> str:
    return time.strftime(format_string, time.gmtime())
