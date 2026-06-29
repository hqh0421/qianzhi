"""Workflow schemas."""

from __future__ import annotations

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
    max_steps: int = Field(default=5, alias="maxSteps")

    model_config = ConfigDict(populate_by_name=True)


class WorkflowRunRequest(BaseSchema):
    workflow_id: str
    input: str = Field(default="")
    node_id: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=128)


class WorkflowSaveRequest(BaseSchema):
    id: str
    name: str
    description: str = ""
    prompt: str = ""
    nodes: list[WorkflowNodeSchema] = Field(default_factory=list)
    edges: list[WorkflowEdgeSchema] = Field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""


class WorkflowStepResult(BaseSchema):
    node_id: str
    title: str
    type: str
    status: str
    output: str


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


class WorkflowDefinitionResponse(BaseSchema):
    id: str
    name: str
    description: str
    prompt: str
    nodes: list[WorkflowNodeSchema]
    edges: list[WorkflowEdgeSchema]
    created_at: str
    updated_at: str


class WorkflowListResponse(BaseSchema):
    workflows: list[WorkflowDefinitionResponse]


class WorkflowNodePortSchema(BaseSchema):
    id: str
    title: str


class WorkflowNodeSubBlockSchema(BaseSchema):
    id: str
    title: str
    type: str
    default_value: object | None = Field(default=None, alias="defaultValue")
    placeholder: str | None = None
    options: list[str] = Field(default_factory=list)
    required: bool = False

    model_config = ConfigDict(populate_by_name=True)


class WorkflowNodeDefinitionSchema(BaseSchema):
    type: str
    name: str
    description: str
    category: str
    priority: str
    inputs: list[WorkflowNodePortSchema] = Field(default_factory=list)
    outputs: list[WorkflowNodePortSchema] = Field(default_factory=list)
    sub_blocks: list[WorkflowNodeSubBlockSchema] = Field(default_factory=list, alias="subBlocks")
    handler_available: bool = Field(default=False, alias="handlerAvailable")

    model_config = ConfigDict(populate_by_name=True)


class WorkflowNodeDefinitionListResponse(BaseSchema):
    nodes: list[WorkflowNodeDefinitionSchema]
