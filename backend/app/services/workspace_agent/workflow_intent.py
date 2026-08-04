"""Resolve whether a workspace-agent turn creates or edits a workflow."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_CREATE_WORKFLOW_PATTERN = re.compile(
    r"(?:创建|新建|生成|搭建|建立|做(?:一个|一套)?|create|build|new)"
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

    if _CREATE_WORKFLOW_PATTERN.search((prompt or "").strip()):
        return WorkspaceWorkflowIntent(action="create")
    return WorkspaceWorkflowIntent(action="none")
