"""PostgreSQL checkpoints, process ownership and conservative side-effect recovery."""

from __future__ import annotations

import asyncio
import json
import re
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from psycopg import AsyncConnection, InterfaceError, OperationalError, sql
from psycopg.rows import dict_row

from app.core.agent.abort import AbortSignal, await_with_abort
from app.core.agent.engine import QianzhiAgentStore
from app.core.agent.framework.host_tools import digest
from app.core.agent.postgres_admission_queue import AdmissionTicketConflictError, PostgresAdmissionQueue
from app.libs.logging import get_logger

logger = get_logger("agent.postgres_persistence")


class RunAlreadyActiveError(RuntimeError):
    pass


class AgentCapacityExceededError(RuntimeError):
    def __init__(
        self,
        message: str = "Native Agent run capacity is exhausted",
        *,
        waited_seconds: float = 0,
        retry_after_seconds: int = 1,
    ):
        self.waited_seconds = waited_seconds
        self.retry_after_seconds = retry_after_seconds
        super().__init__(message)


class RunLeaseLostError(RuntimeError):
    """The worker no longer owns the durable fencing token for this thread."""


class UncertainToolExecutionError(RuntimeError):
    """A tool started but its outcome was not durably recorded; do not run it again."""


def advisory_key(value):
    return int.from_bytes(bytes.fromhex(digest(value))[:8], "big", signed=True)


