"""Generic agent chat/execute schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field, PrivateAttr, model_validator

from app.schemas.agent_intent import AgentIntentDecision
from app.schemas.agent_runtime import AgentCitation, AgentRuntimeToolCall
from app.schemas.agent_session import AgentAttachmentSchema, AgentResourceRefSchema, AgentSurface
from app.schemas.model import BaseSchema


class AgentChatRequest(BaseSchema):
    surface: AgentSurface = "workflow_copilot"
    prompt: str = Field(..., min_length=1, max_length=5000)
    workflow_id: str | None = Field(default=None, alias="workflowId")
    workspace_id: str | None = Field(default=None, alias="workspaceId")
    conversation_id: str | None = Field(default=None, alias="conversationId")
    attachments: list[AgentAttachmentSchema] = Field(default_factory=list)
    resource_refs: list[AgentResourceRefSchema] = Field(default_factory=list, alias="resourceRefs")
    apply: bool = True
    dry_run: bool = Field(default=False, alias="dryRun")
    max_steps: int = Field(default=5, alias="maxSteps", ge=1, le=20)
    approval_mode: Literal["full_access", "ask_every_time", "risk_only"] = Field(
        default="risk_only", alias="approvalMode"
    )
    approved_tool_call_keys: set[str] = Field(default_factory=set, alias="approvedToolCallKeys")
    approval_id: str | None = Field(default=None, alias="approvalId")
    approval_decision: Literal["approve", "reject"] | None = Field(
        default=None,
        alias="approvalDecision",
    )
    approval_feedback: str | None = Field(
        default=None,
        alias="approvalFeedback",
        max_length=2000,
    )

    @model_validator(mode="after")
    def validate_approval_decision(self):
        if self.approval_decision and not self.approval_id:
            raise ValueError("审批决定必须关联有效的 approvalId。")
        if self.approval_decision == "reject" and not (self.approval_feedback or "").strip():
            raise ValueError("不批准时必须填写执行建议。")
        if self.approval_decision == "approve" and not self.approved_tool_call_keys:
            raise ValueError("批准时必须提供完整的工具调用凭证。")
        return self


class AgentChatResponse(BaseSchema):
    _terminal_message_id: str | None = PrivateAttr(default=None)
    surface: AgentSurface
    workflow_id: str | None = Field(default=None, alias="workflowId")
    workspace_id: str | None = Field(default=None, alias="workspaceId")
    conversation_id: str = Field(alias="conversationId")
    content: str
    status: str
    tool_calls: list[AgentRuntimeToolCall] = Field(default_factory=list, alias="toolCalls")
    citations: list[AgentCitation] = Field(default_factory=list)
    workflow_diff: dict[str, Any] = Field(default_factory=dict, alias="workflowDiff")
    workflow: dict[str, Any] | None = None
    workflow_preview_id: str | None = Field(default=None, alias="workflowPreviewId")
    workflow_preview: dict[str, Any] | None = Field(default=None, alias="workflowPreview")
    approval_requests: list[dict[str, Any]] = Field(default_factory=list, alias="approvalRequests")
    selected_skill: str | None = Field(default=None, alias="selectedSkill")
    loaded_skills: list[str] = Field(default_factory=list, alias="loadedSkills")
    skill_executions: list[dict[str, Any]] = Field(default_factory=list, alias="skillExecutions")
    intent_decision: AgentIntentDecision | None = Field(default=None, alias="intentDecision")
    errors: list[str] = Field(default_factory=list)
