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
    latest_version: str = Field(alias="latestVersion")
    update_available: bool = Field(alias="updateAvailable")
    rollback_available: bool = Field(alias="rollbackAvailable")
    rollback_target_version: str | None = Field(default=None, alias="rollbackTargetVersion")
    release_signature_status: Literal["verified", "invalid"] = Field(alias="releaseSignatureStatus")
    release_manifest_sha256: str | None = Field(default=None, alias="releaseManifestSha256")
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


class IntegrationAffectedResource(BaseSchema):
    resource_type: Literal["connection", "action_binding", "workflow"] = Field(alias="resourceType")
    resource_id: str = Field(alias="resourceId")
    name: str
    detail: str = ""


class IntegrationInstallationImpact(BaseSchema):
    installation_id: str = Field(alias="installationId")
    plugin_id: str = Field(alias="pluginId")
    connection_count: int = Field(alias="connectionCount", ge=0)
    enabled_action_count: int = Field(alias="enabledActionCount", ge=0)
    workflow_count: int = Field(alias="workflowCount", ge=0)
    resources: list[IntegrationAffectedResource]
    impact_hash: str = Field(alias="impactHash", min_length=64, max_length=64)


class IntegrationUpgradeDiff(BaseSchema):
    baseline_available: bool = Field(alias="baselineAvailable")
    added_actions: list[str] = Field(alias="addedActions")
    removed_actions: list[str] = Field(alias="removedActions")
    added_permissions: list[str] = Field(alias="addedPermissions")
    removed_permissions: list[str] = Field(alias="removedPermissions")
    added_data_classifications: list[str] = Field(alias="addedDataClassifications")
    removed_data_classifications: list[str] = Field(alias="removedDataClassifications")
    release_notes: list[str] = Field(alias="releaseNotes")
    risk_level: Literal["none", "low", "high"] = Field(alias="riskLevel")
    review_required: bool = Field(alias="reviewRequired")


class IntegrationUpgradePreview(BaseSchema):
    installation_id: str = Field(alias="installationId")
    plugin_id: str = Field(alias="pluginId")
    current_version: str = Field(alias="currentVersion")
    target_version: str = Field(alias="targetVersion")
    update_available: bool = Field(alias="updateAvailable")
    diff: IntegrationUpgradeDiff
    impact: IntegrationInstallationImpact


class IntegrationUpgradeRequest(BaseSchema):
    expected_current_version: str = Field(alias="expectedCurrentVersion", pattern=r"^\d+\.\d+\.\d+$")
    target_version: str = Field(alias="targetVersion", pattern=r"^\d+\.\d+\.\d+$")
    expected_impact_hash: str = Field(alias="expectedImpactHash", min_length=64, max_length=64)
    confirmed: bool


class IntegrationRollbackPreview(BaseSchema):
    installation_id: str = Field(alias="installationId")
    plugin_id: str = Field(alias="pluginId")
    current_version: str = Field(alias="currentVersion")
    target_version: str = Field(alias="targetVersion")
    rollback_available: bool = Field(alias="rollbackAvailable")
    diff: IntegrationUpgradeDiff
    impact: IntegrationInstallationImpact


class IntegrationRollbackRequest(BaseSchema):
    expected_current_version: str = Field(alias="expectedCurrentVersion", pattern=r"^\d+\.\d+\.\d+$")
    target_version: str = Field(alias="targetVersion", pattern=r"^\d+\.\d+\.\d+$")
    expected_impact_hash: str = Field(alias="expectedImpactHash", min_length=64, max_length=64)
    confirmed: bool


class IntegrationReleaseOperationSchema(BaseSchema):
    id: str
    installation_id: str = Field(alias="installationId")
    plugin_id: str = Field(alias="pluginId")
    operation_type: Literal["upgrade", "rollback"] = Field(alias="operationType")
    status: Literal["in_progress", "succeeded", "failed"]
    from_version: str = Field(alias="fromVersion")
    target_version: str = Field(alias="targetVersion")
    impact_hash: str = Field(alias="impactHash")
    error_code: str = Field(alias="errorCode")
    recovery_action: Literal["wait", "none", "review_and_retry"] = Field(alias="recoveryAction")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")

    model_config = BaseSchema.model_config | {"from_attributes": True}
