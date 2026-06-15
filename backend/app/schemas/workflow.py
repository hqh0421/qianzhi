"""工作流 Schemas。"""

from pydantic import ConfigDict, Field

from app.schemas.model import BaseSchema


class WorkflowNodeSchema(BaseSchema):
    """工作流节点。"""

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
    """工作流边。"""

    id: str
    source: str
    target: str
    source_handle: str | None = None
    target_handle: str | None = None


class WorkflowGenerateRequest(BaseSchema):
    """自然语言生成工作流请求。"""

    prompt: str = Field(..., min_length=1, max_length=5000)


class WorkflowRunRequest(BaseSchema):
    """工作流执行请求。"""

    workflow_id: str
    input: str = Field(default="")
    node_id: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=128)


class WorkflowSaveRequest(BaseSchema):
    """保存工作流定义请求。"""

    id: str
    name: str
    description: str = ""
    prompt: str = ""
    nodes: list[WorkflowNodeSchema] = Field(default_factory=list)
    edges: list[WorkflowEdgeSchema] = Field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""


class WorkflowStepResult(BaseSchema):
    """工作流单步执行结果。"""

    node_id: str
    title: str
    type: str
    status: str
    output: str


class WorkflowRunResponse(BaseSchema):
    """工作流执行响应。"""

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
    """工作流定义响应。"""

    id: str
    name: str
    description: str
    prompt: str
    nodes: list[WorkflowNodeSchema]
    edges: list[WorkflowEdgeSchema]
    created_at: str
    updated_at: str


class WorkflowListResponse(BaseSchema):
    """工作流列表响应。"""

    workflows: list[WorkflowDefinitionResponse]
