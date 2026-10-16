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


class WorkspaceSkillPreviewRequest(WorkspaceSkillImportRequest):
    """Validate and inspect a remote Skill package without installing it."""


class WorkspaceSkillPreviewSchema(BaseSchema):
    name: str
    description: str = ""
    version: str = ""
    source_path: str = Field(default="SKILL.md", alias="sourcePath")
    content_hash: str = Field(alias="contentHash")
    package_filename: str = Field(alias="packageFilename")
    package_size: int = Field(alias="packageSize")
    manifest: dict[str, Any] = Field(default_factory=dict)
    executable: bool = False
    execution: dict[str, Any] | None = None
    trust_status: str = Field(default="unverified", alias="trustStatus")


class WorkspaceSkillRegistryResultSchema(BaseSchema):
    namespace: str
    slug: str
    name: str
    description: str = ""
    version: str = "latest"
    source_url: str = Field(default="", alias="sourceUrl")


class WorkspaceSkillTrustRequest(BaseSchema):
    status: Literal["verified", "unverified"]


class WorkspaceSkillEnabledRequest(BaseSchema):
    enabled: bool


class WorkspaceMcpEnabledRequest(BaseSchema):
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
    execution_strategy: Literal["auto", "react", "plan_and_execute"] = Field(
        default="auto",
        alias="executionStrategy",
    )
    invocation_modes: list[Literal["super_agent"]] = Field(
        default_factory=lambda: ["super_agent"],
        alias="invocationModes",
    )
    tool_names: list[str] = Field(alias="toolNames")
    max_steps: int = Field(alias="maxSteps")
    max_parallel_tools: int = Field(alias="maxParallelTools")
    can_run_standalone: bool = Field(default=False, alias="canRunStandalone")
    can_delegate: bool = Field(default=True, alias="canDelegate")


class WorkspaceAgentDraftRequest(BaseSchema):
    id: str | None = None
    name: str
    description: str
    category: str = "通用"
    instructions: str
    tool_names: list[str] = Field(default_factory=list, alias="toolNames")
    workflow_refs: list[str] = Field(default_factory=list, alias="workflowRefs")
    max_steps: int = Field(default=8, ge=1, le=20, alias="maxSteps")
    execution_strategy: Literal["auto", "react", "plan_and_execute"] = Field(
        default="auto",
        alias="executionStrategy",
    )


class WorkspaceAgentDisableRequest(BaseSchema):
    reason: str = ""


class WorkspaceAgentBindingRequest(BaseSchema):
    enabled: bool


class WorkspaceAgentGenerateRequest(BaseSchema):
    requirement: str = Field(min_length=1, max_length=5000)
    current_draft: dict[str, Any] | None = Field(default=None, alias="currentDraft")
    requirement_history: list[str] = Field(default_factory=list, max_length=10, alias="requirementHistory")


class WorkspaceAgentRunRequest(BaseSchema):
    prompt: str = Field(min_length=1, max_length=5000)
    conversation_id: str | None = Field(default=None, alias="conversationId")
    approved_tool_call_keys: set[str] = Field(default_factory=set, alias="approvedToolCallKeys")
    resume_snapshot: dict[str, Any] | None = Field(default=None, alias="resumeSnapshot")


class WorkspaceAgentRunResponse(BaseSchema):
    agent_id: str = Field(alias="agentId")
    revision: int
    conversation_id: str = Field(alias="conversationId")
    content: str
    status: Literal["succeeded", "failed", "approval_required"]
    tool_calls: list[dict[str, Any]] = Field(default_factory=list, alias="toolCalls")
    errors: list[str] = Field(default_factory=list)
    approval_requests: list[dict[str, Any]] = Field(default_factory=list, alias="approvalRequests")
    resume_snapshot: dict[str, Any] | None = Field(default=None, alias="resumeSnapshot")


class WorkspaceAgentBindingSchema(BaseSchema):
    id: str
    workspace_id: str = Field(alias="workspaceId")
    agent_id: str = Field(alias="agentId")
    revision: int
    enabled: bool
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")

    model_config = BaseSchema.model_config | {"from_attributes": True}


class WorkspaceAgentSchema(BaseSchema):
    id: str
    workspace_id: str = Field(alias="workspaceId")
    name: str
    description: str
    category: str
    status: Literal["draft", "published", "disabled"]
    schema_version: str = Field(alias="schemaVersion")
    revision: int
    draft_spec: dict[str, Any] = Field(default_factory=dict, alias="draftSpec")
    published_snapshot: dict[str, Any] = Field(default_factory=dict, alias="publishedSnapshot")
    disabled_reason: str = Field(default="", alias="disabledReason")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")

    model_config = BaseSchema.model_config | {"from_attributes": True}


class DeleteResponse(BaseSchema):
    ok: bool
    id: str
