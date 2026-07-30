from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.model import BaseSchema


IntegrationProvider = Literal["gmail", "feishu", "dingtalk"]
AuthorizationMode = Literal["user_oauth", "workspace_app"]


class IntegrationProviderConfigOverview(BaseSchema):
    provider: IntegrationProvider
    name: str
    configured: bool
    authorization_mode: AuthorizationMode = Field(alias="authorizationMode")
    enabled: bool


class IntegrationProviderConfigUpsertRequest(BaseSchema):
    client_id: str = Field(default="", alias="clientId", max_length=512)
    client_secret: str | None = Field(default=None, alias="clientSecret", max_length=2048, repr=False)
    authorization_mode: AuthorizationMode = Field(alias="authorizationMode")
    enabled: bool = True
