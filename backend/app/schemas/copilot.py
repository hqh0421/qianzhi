"""Workflow Copilot schemas."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from app.schemas.agent_runtime import AgentRuntimeToolCall
from app.schemas.model import BaseSchema


class WorkflowCopilotEditRequest(BaseSchema):
    prompt: str = Field(..., min_length=1, max_length=5000)
    workspace_id: str | None = Field(default=None, alias="workspaceId")
    conversation_id: str | None = Field(default=None, alias="conversationId")
    apply: bool = True
    dry_run: bool = Field(default=False, alias="dryRun")
    max_steps: int = Field(default=5, alias="maxSteps", ge=1, le=20)


class WorkflowCopilotEditResponse(BaseSchema):
    workflow_id: str = Field(alias="workflowId")
    conversation_id: str = Field(alias="conversationId")
    content: str
    status: str
    tool_calls: list[AgentRuntimeToolCall] = Field(default_factory=list, alias="toolCalls")
    workflow_diff: dict[str, Any] = Field(default_factory=dict, alias="workflowDiff")
    workflow: dict[str, Any] | None = None
    workflow_preview_id: str | None = Field(default=None, alias="workflowPreviewId")
    workflow_preview: dict[str, Any] | None = Field(default=None, alias="workflowPreview")
    errors: list[str] = Field(default_factory=list)


class WorkflowPreviewConfirmRequest(BaseSchema):
    preview_id: str = Field(..., alias="previewId")
    conversation_id: str | None = Field(default=None, alias="conversationId")
    fallback_workflow: dict[str, Any] | None = Field(default=None, alias="fallbackWorkflow")
    fallback_workflow_diff: dict[str, Any] | None = Field(default=None, alias="fallbackWorkflowDiff")
    fallback_tool_calls: list[dict[str, Any]] | None = Field(default=None, alias="fallbackToolCalls")
    fallback_base_hash: str | None = Field(default=None, alias="fallbackBaseHash")


class WorkflowPreviewConfirmResponse(BaseSchema):
    workflow_id: str = Field(alias="workflowId")
    conversation_id: str | None = Field(default=None, alias="conversationId")
    workflow: dict[str, Any]
    workflow_diff: dict[str, Any] = Field(default_factory=dict, alias="workflowDiff")
    tool_calls: list[dict[str, Any]] = Field(default_factory=list, alias="toolCalls")
    preview: dict[str, Any]
    status: str = "confirmed"


class WorkflowPreviewCancelRequest(BaseSchema):
    preview_id: str = Field(..., alias="previewId")
    conversation_id: str | None = Field(default=None, alias="conversationId")


class WorkflowPreviewCancelResponse(BaseSchema):
    workflow_id: str = Field(alias="workflowId")
    conversation_id: str | None = Field(default=None, alias="conversationId")
    preview: dict[str, Any]
    status: str = "cancelled"
