"""Durable, tenant-fair admission tickets for Native Agent execution."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from psycopg import AsyncConnection
from psycopg.rows import dict_row

from app.core.agent.framework.langchain_tools import digest


class AdmissionTicketConflictError(RuntimeError):
    """An active ticket already exists for this thread under another tenant."""


class AdmissionClaimLostError(RuntimeError):
    """The ticket claim is no longer owned by this worker."""


@dataclass(frozen=True)
class AdmissionTicket:
    ticket_id: str
    tenant_id: str
    thread_id: str
    status: str
    created_at: datetime
    expires_at: datetime
    claim_token: str | None = None
    claimed_by: str | None = None
    claim_expires_at: datetime | None = None


def _advisory_key(value: object) -> int:
    return int.from_bytes(bytes.fromhex(digest(value))[:8], "big", signed=True)


def _validate_identity(name: str, value: str) -> str:
    normalized = value.strip() if isinstance(value, str) else ""
    if not normalized or len(normalized) > 255:
        raise ValueError(f"{name} must contain between 1 and 255 characters")
    return normalized


def _validate_seconds(name: str, value: float, *, minimum: float, maximum: float) -> float:
    numeric = float(value)
    if not minimum <= numeric <= maximum:
        raise ValueError(f"{name} must be between {minimum:g} and {maximum:g} seconds")
    return numeric


def _validate_uuid(name: str, value: str) -> str:
    normalized = _validate_identity(name, value)
    try:
        return str(UUID(normalized))
    except ValueError as exc:
        raise ValueError(f"{name} must be a UUID") from exc


def _ticket(row) -> AdmissionTicket:
    return AdmissionTicket(
        ticket_id=str(row["ticket_id"]),
        tenant_id=row["tenant_id"],
        thread_id=row["thread_id"],
        status=row["status"],
        created_at=row["created_at"],
        expires_at=row["expires_at"],
        claim_token=str(row["claim_token"]) if row["claim_token"] else None,
        claimed_by=row["claimed_by"],
        claim_expires_at=row["claim_expires_at"],
    )


class PostgresAdmissionQueue:
    """Short-transaction queue primitives; no connection is held while a ticket waits."""

    def __init__(self, conninfo: str, *, schema: str = "qianzhi_agent_runtime"):
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", schema):
            raise ValueError("Invalid PostgreSQL runtime schema name")
        self._conninfo = conninfo
        self.schema = schema

    async def _connect(self):
        return await AsyncConnection.connect(
            self._conninfo,
            autocommit=True,
            prepare_threshold=0,
            row_factory=dict_row,
            connect_timeout=5,
            options=f"-c search_path={self.schema},pg_catalog",
        )

    async def enqueue(
        self,
        *,
        tenant_id: str,
        thread_id: str,
        ttl_seconds: float = 30,
    ) -> AdmissionTicket:
        tenant_id = _validate_identity("tenant_id", tenant_id)
        thread_id = _validate_identity("thread_id", thread_id)
        ttl_seconds = _validate_seconds("ttl_seconds", ttl_seconds, minimum=1, maximum=3600)
        for _ in range(2):
            ticket_id = uuid4()
            async with await self._connect() as connection:
                await connection.execute(
                    "UPDATE agent_admission_tickets SET status = 'expired', updated_at = now() "
                    "WHERE thread_id = %s AND status IN ('queued', 'claimed') AND expires_at <= now()",
                    (thread_id,),
                )
                inserted = await (
                    await connection.execute(
                        "INSERT INTO agent_admission_tickets "
                        "(ticket_id, tenant_id, thread_id, status, expires_at) "
                        "VALUES (%s, %s, %s, 'queued', now() + %s * interval '1 second') "
                        "ON CONFLICT (thread_id) WHERE status IN ('queued', 'claimed') DO NOTHING "
                        "RETURNING *",
                        (ticket_id, tenant_id, thread_id, ttl_seconds),
                    )
                ).fetchone()
                if inserted is not None:
                    return _ticket(inserted)
                existing = await (
                    await connection.execute(
                        "SELECT * FROM agent_admission_tickets "
                        "WHERE thread_id = %s AND status IN ('queued', 'claimed')",
                        (thread_id,),
                    )
                ).fetchone()
                if existing is None:
                    continue
                if existing["tenant_id"] != tenant_id:
                    raise AdmissionTicketConflictError("An active admission ticket already exists for this thread")
                return _ticket(existing)
        raise AdmissionTicketConflictError("Admission ticket state changed concurrently; retry the request")

    async def get(self, *, tenant_id: str, ticket_id: str) -> AdmissionTicket | None:
        tenant_id = _validate_identity("tenant_id", tenant_id)
        ticket_id = _validate_uuid("ticket_id", ticket_id)
        async with await self._connect() as connection:
            row = await (
                await connection.execute(
                    "SELECT * FROM agent_admission_tickets WHERE ticket_id = %s AND tenant_id = %s",
                    (ticket_id, tenant_id),
                )
            ).fetchone()
        return _ticket(row) if row else None

    async def cancel(self, *, tenant_id: str, ticket_id: str) -> AdmissionTicket | None:
        tenant_id = _validate_identity("tenant_id", tenant_id)
        ticket_id = _validate_uuid("ticket_id", ticket_id)
        async with await self._connect() as connection:
            row = await (
                await connection.execute(
                    "UPDATE agent_admission_tickets SET status = 'cancelled', claim_token = NULL, "
                    "claimed_by = NULL, claim_expires_at = NULL, updated_at = now() "
                    "WHERE ticket_id = %s AND tenant_id = %s AND status IN ('queued', 'claimed') RETURNING *",
                    (ticket_id, tenant_id),
                )
            ).fetchone()
        return _ticket(row) if row else None

    async def expire_stale(self) -> int:
        async with await self._connect() as connection:
            cursor = await connection.execute(
                "UPDATE agent_admission_tickets SET status = 'expired', claim_token = NULL, "
                "claimed_by = NULL, claim_expires_at = NULL, updated_at = now() "
                "WHERE status IN ('queued', 'claimed') AND expires_at <= now()"
            )
        return cursor.rowcount

    async def claim_next(self, *, worker_id: str, claim_seconds: float = 15) -> AdmissionTicket | None:
        worker_id = _validate_identity("worker_id", worker_id)
        claim_seconds = _validate_seconds("claim_seconds", claim_seconds, minimum=1, maximum=300)
        claim_token = uuid4()
        scheduler_key = _advisory_key([self.schema, "admission-scheduler"])
        async with await self._connect() as connection, connection.transaction():
            await connection.execute("SELECT pg_advisory_xact_lock(%s)", (scheduler_key,))
            await connection.execute(
                "UPDATE agent_admission_tickets SET status = 'expired', claim_token = NULL, "
                "claimed_by = NULL, claim_expires_at = NULL, updated_at = now() "
                "WHERE status IN ('queued', 'claimed') AND expires_at <= now()"
            )
            await connection.execute(
                "UPDATE agent_admission_tickets SET status = 'queued', claim_token = NULL, "
                "claimed_by = NULL, claim_expires_at = NULL, updated_at = now() "
                "WHERE status = 'claimed' AND claim_expires_at <= now() AND expires_at > now()"
            )
            candidate = await (
                await connection.execute(
                    "SELECT ticket_id FROM agent_admission_tickets AS ticket "
                    "WHERE ticket.status = 'queued' AND ticket.expires_at > now() "
                    "ORDER BY (SELECT count(*) FROM agent_admission_tickets AS active "
                    "          WHERE active.tenant_id = ticket.tenant_id AND active.status = 'claimed'), "
                    "ticket.created_at, ticket.ticket_id FOR UPDATE SKIP LOCKED LIMIT 1"
                )
            ).fetchone()
            if candidate is None:
                return None
            claimed = await (
                await connection.execute(
                    "UPDATE agent_admission_tickets SET status = 'claimed', claim_token = %s, claimed_by = %s, "
                    "claim_expires_at = now() + %s * interval '1 second', updated_at = now() "
                    "WHERE ticket_id = %s AND status = 'queued' RETURNING *",
                    (claim_token, worker_id, claim_seconds, candidate["ticket_id"]),
                )
            ).fetchone()
        return _ticket(claimed) if claimed else None

    async def requeue(self, *, ticket_id: str, claim_token: str) -> AdmissionTicket:
        return await self._finish_claim(ticket_id, claim_token, status="queued")

    async def complete(self, *, ticket_id: str, claim_token: str) -> AdmissionTicket:
        return await self._finish_claim(ticket_id, claim_token, status="completed")

    async def _finish_claim(self, ticket_id: str, claim_token: str, *, status: str) -> AdmissionTicket:
        ticket_id = _validate_uuid("ticket_id", ticket_id)
        claim_token = _validate_uuid("claim_token", claim_token)
        async with await self._connect() as connection:
            row = await (
                await connection.execute(
                    "UPDATE agent_admission_tickets SET status = %s, claim_token = NULL, claimed_by = NULL, "
                    "claim_expires_at = NULL, updated_at = now() "
                    "WHERE ticket_id = %s AND status = 'claimed' AND claim_token = %s "
                    "AND claim_expires_at > now() AND expires_at > now() RETURNING *",
                    (status, ticket_id, claim_token),
                )
            ).fetchone()
        if row is None:
            raise AdmissionClaimLostError("Admission ticket claim is no longer owned by this worker")
        return _ticket(row)