class PostgresRunLease:
    def __init__(self, connection, thread_id, *, owner_id, fencing_token, capacity_slot):
        self.connection = connection
        self.thread_id = thread_id
        self.owner_id = owner_id
        self.fencing_token = fencing_token
        self.capacity_slot = capacity_slot

    async def check_owned(self):
        # This query proves both connection liveness and ownership of the latest fencing epoch.
        try:
            row = await (
                await self.connection.execute(
                    "SELECT owner_id, fencing_token, released_at FROM agent_run_leases WHERE thread_id = %s",
                    (self.thread_id,),
                )
            ).fetchone()
        except (InterfaceError, OperationalError) as exc:
            raise RunLeaseLostError("Agent run lease connection was lost") from exc
        if (
            row is None
            or row["owner_id"] != self.owner_id
            or row["fencing_token"] != self.fencing_token
            or row["released_at"] is not None
        ):
            raise RunLeaseLostError("Agent run lease is no longer owned by this worker")

    async def execute_tool(self, execution_key, fingerprint, tool_name, operation):
        await self.check_owned()
        inserted = await self.connection.execute(
            "INSERT INTO agent_tool_executions "
            "(thread_id, execution_key, fingerprint, tool_name, status, fencing_token) "
            "VALUES (%s, %s, %s, %s, 'started', %s) "
            "ON CONFLICT DO NOTHING RETURNING execution_key",
            (self.thread_id, execution_key, fingerprint, tool_name, self.fencing_token),
        )
        if await inserted.fetchone() is None:
            row = await (
                await self.connection.execute(
                    "SELECT fingerprint, status, result FROM agent_tool_executions "
                    "WHERE thread_id = %s AND execution_key = %s",
                    (self.thread_id, execution_key),
                )
            ).fetchone()
            if row["fingerprint"] != fingerprint:
                raise PermissionError("Saved tool execution does not match current arguments/configuration")
            if row["status"] == "completed":
                return row["result"]
            raise UncertainToolExecutionError(f"Tool outcome requires reconciliation: {execution_key}")
        # autocommit persists 'started' BEFORE external effects. Exceptions deliberately leave it unresolved.
        await self.connection.execute(
            "INSERT INTO agent_tool_outbox (thread_id, execution_key, tool_name, status) "
            "VALUES (%s, %s, %s, 'pending') ON CONFLICT (thread_id, execution_key) DO NOTHING",
            (self.thread_id, execution_key, tool_name),
        )
        result = await operation()
        # 18/FR-7：effect 已提交、账本未落的窗口由 outbox result 覆盖——effect 一
        # 提交立即回写 result（先于 check_owned 与账本 completed），此后任意点崩溃
        # 收敛器都能凭 result 自动对账（无需人工）。
        await self.connection.execute(
            "UPDATE agent_tool_outbox SET result = %s, updated_at = now() "
            "WHERE thread_id = %s AND execution_key = %s",
            (result, self.thread_id, execution_key),
        )
        await self.check_owned()
        completed = await self.connection.execute(
            "UPDATE agent_tool_executions SET status = 'completed', result = %s, updated_at = now() "
            "WHERE thread_id = %s AND execution_key = %s AND fingerprint = %s AND fencing_token = %s",
            (result, self.thread_id, execution_key, fingerprint, self.fencing_token),
        )
        if completed.rowcount != 1:
            raise RunLeaseLostError("Tool result rejected because the run fencing token changed")
        await self.connection.execute(
            "UPDATE agent_tool_outbox SET status = 'delivered', updated_at = now() "
            "WHERE thread_id = %s AND execution_key = %s",
            (self.thread_id, execution_key),
        )
        return result

    async def auto_reconcilable_outbox(self):
        """收敛器视图：effect 已知（outbox 有 result）但账本未完成的行。

        result 为空的 pending 行是「效应未知」窗口，不自动收敛（诚实边界：
        不能凭空断定无效应），仍走人工对账。
        """
        await self.check_owned()
        rows = await (
            await self.connection.execute(
                "SELECT o.execution_key, o.tool_name, o.result FROM agent_tool_outbox o "
                "JOIN agent_tool_executions e ON e.thread_id = o.thread_id "
                "AND e.execution_key = o.execution_key "
                "WHERE o.thread_id = %s AND o.status = 'pending' AND o.result IS NOT NULL "
                "AND e.status = 'started'",
                (self.thread_id,),
            )
        ).fetchall()
        return [
            {"execution_key": row["execution_key"], "tool_name": row["tool_name"], "result": row["result"]}
            for row in rows
        ]

    async def mark_outbox_delivered(self, execution_key):
        await self.connection.execute(
            "UPDATE agent_tool_outbox SET status = 'delivered', updated_at = now() "
            "WHERE thread_id = %s AND execution_key = %s",
            (self.thread_id, execution_key),
        )

    async def uncertain_tools(self):
        await self.check_owned()
        cursor = await self.connection.execute(
            "SELECT execution_key, tool_name, fingerprint, created_at FROM agent_tool_executions "
            "WHERE thread_id = %s AND status = 'started' ORDER BY created_at",
            (self.thread_id,),
        )
        return await cursor.fetchall()

    async def reconcile(self, execution_key, *, actor, evidence, result=None, confirmed_no_effect=False):
        await self.check_owned()
        if not isinstance(evidence, str) or not evidence.strip():
            raise ValueError("Reconciliation requires evidence from the authenticated host")
        if confirmed_no_effect == (result is not None):
            raise ValueError("Choose exactly one: recorded result or confirmed absence of effects")
        if result is not None:
            if not isinstance(result, dict) or not isinstance(result.get("ok"), bool) or "summary" not in result:
                raise ValueError("Recorded result requires ok and summary fields")
            result = json.dumps(result, ensure_ascii=False)
        async with self.connection.transaction():
            row = await (
                await self.connection.execute(
                    "SELECT status FROM agent_tool_executions WHERE thread_id = %s AND execution_key = %s FOR UPDATE",
                    (self.thread_id, execution_key),
                )
            ).fetchone()
            if row is None or row["status"] != "started":
                raise ValueError("Only an unresolved tool execution can be reconciled")
            await self.connection.execute(
                "INSERT INTO agent_tool_reconciliations "
                "(thread_id, execution_key, actor, evidence, resolution, result) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    self.thread_id,
                    execution_key,
                    actor,
                    evidence,
                    "retry_confirmed_no_effect" if confirmed_no_effect else "record_result",
                    result,
                ),
            )
            if confirmed_no_effect:
                await self.connection.execute(
                    "DELETE FROM agent_tool_executions WHERE thread_id = %s AND execution_key = %s",
                    (self.thread_id, execution_key),
                )
            else:
                await self.connection.execute(
                    "UPDATE agent_tool_executions SET status = 'completed', result = %s, updated_at = now() "
                    "WHERE thread_id = %s AND execution_key = %s",
                    (result, self.thread_id, execution_key),
                )


