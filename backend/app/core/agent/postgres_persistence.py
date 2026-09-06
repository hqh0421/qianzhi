"""PostgreSQL checkpoints, process ownership and conservative side-effect recovery."""

from __future__ import annotations

import json
import re
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncConnection, sql
from psycopg.rows import dict_row

from app.core.agent.framework.langchain_tools import digest


class RunAlreadyActiveError(RuntimeError):
    pass


class UncertainToolExecutionError(RuntimeError):
    """A tool started but its outcome was not durably recorded; do not run it again."""


def advisory_key(value):
    return int.from_bytes(bytes.fromhex(digest(value))[:8], "big", signed=True)


class PostgresRunLease:
    def __init__(self, connection, thread_id):
        self.connection = connection
        self.thread_id = thread_id

    async def check_owned(self):
        # A session advisory lock cannot survive loss of this exact connection.
        await self.connection.execute("SELECT 1")

    async def execute_tool(self, execution_key, fingerprint, tool_name, operation):
        await self.check_owned()
        inserted = await self.connection.execute(
            "INSERT INTO agent_tool_executions (thread_id, execution_key, fingerprint, tool_name, status) "
            "VALUES (%s, %s, %s, %s, 'started') ON CONFLICT DO NOTHING RETURNING execution_key",
            (self.thread_id, execution_key, fingerprint, tool_name),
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
        result = await operation()
        await self.connection.execute(
            "UPDATE agent_tool_executions SET status = 'completed', result = %s, updated_at = now() "
            "WHERE thread_id = %s AND execution_key = %s AND fingerprint = %s",
            (result, self.thread_id, execution_key, fingerprint),
        )
        return result

    async def uncertain_tools(self):
        cursor = await self.connection.execute(
            "SELECT execution_key, tool_name, fingerprint, created_at FROM agent_tool_executions "
            "WHERE thread_id = %s AND status = 'started' ORDER BY created_at",
            (self.thread_id,),
        )
        return await cursor.fetchall()

    async def reconcile(self, execution_key, *, actor, evidence, result=None, confirmed_no_effect=False):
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

    def __init__(self, conninfo: str, *, schema: str = "qianzhi_agent_runtime"):
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", schema):
            raise ValueError("Invalid PostgreSQL runtime schema name")
        self._conninfo = conninfo
        self.schema = schema
        self.checkpointer = None

    async def _connect(self):
        return await AsyncConnection.connect(
            self._conninfo,
            autocommit=True,
            prepare_threshold=0,
            row_factory=dict_row,
            connect_timeout=5,
            options=f"-c search_path={self.schema},pg_catalog",
        )

    @asynccontextmanager
    async def open(self, *, setup=False):
        if self.checkpointer is not None:
            raise RuntimeError("Persistence resources are already open")
        async with await self._connect() as connection:
            saver = AsyncPostgresSaver(connection)
            if setup:
                key = advisory_key([self.schema, "schema-migration"])
                await connection.execute("SELECT pg_advisory_lock(%s)", (key,))
                try:
                    await connection.execute(
                        sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(self.schema)),
                    )
                    await saver.setup()
                    await connection.execute(
                        "CREATE TABLE IF NOT EXISTS agent_tool_executions ("
                        "thread_id text NOT NULL, execution_key text NOT NULL, fingerprint text NOT NULL, "
                        "tool_name text NOT NULL, status text NOT NULL CHECK (status IN ('started','completed')), "
                        "result text, created_at timestamptz NOT NULL DEFAULT now(), "
                        "updated_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (thread_id, execution_key))",
                    )
                    await connection.execute(
                        "CREATE TABLE IF NOT EXISTS agent_tool_reconciliations ("
                        "id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, thread_id text NOT NULL, "
                        "execution_key text NOT NULL, actor text NOT NULL, evidence text NOT NULL, "
                        "resolution text NOT NULL, result text, created_at timestamptz NOT NULL DEFAULT now())",
                    )
                finally:
                    await connection.execute("SELECT pg_advisory_unlock(%s)", (key,))
            await self._validate_schema(connection, saver)
            self.checkpointer = saver
            try:
                yield self
            finally:
                self.checkpointer = None

    async def _validate_schema(self, connection, saver) -> None:
        """Fail startup when Alembic has not installed the pinned saver schema."""
        try:
            row = await (await connection.execute("SELECT max(v) AS version FROM checkpoint_migrations")).fetchone()
            relations = await (
                await connection.execute(
                    "SELECT to_regclass('agent_tool_executions') AS executions, "
                    "to_regclass('agent_tool_reconciliations') AS reconciliations"
                )
            ).fetchone()
        except Exception as exc:
            raise RuntimeError(
                "LangGraph persistence schema is missing; run Alembic upgrade before API startup"
            ) from exc
        expected = len(saver.MIGRATIONS) - 1
        actual = int(row["version"]) if row and row["version"] is not None else -1
        if actual < expected or not all(relations.values()):
            raise RuntimeError(
                f"LangGraph persistence schema is outdated (expected migration {expected}, found {actual}); "
                "run Alembic upgrade before API startup"
            )

    @asynccontextmanager
    async def lease(self, thread_id):
        if self.checkpointer is None:
            raise RuntimeError("Persistence resources must be opened before execution")
        async with await self._connect() as connection:
            key = advisory_key([self.schema, thread_id])
            row = await (await connection.execute("SELECT pg_try_advisory_lock(%s) AS owned", (key,))).fetchone()
            if not row["owned"]:
                raise RunAlreadyActiveError("Another process owns this Agent thread")
            # Closing the dedicated connection releases ownership, including on process death.
            yield PostgresRunLease(connection, thread_id)
