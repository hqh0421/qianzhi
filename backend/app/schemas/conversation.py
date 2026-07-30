"""Generic Agent/Copilot conversation schemas."""

from pydantic import Field

from app.schemas.model import BaseSchema


class ConversationCreateRequest(BaseSchema):
    surface: str = Field(default="workflow_copilot", max_length=50)
    scope_type: str = Field(default="workflow", max_length=32)
    scope_id: str | None = Field(default=None, max_length=128)
    workflow_id: str | None = None
    title: str = Field(default="新对话", max_length=200)
    workspace_id: str | None = None
    user_id: str | None = None


class ConversationRenameRequest(BaseSchema):
    title: str = Field(..., min_length=1, max_length=200)


class ConversationMessageCreateRequest(BaseSchema):
    role: str = Field(..., pattern="^(user|assistant|system|tool)$")
    content: str = Field(default="")
    tool_calls: list = Field(default_factory=list)
    workflow_diff: dict = Field(default_factory=dict)
    metadata: dict = Field(default_factory=dict)


class ConversationUpdateRequest(BaseSchema):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    pinned: bool | None = None


class ConversationResponse(BaseSchema):
    id: str
    surface: str = "workflow_copilot"
    scope_type: str = "workflow"
    scope_id: str = ""
    workflow_id: str | None = None
    workspace_id: str | None = None
    user_id: str | None = None
    key: str
    title: str
    summary: str = ""
    memory: dict = Field(default_factory=dict)
    pinned: bool = False
    pinned_at: str | None = None
    created_at: str = ""
    updated_at: str = ""


class ConversationMessageResponse(BaseSchema):
    id: str
    conversation_id: str
    surface: str = "workflow_copilot"
    scope_type: str = "workflow"
    scope_id: str = ""
    workflow_id: str | None = None
    role: str
    content: str
    tool_calls: list = Field(default_factory=list)
    workflow_diff: dict = Field(default_factory=dict)
    metadata: dict = Field(default_factory=dict)
    created_at: str = ""
