"""工作流级 Agent/Copilot 会话 Schemas。"""

from pydantic import Field

from app.schemas.model import BaseSchema


class ConversationCreateRequest(BaseSchema):
    workflow_id: str
    title: str = Field(default="新对话", max_length=200)
    workspace_id: str | None = None
    user_id: str | None = None


class ConversationMessageCreateRequest(BaseSchema):
    role: str = Field(..., pattern="^(user|assistant|system|tool)$")
    content: str = Field(default="")
    tool_calls: list = Field(default_factory=list)
    workflow_diff: dict = Field(default_factory=dict)
    metadata: dict = Field(default_factory=dict)


class ConversationResponse(BaseSchema):
    id: str
    workflow_id: str
    workspace_id: str | None = None
    user_id: str | None = None
    key: str
    title: str
    summary: str = ""
    memory: dict = Field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""


class ConversationMessageResponse(BaseSchema):
    id: str
    conversation_id: str
    workflow_id: str
    role: str
    content: str
    tool_calls: list = Field(default_factory=list)
    workflow_diff: dict = Field(default_factory=dict)
    metadata: dict = Field(default_factory=dict)
    created_at: str = ""
