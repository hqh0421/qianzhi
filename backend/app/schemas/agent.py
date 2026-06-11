"""Agent Schemas。"""

from pydantic import ConfigDict, Field

from app.schemas.model import BaseSchema


class AgentInput(BaseSchema):
    """Agent 运行输入。"""

    goal: str = Field(..., min_length=1, max_length=5000)
    context: str = Field(default="", max_length=10000)
    tone: str = Field(default="", max_length=100)


class AgentRunResponse(BaseSchema):
    """Agent 运行结果响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    agent_id: str
    agent_name: str
    input: dict
    output: str
    status: str
    model: str
    tokens: int
    cost_cents: int
    duration_ms: int
    created_at: str
