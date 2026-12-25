"""SQLite (WAL) snapshot & pending-approval store for Qianzhi-Harness.

Drop-in replacement for QianzhiAgentStore / InMemoryAgentStore when running
locally without PostgreSQL.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import aiosqlite

from qianzhi_harness.engine.checkpoint import (
    SNAPSHOT_SCHEMA_VERSION,
    StoredSnapshot,
    _state_from_payload,
    _state_payload,
)

__all__ = ["SqliteAgentStore"]

_DDL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS qz_agent_snapshots (
  thread_id TEXT NOT NULL,
  checkpoint_id TEXT NOT NULL,
  step INTEGER NOT NULL,
  next_step TEXT,
  schema_version INTEGER NOT NULL,
  state_json TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (thread_id, checkpoint_id)
);

CREATE INDEX IF NOT EXISTS ix_qz_agent_snapshots_thread_step
  ON qz_agent_snapshots (thread_id, step DESC, checkpoint_id DESC);

CREATE TABLE IF NOT EXISTS qz_agent_thread_latest (
  thread_id TEXT PRIMARY KEY,
  checkpoint_id TEXT NOT NULL,
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS qz_agent_pending_approvals (
  thread_id TEXT NOT NULL,
  call_id TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  decision_json TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  decided_at TEXT,
  PRIMARY KEY (thread_id, call_id)
);
"""


