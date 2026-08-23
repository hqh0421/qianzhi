from datetime import datetime

from pydantic import Field

from app.schemas.model import BaseSchema


class IntegrationActionTraceSchema(BaseSchema):
    id: str
    connection_id: str = Field(alias="connectionId")
    actor_user_id: str | None = Field(default=None, alias="actorUserId")
    provider: str
    action_id: str = Field(alias="actionId")
    tool_name: str = Field(alias="toolName")
    status: str
    duration_ms: int = Field(alias="durationMs")
    error_code: str = Field(alias="errorCode")
    version: str
    source: str
    summary: str
    created_at: datetime = Field(alias="createdAt")

    model_config = BaseSchema.model_config | {"from_attributes": True}
