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


def render_template(
    template: object,
    user_input: str,
    step_outputs: dict[str, str],
    variables: dict[str, Any],
) -> str:
    if not isinstance(template, str):
        return "" if template is None else str(template)

    context: dict[str, Any] = {
        "input": user_input,
        "query": user_input,
        "prev": {"output": next(reversed(step_outputs.values()), "")} if step_outputs else {"output": ""},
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
