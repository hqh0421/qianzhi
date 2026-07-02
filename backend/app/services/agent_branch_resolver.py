"""Resolve agent branches from a generic request scope."""

from __future__ import annotations

from dataclasses import dataclass

from app.schemas.agent_session import AgentScopeType, AgentSurface


@dataclass(slots=True)
class AgentBranch:
    surface: AgentSurface
    scope_type: AgentScopeType
    scope_id: str | None
    workflow_id: str | None
    workspace_id: str | None


def resolve_agent_branch(
    *,
    surface: AgentSurface,
    workflow_id: str | None,
    workspace_id: str | None,
) -> AgentBranch:
    """Resolve the current branch from surface + scope."""

    if surface == "workflow_copilot":
        if not workflow_id:
            raise ValueError("workflow_copilot 需要 workflowId")
        return AgentBranch(surface=surface, scope_type="workflow", scope_id=workflow_id, workflow_id=workflow_id, workspace_id=workspace_id)

    if surface in {"workspace_agent", "knowledge_agent"}:
        if not workspace_id:
            raise ValueError(f"{surface} 需要 workspaceId")
        return AgentBranch(surface=surface, scope_type="workspace", scope_id=workspace_id, workflow_id=workflow_id, workspace_id=workspace_id)

    if surface == "file_agent":
        return AgentBranch(
            surface=surface,
            scope_type="workspace" if workspace_id else "global",
            scope_id=workspace_id or "file-session",
            workflow_id=workflow_id,
            workspace_id=workspace_id,
        )

    scope_type: AgentScopeType = "workspace" if workspace_id else "global"
    return AgentBranch(surface=surface, scope_type=scope_type, scope_id=workspace_id, workflow_id=workflow_id, workspace_id=workspace_id)
