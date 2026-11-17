"""Checkpoint 存储（Phase 2 自研）：自有表 ``agent_graph_snapshots`` + 显式序列化。

之前把图状态交给上游的 ``AsyncPostgresSaver``：它自带一套表结构
（``checkpoints`` / ``checkpoint_writes`` / ``checkpoint_blobs``）、自己的
序列化格式（msgpack + 类型白名单）和线程清理语义。问题不在「不好用」，而在
这层格式一旦升级，历史会话就再也读不回来——而我们已经有 ``agent_runtime_state``
和 ``agent_tool_executions`` 两套自己的账本，再叠一套不可控的序列化格式是纯负债。

Phase 2 的边界（见 LANGGRAPH_DECOUPLING.md §5）：

* 存储与序列化归我们：``QianzhiSnapshotStore`` 把快照写成显式 JSON 列
  （values / channel_versions / versions_seen / metadata / pending_writes），
  消息对象走显式类型注册表（``_MESSAGE_CLASSES``），未知类型 fail-closed，
  不做 pickle/msgpack 兜底；
* 消息类仍是上游类——它们的生死由 Phase 1b（消息类型自研）决定，Phase 2 只收回
  序列化格式：``schema_version`` 进表头，格式演进时按版本迁移；
* 调度仍借上游：``DualWriteCheckpointStore`` 是 ``BaseCheckpointSaver``，
  编译图照常 ``compile(checkpointer=...)``。双写期（本阶段）：新表与旧表同写，
  读优先新表、新表缺失回落旧表，两边内容比对差异只记日志不阻断。
"""

from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    FunctionMessage,
    HumanMessage,
    RemoveMessage,
    SystemMessage,
    ToolMessage,
)
from langgraph.checkpoint.base import (
    BaseCheckpointSaver,
    Checkpoint,
    CheckpointTuple,
    get_checkpoint_id,
)
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Interrupt

__all__ = [
    "DualWriteCheckpointStore",
    "InMemoryCheckpointStore",
    "PostgresCheckpointStore",
    "QianzhiSnapshotStore",
    "SNAPSHOT_SCHEMA_VERSION",
]

logger = logging.getLogger(__name__)

#: 快照格式版本。序列化格式破坏性变更时 +1，读取端按版本走一次性迁移。
SNAPSHOT_SCHEMA_VERSION = 1

#: 显式消息类型注册表。不在表内的消息类型 fail-closed（Phase 1b 换自研消息类时
#: 这张表就是迁移映射表，格式版本随消息类变更而演进）。
_MESSAGE_CLASSES: dict[str, type[BaseMessage]] = {
    cls.__name__: cls
    for cls in (AIMessage, HumanMessage, SystemMessage, ToolMessage, FunctionMessage, RemoveMessage)
}


class SnapshotSerializationError(ValueError):
    """快照里出现了注册表之外的类型。宁可失败也不静默丢字段。"""


def serialize_channel_value(value: Any) -> dict[str, Any]:
    """把一个 channel value 序列化成带类型标签的 JSON 结构。

    显式支持五类：消息对象列表、单个消息对象、Interrupt（审批挂起载荷）、
    非 JSON 安全的序列（递归逐元素打标）、JSON 原生值。
    """
    if isinstance(value, list) and value and all(isinstance(item, BaseMessage) for item in value):
        return {
            "k": "messages",
            "items": [_serialize_message(item) for item in value],
        }
    if isinstance(value, BaseMessage):
        return {"k": "message", "item": _serialize_message(value)}
    if isinstance(value, Interrupt):
        # 审批挂起载荷（``__interrupt__`` channel 的 pending write）。**id 必须保留**：
        # langgraph 的 resume decisions 以 Interrupt.id 为键匹配重放值，重建时丢 id
        # 会让 id 落到默认的 placeholder-id，审批直接断（灰度 2026-11-17 实测）。
        return {"k": "interrupt", "id": value.id, "value": serialize_channel_value(value.value)}
    if isinstance(value, (list, tuple)):
        if all(_json_safe(item) for item in value):
            return {"k": "json", "v": value if isinstance(value, list) else list(value)}
        return {
            "k": "seq",
            "tuple": isinstance(value, tuple),
            "items": [serialize_channel_value(item) for item in value],
        }
    try:
        json.dumps(value)
    except (TypeError, ValueError) as exc:
        raise SnapshotSerializationError(
            f"channel value type {type(value).__name__} is not JSON-safe and not a registered message type"
        ) from exc
    return {"k": "json", "v": value}


