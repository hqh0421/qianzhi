"""Workflow Copilot response shaping helpers."""

from __future__ import annotations

from typing import Any


def build_assistant_content(content: str, tool_calls: list[Any], errors: list[str]) -> str:
    """Build the final assistant message persisted to conversation history."""

    if errors:
        return f"修改失败：{errors[0]}"
    changed = [call for call in tool_calls if (call.result or {}).get("workflowDiff")]
    if changed:
        summaries = [str((call.result or {}).get("summary") or call.name) for call in changed]
        return "已完成：" + "；".join(summaries)
    return content or "我已查看当前工作流，暂未做结构修改。"

