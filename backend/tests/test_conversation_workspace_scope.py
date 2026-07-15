"""Regression tests for authenticated workspace conversation scopes."""

from app.api.v1.conversation import _resolve_create_branch
from app.schemas.conversation import ConversationCreateRequest


def test_workspace_conversation_ignores_client_default_scope() -> None:
    body = ConversationCreateRequest(
        surface="workspace_agent",
        scopeType="workspace",
        scopeId="default",
        workspaceId="default",
    )

    branch = _resolve_create_branch(body, "workspace-real")

    assert branch.surface == "workspace_agent"
    assert branch.scope_type == "workspace"
    assert branch.scope_id == "workspace-real"
    assert branch.workspace_id == "workspace-real"


def test_workflow_conversation_keeps_workflow_scope() -> None:
    body = ConversationCreateRequest(
        surface="workflow_copilot",
        workflowId="workflow-real",
        scopeId="default",
        workspaceId="default",
    )

    branch = _resolve_create_branch(body, "workspace-real")

    assert branch.scope_type == "workflow"
    assert branch.scope_id == "workflow-real"
    assert branch.workflow_id == "workflow-real"
    assert branch.workspace_id == "workspace-real"
