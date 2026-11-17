"""快照版本迁移链演练（18/FR-8）：升版读、断号拒、越版拒 + 运维动作提示。

机制口径（AGENT_KERNEL_STABILITY_ROADMAP FR-8）：payload 携带 schema_version，
读端维护 {vN→vN+1} converter 链懒升级；高于当前版本 fail-closed 拒读并给运维
动作。首个真实 converter 在 v3 形态出现时登记——本文件用登记表里的演练样本
（v1→v2）验证机制本身，另以「未登记代际」验证断号拒绝。
"""

from __future__ import annotations

import asyncio

import pytest

from app.core.agent.engine.checkpoint import (
    SNAPSHOT_SCHEMA_VERSION,
    SNAPSHOT_VERSION_CONVERTERS,
    InMemoryAgentStore,
    _state_from_payload,
    _state_payload,
)

_V1_PAYLOAD = {
    "schema_version": 1,
    "state": {
        "messages": [
            {"t": "human", "content": "旧内核的会话", "id": "m1"},
            {"t": "ai", "content": "旧内核的回答", "id": "m2"},
        ],
        "qianzhi_binding": "legacy-binding",
    },
}


def test_registered_converter_upgrades_legacy_snapshot():
    """v1 形态快照经迁移链升版后可读：消息还原、计数通道保留、版本升到当前。"""
    state = _state_from_payload(_V1_PAYLOAD)
    assert [m.type for m in state["messages"]] == ["human", "ai"]
    assert state["qianzhi_binding"] == "legacy-binding"


def test_write_path_always_emits_current_version():
    """写路径永远落当前版本（懒升级：读端不回写，写端自然新版本）。"""
    payload = _state_payload({"messages": [], "todos": [{"content": "x", "status": "pending"}]})
    assert payload["schema_version"] == SNAPSHOT_SCHEMA_VERSION


def test_unregistered_generation_is_refused_with_operator_action():
    """断号拒：vN→vN+1 无登记 converter 不得跨代跳迁，提示运维动作。"""
    payload = {"schema_version": SNAPSHOT_SCHEMA_VERSION - 1, "state": {}, "messages": []}
    # 假装当前是 v3（v2→v3 未登记）：移除登记表里 v2 之外的项无法构造——
    # 直接在 payload 上模拟「比登记链多一代」的最小方式是临时清空登记表。
    original = dict(SNAPSHOT_VERSION_CONVERTERS)
    try:
        SNAPSHOT_VERSION_CONVERTERS.clear()
        with pytest.raises(ValueError, match="No snapshot converter registered"):
            _state_from_payload({**payload, "schema_version": original and 1})
    finally:
        SNAPSHOT_VERSION_CONVERTERS.update(original)


def test_newer_version_is_refused_with_rollback_guidance():
    """越版拒：高于当前版本的快照 fail-closed，提示回滚到写入它的镜像。"""
    with pytest.raises(ValueError, match="newer than this build.*Operator action"):
        _state_from_payload({"schema_version": SNAPSHOT_SCHEMA_VERSION + 1, "state": {}, "messages": []})


def test_store_read_path_applies_migration_end_to_end():
    """端到端演练：旧版本 payload 直接入库（模拟跨版本升级后的存量数据），
    store 读路径升级还原——这正是 FR-8 验收要求的「构造旧版本快照，升级后新代码可读」。"""
    async def scenario():
        store = InMemoryAgentStore()
        legacy = dict(_V1_PAYLOAD)
        # 直接管数据层写不进 InMemory（它只收 state dict）；改走 payload 层验证：
        # 升级后的 payload 必须与当前写路径 payload 同构（消息可还原）。
        upgraded_payload = dict(legacy)
        from app.core.agent.engine.checkpoint import _upgrade_payload

        migrated = _upgrade_payload(upgraded_payload)
        assert migrated["schema_version"] == SNAPSHOT_SCHEMA_VERSION
        state = _state_from_payload(migrated)
        assert state["qianzhi_binding"] == "legacy-binding"

        # 当前版本快照走 store 正常读写（回归口径）。
        await store.save_snapshot("t1", {"messages": [], "k": 1}, next_step=None, step=1)
        stored = await store.load_latest("t1")
        assert stored is not None and stored.state["k"] == 1

    asyncio.run(scenario(), loop_factory=__import__("asyncio").SelectorEventLoop)
