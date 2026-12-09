"""Workflow schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import ConfigDict, Field

from app.schemas.model import BaseSchema


class WorkflowNodeSchema(BaseSchema):
    id: str
    type: str
    title: str
    description: str
    config: dict = Field(default_factory=dict)
    position: dict = Field(default_factory=lambda: {"x": 0, "y": 0})
    enabled: bool = True
    outputs: dict = Field(default_factory=dict)
    data: dict = Field(default_factory=dict)
    data_bindings: list[dict] = Field(default_factory=list, alias="dataBindings")


class WorkflowEdgeSchema(BaseSchema):
    id: str
    source: str
    target: str
    source_handle: str | None = None
    target_handle: str | None = None


class WorkflowGenerateRequest(BaseSchema):
    prompt: str = Field(..., min_length=1, max_length=5000)
    workflow_id: str | None = Field(default=None, alias="workflowId")
    conversation_id: str | None = Field(default=None, alias="conversationId")
    apply: bool = True
    dry_run: bool = Field(default=False, alias="dryRun")
    max_steps: int = Field(default=5, alias="maxSteps")
    attachments: list[dict] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True)


class WorkflowRunRequest(BaseSchema):
    workflow_id: str
    inputs: dict[str, object] = Field(default_factory=dict)
    # Deprecated compatibility field. New callers must send ``inputs``.
    input: str = Field(default="")
    node_id: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=128)
    workflow_snapshot: dict | None = Field(default=None, alias="workflowSnapshot")
    pinned_step_outputs: dict[str, str] = Field(default_factory=dict, alias="pinnedStepOutputs")


class WorkflowApprovalRequest(BaseSchema):
    approval_id: str = Field(alias="approvalId", min_length=1, max_length=96)
    decision: Literal["approve", "reject"]


class WorkflowSaveRequest(BaseSchema):
    id: str
    name: str
    description: str = ""
    prompt: str = ""
    nodes: list[WorkflowNodeSchema] = Field(default_factory=list)
    edges: list[WorkflowEdgeSchema] = Field(default_factory=list)
    settings: dict = Field(default_factory=lambda: {"manualReviewRequired": True})
    pinned: bool | None = None
    pinned_at: str | None = None
    created_at: str = ""
    updated_at: str = ""


class WorkflowListEntryUpdateRequest(BaseSchema):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    pinned: bool | None = None


class WorkflowStepResult(BaseSchema):
    node_id: str
    title: str
    type: str
    status: str
    output: str


class WorkflowTraceTokenSchema(BaseSchema):
    input: int = 0
    output: int = 0
    total: int = 0


class WorkflowTraceModelToolCallSchema(BaseSchema):
    id: str
    name: str
    arguments: dict | str = Field(default_factory=dict)


class WorkflowTraceSpanSchema(BaseSchema):
    id: str
    name: str
    type: str
    duration: int = 0
    start_time: str = Field(default="", alias="startTime")
    end_time: str = Field(default="", alias="endTime")
    children: list["WorkflowTraceSpanSchema"] = Field(default_factory=list)
    status: str = "success"
    tokens: WorkflowTraceTokenSchema = Field(default_factory=WorkflowTraceTokenSchema)
    block_id: str | None = Field(default=None, alias="blockId")
    execution_order: int | None = Field(default=None, alias="executionOrder")
    input: dict = Field(default_factory=dict)
    output: dict = Field(default_factory=dict)
    model: str | None = None
    provider: str | None = None
    finish_reason: str | None = Field(default=None, alias="finishReason")
    model_tool_calls: list[WorkflowTraceModelToolCallSchema] = Field(default_factory=list, alias="modelToolCalls")
    tool_call_id: str | None = Field(default=None, alias="toolCallId")
    error_type: str | None = Field(default=None, alias="errorType")
    error_message: str | None = Field(default=None, alias="errorMessage")

    model_config = ConfigDict(populate_by_name=True)


class WorkflowTraceSummarySchema(BaseSchema):
    span_count: int = Field(default=0, alias="spanCount")
    has_errors: bool = Field(default=False, alias="hasErrors")

    model_config = ConfigDict(populate_by_name=True)


class WorkflowRunResponse(BaseSchema):
    id: str
    workflow_id: str
    workflow_name: str
    status: str
    input: str
    output: str
    steps: list[WorkflowStepResult]
    model: str
    tokens: int
    duration_ms: int
    created_at: str
    trace_spans: list[WorkflowTraceSpanSchema] = Field(default_factory=list, alias="traceSpans")
    trace_summary: WorkflowTraceSummarySchema = Field(default_factory=WorkflowTraceSummarySchema, alias="traceSummary")


class WorkflowDefinitionResponse(BaseSchema):
    id: str
    name: str
    description: str
    prompt: str
    nodes: list[WorkflowNodeSchema]
    edges: list[WorkflowEdgeSchema]
    settings: dict = Field(default_factory=lambda: {"manualReviewRequired": True})
    pinned: bool = False
    pinned_at: str | None = None
    created_at: str
    updated_at: str


class WorkflowListResponse(BaseSchema):
    workflows: list[WorkflowDefinitionResponse]


class WorkflowToolPublishRequest(BaseSchema):
    tool_key: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_]*$")
    display_name: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    version: int | None = Field(default=None, ge=1, le=2_147_483_647)
    source_workflow_hash: str = Field(..., min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")
    tool_enabled: bool = True
    assistant_enabled: bool = False
    api_enabled: bool = False
    assistant_welcome_message: str = Field(default="", max_length=1000)


class WorkflowToolUpdateRequest(BaseSchema):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    enabled: bool | None = None


class WorkflowAppSurfaceUpdateRequest(BaseSchema):
    tool_enabled: bool | None = None
    assistant_enabled: bool | None = None
    api_enabled: bool | None = None
    assistant_welcome_message: str | None = Field(default=None, max_length=1000)


class WorkflowToolRevisionResponse(BaseSchema):
    id: str
    version: int
    source_workflow_hash: str
    input_schema: dict
    output_schema: dict
    field_mapping: dict
    risk_summary: dict
    successful_run_id: str | None = None
    published_by: str | None = None
    published_at: str
    active: bool = False


class WorkflowToolResponse(BaseSchema):
    id: str
    workspace_id: str
    source_workflow_id: str
    tool_key: str
    registry_name: str
    display_name: str
    description: str
    enabled: bool
    tool_enabled: bool = True
    assistant_enabled: bool = False
    api_enabled: bool = False
    assistant_welcome_message: str = ""
    active_revision_id: str | None = None
    current_source_hash: str = ""
    published_source_hash: str = ""
    draft_changed: bool = False
    revisions: list[WorkflowToolRevisionResponse] = Field(default_factory=list)
    created_at: str
    updated_at: str


class WorkflowToolListResponse(BaseSchema):
    tools: list[WorkflowToolResponse]


class WorkflowToolPreviewResponse(BaseSchema):
    source_workflow_id: str
    source_workflow_hash: str
    next_version: int = 1
    current_tool_key: str | None = None
    current_display_name: str | None = None
    current_description: str | None = None
    input_schema: dict
    output_schema: dict
    field_mapping: dict
    risk_summary: dict
    warnings: list[str] = Field(default_factory=list)


class WorkflowNodePortSchema(BaseSchema):
    id: str
    title: str
    value_type: str = Field(default="any", alias="valueType")


class WorkflowNodeFlowSchema(BaseSchema):
    accepts_incoming: bool = Field(default=True, alias="acceptsIncoming")
    emits_outgoing: bool = Field(default=True, alias="emitsOutgoing")
    target_handle: str = Field(default="input", alias="targetHandle")

    model_config = ConfigDict(populate_by_name=True)


class WorkflowNodeSubBlockSchema(BaseSchema):
    id: str
    title: str
    type: str
    default_value: object | None = Field(default=None, alias="defaultValue")
    placeholder: str | None = None
    options: list[object] = Field(default_factory=list)
    helper: str | None = None
    condition: dict[str, object] | None = None
    required: bool = False

    model_config = ConfigDict(populate_by_name=True)


class WorkflowNodeDefinitionSchema(BaseSchema):
    type: str
    name: str
    description: str
    category: str
    node_category: str = Field(default="blocks", alias="nodeCategory")
    priority: str
    inputs: list[WorkflowNodePortSchema] = Field(default_factory=list)
    outputs: list[WorkflowNodePortSchema] = Field(default_factory=list)
    runtime_inputs: list[WorkflowNodePortSchema] = Field(default_factory=list, alias="runtimeInputs")
    flow: WorkflowNodeFlowSchema = Field(default_factory=WorkflowNodeFlowSchema)
    sub_blocks: list[WorkflowNodeSubBlockSchema] = Field(default_factory=list, alias="subBlocks")
    handler_available: bool = Field(default=False, alias="handlerAvailable")
    # v3.0 细粒度节点库冻结（FRZ-1）：冻结类型与替代能力块随 node-schemas 透传
    frozen: bool = Field(default=False)
    replaced_by: str | None = Field(default=None, alias="replacedBy")

    model_config = ConfigDict(populate_by_name=True)


class WorkflowNodeDefinitionListResponse(BaseSchema):
    nodes: list[WorkflowNodeDefinitionSchema]


WorkflowTraceSpanSchema.model_rebuild()