def deserialize_channel_value(data: Any) -> Any:
    if not isinstance(data, dict) or "k" not in data:
        raise SnapshotSerializationError("channel value payload missing type tag")
    kind = data["k"]
    if kind == "messages":
        return [_deserialize_message(item) for item in data["items"]]
    if kind == "message":
        return _deserialize_message(data["item"])
    if kind == "interrupt":
        return Interrupt(value=deserialize_channel_value(data["value"]), id=data["id"])
    if kind == "seq":
        items = [deserialize_channel_value(item) for item in data["items"]]
        return tuple(items) if data.get("tuple") else items
    if kind == "json":
        return data["v"]
    raise SnapshotSerializationError(f"unknown channel value kind: {kind}")


def _json_safe(value: Any) -> bool:
    try:
        json.dumps(value)
    except (TypeError, ValueError):
        return False
    return True


def _serialize_message(message: BaseMessage) -> dict[str, Any]:
    type_name = type(message).__name__
    if type_name not in _MESSAGE_CLASSES:
        raise SnapshotSerializationError(
            f"message type {type_name} is not in the explicit registry; "
            "extend _MESSAGE_CLASSES or bump SNAPSHOT_SCHEMA_VERSION with a migration"
        )
    return {"t": type_name, "d": message.model_dump(mode="json")}


def _deserialize_message(data: Any) -> BaseMessage:
    if not isinstance(data, dict) or "t" not in data or "d" not in data:
        raise SnapshotSerializationError("message payload missing type/data")
    cls = _MESSAGE_CLASSES.get(data["t"])
    if cls is None:
        raise SnapshotSerializationError(f"unknown message type in snapshot: {data['t']}")
    return cls(**data["d"])


def _as_obj(value: Any) -> Any:
    """psycopg dict_row 会把 jsonb 列解析成 dict；兼容文本与已解析两种形态。"""
    return json.loads(value) if isinstance(value, (str, bytes, bytearray)) else value


def _serialize_checkpoint_payload(checkpoint: Checkpoint) -> dict[str, Any]:
    """序列化 channel_values；versions/seen/updated_channels 是纯 JSON 结构，原样保留。

    ``updated_channels`` 是 resume 重放的必需字段——丢掉它，恢复会在
    langgraph 内部 ``KeyError``（灰度 2026-11-17 实测）。
    """
    return {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "v": checkpoint.get("v"),
        "ts": checkpoint.get("ts"),
        "channels": {
            name: serialize_channel_value(value)
            for name, value in (checkpoint.get("channel_values") or {}).items()
        },
        "updated_channels": list(checkpoint.get("updated_channels") or []),
    }


def _deserialize_checkpoint_payload(row_values: dict[str, Any]) -> Checkpoint:
    payload = json.loads(row_values) if isinstance(row_values, str) else dict(row_values)
    if int(payload.get("schema_version") or 0) != SNAPSHOT_SCHEMA_VERSION:
        raise SnapshotSerializationError(
            f"snapshot schema_version {payload.get('schema_version')} != {SNAPSHOT_SCHEMA_VERSION}; "
            "run the version migration before reading this snapshot"
        )
    return {
        "v": payload.get("v"),
        "id": None,  # 由调用方用行内的 checkpoint_id 回填
        "ts": payload.get("ts"),
        "channel_values": {
            name: deserialize_channel_value(data) for name, data in payload["channels"].items()
        },
        "channel_versions": {},
        "versions_seen": {},
        "updated_channels": list(payload.get("updated_channels") or []),
    }