class SqliteAgentStore:
    """Async SQLite checkpoint and human-in-the-loop approval store."""

    def __init__(self, db_path: str | Path = ".qianzhi_harness.db") -> None:
        self.db_path = Path(db_path)

    async def setup(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.executescript(_DDL)
            await db.commit()

    async def save_snapshot(
        self,
        thread_id: str,
        state: dict[str, Any],
        *,
        next_step: str | None,
        step: int,
    ) -> str:
        checkpoint_id = uuid.uuid4().hex
        payload = json.dumps(_state_payload(state), ensure_ascii=False)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT INTO qz_agent_snapshots "
                "(thread_id, checkpoint_id, step, next_step, schema_version, state_json) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (thread_id, checkpoint_id, step, next_step, SNAPSHOT_SCHEMA_VERSION, payload),
            )
            await db.execute(
                "INSERT INTO qz_agent_thread_latest (thread_id, checkpoint_id, updated_at) "
                "VALUES (?, ?, datetime('now')) "
                "ON CONFLICT(thread_id) DO UPDATE SET checkpoint_id=excluded.checkpoint_id, updated_at=datetime('now')",
                (thread_id, checkpoint_id),
            )
            await db.commit()
        return checkpoint_id

    async def load_latest(self, thread_id: str) -> StoredSnapshot | None:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT checkpoint_id FROM qz_agent_thread_latest WHERE thread_id = ?",
                (thread_id,),
            ) as cur:
                pointer = await cur.fetchone()
        if pointer is not None:
            snap = await self._load_by_checkpoint(thread_id, str(pointer["checkpoint_id"]))
            if snap is not None:
                return snap
        return await self._load_by_checkpoint(thread_id, None)

    async def load_snapshot(self, thread_id: str, checkpoint_id: str) -> StoredSnapshot | None:
        return await self._load_by_checkpoint(thread_id, checkpoint_id)

    async def rewind_latest_to(self, thread_id: str, checkpoint_id: str) -> StoredSnapshot:
        snap = await self._load_by_checkpoint(thread_id, checkpoint_id)
        if snap is None:
            raise ValueError(f"Rewind target snapshot not found: thread={thread_id} checkpoint={checkpoint_id}")
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT INTO qz_agent_thread_latest (thread_id, checkpoint_id, updated_at) "
                "VALUES (?, ?, datetime('now')) "
                "ON CONFLICT(thread_id) DO UPDATE SET checkpoint_id=excluded.checkpoint_id, updated_at=datetime('now')",
                (thread_id, checkpoint_id),
            )
            await db.commit()
        return snap

    async def list_snapshots(self, thread_id: str, *, limit: int = 200) -> list[StoredSnapshot]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT thread_id, checkpoint_id, step, next_step, state_json, created_at "
                "FROM qz_agent_snapshots WHERE thread_id = ? "
                "ORDER BY step DESC, checkpoint_id DESC LIMIT ?",
                (thread_id, limit),
            ) as cur:
                rows = await cur.fetchall()
        return [
            StoredSnapshot(
                thread_id=str(r["thread_id"]),
                checkpoint_id=str(r["checkpoint_id"]),
                state=_state_from_payload(json.loads(r["state_json"])),
                next_step=r["next_step"],
                step=int(r["step"]),
                created_at=str(r["created_at"]) if r["created_at"] else None,
            )
            for r in rows
        ]

    async def _load_by_checkpoint(self, thread_id: str, checkpoint_id: str | None) -> StoredSnapshot | None:
        if checkpoint_id is None:
            sql = (
                "SELECT thread_id, checkpoint_id, step, next_step, state_json, created_at "
                "FROM qz_agent_snapshots WHERE thread_id = ? "
                "ORDER BY step DESC, checkpoint_id DESC LIMIT 1"
            )
            params: tuple[Any, ...] = (thread_id,)
        else:
            sql = (
                "SELECT thread_id, checkpoint_id, step, next_step, state_json, created_at "
                "FROM qz_agent_snapshots WHERE thread_id = ? AND checkpoint_id = ?"
            )
            params = (thread_id, checkpoint_id)
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(sql, params) as cur:
                row = await cur.fetchone()
        if row is None:
            return None
        return StoredSnapshot(
            thread_id=str(row["thread_id"]),
            checkpoint_id=str(row["checkpoint_id"]),
            state=_state_from_payload(json.loads(row["state_json"])),
            next_step=row["next_step"],
            step=int(row["step"]),
            created_at=str(row["created_at"]) if row["created_at"] else None,
        )

    async def delete_thread(self, thread_id: str) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM qz_agent_snapshots WHERE thread_id = ?", (thread_id,))
            await db.execute("DELETE FROM qz_agent_thread_latest WHERE thread_id = ?", (thread_id,))
            await db.execute("DELETE FROM qz_agent_pending_approvals WHERE thread_id = ?", (thread_id,))
            await db.commit()

    async def save_pending_approval(self, thread_id: str, payload: dict[str, Any]) -> None:
        call_id = str(payload.get("call_id") or "")
        if not call_id:
            raise ValueError("Pending approval payload requires call_id")
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT INTO qz_agent_pending_approvals (thread_id, call_id, payload_json) "
                "VALUES (?, ?, ?) ON CONFLICT(thread_id, call_id) DO UPDATE SET "
                "payload_json=excluded.payload_json, decision_json=NULL, decided_at=NULL",
                (thread_id, call_id, json.dumps(payload, ensure_ascii=False)),
            )
            await db.commit()

    async def load_pending_approvals(self, thread_id: str) -> dict[str, dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT call_id, payload_json FROM qz_agent_pending_approvals "
                "WHERE thread_id = ? AND decision_json IS NULL",
                (thread_id,),
            ) as cur:
                rows = await cur.fetchall()
        return {str(r["call_id"]): json.loads(r["payload_json"]) for r in rows}

    async def record_decisions(self, thread_id: str, decisions: dict[str, dict[str, Any]]) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            for call_id, decision in decisions.items():
                await db.execute(
                    "UPDATE qz_agent_pending_approvals SET decision_json=?, decided_at=datetime('now') "
                    "WHERE thread_id=? AND call_id=? AND decision_json IS NULL",
                    (json.dumps(decision, ensure_ascii=False), thread_id, call_id),
                )
            await db.commit()

    async def clear_pending_approvals(self, thread_id: str) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM qz_agent_pending_approvals WHERE thread_id = ?", (thread_id,))
            await db.commit()
