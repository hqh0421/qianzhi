"""Durable, tenant-fair admission tickets for Native Agent execution."""

from __future__ import annotations

import asyncio
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.core.agent.framework.host_tools import digest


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

    def __init__(
        self,
        conninfo: str,
        *,
        schema: str = "qianzhi_agent_runtime",
        statement_timeout_seconds: float = 30,
    ):
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", schema):
            raise ValueError("Invalid PostgreSQL runtime schema name")
        # 单查询会话级超时（18/FR-5 软肋②收口）：排队/claim/租约都是毫秒级
        # 短查询，statement_timeout 让锁等待等单查询挂死在秒级失败（触发
        # 瞬态重试/租约移交），而不是等 600s deadline 兜底。0 = 关闭（不注入）。
        if statement_timeout_seconds < 0:
            raise ValueError("Statement timeout must be non-negative")
        self._conninfo = conninfo
        self.schema = schema
        self.statement_timeout_seconds = statement_timeout_seconds
        self._claim_lock = asyncio.Lock()
        self._pool = None

    def _connection_kwargs(self):
        options = f"-c search_path={self.schema},pg_catalog"
        if self.statement_timeout_seconds > 0:
            options += f" -c statement_timeout={int(self.statement_timeout_seconds * 1000)}"
        return {
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
            "connect_timeout": 5,
            "options": options,
        }

    async def _connect(self):
        return await AsyncConnection.connect(self._conninfo, **self._connection_kwargs())

    async def start(self):
        if self._pool is not None:
            raise RuntimeError("Admission queue resources are already open")
        pool = AsyncConnectionPool(
            self._conninfo,
            min_size=2,
            max_size=2,
            open=False,
            kwargs=self._connection_kwargs(),
        )
        try:
            await pool.open(wait=True)
        except BaseException:
            await pool.close()
            raise
        self._pool = pool

    async def close(self):
        pool, self._pool = self._pool, None
        if pool is not None:
            await pool.close()

    @asynccontextmanager
    async def _short_connection(self):
        """Borrow a transient queue connection without owning it while waiting."""
        if self._pool is None:
            async with await self._connect() as connection:
                yield connection
        else:
            async with self._pool.connection() as connection:
                yield connection

    async def enqueue(
        self,
        *,
        tenant_id: str,
        thread_id: str,
        ttl_seconds: float = 30,
        reuse_existing: bool = True,
    ) -> AdmissionTicket:
        tenant_id = _validate_identity("tenant_id", tenant_id)
        thread_id = _validate_identity("thread_id", thread_id)
        ttl_seconds = _validate_seconds("ttl_seconds", ttl_seconds, minimum=1, maximum=3600)
        for _ in range(2):
            ticket_id = uuid4()
            async with self._short_connection() as connection:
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
                if existing["tenant_id"] != tenant_id or not reuse_existing:
                    raise AdmissionTicketConflictError("An active admission ticket already exists for this thread")
                return _ticket(existing)
        raise AdmissionTicketConflictError("Admission ticket state changed concurrently; retry the request")

    async def get(self, *, tenant_id: str, ticket_id: str) -> AdmissionTicket | None:
        tenant_id = _validate_identity("tenant_id", tenant_id)
        ticket_id = _validate_uuid("ticket_id", ticket_id)
        async with self._short_connection() as connection:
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
        async with self._short_connection() as connection:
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
        async with self._short_connection() as connection:
            cursor = await connection.execute(
                "UPDATE agent_admission_tickets SET status = 'expired', claim_token = NULL, "
                "claimed_by = NULL, claim_expires_at = NULL, updated_at = now() "
                "WHERE status IN ('queued', 'claimed') AND expires_at <= now()"
            )
        return cursor.rowcount

    async def claim_next(self, *, worker_id: str, claim_seconds: float = 15) -> AdmissionTicket | None:
        worker_id = _validate_identity("worker_id", worker_id)
        claim_seconds = _validate_seconds("claim_seconds", claim_seconds, minimum=1, maximum=300)
        return await self._claim_candidate(worker_id=worker_id, claim_seconds=claim_seconds)

    async def claim_if_next(
        self,
        *,
        tenant_id: str,
        ticket_id: str,
        worker_id: str,
        claim_seconds: float = 15,
    ) -> AdmissionTicket | None:
        """Claim one caller-owned ticket only when it is the fair global head."""
        tenant_id = _validate_identity("tenant_id", tenant_id)
        ticket_id = _validate_uuid("ticket_id", ticket_id)
        worker_id = _validate_identity("worker_id", worker_id)
        claim_seconds = _validate_seconds("claim_seconds", claim_seconds, minimum=1, maximum=300)
        return await self._claim_candidate(
            worker_id=worker_id,
            claim_seconds=claim_seconds,
            tenant_id=tenant_id,
            ticket_id=ticket_id,
        )

    async def _claim_candidate(
        self,
        *,
        worker_id: str,
        claim_seconds: float,
        tenant_id: str | None = None,
        ticket_id: str | None = None,
    ) -> AdmissionTicket | None:
        claim_token = uuid4()
        scheduler_key = _advisory_key([self.schema, "admission-scheduler"])
        # Local contenders wait on an asyncio primitive instead of accumulating
        # PostgreSQL sessions behind the cross-process scheduler lock.
        async with self._claim_lock, self._short_connection() as connection, connection.transaction():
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
                        "SELECT ticket_id, tenant_id FROM agent_admission_tickets AS ticket "
                        "WHERE ticket.status = 'queued' AND ticket.expires_at > now() "
                        "ORDER BY (SELECT count(*) FROM agent_admission_tickets AS active "
                        "          WHERE active.tenant_id = ticket.tenant_id AND active.status = 'claimed'), "
                        "ticket.created_at, ticket.ticket_id FOR UPDATE SKIP LOCKED LIMIT 1"
                )
            ).fetchone()
            if candidate is None or (
                ticket_id is not None
                and (str(candidate["ticket_id"]) != ticket_id or candidate["tenant_id"] != tenant_id)
            ):
                return None
            claimed = await (
                await connection.execute(
                        "UPDATE agent_admission_tickets SET status = 'claimed', claim_token = %s, "
                        "claimed_by = %s, claim_expires_at = now() + %s * interval '1 second', "
                        "updated_at = now() WHERE ticket_id = %s AND status = 'queued' RETURNING *",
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
        async with self._short_connection() as connection:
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
