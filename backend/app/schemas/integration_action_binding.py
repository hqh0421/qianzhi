from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.model import BaseSchema

IntegrationActionId = Literal[
    "gmail.search_messages",
    "gmail.read_message",
    "gmail.create_draft",
    "gmail.send_message",
    "outlook.search_messages",
    "outlook.read_message",
    "outlook.create_draft",
    "outlook.send_message",
    "github.get_me",
    "github.search_repositories",
    "github.get_file_contents",
    "github.list_issues",
    "notion.get_self",
    "notion.search",
    "notion.fetch",
    "google-calendar.list_events",
    "google-calendar.find_free_time",
    "google-calendar.create_event",
    "google-calendar.update_event",
    "feishu.send_message",
    "feishu.bitable.list_records",
    "feishu.bitable.create_record",
    "feishu.bitable.update_record",
    "feishu.docs.read",
    "dingtalk.send_group_message",
    "dingtalk.create_todo",
]


class IntegrationActionBindingSchema(BaseSchema):
    id: str
    connection_id: str = Field(alias="connectionId")
    action_id: IntegrationActionId = Field(alias="actionId")
    enabled: bool
    exposed: bool
    approval_mode: Literal["not_required", "always"] = Field(alias="approvalMode")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")

    model_config = BaseSchema.model_config | {"from_attributes": True}


class IntegrationActionBindingUpsertRequest(BaseSchema):
    enabled: bool
