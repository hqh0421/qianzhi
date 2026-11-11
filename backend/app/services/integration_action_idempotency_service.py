"""Durable, fail-closed idempotency for side-effecting integration actions."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.session_factory import session_factory
from app.models.integration_action_execution import IntegrationActionExecution
from app.services.outlook_connector_service import OutlookGraphRequestError

ExecutionDecision = Literal["execute", "replay", "blocked", "conflict"]


class IntegrationActionIdempotencyError(ValueError):
    """Safe error raised when a write cannot be retried without duplicate risk."""


@dataclass(frozen=True)
class ExecutionReservation:
    decision: ExecutionDecision
    execution_id: str
    status: str
    result: dict[str, Any]


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _request_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return _sha256_text(canonical)


def _existing_decision(
    *,
    existing_request_hash: str,
    requested_hash: str,
    status: str,
) -> ExecutionDecision:
    if existing_request_hash != requested_hash:
        return "conflict"
    if status == "succeeded":
        return "replay"
    if status in {"in_progress", "uncertain"}:
        return "blocked"
    if status == "failed":
        return "execute"
    return "blocked"


class IntegrationActionExecutionStore:
    """Use short independent transactions so reservations survive caller rollback or process loss."""

    async def reserve(
        self,
        *,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
        action_id: str,
        idempotency_key: str,
        request_payload: dict[str, Any],
    ) -> ExecutionReservation:
        key_hash = _sha256_text(idempotency_key.strip())
        payload_hash = _request_hash(request_payload)
        row = IntegrationActionExecution(
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            connection_id=connection_id,
            action_id=action_id,
            idempotency_key_hash=key_hash,
            request_hash=payload_hash,
            status="in_progress",
            attempt_count=1,
            result_payload={},
            error_code="",
        )
        async with session_factory.create_session() as db:
            db.add(row)
            try:
                await db.commit()
                return ExecutionReservation("execute", row.id, row.status, {})
            except IntegrityError:
                await db.rollback()

        async with session_factory.create_session() as db:
            result = await db.execute(
                select(IntegrationActionExecution)
                .where(
                    IntegrationActionExecution.connection_id == connection_id,
                    IntegrationActionExecution.action_id == action_id,
                    IntegrationActionExecution.idempotency_key_hash == key_hash,
                )
                .with_for_update()
            )
            existing = result.scalar_one()
            decision = _existing_decision(
                existing_request_hash=existing.request_hash,
                requested_hash=payload_hash,
                status=existing.status,
            )
            if decision == "execute":
                existing.status = "in_progress"
                existing.attempt_count += 1
                existing.error_code = ""
                existing.result_payload = {}
                await db.commit()
            return ExecutionReservation(
                decision,
                existing.id,
                existing.status,
                dict(existing.result_payload or {}),
            )

    async def finish(
        self,
        execution_id: str,
        *,
        status: Literal["succeeded", "failed", "uncertain"],
        result: dict[str, Any] | None = None,
        error_code: str = "",
    ) -> None:
        async with session_factory.create_session() as db:
            row = await db.get(IntegrationActionExecution, execution_id, with_for_update=True)
            if row is None:
                raise RuntimeError("integration action execution reservation is missing")
            if row.status != "in_progress":
                raise RuntimeError("integration action execution is no longer active")
            row.status = status
            row.result_payload = dict(result or {}) if status == "succeeded" else {}
            row.error_code = error_code[:64]
            await db.commit()


class IntegrationActionIdempotencyService:
    """Coordinate one remote write and persist enough state to prevent duplicate retries."""

    def __init__(self, store: IntegrationActionExecutionStore | None = None):
        self._store = store or IntegrationActionExecutionStore()

    async def execute(
        self,
        *,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
        action_id: str,
        idempotency_key: str,
        request_payload: dict[str, Any],
        operation: Callable[[], Awaitable[dict[str, Any]]],
    ) -> dict[str, Any]:
        reservation = await self._store.reserve(
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            connection_id=connection_id,
            action_id=action_id,
            idempotency_key=idempotency_key,
            request_payload=request_payload,
        )
        if reservation.decision == "conflict":
            raise IntegrationActionIdempotencyError(
                "Idempotency key cannot be reused with different Outlook write content"
            )
        if reservation.decision == "blocked":
            raise IntegrationActionIdempotencyError(
                "Outlook write is in progress or uncertain; automatic retry is blocked to prevent duplicates"
            )
        if reservation.decision == "replay":
            return {**reservation.result, "idempotentReplay": True}

        try:
            result = await operation()
        except OutlookGraphRequestError as exc:
            status = "uncertain" if exc.outcome_uncertain else "failed"
            await self._store.finish(
                reservation.execution_id,
                status=status,
                error_code="upstream_outcome_uncertain" if exc.outcome_uncertain else "upstream_rejected",
            )
            raise
        except ValueError:
            await self._store.finish(reservation.execution_id, status="failed", error_code="validation_failed")
            raise
        except Exception:
            await self._store.finish(
                reservation.execution_id,
                status="uncertain",
                error_code="unexpected_outcome_uncertain",
            )
            raise

        stored_result = {**result, "idempotentReplay": False}
        await self._store.finish(reservation.execution_id, status="succeeded", result=stored_result)
        return stored_result
