"""Deterministic supervision helpers for workflow Copilot edits."""

from __future__ import annotations

from typing import Any


def build_supervised_retry_message(user_message: str, errors: list[str]) -> str:
    """Build the retry instruction appended after a failed supervision pass."""

    return (
        f"{user_message}\n\n"
        "上一轮没有通过工作流编辑验收，原因：\n"
        + "\n".join(f"- {error}" for error in errors)
        + "\n\n请重新执行。必须调用 `workflow` 子智能体，让它使用 `edit_workflow` 完成实际修改；"
        "不要只输出自然语言总结。完成后必须能产生非空 workflow diff。"
    )


def collect_workflow_diffs(tool_calls: list[Any]) -> list[dict[str, Any]]:
    """Collect workflow diffs from nested tool results recursively."""

    diffs: list[dict[str, Any]] = []
    for call in tool_calls or []:
        result = getattr(call, "result", None) or {}
        if not isinstance(result, dict):
            continue
        diff = result.get("workflowDiff")
        if isinstance(diff, dict) and diff:
            diffs.append(diff)
        data = result.get("data")
        if isinstance(data, dict):
            nested = data.get("toolCalls")
            if isinstance(nested, list):
                diffs.extend(_collect_workflow_diffs_from_dicts(nested))
    return diffs


def supervise_workflow_copilot_edit(
    prompt: str,
    tool_calls: list[Any],
    workflow_diff: dict[str, Any],
) -> dict[str, Any]:
    """Verify workflow-edit requests using tool execution and diff evidence."""

    tool_names = collect_tool_names(tool_calls)
    changed = workflow_diff_has_changes(workflow_diff)
    expects_change = is_mutation_request(prompt)
    expects_llm_prompt_change = is_llm_prompt_request(prompt)
    errors: list[str] = []

    if expects_change and not tool_names:
        errors.append("Copilot 未调用任何工具，不能确认已实际修改工作流。")
    if expects_change and "workflow" not in tool_names and "edit_workflow" not in tool_names:
        errors.append("Copilot 未委派 workflow 子智能体或 edit_workflow 工具，未进入工作流编辑链路。")
    if expects_change and "edit_workflow" not in tool_names:
        errors.append("Copilot 未调用 edit_workflow，未执行可验证的工作流编辑操作。")
    if expects_change and not changed:
        errors.append("Copilot 未产生任何工作流 diff，未检测到实际变更。")
    if expects_llm_prompt_change and changed and not diff_updates_llm_system_prompt(workflow_diff):
        errors.append("用户要求修改大模型提示词，但 diff 中未检测到 LLM 节点 config.systemPrompt 变更。")

    return {
        "expectsChange": expects_change,
        "expectsLlmPromptChange": expects_llm_prompt_change,
        "toolNames": tool_names,
        "hasWorkflowDiff": changed,
        "llmSystemPromptUpdated": diff_updates_llm_system_prompt(workflow_diff),
        "shouldRetry": bool(errors) and expects_change and is_retryable_supervision_failure(tool_names, changed),
        "errors": errors,
    }


def merge_workflow_diffs(diffs: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge multiple workflow diffs into a single summary diff."""

    merged: dict[str, Any] = {
        "addedNodes": [],
        "updatedNodes": [],
        "removedNodeIds": [],
        "addedEdges": [],
        "updatedEdges": [],
        "removedEdgeIds": [],
    }
    workflow_id = None
    for diff in diffs:
        if not diff:
            continue
        workflow_id = workflow_id or diff.get("workflowId")
        for key in merged:
            value = diff.get(key) or []
            if isinstance(value, list):
                merged[key].extend(value)
    if workflow_id:
        merged["workflowId"] = workflow_id
    return merged


def collect_tool_names(tool_calls: list[Any]) -> list[str]:
    """Collect tool names recursively from tool-call outputs."""

    names: list[str] = []
    for call in tool_calls or []:
        name = getattr(call, "name", "")
        if name:
            names.append(str(name))
        result = getattr(call, "result", None) or {}
        if not isinstance(result, dict):
            continue
        data = result.get("data")
        if isinstance(data, dict):
            nested = data.get("toolCalls")
            if isinstance(nested, list):
                names.extend(_collect_tool_names_from_dicts(nested))
    return names


def is_retryable_supervision_failure(tool_names: list[str], changed: bool) -> bool:
    """Return whether the failed supervision case is safe to auto-retry once."""

    return not tool_names or "edit_workflow" not in tool_names or not changed


def is_mutation_request(prompt: str) -> bool:
    text = (prompt or "").lower()
    keywords = (
        "修改", "改", "更新", "调整", "优化", "增加", "新增", "添加", "删除", "移除",
        "替换", "接入", "配置", "提示词", "系统提示词", "prompt", "systemprompt",
        "rename", "update", "change", "edit", "delete", "add", "remove",
    )
    return any(keyword in text for keyword in keywords)


def is_llm_prompt_request(prompt: str) -> bool:
    text = (prompt or "").lower()
    has_llm_target = any(keyword in text for keyword in ("大模型", "llm", "模型节点", "ai节点", "ai 节点"))
    has_prompt_intent = any(keyword in text for keyword in ("提示词", "系统提示词", "prompt", "systemprompt", "指令"))
    return has_llm_target and has_prompt_intent


def workflow_diff_has_changes(diff: dict[str, Any]) -> bool:
    return any(
        bool(diff.get(key))
        for key in ("addedNodes", "updatedNodes", "removedNodeIds", "addedEdges", "updatedEdges", "removedEdgeIds")
    )


def diff_updates_llm_system_prompt(diff: dict[str, Any]) -> bool:
    for node in diff.get("addedNodes") or []:
        if not isinstance(node, dict):
            continue
        if node.get("type") == "llm" and (node.get("config") or {}).get("systemPrompt"):
            return True

    for item in diff.get("updatedNodes") or []:
        if not isinstance(item, dict):
            continue
        before = item.get("before") or {}
        after = item.get("after") or {}
        if not isinstance(before, dict) or not isinstance(after, dict):
            continue
        if after.get("type") != "llm" and before.get("type") != "llm":
            continue
        before_prompt = (before.get("config") or {}).get("systemPrompt")
        after_prompt = (after.get("config") or {}).get("systemPrompt")
        if after_prompt and after_prompt != before_prompt:
            return True
    return False


def _collect_workflow_diffs_from_dicts(tool_calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    diffs: list[dict[str, Any]] = []
    for call in tool_calls or []:
        if not isinstance(call, dict):
            continue
        result = call.get("result") or {}
        if not isinstance(result, dict):
            continue
        diff = result.get("workflowDiff")
        if isinstance(diff, dict) and diff:
            diffs.append(diff)
        data = result.get("data")
        if isinstance(data, dict):
            nested = data.get("toolCalls")
            if isinstance(nested, list):
                diffs.extend(_collect_workflow_diffs_from_dicts(nested))
    return diffs


def _collect_tool_names_from_dicts(tool_calls: list[dict[str, Any]]) -> list[str]:
    names: list[str] = []
    for call in tool_calls or []:
        if not isinstance(call, dict):
            continue
        name = call.get("name")
        if name:
            names.append(str(name))
        result = call.get("result") or {}
        if not isinstance(result, dict):
            continue
        data = result.get("data")
        if isinstance(data, dict):
            nested = data.get("toolCalls")
            if isinstance(nested, list):
                names.extend(_collect_tool_names_from_dicts(nested))
    return names

