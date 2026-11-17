"""Native 线程「死亡执行」自愈：新消息自动清理半程图状态（回归防护）。

故障背景：Native 运行中途崩溃（异常/取消/断连）会留下半程 checkpoint 状态，
该会话后续所有新消息都被 "unfinished execution" 拒绝，只能手工清库。
根治语义：新消息到达且线程无 pending interrupt（即没有等待审批的合法暂停）时，
自动清理死亡执行并按新消息全新开始；等待审批的线程保持原状要求先走审批。
"""

import asyncio

from app.core.agent.graph_runtime import GraphRuntime


class _FakeSaver:
    """Phase 5 自有 store 契约：``delete_thread`` 清快照与待审批行。"""

    def __init__(self):
        self.deleted: list[str] = []

    async def delete_thread(self, thread_id: str) -> None:
        self.deleted.append(thread_id)


class _FakePersistence:
    def __init__(self, saver):
        self.checkpointer = saver


def _bare_runtime(persistence) -> GraphRuntime:
    runtime = object.__new__(GraphRuntime)
    runtime.persistence = persistence
    runtime._store = persistence.checkpointer
    return runtime


def test_dead_execution_thread_is_deleted():
    saver = _FakeSaver()
    runtime = _bare_runtime(_FakePersistence(saver))
    asyncio.run(runtime._clear_dead_execution("thread-a"))
    assert saver.deleted == ["thread-a"]


def test_each_dead_thread_is_deleted_exactly_once():
    saver = _FakeSaver()
    runtime = _bare_runtime(_FakePersistence(saver))

    async def twice():
        await runtime._clear_dead_execution("thread-b")
        await runtime._clear_dead_execution("thread-b")

    asyncio.run(twice())
    assert saver.deleted == ["thread-b", "thread-b"]
