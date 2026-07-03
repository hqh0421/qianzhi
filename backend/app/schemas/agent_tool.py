"""Agent tool schemas."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from app.schemas.model import BaseSchema


class AgentToolSchema(BaseSchema):
    name: str
    title: str
    description: str
    category: str
    service: str | None = None
    input_schema: dict[str, Any] = Field(alias="inputSchema")
    defer_loading: bool = Field(default=True, alias="deferLoading")
    execute_locally: bool = Field(default=False, alias="executeLocally")
    params: dict[str, Any] = Field(default_factory=dict)
    oauth: dict[str, Any] | None = None
    exposed: bool = True


class AgentToolListResponse(BaseSchema):
    tools: list[AgentToolSchema]


class DynamicToolUpsertRequest(BaseSchema):
    workspace_id: str = Field(default="default", alias="workspaceId")
    name: str
    title: str = ""
    description: str = ""
    category: str = "integration"
    service: str = "dynamic"
    tool_type: str = Field(default="http", alias="toolType")
    input_schema: dict[str, Any] = Field(default_factory=dict, alias="inputSchema")
    config: dict[str, Any] = Field(default_factory=dict)
    auth_config: dict[str, Any] = Field(default_factory=dict, alias="authConfig")
    enabled: bool = True
    exposed: bool = True


class DynamicToolDeleteResponse(BaseSchema):
    ok: bool
    name: str


class AgentToolExecuteRequest(BaseSchema):
    payload: dict[str, Any] = Field(default_factory=dict)


class AgentToolExecuteResponse(BaseSchema):
    tool: str
    ok: bool
    summary: str
    data: dict[str, Any] = Field(default_factory=dict)
    workflow_diff: dict[str, Any] = Field(default_factory=dict, alias="workflowDiff")
    errors: list[str] = Field(default_factory=list)