class PostgresAgentPersistence:
    """Host-owned resources. setup=True is an explicit migration, never an implicit startup action."""

    def __init__(
        self,
        conninfo: str,
        *,
        schema: str = "qianzhi_agent_runtime",
        max_concurrent_runs: int = 32,
        capacity_wait_seconds: float = 1,
        statement_timeout_seconds: float = 30,
    ):
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", schema):
            raise ValueError("Invalid PostgreSQL runtime schema name")
        if not 1 <= max_concurrent_runs <= 1024:
            raise ValueError("Native Agent concurrency must be between 1 and 1024")
        if not 0 <= capacity_wait_seconds <= 30:
            raise ValueError("Native Agent capacity wait must be between 0 and 30 seconds")
        # 单查询会话级超时（18/FR-5 软肋②收口）：快照/租约/账本查询毫秒级，
        # statement_timeout 把锁等待等单查询挂死在秒级失败（进入瞬态重试/
        # 细分错误码路径），不再仅靠 600s deadline 粗粒度兜底。0 = 关闭。
        if statement_timeout_seconds < 0:
            raise ValueError("Statement timeout must be non-negative")
        self._conninfo = conninfo
        self.schema = schema
        self.max_concurrent_runs = max_concurrent_runs
        self.capacity_wait_seconds = capacity_wait_seconds
        self.statement_timeout_seconds = statement_timeout_seconds
        self.admission_queue = PostgresAdmissionQueue(
            conninfo, schema=schema, statement_timeout_seconds=statement_timeout_seconds
        )
        self._admission_handoff_slots = asyncio.Semaphore(max_concurrent_runs)
        self.checkpointer = None

    def _session_options(self) -> str:
        """连接 options 串（search_path + 可选 statement_timeout，纯函数可测）。"""
        options = f"-c search_path={self.schema},pg_catalog"
        if self.statement_timeout_seconds > 0:
            options += f" -c statement_timeout={int(self.statement_timeout_seconds * 1000)}"
        return options

    async def _connect(self):
        return await AsyncConnection.connect(
            self._conninfo,
            autocommit=True,
            prepare_threshold=0,
            row_factory=dict_row,
            connect_timeout=5,
            options=self._session_options(),
        )

    @asynccontextmanager
    async def open(self, *, setup=False):
        if self.checkpointer is not None:
            raise RuntimeError("Persistence resources are already open")
        async with await self._connect() as connection:
            # Phase 5 收口后只有一条连接、一个自有存储（QianzhiAgentStore）：
            # 上游 saver 与双写包装已随 langgraph 依赖一起摘除（v2.7.1 未部署
            # 生产、零存量生产会话，双写观察期提前结束，旧表择期清理）。
            store = QianzhiAgentStore(connection)
            if setup:
                key = advisory_key([self.schema, "schema-migration"])
                await connection.execute("SELECT pg_advisory_lock(%s)", (key,))
                try:
                    await connection.execute(
                        sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(self.schema)),
                    )
                    await store.setup()
                    await connection.execute(
                        "CREATE TABLE IF NOT EXISTS agent_tool_executions ("
                        "thread_id text NOT NULL, execution_key text NOT NULL, fingerprint text NOT NULL, "
                        "tool_name text NOT NULL, status text NOT NULL CHECK (status IN ('started','completed')), "
                        "result text, created_at timestamptz NOT NULL DEFAULT now(), "
                        "updated_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (thread_id, execution_key))",
                    )
                    await connection.execute(
                        # 18/FR-7 提交窗口 outbox：工具效应已知但账本未落的窗口，
                        # 收敛器凭 outbox 的 result 自动对账，不再依赖人工提供 evidence。
                        "CREATE TABLE IF NOT EXISTS agent_tool_outbox ("
                        "thread_id text NOT NULL, execution_key text NOT NULL, tool_name text NOT NULL, "
                        "status text NOT NULL CHECK (status IN ('pending','delivered')), "
                        "result text, created_at timestamptz NOT NULL DEFAULT now(), "
                        "updated_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (thread_id, execution_key))",
                    )
                    await connection.execute(
                        "CREATE TABLE IF NOT EXISTS agent_tool_reconciliations ("
                        "id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, thread_id text NOT NULL, "
                        "execution_key text NOT NULL, actor text NOT NULL, evidence text NOT NULL, "
                        "resolution text NOT NULL, result text, created_at timestamptz NOT NULL DEFAULT now())",
                    )
                    await connection.execute("CREATE SEQUENCE IF NOT EXISTS agent_run_fencing_tokens AS BIGINT")
                    await connection.execute(
                        "CREATE TABLE IF NOT EXISTS agent_run_leases ("
                        "thread_id text PRIMARY KEY, fencing_token bigint NOT NULL, owner_id text NOT NULL, "
                        "capacity_slot integer NOT NULL, acquired_at timestamptz NOT NULL DEFAULT now(), "
                        "released_at timestamptz)"
                    )
                    await connection.execute(
                        "CREATE TABLE IF NOT EXISTS agent_admission_tickets ("
                        "ticket_id uuid PRIMARY KEY, tenant_id text NOT NULL, thread_id text NOT NULL, "
                        "status text NOT NULL CHECK "
                        "(status IN ('queued','claimed','completed','cancelled','expired')), "
                        "claim_token uuid, claimed_by text, claim_expires_at timestamptz, "
                        "created_at timestamptz NOT NULL DEFAULT now(), "
                        "updated_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL, "
                        "CHECK ((status = 'claimed') = (claim_token IS NOT NULL AND claimed_by IS NOT NULL "
                        "AND claim_expires_at IS NOT NULL)))"
                    )
                    await connection.execute(
                        "CREATE UNIQUE INDEX IF NOT EXISTS uq_agent_admission_active_thread "
                        "ON agent_admission_tickets (thread_id) WHERE status IN ('queued','claimed')"
                    )
                    await connection.execute(
                        "CREATE INDEX IF NOT EXISTS ix_agent_admission_dispatch "
                        "ON agent_admission_tickets (status, created_at, ticket_id)"
                    )
                    await connection.execute(
                        "CREATE INDEX IF NOT EXISTS ix_agent_admission_tenant_status "
                        "ON agent_admission_tickets (tenant_id, status)"
                    )
                    await connection.execute(
                        "ALTER TABLE agent_tool_executions ADD COLUMN IF NOT EXISTS fencing_token bigint"
                    )
                    await connection.execute(
                        "UPDATE agent_tool_executions SET fencing_token = 0 WHERE fencing_token IS NULL"
                    )
                    await connection.execute(
                        "ALTER TABLE agent_tool_executions ALTER COLUMN fencing_token SET NOT NULL"
                    )
                finally:
                    await connection.execute("SELECT pg_advisory_unlock(%s)", (key,))
            await self._validate_schema(connection, store)
            await self.admission_queue.start()
            self.checkpointer = store
            try:
                yield self
            finally:
                self.checkpointer = None
                await self.admission_queue.close()

    async def pending_outbox_threads(self) -> list[str]:
        """收敛器视图：存在「outbox 有 result 且账本 started」行的线程清单。"""
        async with await self._connect() as connection:
            rows = await (
                await connection.execute(
                    "SELECT DISTINCT o.thread_id FROM agent_tool_outbox o "
                    "JOIN agent_tool_executions e ON e.thread_id = o.thread_id "
                    "AND e.execution_key = o.execution_key "
                    "WHERE o.status = 'pending' AND o.result IS NOT NULL AND e.status = 'started' "
                    "ORDER BY o.thread_id"
                )
            ).fetchall()
        return [row["thread_id"] for row in rows]

    async def _validate_schema(self, connection, store) -> None:
        """Fail startup when the runtime schema is not provisioned."""
        relations = await (
            await connection.execute(
                "SELECT to_regclass('agent_tool_executions') AS executions, "
                "to_regclass('agent_tool_reconciliations') AS reconciliations, "
                "to_regclass('agent_run_leases') AS leases, "
                "to_regclass('agent_admission_tickets') AS admission_tickets, "
                "to_regclass('agent_run_fencing_tokens') AS fencing_tokens, "
                "to_regclass('agent_graph_snapshots') AS graph_snapshots, "
                "to_regclass('agent_pending_approvals') AS pending_approvals, "
                "EXISTS (SELECT 1 FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = 'agent_tool_executions' "
                "AND column_name = 'fencing_token' AND is_nullable = 'NO') AS tool_fencing_column"
            )
        ).fetchone()
        if relations is None or not all(relations.values()):
            raise RuntimeError(
                "Agent runtime persistence schema is missing; run Alembic upgrade and the "
                "runtime schema provision before API startup"
            )

    async def _try_capacity_slot(self, connection, thread_id):
        start_slot = abs(advisory_key([self.schema, thread_id, "capacity-start"])) % self.max_concurrent_runs
        for offset in range(self.max_concurrent_runs):
            slot = (start_slot + offset) % self.max_concurrent_runs
            slot_key = advisory_key([self.schema, "run-capacity", slot])
            slot_row = await (
                await connection.execute("SELECT pg_try_advisory_lock(%s) AS owned", (slot_key,))
            ).fetchone()
            if slot_row["owned"]:
                return slot
        return None

    async def _acquire_capacity_slot(self, connection, thread_id, abort_signal):
        started = time.monotonic()
        while True:
            capacity_slot = await self._try_capacity_slot(connection, thread_id)
            if capacity_slot is not None:
                return capacity_slot
            waited = time.monotonic() - started
            remaining = self.capacity_wait_seconds - waited
            if remaining <= 0:
                raise AgentCapacityExceededError(waited_seconds=waited)
            await await_with_abort(
                asyncio.sleep(min(0.05, remaining)),
                abort_signal,
                context="native_capacity_admission",
            )

    async def _record_lease(self, connection, thread_id, capacity_slot):
        owner_id = uuid4().hex
        lease_row = await (
            await connection.execute(
                "INSERT INTO agent_run_leases "
                "(thread_id, fencing_token, owner_id, capacity_slot, acquired_at, released_at) "
                "VALUES (%s, nextval('agent_run_fencing_tokens'), %s, %s, now(), NULL) "
                "ON CONFLICT (thread_id) DO UPDATE SET "
                "fencing_token = excluded.fencing_token, owner_id = excluded.owner_id, "
                "capacity_slot = excluded.capacity_slot, acquired_at = now(), released_at = NULL "
                "RETURNING fencing_token",
                (thread_id, owner_id, capacity_slot),
            )
        ).fetchone()
        return PostgresRunLease(
            connection,
            thread_id,
            owner_id=owner_id,
            fencing_token=lease_row["fencing_token"],
            capacity_slot=capacity_slot,
        )

    async def _release_lease(self, connection, lease):
        try:
            await connection.execute(
                "UPDATE agent_run_leases SET released_at = now() "
                "WHERE thread_id = %s AND owner_id = %s AND fencing_token = %s",
                (lease.thread_id, lease.owner_id, lease.fencing_token),
            )
        except Exception as exc:
            # Closing this exact connection still releases both advisory locks.
            logger.warning("Failed to mark Agent run lease released: %s", type(exc).__name__)

    @asynccontextmanager
    async def lease(self, thread_id, *, abort_signal: AbortSignal | None = None):
        if self.checkpointer is None:
            raise RuntimeError("Persistence resources must be opened before execution")
        async with await self._connect() as connection:
            key = advisory_key([self.schema, thread_id])
            row = await (await connection.execute("SELECT pg_try_advisory_lock(%s) AS owned", (key,))).fetchone()
            if not row["owned"]:
                raise RunAlreadyActiveError("Another process owns this Agent thread")
            capacity_slot = await self._acquire_capacity_slot(connection, thread_id, abort_signal)
            lease = await self._record_lease(connection, thread_id, capacity_slot)
            try:
                yield lease
            finally:
                await self._release_lease(connection, lease)

    @asynccontextmanager
    async def admitted_lease(self, thread_id, *, tenant_id: str, abort_signal: AbortSignal | None = None):
        """Wait via short queue transactions, then hand one claim to a run lease."""
        if self.checkpointer is None:
            raise RuntimeError("Persistence resources must be opened before execution")
        if abort_signal is not None:
            abort_signal.check("native_capacity_admission")
        if self.capacity_wait_seconds == 0:
            async with self.lease(thread_id, abort_signal=abort_signal) as lease:
                yield lease
            return
        try:
            ticket = await self.admission_queue.enqueue(
                tenant_id=tenant_id,
                thread_id=thread_id,
                ttl_seconds=max(1, self.capacity_wait_seconds + 10),
                reuse_existing=False,
            )
        except AdmissionTicketConflictError as exc:
            raise RunAlreadyActiveError("Another request owns this Agent thread admission") from exc
        started = time.monotonic()
        worker_id = uuid4().hex
        completed = False
        try:
            while True:
                waited = time.monotonic() - started
                remaining = self.capacity_wait_seconds - waited
                if remaining <= 0:
                    raise AgentCapacityExceededError(waited_seconds=waited)
                claimed = await await_with_abort(
                    self.admission_queue.claim_if_next(
                        tenant_id=tenant_id,
                        ticket_id=ticket.ticket_id,
                        worker_id=worker_id,
                    ),
                    abort_signal,
                    context="native_capacity_admission",
                )
                if claimed is None:
                    remaining = self.capacity_wait_seconds - (time.monotonic() - started)
                    if remaining <= 0:
                        raise AgentCapacityExceededError(waited_seconds=time.monotonic() - started)
                    await await_with_abort(
                        asyncio.sleep(min(0.05, remaining)),
                        abort_signal,
                        context="native_capacity_admission",
                    )
                    continue

                lease = await self._handoff_admission_claim(
                    thread_id,
                    ticket_id=ticket.ticket_id,
                    claim_token=claimed.claim_token,
                    started=started,
                    abort_signal=abort_signal,
                )
                if lease is None:
                    remaining = self.capacity_wait_seconds - (time.monotonic() - started)
                    if remaining <= 0:
                        raise AgentCapacityExceededError(waited_seconds=time.monotonic() - started)
                    await await_with_abort(
                        asyncio.sleep(min(0.05, remaining)),
                        abort_signal,
                        context="native_capacity_admission",
                    )
                    continue
                completed = True
                try:
                    yield lease
                finally:
                    try:
                        await self._release_lease(lease.connection, lease)
                    finally:
                        await lease.connection.close()
                return
        finally:
            if not completed:
                try:
                    await self.admission_queue.cancel(tenant_id=tenant_id, ticket_id=ticket.ticket_id)
                except Exception as exc:
                    logger.warning("Failed to cancel Agent admission ticket: %s", type(exc).__name__)

    async def _handoff_admission_claim(
        self,
        thread_id,
        *,
        ticket_id,
        claim_token,
        started,
        abort_signal,
    ):
        remaining = self.capacity_wait_seconds - (time.monotonic() - started)
        if remaining <= 0:
            raise AgentCapacityExceededError(waited_seconds=time.monotonic() - started)
        try:
            await await_with_abort(
                asyncio.wait_for(self._admission_handoff_slots.acquire(), timeout=remaining),
                abort_signal,
                context="native_capacity_handoff",
            )
        except TimeoutError as exc:
            raise AgentCapacityExceededError(waited_seconds=time.monotonic() - started) from exc
        connection = None
        try:
            remaining = self.capacity_wait_seconds - (time.monotonic() - started)
            if remaining <= 0:
                raise AgentCapacityExceededError(waited_seconds=time.monotonic() - started)
            try:
                connection = await await_with_abort(
                    asyncio.wait_for(self._connect(), timeout=remaining),
                    abort_signal,
                    context="native_capacity_lease_connection",
                )
            except TimeoutError as exc:
                raise AgentCapacityExceededError(waited_seconds=time.monotonic() - started) from exc
            key = advisory_key([self.schema, thread_id])
            row = await (
                await connection.execute("SELECT pg_try_advisory_lock(%s) AS owned", (key,))
            ).fetchone()
            if not row["owned"]:
                raise RunAlreadyActiveError("Another process owns this Agent thread")
            capacity_slot = await self._try_capacity_slot(connection, thread_id)
            if capacity_slot is None:
                await self.admission_queue.requeue(ticket_id=ticket_id, claim_token=claim_token)
                await connection.close()
                return None
            lease = await self._record_lease(connection, thread_id, capacity_slot)
            await self.admission_queue.complete(ticket_id=ticket_id, claim_token=claim_token)
            return lease
        except BaseException:
            if connection is not None:
                await connection.close()
            raise
        finally:
            self._admission_handoff_slots.release()
