from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.model import BaseSchema

IntegrationSetupStatus = Literal[
    "not_installed",
    "disabled",
    "ready",
    "configuration_saved",
    "needs_configuration",
    "needs_connection",
    "reauth_required",
    "connected",
]


class IntegrationSetupStatusItem(BaseSchema):
    plugin_id: str = Field(alias="pluginId")
    installed: bool
    enabled: bool
    version: str | None = None
    configured: bool
    runtime_ready: bool = Field(alias="runtimeReady")
    runtime_kind: Literal["native_connector", "configuration_only"] = Field(alias="runtimeKind")
    connection_count: int = Field(default=0, alias="connectionCount", ge=0)
    active_connection_count: int = Field(default=0, alias="activeConnectionCount", ge=0)
    reauth_connection_count: int = Field(default=0, alias="reauthConnectionCount", ge=0)
    status: IntegrationSetupStatus


class IntegrationSetupStatusResponse(BaseSchema):
    items: list[IntegrationSetupStatusItem]
