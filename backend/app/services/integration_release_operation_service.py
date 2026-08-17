from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.integration_installation import IntegrationInstallation
from app.models.integration_release_operation import IntegrationReleaseOperation

_OPERATION_TYPES = {"upgrade", "rollback"}
_ERROR_CODES = {
    "archive_verification_failed",
    "confirmation_required",
    "impact_conflict",
    "internal_error",
    "invalid_target",
    "version_conflict",
}


def classify_release_operation_error(exc: Exception) -> str:
    """Map exceptions to a stable, non-sensitive recovery code."""
    if not isinstance(exc, ValueError):
        return "internal_error"
    message = str(exc).lower()
    if "confirm" in message or "确认" in message:
        return "confirmation_required"
    if "impact" in message or "resource" in message or "影响" in message or "资源" in message:
        return "impact_conflict"
    if "version changed" in message or "版本已变化" in message or "版本变化" in message:
        return "version_conflict"
    archive_markers = ("signature", "manifest", "archive", "scan", "签名", "清单", "归档", "扫描")
    if any(marker in message for marker in archive_markers):
        return "archive_verification_failed"
    return "invalid_target"


class IntegrationReleaseOperationService:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def start(
        self,
        *,
        workspace_id: str,
        installation_id: str,
        operation_type: str,
        expected_current_version: str,
        target_version: str,
        impact_hash: str,
        actor_user_id: str | None,
    ) -> IntegrationReleaseOperation:
        if operation_type not in _OPERATION_TYPES:
            raise ValueError("Unsupported release operation type.")
        installation = await self._session.scalar(
            select(IntegrationInstallation).where(
                IntegrationInstallation.workspace_id == workspace_id,
                IntegrationInstallation.id == installation_id,
            )
        )
        if installation is None:
            raise ValueError("Integration installation does not exist.")
        operation = IntegrationReleaseOperation(
            workspace_id=workspace_id,
            installation_id=installation_id,
            actor_user_id=actor_user_id,
            plugin_id=installation.plugin_id,
            operation_type=operation_type,
            status="in_progress",
            from_version=expected_current_version,
            target_version=target_version,
            impact_hash=impact_hash,
            error_code="",
            recovery_action="wait",
        )
        self._session.add(operation)
        await self._session.flush()
        return operation

    async def mark_succeeded(
        self,
        *,
        workspace_id: str,
        operation_id: str,
    ) -> IntegrationReleaseOperation:
        operation = await self._get_for_update(workspace_id=workspace_id, operation_id=operation_id)
        if operation.status != "in_progress":
            raise ValueError("Release operation is no longer in progress.")
        operation.status = "succeeded"
        operation.error_code = ""
        operation.recovery_action = "none"
        return operation

    async def mark_failed(
        self,
        *,
        workspace_id: str,
        operation_id: str,
        error_code: str,
    ) -> IntegrationReleaseOperation:
        operation = await self._get_for_update(workspace_id=workspace_id, operation_id=operation_id)
        if operation.status == "succeeded":
            return operation
        operation.status = "failed"
        operation.error_code = error_code if error_code in _ERROR_CODES else "internal_error"
        operation.recovery_action = "review_and_retry"
        return operation

    async def list_for_installation(
        self,
        *,
        workspace_id: str,
        installation_id: str,
        limit: int = 20,
    ) -> list[IntegrationReleaseOperation]:
        result = await self._session.scalars(
            select(IntegrationReleaseOperation)
            .where(
                IntegrationReleaseOperation.workspace_id == workspace_id,
                IntegrationReleaseOperation.installation_id == installation_id,
            )
            .order_by(IntegrationReleaseOperation.created_at.desc())
            .limit(max(1, min(limit, 50)))
        )
        return list(result.all())

    async def _get_for_update(
        self,
        *,
        workspace_id: str,
        operation_id: str,
    ) -> IntegrationReleaseOperation:
        operation = await self._session.scalar(
            select(IntegrationReleaseOperation)
            .where(
                IntegrationReleaseOperation.workspace_id == workspace_id,
                IntegrationReleaseOperation.id == operation_id,
            )
            .with_for_update()
        )
        if operation is None:
            raise ValueError("Release operation does not exist.")
        return operation
