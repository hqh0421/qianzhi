from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.model import BaseSchema


class GmailAuthorizationStartRequest(BaseSchema):
    display_name: str = Field(default="我的 Gmail", alias="displayName", min_length=1, max_length=120)


class GmailAuthorizationStartResponse(BaseSchema):
    authorization_url: str = Field(alias="authorizationUrl")


class GoogleCalendarAuthorizationStartRequest(BaseSchema):
    display_name: str = Field(default="我的 Google 日历", alias="displayName", min_length=1, max_length=120)


class WorkspaceIntegrationConnectionCreateRequest(BaseSchema):
    display_name: str = Field(default="", alias="displayName", max_length=120)


class IntegrationConnectionSchema(BaseSchema):
    id: str
    provider: Literal["gmail", "google-calendar", "feishu", "dingtalk"]
    auth_mode: Literal["user_oauth", "workspace_app"] = Field(alias="authMode")
    display_name: str = Field(alias="displayName")
    status: Literal["active", "reauth_required", "revoked"]
    granted_scopes: list[str] = Field(alias="grantedScopes")
    expires_at: datetime | None = Field(default=None, alias="expiresAt")
    last_verified_at: datetime | None = Field(default=None, alias="lastVerifiedAt")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")

    model_config = BaseSchema.model_config | {"from_attributes": True}


class IntegrationConnectionDeleteResponse(BaseSchema):
    ok: bool
    id: str


class IntegrationAcceptanceCheck(BaseSchema):
    id: str
    label: str
    status: Literal["passed", "failed", "skipped"]
    message: str


class IntegrationAcceptanceResponse(BaseSchema):
    connection_id: str = Field(alias="connectionId")
    provider: Literal["gmail", "google-calendar", "feishu", "dingtalk"]
    status: Literal["passed", "failed"]
    checked_at: datetime = Field(alias="checkedAt")
    checks: list[IntegrationAcceptanceCheck]


class GmailMessageSummary(BaseSchema):
    id: str
    thread_id: str = Field(alias="threadId")
    from_: str = Field(alias="from")
    to: str = ""
    subject: str = ""
    date: str = ""
    snippet: str = ""
    label_ids: list[str] = Field(default_factory=list, alias="labelIds")


class GmailMessageListResponse(BaseSchema):
    messages: list[GmailMessageSummary]
    next_page_token: str | None = Field(default=None, alias="nextPageToken")
    result_size_estimate: int = Field(alias="resultSizeEstimate")


class GmailMessageDetail(GmailMessageSummary):
    body_text: str = Field(alias="bodyText")
    body_truncated: bool = Field(alias="bodyTruncated")
