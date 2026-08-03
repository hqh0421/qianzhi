from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.schemas.model import BaseSchema


class WorkspaceSkillSchema(BaseSchema):
    id: str
    workspace_id: str = Field(alias="workspaceId")
    name: str
    description: str = ""
    content: str = ""
    source_type: str = Field(default="manual", alias="sourceType")
    source_url: str = Field(default="", alias="sourceUrl")
    source_ref: str = Field(default="", alias="sourceRef")
    source_path: str = Field(default="", alias="sourcePath")
    version: str = ""
    content_hash: str = Field(default="", alias="contentHash")
    package_manifest: dict[str, Any] = Field(default_factory=dict, alias="packageManifest")
    package_object_key: str = Field(default="", alias="packageObjectKey")
    package_filename: str = Field(default="", alias="packageFilename")
    package_size: int = Field(default=0, alias="packageSize")
    package_mime_type: str = Field(default="application/zip", alias="packageMimeType")
    trust_status: str = Field(default="unverified", alias="trustStatus")
    verified_at: datetime | None = Field(default=None, alias="verifiedAt")
    verified_by: str | None = Field(default=None, alias="verifiedBy")
    executable: bool = False
    execution: dict[str, Any] | None = None
    enabled: bool = True

    model_config = BaseSchema.model_config | {"from_attributes": True}


class WorkspaceSkillUpsertRequest(BaseSchema):
    id: str | None = None
    workspace_id: str = Field(alias="workspaceId")
    name: str
    description: str = ""
    content: str
    enabled: bool = True


class WorkspaceSkillImportRequest(BaseSchema):
    workspace_id: str = Field(alias="workspaceId")
    source_type: Literal["skillhub", "github", "url"] = Field(alias="sourceType")
    registry_url: str = Field(default="", alias="registryUrl")
    namespace: str = ""
    slug: str = ""
    version: str = "latest"
    source_url: str = Field(default="", alias="sourceUrl")
    source_path: str = Field(default="", alias="sourcePath")
    auth_token: str = Field(default="", alias="authToken", repr=False)
    enabled: bool = True


class WorkspaceSkillTrustRequest(BaseSchema):
    status: Literal["verified", "unverified"]


class WorkspaceSkillEnabledRequest(BaseSchema):
    enabled: bool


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


class BuiltinSubAgentSchema(BaseSchema):
    """面向产品目录展示的系统内置子智能体。"""

    id: str
    display_name: str = Field(alias="displayName")
    description: str
    category: str
    icon_key: str = Field(alias="iconKey")
    source_type: Literal["system"] = Field(default="system", alias="sourceType")
    kind: Literal["subagent"] = "subagent"
    status: Literal["published"] = "published"
    runtime_mode: Literal["react"] = Field(default="react", alias="runtimeMode")
    invocation_modes: list[Literal["super_agent"]] = Field(
        default_factory=lambda: ["super_agent"],
        alias="invocationModes",
    )
    tool_names: list[str] = Field(alias="toolNames")
    max_steps: int = Field(alias="maxSteps")
    max_parallel_tools: int = Field(alias="maxParallelTools")
    can_run_standalone: bool = Field(default=False, alias="canRunStandalone")
    can_delegate: bool = Field(default=True, alias="canDelegate")


class DeleteResponse(BaseSchema):
    ok: bool
    id: str
