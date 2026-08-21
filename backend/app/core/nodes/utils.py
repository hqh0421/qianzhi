"""节点执行工具函数。"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime
from typing import Any


def get_upstream_output(node_id: str, step_outputs: dict[str, str], edges: list[dict]) -> str:
    """获取节点所有上游输出。"""
    upstream_ids = [edge["source"] for edge in edges if edge.get("target") == node_id]
    return "\n\n".join(filter(None, [step_outputs.get(source_id, "") for source_id in upstream_ids]))


def get_upstream_node_ids(node_id: str, edges: list[dict]) -> list[str]:
    return [str(edge["source"]) for edge in edges if edge.get("target") == node_id and edge.get("source")]


def start_variable_key(item: dict[str, Any]) -> str:
    """开始节点变量的统一键名。

    历史上存在三种写法：``id``（前端原生）、``name``（LLM 生成工作流）、
    ``variable``（Dify 兼容导入）。读取侧统一走本函数，避免某种形状的
    变量在运行弹窗或执行器中被静默丢弃。
    """
    for key in ("key", "id", "name", "variable"):
        value = str(item.get(key) or "").strip()
        if value:
            return value
    return ""


def canonicalize_start_variables(workflow: dict[str, Any]) -> dict[str, Any]:
    """Normalize Start input fields to the platform's canonical persisted shape."""
    type_aliases = {"text": "string"}
    for node in workflow.get("nodes", []) or []:
        if node.get("type") not in {"start", "webhook"}:
            continue
        config = node.get("config") or {}
        raw_variables = config.get("variables")
        if not isinstance(raw_variables, list):
            continue
        normalized: list[Any] = []
        seen_keys: set[str] = set()
        for item in raw_variables:
            if not isinstance(item, dict):
                normalized.append(item)
                continue
            field_key = start_variable_key(item)
            if not field_key:
                raise ValueError("开始节点输入字段缺少 key")
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", field_key):
                raise ValueError(f"开始节点输入字段 key 不合法：{field_key}")
            if field_key in seen_keys:
                raise ValueError(f"开始节点存在重复输入字段：{field_key}")
            seen_keys.add(field_key)
            field_type = str(item.get("type") or "string").strip().lower()
            canonical: dict[str, Any] = {
                "key": field_key,
                "label": str(item.get("label") or field_key),
                "type": type_aliases.get(field_type, field_type),
                "required": item.get("required") is True,
            }
            description = item.get("description")
            if description not in (None, ""):
                canonical["description"] = description
            default = item.get("default", item.get("defaultValue"))
            if default not in (None, ""):
                canonical["default"] = default
            options = item.get("options")
            if isinstance(options, list):
                canonical["options"] = [
                    option if isinstance(option, dict) else {"label": str(option), "value": option}
                    for option in options
                ]
            normalized.append(canonical)
        node["config"] = {**config, "variables": normalized}
    return workflow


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
    # Template nodes own the Jinja rendering lifecycle.  Pre-rendering the source
    # here would consume expressions that refer to local loop variables (for
    # example ``{{ item.name }}``) before Jinja evaluates the surrounding loop.
    if node.get("type") == "template" and isinstance(config, dict) and isinstance(resolved_config, dict):
        if "template" in config:
            resolved_config["template"] = config["template"]
    binding_values, binding_errors = resolve_data_bindings(
        node.get("dataBindings"),
        step_outputs,
    )
    for target_field, value in binding_values.items():
        _assign_config_value(resolved_config, target_field, value)
    primary_input = upstream_output if upstream_node_ids else ""
    display_inputs = build_display_inputs(resolved_config, upstream_output, port_inputs)
    inputs: dict[str, Any] = {
        "nodeId": node.get("id"),
        "nodeType": node.get("type"),
        "nodeTitle": node.get("title", ""),
        "config": config,
        "resolvedConfig": resolved_config,
        "userInput": user_input,
        "input": primary_input,
        "upstreamOutput": upstream_output,
        "upstreamOutputs": upstream_outputs,
        "upstreamNodeIds": upstream_node_ids,
        "ports": port_inputs,
        "variables": dict(variables),
        "displayInputs": display_inputs,
        "dataBindings": binding_values,
        "bindingErrors": binding_errors,
    }
    inputs.update(port_inputs)
    return inputs


def resolve_data_bindings(
    bindings: object,
    step_outputs: dict[str, str],
) -> tuple[dict[str, Any], list[str]]:
    """Resolve explicit data bindings without consulting control-flow handles."""
    resolved: dict[str, Any] = {}
    errors: list[str] = []
    if not isinstance(bindings, list):
        return resolved, errors
    for index, binding in enumerate(bindings):
        if not isinstance(binding, dict):
            errors.append(f"dataBindings[{index}] 必须是对象")
            continue
        target = str(binding.get("targetField") or "").strip()
        source_node_id = str(binding.get("sourceNodeId") or "").strip()
        source_output = str(binding.get("sourceOutput") or "output").strip()
        if not target or not source_node_id:
            errors.append(f"dataBindings[{index}] 缺少 targetField 或 sourceNodeId")
            continue
        raw = step_outputs.get(source_node_id)
        if raw is None:
            errors.append(f"dataBindings[{index}] 上游节点 {source_node_id} 尚无输出")
            continue
        value = parse_execution_output(raw)
        if source_output not in {"", "output"}:
            if isinstance(value, dict) and source_output in value:
                value = value[source_output]
            else:
                errors.append(f"dataBindings[{index}] 找不到输出字段 {source_output}")
                continue
        resolved[target] = value
    return resolved, errors


