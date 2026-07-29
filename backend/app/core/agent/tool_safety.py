"""Shared runtime guards for agent tool budgets and side effects."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.core.agent.tools.registry import AgentToolExecutionResult

CONFIRMATION_REQUIRED_TOOLS = frozenset(
    {
        "edit_workflow",
        "run_workflow",
        "file_write",
        "file_append",
        "file_fetch",
        "file_compress",
        "file_decompress",
        "file_manage_sharing",
        "file_rename",
        "file_delete",
        "file_move",
        "file_create_folder",
        "file_patch",
        "create_workspace_skill",
        "run_user_skill",
    }
)

_READ_ONLY_TABLE_OPERATIONS = frozenset({"list_tables", "get_schema", "query_rows", "get_row"})


def approval_key(tool_name: str, arguments: dict[str, Any]) -> str:
    """Return a stable key that binds a confirmation to exact tool arguments."""
    payload = json.dumps({"name": tool_name, "arguments": arguments}, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def requires_confirmation(
    tool_name: str,
    arguments: dict[str, Any],
    *,
    dry_run: bool = False,
    approval_mode: str = "risk_only",
) -> bool:
    """Decide whether this exact call needs user confirmation.

    ``full_access`` deliberately disables the guard; ``ask_every_time`` applies
    to every executable tool call; ``risk_only`` keeps the conservative v1
    side-effect classification.
    """
    if dry_run:
        return False
    if approval_mode == "full_access":
        return False
    if approval_mode == "ask_every_time":
        return True
    if tool_name == "table":
        return str(arguments.get("operation") or "") not in _READ_ONLY_TABLE_OPERATIONS
    return tool_name in CONFIRMATION_REQUIRED_TOOLS


def approval_required_result(tool_name: str, arguments: dict[str, Any]) -> AgentToolExecutionResult:
    key = approval_key(tool_name, arguments)
    return AgentToolExecutionResult(
        ok=True,
        summary=f"工具 {tool_name} 等待用户确认后才能执行。",
        data={
            "requiresApproval": True,
            "approvalKey": key,
            "tool": tool_name,
            "arguments": arguments,
        },
    )
