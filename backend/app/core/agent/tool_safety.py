"""Shared runtime guards for agent tool budgets and side effects."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.config import settings
from app.core.agent.tools.registry import AgentToolExecutionResult
from app.libs.logging import get_logger

logger = get_logger("agent.tool_safety")

VALID_APPROVAL_MODES = frozenset({"risk_only", "ask_every_time", "full_access"})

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
_RPA_CONFIRMATION_ACTIONS = frozenset({"upload", "save_draft", "submit"})
_ALWAYS_CONFIRMATION_TOOL_PREFIXES = (
    "workflow_tool_",
    "gmail_create_draft_",
    "gmail_send_message_",
    "outlook_create_draft_",
    "outlook_send_message_",
    "google_calendar_create_event_",
    "google_calendar_update_event_",
    "feishu_send_message_",
    "feishu_bitable_create_record_",
    "feishu_bitable_update_record_",
    "dingtalk_send_group_message_",
    "dingtalk_create_todo_",
)


def resolve_effective_approval_mode(
    requested_mode: str | None,
    *,
    allow_full_access: bool | None = None,
) -> str:
    """Resolve the effective approval mode under deployment policy.

    When ``agent_allow_full_access`` is disabled (default), any request for
    ``full_access`` is downgraded to ``risk_only``.
    """
    normalized = str(requested_mode or "risk_only").strip()
    if normalized not in VALID_APPROVAL_MODES:
        return "risk_only"
    allowed = settings.agent_allow_full_access if allow_full_access is None else allow_full_access
    if normalized == "full_access" and not allowed:
        logger.warning("approval_mode=full_access blocked by deployment policy; downgrading to risk_only")
        return "risk_only"
    return normalized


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
    definition: Any = None,
) -> bool:
    """Decide whether this exact call needs user confirmation.

    Integration writes always require confirmation. For other tools,
    ``full_access`` disables the guard, ``ask_every_time`` applies to every
    executable tool call, and ``risk_only`` keeps the conservative v1
    side-effect classification.
    """
    from app.core.agent.framework.lifecycle import active_lifecycle

    lifecycle = active_lifecycle.get()
    if lifecycle and lifecycle.needs_approval(tool_name):
        return True
    if definition and definition.requires_approval:
        return True
    if dry_run:
        return False
    if tool_name.startswith(_ALWAYS_CONFIRMATION_TOOL_PREFIXES):
        return True
    if tool_name == "run_browser_task" and any(
        str(step.get("action") or "") in _RPA_CONFIRMATION_ACTIONS
        for step in (
            list(arguments.get("steps") or [])
            + list(
                (arguments.get("workflowDefinition") or arguments.get("workflow_definition") or {}).get("steps") or []
            )
        )
        if isinstance(step, dict)
    ):
        return True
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