def _assign_config_value(config: Any, target_field: str, value: Any) -> None:
    if not isinstance(config, dict):
        return
    path = [part for part in target_field.removeprefix("config.").split(".") if part]
    if not path:
        return
    current = config
    for part in path[:-1]:
        child = current.get(part)
        if not isinstance(child, dict):
            child = {}
            current[part] = child
        current = child
    current[path[-1]] = value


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

    context = build_template_context(user_input, step_outputs, variables, prev_output=prev_output)

    def replace(match: re.Match[str]) -> str:
        path = match.group(1).strip()
        value = resolve_path(context, path)
        return "" if value is None else str(value)

    rendered = re.sub(r"\{\{\s*([^}]+)\s*\}\}", replace, template)
    return re.sub(r"(?<!\{)\{\s*([A-Za-z_][A-Za-z0-9_.]*)\s*\}(?!\})", replace, rendered)


def build_template_context(
    user_input: str,
    step_outputs: dict[str, str],
    variables: dict[str, Any],
    *,
    prev_output: str = "",
) -> dict[str, Any]:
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
    return context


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
    matched, _ = evaluate_condition_branch(config, user_input, step_outputs, variables)
    return matched


def evaluate_condition_branch(
    config: dict,
    user_input: str,
    step_outputs: dict[str, str],
    variables: dict[str, Any],
) -> tuple[bool, str]:
    config = _normalize_condition_config(config)
    case_handle = _evaluate_if_else_cases(config, user_input, step_outputs, variables)
    if case_handle is not None:
        return case_handle != "false", case_handle

    conditions = config.get("conditions")
    if isinstance(conditions, list) and conditions:
        matched = _evaluate_legacy_conditions(conditions, config, user_input, step_outputs, variables)
        return matched, "true" if matched else "false"

    expression = config.get("condition") or config.get("expression")
    rendered = render_template(expression or "", user_input, step_outputs, variables).strip()
    matched = evaluate_simple_expression(rendered)
    return matched, "true" if matched else "false"


