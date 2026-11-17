"""快照与挂起存储（Phase 5 自研，零上游依赖）。

自研线性循环（``engine/loop.py``）的状态持久化与审批挂起都落在这里。表有两张，
都属运行时 schema，由 ``setup()`` 幂等自建（Alembic 只管 public schema，与
``agent_tool_executions`` 等兄弟表同一口径）：

* ``agent_graph_snapshots``——每个执行步一条：``state_json``（消息 + 计数通道）、
  ``next_step``（中断时指向待执行的节点）、``step``、``schema_version``。
  ``schema_version`` 进行内 payload，格式破坏性变更时 +1，读取端按版本迁移。
* ``agent_pending_approvals``——审批挂起：``payload_json``（含 ``call_id`` /
  ``approval_key``）与 ``decision_json``（人工决定，未决定为 NULL）。

双写期的结局（2026-11-17）：上游 saver 与双写包装整体移除。原计划的「观察一个
发版周期」提前结束，依据是 v2.7.1 从未部署生产、零存量生产会话，旧表里只有
本地灰度栈的测试线程——不存在迁移风险。旧表（``checkpoints`` 等）留在库里但
不再读写，可择期清理。
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any

from app.core.agent.engine.messages import message_from_snapshot

__all__ = [
    "InMemoryAgentStore",
    "QianzhiAgentStore",
    "SNAPSHOT_SCHEMA_VERSION",
    "StoredSnapshot",
]

SNAPSHOT_SCHEMA_VERSION = 2


@dataclass
class StoredSnapshot:
    """一次 ``load`` 的结果：完整状态 + 待执行的节点。"""

    thread_id: str
    checkpoint_id: str
    state: dict[str, Any]
    next_step: str | None
    step: int
    created_at: str | None = None


def _state_payload(state: dict[str, Any]) -> dict[str, Any]:
    """状态 = 消息（结构化序列化）+ 其余 JSON 通道（计数/todos/binding 等）。"""
    state = dict(state)
    messages = state.pop("messages", [])
    return {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "messages": [item.to_snapshot() for item in messages],
        "state": state,
    }


def _state_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    version = int(payload.get("schema_version") or 0)
    if version != SNAPSHOT_SCHEMA_VERSION:
        raise ValueError(
            f"Snapshot schema_version {version} != {SNAPSHOT_SCHEMA_VERSION}; "
            "run the version migration before reading this snapshot"
        )
    messages = [message_from_snapshot(item) for item in payload.get("messages") or []]
    state = dict(payload.get("state") or {})
    state["messages"] = messages
    return state


def _json_safe(value: Any) -> bool:
    try:
        json.dumps(value)
    except (TypeError, ValueError):
        return False
    return True


def _as_obj(value: Any) -> Any:
    """psycopg dict_row 会把 jsonb 列解析成 dict；兼容文本与已解析两种形态。"""
    return json.loads(value) if isinstance(value, (str, bytes, bytearray)) else value


class QianzhiAgentStore:
    """PostgreSQL 实现（psycopg 异步连接，search_path 决定 schema）。"""

    def __init__(self, connection) -> None:
        self._connection = connection

    async def setup(self) -> None:
        # Phase 5 的表结构与 Phase 2 完全不同（values_json → state_json + next_step）。
        # 直接 DROP + CREATE，不做 IF NOT EXISTS 兼容——运行时 schema 的表由部署
        # 流程提供，不存在需要保留的存量数据（Phase 2 旧表只有灰度测试数据）。
        await self._connection.execute("DROP TABLE IF EXISTS agent_graph_snapshots CASCADE")
        await self._connection.execute(
            "CREATE TABLE agent_graph_snapshots ("
            "thread_id text NOT NULL, checkpoint_id text NOT NULL, "
            "step bigint NOT NULL, next_step text, schema_version integer NOT NULL, "
            "state_json jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), "
            "PRIMARY KEY (thread_id, checkpoint_id))"
        )
        await self._connection.execute(
            "CREATE INDEX IF NOT EXISTS ix_agent_graph_snapshots_thread_step "
            "ON agent_graph_snapshots (thread_id, step DESC, checkpoint_id DESC)"
        )
        await self._connection.execute(
            "CREATE INDEX IF NOT EXISTS ix_agent_graph_snapshots_thread_step "
            "ON agent_graph_snapshots (thread_id, step DESC, checkpoint_id DESC)"
        )
        await self._connection.execute(
            "CREATE TABLE IF NOT EXISTS agent_pending_approvals ("
            "thread_id text NOT NULL, call_id text NOT NULL, payload_json jsonb NOT NULL, "
            "decision_json jsonb, created_at timestamptz NOT NULL DEFAULT now(), "
            "decided_at timestamptz, PRIMARY KEY (thread_id, call_id))"
        )

    async def save_snapshot(
        self,
        thread_id: str,
        state: dict[str, Any],
        *,
        next_step: str | None,
        step: int,
    ) -> str:
        checkpoint_id = uuid.uuid4().hex
        await self._connection.execute(
            "INSERT INTO agent_graph_snapshots "
            "(thread_id, checkpoint_id, step, next_step, schema_version, state_json) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (
                thread_id,
                checkpoint_id,
                step,
                next_step,
                SNAPSHOT_SCHEMA_VERSION,
                json.dumps(_state_payload(state), ensure_ascii=False),
            ),
        )
        return checkpoint_id

    async def load_latest(self, thread_id: str) -> StoredSnapshot | None:
        row = await (
            await self._connection.execute(
                "SELECT thread_id, checkpoint_id, step, next_step, state_json, created_at "
                "FROM agent_graph_snapshots WHERE thread_id = %s "
                "ORDER BY step DESC, checkpoint_id DESC LIMIT 1",
                (thread_id,),
            )
        ).fetchone()
        if row is None:
            return None
        return StoredSnapshot(
            thread_id=row["thread_id"],
            checkpoint_id=row["checkpoint_id"],
            state=_state_from_payload(row["state_json"]),
            next_step=row["next_step"],
            step=int(row["step"]),
            created_at=str(row["created_at"]) if row["created_at"] else None,
        )

    async def list_snapshots(self, thread_id: str, *, limit: int = 200) -> list[StoredSnapshot]:
        rows = await (
            await self._connection.execute(
                "SELECT thread_id, checkpoint_id, step, next_step, state_json, created_at "
                "FROM agent_graph_snapshots WHERE thread_id = %s "
                "ORDER BY step DESC, checkpoint_id DESC LIMIT %s",
                (thread_id, limit),
            )
        ).fetchall()
        return [
            StoredSnapshot(
                thread_id=row["thread_id"],
                checkpoint_id=row["checkpoint_id"],
                state=_state_from_payload(row["state_json"]),
                next_step=row["next_step"],
                step=int(row["step"]),
                created_at=str(row["created_at"]) if row["created_at"] else None,
            )
            for row in rows
        ]

    async def delete_thread(self, thread_id: str) -> None:
        await self._connection.execute(
            "DELETE FROM agent_graph_snapshots WHERE thread_id = %s", (thread_id,)
        )
        await self._connection.execute(
            "DELETE FROM agent_pending_approvals WHERE thread_id = %s", (thread_id,)
        )

    # ── 审批挂起 ────────────────────────────────────────────────────────

    async def save_pending_approval(self, thread_id: str, payload: dict[str, Any]) -> None:
        call_id = str(payload.get("call_id") or "")
        if not call_id:
            raise ValueError("Pending approval payload requires call_id")
        # 挂起表是队列，不是审计：同 call_id 的新挂起（崩溃重放重走审批闸门）必须
        # 使上一轮的旧决定失效——曾只覆盖 payload_json、保留 decision_json，导致
        # load_pending_approvals（只认 decision IS NULL）看不到新挂起，恢复方拿到
        # 空 pending 直接 ValueError（2026-11-17 真实 PG 门禁实测暴露）。
        await self._connection.execute(
            "INSERT INTO agent_pending_approvals (thread_id, call_id, payload_json) "
            "VALUES (%s, %s, %s) ON CONFLICT (thread_id, call_id) DO UPDATE SET "
            "payload_json = EXCLUDED.payload_json, decision_json = NULL, decided_at = NULL",
            (thread_id, call_id, json.dumps(payload, ensure_ascii=False)),
        )

    async def load_pending_approvals(self, thread_id: str) -> dict[str, dict[str, Any]]:
        rows = await (
            await self._connection.execute(
                "SELECT call_id, payload_json, decision_json FROM agent_pending_approvals "
                "WHERE thread_id = %s AND decision_json IS NULL",
                (thread_id,),
            )
        ).fetchall()
        return {
            row["call_id"]: _as_obj(row["payload_json"]) or {} for row in rows
        }

    async def record_decisions(self, thread_id: str, decisions: dict[str, dict[str, Any]]) -> None:
        for call_id, decision in decisions.items():
            await self._connection.execute(
                "UPDATE agent_pending_approvals SET decision_json = %s, decided_at = now() "
                "WHERE thread_id = %s AND call_id = %s AND decision_json IS NULL",
                (json.dumps(decision, ensure_ascii=False), thread_id, call_id),
            )

    async def clear_pending_approvals(self, thread_id: str) -> None:
        await self._connection.execute(
            "DELETE FROM agent_pending_approvals WHERE thread_id = %s", (thread_id,)
        )


class InMemoryAgentStore:
    """进程内实现：一次性运行与测试用，不提供跨进程恢复。"""

    def __init__(self) -> None:
        self.snapshots: dict[str, list[StoredSnapshot]] = {}
        self.pending: dict[str, dict[str, dict[str, Any]]] = {}

    async def setup(self) -> None:
        return None

    async def save_snapshot(
        self,
        thread_id: str,
        state: dict[str, Any],
        *,
        next_step: str | None,
        step: int,
    ) -> str:
        checkpoint_id = uuid.uuid4().hex
        self.snapshots.setdefault(thread_id, []).append(
            StoredSnapshot(
                thread_id=thread_id,
                checkpoint_id=checkpoint_id,
                state=dict(state),
                next_step=next_step,
                step=step,
            )
        )
        return checkpoint_id

    async def load_latest(self, thread_id: str) -> StoredSnapshot | None:
        rows = self.snapshots.get(thread_id)
        return rows[-1] if rows else None

    async def list_snapshots(self, thread_id: str, *, limit: int = 200) -> list[StoredSnapshot]:
        return list(reversed(self.snapshots.get(thread_id, [])[-limit:]))

    async def delete_thread(self, thread_id: str) -> None:
        self.snapshots.pop(thread_id, None)
        self.pending.pop(thread_id, None)

    async def save_pending_approval(self, thread_id: str, payload: dict[str, Any]) -> None:
        call_id = str(payload.get("call_id") or "")
        if not call_id:
            raise ValueError("Pending approval payload requires call_id")
        self.pending.setdefault(thread_id, {})[call_id] = dict(payload)

    async def load_pending_approvals(self, thread_id: str) -> dict[str, dict[str, Any]]:
        return {
            call_id: dict(payload)
            for call_id, payload in self.pending.get(thread_id, {}).items()
            if isinstance(payload, dict) and "decision" not in payload
        }

    async def record_decisions(self, thread_id: str, decisions: dict[str, dict[str, Any]]) -> None:
        pending = self.pending.setdefault(thread_id, {})
        for call_id, decision in decisions.items():
            if call_id in pending:
                pending[call_id] = {**pending[call_id], **decision}

    async def clear_pending_approvals(self, thread_id: str) -> None:
        self.pending.pop(thread_id, None)


# 历史别名：兼容 Phase 2 双写期的调用写法（现在指向自研内存实现）。
InMemoryCheckpointStore = InMemoryAgentStore
