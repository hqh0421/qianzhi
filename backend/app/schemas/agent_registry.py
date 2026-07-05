from __future__ import annotations

from typing import Any

from pydantic import Field

from app.schemas.model import BaseSchema


class WorkspaceSkillSchema(BaseSchema):
    id: str
    workspace_id: str = Field(alias="workspaceId")
    name: str
    description: str = ""
    content: str = ""
    enabled: bool = True

    model_config = BaseSchema.model_config | {"from_attributes": True}


class WorkspaceSkillUpsertRequest(BaseSchema):
    id: str | None = None
    workspace_id: str = Field(alias="workspaceId")
    name: str
    description: str = ""
    content: str
    enabled: bool = True


class WorkspaceMcpServerSchema(BaseSchema):
    id: str
    workspace_id: str = Field(alias="workspaceId")
    name: str
    description: str = ""
    endpoint: str = ""
    headers: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True

    model_config = BaseSchema.model_config | {"from_attributes": True}


class WorkspaceMcpServerUpsertRequest(BaseSchema):
    id: str | None = None
    workspace_id: str = Field(alias="workspaceId")
    name: str
    description: str = ""
    endpoint: str
    headers: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True


class WorkspaceMcpToolSchema(BaseSchema):
    id: str
    server_id: str = Field(alias="serverId")
    workspace_id: str = Field(alias="workspaceId")
    name: str
    title: str = ""
    description: str = ""
    tool_name: str = Field(default="", alias="toolName")
    input_schema: dict[str, Any] = Field(default_factory=dict, alias="inputSchema")
    config: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    exposed: bool = True

    model_config = BaseSchema.model_config | {"from_attributes": True}


class WorkspaceMcpToolUpsertRequest(BaseSchema):
    id: str | None = None
    server_id: str = Field(alias="serverId")
    workspace_id: str = Field(alias="workspaceId")
    name: str
    title: str = ""
    description: str = ""
    tool_name: str = Field(alias="toolName")
    input_schema: dict[str, Any] = Field(default_factory=dict, alias="inputSchema")
    config: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    exposed: bool = True


class DeleteResponse(BaseSchema):
    ok: bool
    id: str