class QianzhiSnapshotStore(BaseCheckpointSaver):
    """自有快照存储：``agent_graph_snapshots`` 表 + 显式 JSON 序列化。

    连接的 ``search_path`` 决定表落在哪个 schema（生产是 ``qianzhi_agent_runtime``）。
    ``setup()`` 幂等建表，与同 schema 的 ``agent_tool_executions`` 等兄弟表同一套
    自建口径；Alembic 只管 public schema，运行时 schema 不经 Alembic。
    """

    def __init__(self, connection):
        super().__init__()
        self._connection = connection

    async def setup(self) -> None:
        await self._connection.execute(
            "CREATE TABLE IF NOT EXISTS agent_graph_snapshots ("
            "thread_id text NOT NULL, checkpoint_ns text NOT NULL DEFAULT '', "
            "checkpoint_id text NOT NULL, parent_checkpoint_id text, "
            "step bigint NOT NULL, schema_version integer NOT NULL, "
            "values_json jsonb NOT NULL, channel_versions_json jsonb NOT NULL, "
            "versions_seen_json jsonb NOT NULL, metadata_json jsonb NOT NULL, "
            "pending_writes_json jsonb, "
            "created_at timestamptz NOT NULL DEFAULT now(), "
            "PRIMARY KEY (checkpoint_ns, thread_id, checkpoint_id))"
        )
        await self._connection.execute(
            "CREATE INDEX IF NOT EXISTS ix_agent_graph_snapshots_thread_step "
            "ON agent_graph_snapshots (thread_id, checkpoint_ns, step DESC, checkpoint_id DESC)"
        )

    async def aget_tuple(self, config):
        thread_id = (config or {}).get("configurable", {}).get("thread_id")
        if not thread_id:
            return None
        namespace = (config or {}).get("configurable", {}).get("checkpoint_ns", "")
        checkpoint_id = get_checkpoint_id(config)
        if checkpoint_id:
            row = await (
                await self._connection.execute(
                    "SELECT * FROM agent_graph_snapshots "
                    "WHERE thread_id = %s AND checkpoint_ns = %s AND checkpoint_id = %s",
                    (thread_id, namespace, checkpoint_id),
                )
            ).fetchone()
        else:
            row = await (
                await self._connection.execute(
                    "SELECT * FROM agent_graph_snapshots "
                    "WHERE thread_id = %s AND checkpoint_ns = %s "
                    "ORDER BY step DESC, checkpoint_id DESC LIMIT 1",
                    (thread_id, namespace),
                )
            ).fetchone()
        if row is None:
            return None
        checkpoint = _deserialize_checkpoint_payload(row["values_json"])
        checkpoint["id"] = row["checkpoint_id"]
        checkpoint["channel_versions"] = _as_obj(row["channel_versions_json"])
        checkpoint["versions_seen"] = _as_obj(row["versions_seen_json"])
        metadata = _as_obj(row["metadata_json"])
        pending = _deserialize_pending_writes(row["pending_writes_json"])
        inner = {"configurable": {"thread_id": thread_id, "checkpoint_ns": namespace}}
        parent_config = (
            {
                "configurable": {
                    "thread_id": thread_id,
                    "checkpoint_ns": namespace,
                    "checkpoint_id": row["parent_checkpoint_id"],
                }
            }
            if row["parent_checkpoint_id"]
            else None
        )
        return CheckpointTuple(
            config={**inner, "configurable": {**inner["configurable"], "checkpoint_id": row["checkpoint_id"]}},
            checkpoint=checkpoint,
            metadata=metadata,
            parent_config=parent_config,
            pending_writes=pending,
        )

    async def aput(self, config, checkpoint, metadata, new_versions):
        thread_id = config["configurable"]["thread_id"]
        namespace = config["configurable"].get("checkpoint_ns", "")
        parent_id = get_checkpoint_id(config)
        payload = _serialize_checkpoint_payload(checkpoint)
        metadata_json = json.dumps(_json_safe_metadata(metadata), ensure_ascii=False)
        await self._connection.execute(
            "INSERT INTO agent_graph_snapshots "
            "(thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, step, schema_version, "
            "values_json, channel_versions_json, versions_seen_json, metadata_json, pending_writes_json) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (checkpoint_ns, thread_id, checkpoint_id) DO UPDATE SET "
            "parent_checkpoint_id = EXCLUDED.parent_checkpoint_id, step = EXCLUDED.step, "
            "schema_version = EXCLUDED.schema_version, values_json = EXCLUDED.values_json, "
            "channel_versions_json = EXCLUDED.channel_versions_json, "
            "versions_seen_json = EXCLUDED.versions_seen_json, metadata_json = EXCLUDED.metadata_json",
            (
                thread_id,
                namespace,
                checkpoint["id"],
                parent_id,
                int(checkpoint.get("step") or 0),
                SNAPSHOT_SCHEMA_VERSION,
                json.dumps(payload, ensure_ascii=False),
                json.dumps(checkpoint.get("channel_versions") or {}, ensure_ascii=False),
                json.dumps(checkpoint.get("versions_seen") or {}, ensure_ascii=False),
                metadata_json,
                json.dumps({"schema_version": SNAPSHOT_SCHEMA_VERSION, "writes": []}, ensure_ascii=False),
            ),
        )
        return {
            "configurable": {
                **config["configurable"],
                "thread_id": thread_id,
                "checkpoint_ns": namespace,
                "checkpoint_id": checkpoint["id"],
            }
        }

    async def aput_writes(self, config, writes, task_id, task_path: str = ""):
        thread_id = config["configurable"]["thread_id"]
        namespace = config["configurable"].get("checkpoint_ns", "")
        checkpoint_id = get_checkpoint_id(config)
        if not checkpoint_id:
            raise ValueError("aput_writes requires a checkpoint_id in config")
        row = await (
            await self._connection.execute(
                "SELECT pending_writes_json FROM agent_graph_snapshots "
                "WHERE thread_id = %s AND checkpoint_ns = %s AND checkpoint_id = %s",
                (thread_id, namespace, checkpoint_id),
            )
        ).fetchone()
        if row is None:
            raise ValueError(f"Cannot checkpoint pending writes for a missing snapshot: {checkpoint_id}")
        payload = _as_obj(row["pending_writes_json"]) or {"writes": []}
        for channel, value in writes:
            payload["writes"].append(
                {
                    "channel": channel,
                    "value": serialize_channel_value(value),
                    "task_id": task_id,
                    "task_path": task_path,
                }
            )
        await self._connection.execute(
            "UPDATE agent_graph_snapshots SET pending_writes_json = %s "
            "WHERE thread_id = %s AND checkpoint_ns = %s AND checkpoint_id = %s",
            (
                json.dumps(payload, ensure_ascii=False),
                thread_id,
                namespace,
                checkpoint_id,
            ),
        )

    async def alist(self, config, *, filter=None, before=None, limit=None):
        thread_id = None
        namespace = ""
        if config is not None:
            configurable = config.get("configurable", {})
            thread_id = configurable.get("thread_id")
            namespace = configurable.get("checkpoint_ns", "")
        before_id = get_checkpoint_id(before) if before else None
        rows = await (
            await self._connection.execute(
                "SELECT * FROM agent_graph_snapshots "
                "WHERE (%s::text IS NULL OR thread_id = %s) "
                "AND (%s::text IS NULL OR checkpoint_ns = %s) "
                "AND (%s::text IS NULL OR checkpoint_id < %s) "
                "ORDER BY step DESC, checkpoint_id DESC "
                "LIMIT %s",
                (thread_id, thread_id, namespace, namespace, before_id, before_id, limit or 1000),
            )
        ).fetchall()
        for row in rows:
            if filter:
                metadata = _as_obj(row["metadata_json"]) or {}
                if any(metadata.get(key) != value for key, value in filter.items()):
                    continue
            checkpoint = _deserialize_checkpoint_payload(row["values_json"])
            checkpoint["id"] = row["checkpoint_id"]
            checkpoint["channel_versions"] = _as_obj(row["channel_versions_json"])
            checkpoint["versions_seen"] = _as_obj(row["versions_seen_json"])
            inner = {"configurable": {"thread_id": row["thread_id"], "checkpoint_ns": row["checkpoint_ns"]}}
            tuple_config = {
                **inner,
                "configurable": {**inner["configurable"], "checkpoint_id": row["checkpoint_id"]},
            }
            parent_config = (
                {
                    "configurable": {
                        "thread_id": row["thread_id"],
                        "checkpoint_ns": row["checkpoint_ns"],
                        "checkpoint_id": row["parent_checkpoint_id"],
                    }
                }
                if row["parent_checkpoint_id"]
                else None
            )
            yield CheckpointTuple(
                config=tuple_config,
                checkpoint=checkpoint,
                metadata=_as_obj(row["metadata_json"]) or {},
                parent_config=parent_config,
                pending_writes=_deserialize_pending_writes(row["pending_writes_json"]),
            )

    async def adelete_thread(self, thread_id: str) -> None:
        await self._connection.execute(
            "DELETE FROM agent_graph_snapshots WHERE thread_id = %s",
            (thread_id,),
        )


