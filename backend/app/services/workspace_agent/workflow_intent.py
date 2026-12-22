"""Resolve whether a workspace-agent turn creates or edits a workflow."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.services.workspace_agent.routing_service import (
    is_conceptual_request,
    recognize_intent_constraints,
)

_CREATE_WORKFLOW_PATTERN = re.compile(
    r"^(?:(?:请|麻烦|帮我|给我|我想|我要|我需要|please\b|help me\b|i want to\b)\s*)*"
    r"(?:创建|新建|生成|搭建|建立|做(?:一个|一套)?|create\b|build\b)"
    r".{0,16}(?:新的?|一(?:个|套)?|new)?\s*(?:工作流|workflow)",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class WorkspaceWorkflowIntent:
    """The workflow scope selected for one workspace-agent turn."""

    action: str  # "create", "edit", or "none"
    workflow_id: str | None = None


def resolve_workspace_workflow_intent(
    prompt: str,
    resource_refs: list[dict[str, Any]],
    requested_workflow_id: str | None = None,
) -> WorkspaceWorkflowIntent:
    """Prefer an explicit workflow target; otherwise recognize create requests."""

    explicit_id = (requested_workflow_id or "").strip()
    if explicit_id:
        return WorkspaceWorkflowIntent(action="edit", workflow_id=explicit_id)

    for ref in resource_refs:
        if str(ref.get("type") or "").lower() != "workflow":
            continue
        workflow_id = str(ref.get("id") or "").strip()
        if workflow_id:
            return WorkspaceWorkflowIntent(action="edit", workflow_id=workflow_id)

    text = (prompt or "").strip()
    # This decision can create a durable workflow before Agent execution.
    # Abstain on restrictions, questions, citations and hypothetical requests.
    # A referenced workflow is only an edit scope and was handled above.
    if (
        _CREATE_WORKFLOW_PATTERN.match(text)
        and not recognize_intent_constraints(text.lower())
        and not is_conceptual_request(text)
        and not re.search(r"如何|怎么|能否|是否|可不可以|假如|假设|示例|[?？]|\b(?:how|whether|example)\b", text, re.IGNORECASE)
    ):
        return WorkspaceWorkflowIntent(action="create")
    return WorkspaceWorkflowIntent(action="none")
