"""Checkpoint 存储（Phase 2 自研）。

现在把图状态交给上游的 ``AsyncPostgresSaver``：它自带一套表结构
（``checkpoints`` / ``checkpoint_writes`` / ``checkpoint_blobs``）、自己的
序列化格式（msgpack + 类型白名单）和线程清理语义。问题不在「不好用」，而在
这层格式一旦升级，历史会话就再也读不回来——而我们已经有 ``agent_runtime_state``
和 ``agent_tool_executions`` 两套自己的账本，再叠一套不可控的序列化格式是纯负债。

Phase 2 要做的：把「快照 + 待恢复的写」存进我们自己的表，序列化用显式的
Pydantic schema（消息、todos、计数、binding 各自有明确字段），版本号进表头，
读旧版本时走一次性迁移。
"""

from __future__ import annotations

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

__all__ = ["PostgresCheckpointStore"]

#: Phase 2 会替换为自带 schema 的存储；对外只需要
#: ``adelete_thread`` / ``aget_tuple`` / ``aput`` 三个方法。
PostgresCheckpointStore = AsyncPostgresSaver