def _deserialize_pending_writes(payload: Any) -> list[dict[str, Any]] | None:
    """还原成 langgraph 的 PendingWrite 形态：``(task_id, channel, value)`` 三元组。

    resume 重放按 ``w[0]``/``w[1]`` 访问（task_id / channel），必须保持元组形态。
    """
    if not payload:
        return None
    data = _as_obj(payload) or {}
    writes = []
    for item in data.get("writes") or []:
        writes.append((item.get("task_id"), item["channel"], deserialize_channel_value(item["value"])))
    return writes or None


def _json_safe_metadata(metadata) -> dict[str, Any]:
    """metadata 里 source/step/parents 是纯 JSON；writes 若存在也必须 JSON 化。"""
    if not isinstance(metadata, dict):
        raise SnapshotSerializationError("checkpoint metadata must be a dict")
    json.dumps(metadata)
    return metadata


class DualWriteCheckpointStore(BaseCheckpointSaver):
    """双写期存储：上游 saver（兼容退路）+ 自有快照（事实源）。

    写：两边都写。自有表写入失败只记 ERROR 不打断运行——双写期旧表仍是可读
    退路，直接抛异常会把存量会话变成故障；差异会在读比对与对账时暴露。
    读：优先自有表；自有表缺失（存量会话/新表写入失败）回落旧表。两边都有时
    做轻量比对（step / 消息条数 / channel 名单），差异只记日志不阻断。
    """

    def __init__(self, upstream: BaseCheckpointSaver, snapshots: QianzhiSnapshotStore) -> None:
        super().__init__()
        self._upstream = upstream
        self._snapshots = snapshots

    async def setup(self) -> None:
        await self._upstream.setup()
        await self._snapshots.setup()

    async def aget_tuple(self, config):
        ours = None
        try:
            ours = await self._snapshots.aget_tuple(config)
        except Exception as exc:
            logger.error("Snapshot read failed, falling back to upstream saver: %s", exc)
        if ours is not None:
            await self._compare_with_upstream(config, ours)
            return ours
        return await self._upstream.aget_tuple(config)

    async def aput(self, config, checkpoint, metadata, new_versions):
        upstream_config = await self._upstream.aput(config, checkpoint, metadata, new_versions)
        try:
            ours_config = await self._snapshots.aput(config, checkpoint, metadata, new_versions)
        except Exception:
            logger.exception(
                "Snapshot write failed; upstream checkpoint is the fallback (thread=%s checkpoint=%s)",
                config.get("configurable", {}).get("thread_id"),
                checkpoint.get("id"),
            )
            return upstream_config
        return ours_config or upstream_config

    async def aput_writes(self, config, writes, task_id, task_path: str = ""):
        await self._upstream.aput_writes(config, writes, task_id, task_path)
        try:
            await self._snapshots.aput_writes(config, writes, task_id, task_path)
        except Exception:
            logger.exception(
                "Snapshot pending-write failed (thread=%s checkpoint=%s task=%s)",
                config.get("configurable", {}).get("thread_id"),
                get_checkpoint_id(config),
                task_id,
            )

    async def alist(self, config, *, filter=None, before=None, limit=None):
        ours_yielded = False
        try:
            async for item in self._snapshots.alist(config, filter=filter, before=before, limit=limit):
                ours_yielded = True
                yield item
        except Exception as exc:
            logger.error("Snapshot history read failed, falling back to upstream saver: %s", exc)
        if not ours_yielded:
            async for item in self._upstream.alist(config, filter=filter, before=before, limit=limit):
                yield item

    async def adelete_thread(self, thread_id: str) -> None:
        await self._upstream.adelete_thread(thread_id)
        try:
            await self._snapshots.adelete_thread(thread_id)
        except Exception:
            logger.exception("Snapshot thread delete failed (thread=%s)", thread_id)

    async def _compare_with_upstream(self, config, ours: CheckpointTuple) -> None:
        try:
            upstream = await self._upstream.aget_tuple(config)
        except Exception:
            return
        if upstream is None:
            logger.warning(
                "Snapshot exists but upstream checkpoint missing (thread=%s checkpoint=%s)",
                ours.config["configurable"].get("thread_id"),
                ours.checkpoint["id"],
            )
            return
        ours_messages = (ours.checkpoint.get("channel_values") or {}).get("messages")
        upstream_messages = (upstream.checkpoint.get("channel_values") or {}).get("messages")
        # 上游 saver 直呼时 messages channel 不进 channel_values（blob 机制在图内往返），
        # 只有两边都能给出消息列表时才有可比性。
        if not isinstance(ours_messages, list) or not isinstance(upstream_messages, list):
            return
        if len(ours_messages) != len(upstream_messages):
            logger.warning(
                "Snapshot divergence detected: messages ours=%s upstream=%s (thread=%s checkpoint=%s)",
                len(ours_messages),
                len(upstream_messages),
                ours.config["configurable"].get("thread_id"),
                ours.checkpoint["id"],
            )


#: Phase 2 之前的上游存储别名（双写期的兼容退路）。
PostgresCheckpointStore = AsyncPostgresSaver

#: 进程内快照：给「一次性运行、绝不落库」的场景用（例如 RSI 实验的单条 run）。
#: 它不提供跨进程恢复，正因为如此才适合实验——实验不该在数据库里留下半程状态，
#: 也不该让两次实验互相影响。
InMemoryCheckpointStore = InMemorySaver
