"""Admin reconciliation for Outlook writes whose remote outcome is unknown."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.integration_action_execution import IntegrationActionExecution
from app.repositories.integration_oauth_repository import IntegrationOAuthRepository

OUTLOOK_DRAFT_ACTION = "outlook.create_draft"
OUTLOOK_SEND_ACTION = "outlook.send_message"
OUTLOOK_WRITE_ACTIONS = (OUTLOOK_DRAFT_ACTION, OUTLOOK_SEND_ACTION)
OPEN_EXECUTION_STATUSES = ("in_progress", "uncertain")
IN_PROGRESS_RECONCILIATION_DELAY = timedelta(minutes=5)
_SUCCESS_VERIFICATION = {
    OUTLOOK_DRAFT_ACTION: "draft_found",
    OUTLOOK_SEND_ACTION: "sent_item_found",
}


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class IntegrationActionReconciliationService:
    """Require explicit mailbox evidence before reopening or closing an ambiguous write."""

    def __init__(self, session: AsyncSession):
        self._session = session
        self._connections = IntegrationOAuthRepository(session)

    async def list_open(self, *, workspace_id: str, connection_id: str) -> list[IntegrationActionExecution]:
        await self._require_outlook_connection(workspace_id, connection_id)
        result = await self._session.execute(
            select(IntegrationActionExecution)
            .where(
                IntegrationActionExecution.workspace_id == workspace_id,
                IntegrationActionExecution.connection_id == connection_id,
                IntegrationActionExecution.action_id.in_(OUTLOOK_WRITE_ACTIONS),
                IntegrationActionExecution.status.in_(OPEN_EXECUTION_STATUSES),
            )
            .order_by(IntegrationActionExecution.updated_at.desc())
            .limit(100)
        )
        return list(result.scalars().all())

    async def reconcile(
        self,
        *,
        workspace_id: str,
        connection_id: str,
        execution_id: str,
        resolution: str,
        verification: str,
    ) -> IntegrationActionExecution:
        await self._require_outlook_connection(workspace_id, connection_id)
        result = await self._session.execute(
            select(IntegrationActionExecution)
            .where(
                IntegrationActionExecution.id == execution_id,
                IntegrationActionExecution.workspace_id == workspace_id,
                IntegrationActionExecution.connection_id == connection_id,
                IntegrationActionExecution.action_id.in_(OUTLOOK_WRITE_ACTIONS),
            )
            .with_for_update()
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise ValueError("Outlook action execution record does not exist")
        if row.status not in OPEN_EXECUTION_STATUSES:
            raise ValueError("Outlook action execution has already been reconciled")
        if not self.can_reconcile(row):
            raise ValueError("Outlook action execution is still active; wait before manual reconciliation")

        self._validate_evidence(row.action_id, resolution, verification)
        if resolution == "confirmed_succeeded":
            row.status = "succeeded"
            row.result_payload = {
                "manuallyReconciled": True,
                "confirmedOutcome": "succeeded",
                "verification": verification,
            }
            row.error_code = ""
        else:
            row.status = "failed"
            row.result_payload = {}
            row.error_code = "manually_confirmed_not_applied"
        await self._session.flush()
        return row

    @staticmethod
    def can_reconcile(row: IntegrationActionExecution, *, now: datetime | None = None) -> bool:
        if row.status == "uncertain":
            return True
        if row.status != "in_progress":
            return False
        current = now or datetime.now(UTC)
        return _utc(row.updated_at or row.created_at) + IN_PROGRESS_RECONCILIATION_DELAY <= current

    @staticmethod
    def reconcile_after(row: IntegrationActionExecution) -> datetime | None:
        if row.status != "in_progress":
            return None
        return _utc(row.updated_at or row.created_at) + IN_PROGRESS_RECONCILIATION_DELAY

    @classmethod
    def serialize(cls, row: IntegrationActionExecution, *, now: datetime | None = None) -> dict[str, Any]:
        return {
            "id": row.id,
            "connectionId": row.connection_id,
            "actionId": row.action_id,
            "status": row.status,
            "attemptCount": row.attempt_count,
            "errorCode": row.error_code,
            "canReconcile": cls.can_reconcile(row, now=now),
            "reconcileAfter": cls.reconcile_after(row),
            "createdAt": row.created_at,
            "updatedAt": row.updated_at,
        }

    async def _require_outlook_connection(self, workspace_id: str, connection_id: str) -> None:
        connection = await self._connections.get_connection(workspace_id, connection_id)
        if connection is None or connection.provider != "outlook":
            raise ValueError("Outlook connection does not exist")

    @staticmethod
    def _validate_evidence(action_id: str, resolution: str, verification: str) -> None:
        if resolution == "confirmed_succeeded":
            if verification != _SUCCESS_VERIFICATION[action_id]:
                raise ValueError("Confirmed success requires matching mailbox evidence")
            return
        if resolution == "confirmed_not_applied" and verification == "not_found":
            return
        raise ValueError("Confirmed non-execution requires not_found evidence")