def _normalize_condition_config(config: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(config, dict):
        return {}
    if "ifElseConfig" in config:
        nested = config.get("ifElseConfig")
        if isinstance(nested, dict):
            return nested
        if isinstance(nested, str) and nested.strip():
            try:
                parsed = json.loads(nested)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                return {}
    return config


def _evaluate_if_else_cases(
    config: dict[str, Any],
    user_input: str,
    step_outputs: dict[str, str],
    variables: dict[str, Any],
) -> str | None:
    cases = config.get("cases")
    if not isinstance(cases, list) or not cases:
        return None

    for case in cases:
        if not isinstance(case, dict):
            continue
        case_id = str(case.get("case_id") or "").strip()
        if not case_id:
            continue
        conditions = case.get("conditions")
        if not isinstance(conditions, list):
            continue
        if _evaluate_dify_conditions(conditions, case.get("logical_operator"), user_input, step_outputs, variables):
            return case_id

    # ELSE 回退：优先使用 _targetBranches 最后一个分支 ID，否则用 "false"
    target_branches = config.get("_targetBranches")
    if isinstance(target_branches, list) and target_branches:
        last_branch = target_branches[-1]
        if isinstance(last_branch, dict):
            else_id = str(last_branch.get("id") or "").strip()
            if else_id:
                return else_id
    return "false"


def _evaluate_dify_conditions(
    conditions: list[Any],
    logical_operator: Any,
    user_input: str,
    step_outputs: dict[str, str],
    variables: dict[str, Any],
) -> bool:
    results: list[bool] = []
    for item in conditions:
        if not isinstance(item, dict):
            continue
        left = _resolve_condition_left_operand(item, user_input, step_outputs, variables)
        operator = str(item.get("comparison_operator") or item.get("operator") or "is").strip()
        right = _resolve_condition_right_operand(item.get("value"), user_input, step_outputs, variables)
        results.append(compare_values(left, right, operator, value_type=item.get("value_type")))
    if not results:
        return False
    return all(results) if str(logical_operator or "and").lower() == "and" else any(results)


def _evaluate_legacy_conditions(
    conditions: list[Any],
    config: dict[str, Any],
    user_input: str,
    step_outputs: dict[str, str],
    variables: dict[str, Any],
) -> bool:
    results: list[bool] = []
    for item in conditions:
        if not isinstance(item, dict):
            continue
        variable_name = item.get("variable") or item.get("left")
        left = render_template("{{" + str(variable_name) + "}}", user_input, step_outputs, variables) if variable_name else ""
        right = _resolve_condition_right_operand(item.get("value", ""), user_input, step_outputs, variables)
        operator = str(item.get("operator", "equals"))
        results.append(compare_values(left, right, operator))
    if not results:
        return False
    return all(results) if str(config.get("logicalOperator", "AND")).upper() == "AND" else any(results)


def _resolve_condition_left_operand(
    item: dict[str, Any],
    user_input: str,
    step_outputs: dict[str, str],
    variables: dict[str, Any],
) -> Any:
    selector = item.get("variable_selector")
    if isinstance(selector, list) and selector:
        path = ".".join(str(part) for part in selector if str(part).strip())
        if path:
            return render_template("{{" + path + "}}", user_input, step_outputs, variables)

    variable_name = item.get("variable") or item.get("left") or item.get("key") or item.get("name")
    if variable_name:
        return render_template("{{" + str(variable_name) + "}}", user_input, step_outputs, variables)
    return ""


def _resolve_condition_right_operand(
    value: Any,
    user_input: str,
    step_outputs: dict[str, str],
    variables: dict[str, Any],
) -> Any:
    if isinstance(value, str):
        return render_template(value, user_input, step_outputs, variables)
    if isinstance(value, list):
        return [_resolve_condition_right_operand(item, user_input, step_outputs, variables) for item in value]
    return value


def compare_values(left: Any, right: Any, operator: str, value_type: Any | None = None) -> bool:
    normalized_operator = operator.strip().lower().replace("_", " ")
    left_text = "" if left is None else str(left)

    if normalized_operator in {"equals", "is", "="}:
        return left_text == _coerce_text(right)
    if normalized_operator in {"not equals", "not_equals", "is not", "!="}:
        return left_text != _coerce_text(right)
    if normalized_operator == "contains":
        return _contains(left, right)
    if normalized_operator == "not contains":
        return not _contains(left, right)
    if normalized_operator == "start with":
        return left_text.startswith(_coerce_text(right))
    if normalized_operator == "end with":
        return left_text.endswith(_coerce_text(right))
    if normalized_operator in {"is empty", "empty"}:
        return not left_text.strip()
    if normalized_operator in {"is not empty", "not empty"}:
        return bool(left_text.strip())
    if normalized_operator == "in":
        return _in_membership(left, right)
    if normalized_operator == "not in":
        return not _in_membership(left, right)
    if normalized_operator in {"greater than", ">", "after"}:
        if str(value_type or "").lower() == "datetime":
            return _compare_datetimes(left, right, lambda a, b: a > b)
        return _compare_numbers(left, right, lambda a, b: a > b)
    if normalized_operator in {"less than", "<", "before"}:
        if str(value_type or "").lower() == "datetime":
            return _compare_datetimes(left, right, lambda a, b: a < b)
        return _compare_numbers(left, right, lambda a, b: a < b)
    if normalized_operator in {"greater than or equal", ">=", "≥"}:
        if str(value_type or "").lower() == "datetime":
            return _compare_datetimes(left, right, lambda a, b: a >= b)
        return _compare_numbers(left, right, lambda a, b: a >= b)
    if normalized_operator in {"less than or equal", "<=", "≤"}:
        if str(value_type or "").lower() == "datetime":
            return _compare_datetimes(left, right, lambda a, b: a <= b)
        return _compare_numbers(left, right, lambda a, b: a <= b)
    return False


def _coerce_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ",".join("" if item is None else str(item) for item in value)
    return str(value)


def _contains(left: Any, right: Any) -> bool:
    if isinstance(left, list):
        right_text = _coerce_text(right)
        return any(str(item) == right_text for item in left)
    return _coerce_text(right) in _coerce_text(left)


def _in_membership(left: Any, right: Any) -> bool:
    if isinstance(right, list):
        left_text = _coerce_text(left)
        return any(left_text == _coerce_text(item) for item in right)
    if isinstance(left, list):
        right_text = _coerce_text(right)
        return any(_coerce_text(item) == right_text for item in left)
    return _coerce_text(left) == _coerce_text(right)


def _compare_numbers(left: Any, right: Any, predicate: Any) -> bool:
    try:
        left_num = float(_coerce_text(left))
        right_num = float(_coerce_text(right))
    except ValueError:
        return False
    return bool(predicate(left_num, right_num))


def _compare_datetimes(left: Any, right: Any, predicate: Any) -> bool:
    left_dt = _parse_datetime_value(left)
    right_dt = _parse_datetime_value(right)
    if left_dt is None or right_dt is None:
        return False
    return bool(predicate(left_dt, right_dt))


def _parse_datetime_value(value: Any) -> datetime | None:
    text = _coerce_text(value).strip()
    if not text:
        return None
    normalized = text.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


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
