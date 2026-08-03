from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.model import BaseSchema

InstallationStatus = Literal["configuration_required", "disabled"]


class IntegrationInstallationSchema(BaseSchema):
    id: str
    workspace_id: str = Field(alias="workspaceId")
    plugin_id: str = Field(alias="pluginId", min_length=1, max_length=64, pattern="^[a-z][a-z0-9_-]{0,63}$")
    version: str
    status: InstallationStatus
    enabled: bool
    installed_by: str | None = Field(default=None, alias="installedBy")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")

    model_config = BaseSchema.model_config | {"from_attributes": True}


class IntegrationInstallationCreateRequest(BaseSchema):
    plugin_id: str = Field(alias="pluginId", min_length=1, max_length=64, pattern="^[a-z][a-z0-9_-]{0,63}$")


class IntegrationInstallationUpdateRequest(BaseSchema):
    enabled: bool


class IntegrationInstallationDeleteResponse(BaseSchema):
    ok: bool
    id: str
