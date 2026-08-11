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


class OutlookAuthorizationStartRequest(BaseSchema):
    display_name: str = Field(default="我的 Outlook", alias="displayName", min_length=1, max_length=120)


class GitHubAuthorizationStartRequest(BaseSchema):
    display_name: str = Field(default="我的 GitHub", alias="displayName", min_length=1, max_length=120)


class NotionAuthorizationStartRequest(BaseSchema):
    display_name: str = Field(default="我的 Notion", alias="displayName", min_length=1, max_length=120)


class WorkspaceIntegrationConnectionCreateRequest(BaseSchema):
    display_name: str = Field(default="", alias="displayName", max_length=120)


class IntegrationConnectionSchema(BaseSchema):
    id: str
    provider: Literal["gmail", "google-calendar", "outlook", "github", "notion", "feishu", "dingtalk"]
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


class IntegrationAcceptanceRequest(BaseSchema):
    repository_owner: str = Field(default="", alias="repositoryOwner", max_length=100)
    repository_name: str = Field(default="", alias="repositoryName", max_length=100)
    repository_search_query: str = Field(default="", alias="repositorySearchQuery", max_length=500)
    test_file_path: str = Field(default="", alias="testFilePath", max_length=1024)
    ensure_action_bindings: bool = Field(default=False, alias="ensureActionBindings")


class IntegrationAcceptanceResponse(BaseSchema):
    connection_id: str = Field(alias="connectionId")
    provider: Literal["gmail", "google-calendar", "outlook", "github", "notion", "feishu", "dingtalk"]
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


class OutlookMessageSummary(BaseSchema):
    id: str
    conversation_id: str = Field(alias="conversationId")
    from_: str = Field(alias="from")
    to: str = ""
    subject: str = ""
    received_date_time: str = Field(default="", alias="receivedDateTime")
    sent_date_time: str = Field(default="", alias="sentDateTime")
    body_preview: str = Field(default="", alias="bodyPreview")
    is_read: bool = Field(default=False, alias="isRead")
    has_attachments: bool = Field(default=False, alias="hasAttachments")
    web_link: str = Field(default="", alias="webLink")


class OutlookMessageListResponse(BaseSchema):
    messages: list[OutlookMessageSummary]
    next_page_token: str | None = Field(default=None, alias="nextPageToken")
    result_size_estimate: int = Field(alias="resultSizeEstimate")


class OutlookMessageDetail(OutlookMessageSummary):
    cc: str = ""
    bcc: str = ""
    body_text: str = Field(alias="bodyText")
    body_truncated: bool = Field(alias="bodyTruncated")
