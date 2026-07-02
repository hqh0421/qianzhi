"""Generic agent session schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.model import BaseSchema

AgentSurface = Literal["workflow_copilot", "workspace_agent", "file_agent", "knowledge_agent"]
AgentScopeType = Literal["workflow", "workspace", "global"]


class AgentAttachmentSchema(BaseSchema):
    id: str
    url: str
    name: str
    size: int = 0
    content_type: str = Field(default="", alias="contentType")


class AgentResourceRefSchema(BaseSchema):
    type: str
    id: str
    title: str | None = None
    active: bool | None = None


class AgentSessionResolveRequest(BaseSchema):
    surface: AgentSurface = "workflow_copilot"
    workflow_id: str | None = Field(default=None, alias="workflowId")
    workspace_id: str | None = Field(default=None, alias="workspaceId")
    conversation_id: str | None = Field(default=None, alias="conversationId")
    title: str | None = None


class AgentSessionInfo(BaseSchema):
    session_id: str = Field(alias="sessionId")
    surface: AgentSurface
    scope_type: AgentScopeType = Field(alias="scopeType")
    scope_id: str | None = Field(default=None, alias="scopeId")
    workflow_id: str | None = Field(default=None, alias="workflowId")
    workspace_id: str | None = Field(default=None, alias="workspaceId")
    title: str = ""
