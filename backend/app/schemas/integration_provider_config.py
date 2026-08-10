from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator

from app.schemas.model import BaseSchema

IntegrationProvider = Literal[
    "gmail",
    "feishu",
    "dingtalk",
    "wecom",
    "wechat",
    "outlook",
    "github",
    "slack",
    "notion",
    "google-calendar",
    "microsoft-teams",
]
AuthorizationMode = Literal["user_oauth", "workspace_app", "api_key", "webhook"]
RuntimeKind = Literal["native_connector", "configuration_only"]


class IntegrationCredentialFieldSchema(BaseSchema):
    key: str = Field(pattern=r"^[a-z][A-Za-z0-9]{0,63}$")
    label: str
    secret: bool
    required: bool
    placeholder: str = ""


class IntegrationProviderConfigOverview(BaseSchema):
    provider: IntegrationProvider
    name: str
    configured: bool
    authorization_mode: AuthorizationMode = Field(alias="authorizationMode")
    enabled: bool
    credential_fields: list[IntegrationCredentialFieldSchema] = Field(alias="credentialFields")
    summary: str
    setup_steps: list[str] = Field(alias="setupSteps")
    runtime_ready: bool = Field(alias="runtimeReady")
    runtime_kind: RuntimeKind = Field(alias="runtimeKind")


class IntegrationProviderConfigUpsertRequest(BaseSchema):
    client_id: str = Field(default="", alias="clientId", max_length=512)
    client_secret: str | None = Field(default=None, alias="clientSecret", max_length=2048, repr=False)
    authorization_mode: AuthorizationMode = Field(alias="authorizationMode")
    enabled: bool = True
    credentials: dict[str, str] = Field(default_factory=dict, max_length=20)

    @field_validator("credentials")
    @classmethod
    def validate_credentials(cls, value: dict[str, str]) -> dict[str, str]:
        for key, credential_value in value.items():
            if not key or len(key) > 64 or not key[0].islower() or not key.replace("_", "").isalnum():
                raise ValueError("凭据字段名无效")
            if len(credential_value) > 4096:
                raise ValueError(f"凭据字段过长：{key}")
        return value
