"""细粒度节点库冻结守卫（V30-WP-FRZ-1）——AC2 透传 + AC3 快照守卫。

对照 AC（docs/product/v3-AgentOS-需求拆解与排期.md §2.4）：
- AC2〔冒烟→路由级〕node-schemas 对冻结类型返回 frozen=true（+replacedBy）；
  活动 HTTP 冒烟随 v3.0 计划最小面冒烟批次统一补跑（本机内存压力暂停期，
  路由级断言先行，判定等价：同一 normalize→schema 透传链路）。
- AC3★〔守卫〕冻结节点定义快照：冻结节点的字段/端口定义变更使测试失败，
  须显式更新快照并附理由（"停止新增能力"的机械化口径）。
- 附带〔守卫〕新增节点类型必须显式归类（保留/冻结），防静默夹带。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.core.nodes.catalog import (
    FROZEN_NODE_REPLACEMENTS,
    FROZEN_NODE_TYPES,
    NODE_CATALOG,
    get_node_definition,
    list_node_definitions,
)

SNAPSHOT_PATH = Path(__file__).parent / "snapshots" / "frozen_node_catalog_hash.txt"

EXPECTED_FROZEN = {
    "agent", "api", "calculator", "classifier", "code", "datetime",
    "evaluator", "file", "file_parser", "human_approval", "json",
    "knowledge", "list", "llm", "param-extract", "router", "search",
    "table", "template", "tool", "translate", "var-agg", "variable", "wait",
}
EXPECTED_KEPT = {
    "start", "end", "webhook", "schedule_trigger",
    "condition", "loop", "iteration", "merge", "parallel",
}


def test_freeze_set_matches_registration() -> None:
    assert FROZEN_NODE_TYPES == EXPECTED_FROZEN
    assert not (FROZEN_NODE_TYPES & EXPECTED_KEPT)


def test_replacement_targets_are_capability_blocks() -> None:
    """replacedBy 只指向 capability-block/v1 初始六块。"""
    valid_targets = {
        "agent-loop", "tool-call", "knowledge-recall", "skill", "human-approval", "wait-trigger",
    }
    assert set(FROZEN_NODE_REPLACEMENTS) == EXPECTED_FROZEN
    for node_type, target in FROZEN_NODE_REPLACEMENTS.items():
        assert target in valid_targets, f"{node_type} 的替代块 {target} 不在 capability-block/v1 集合"


def test_frozen_flag_passthrough() -> None:
    """AC2：目录定义携带 frozen/replacedBy（node-schemas 透传同源）。"""
    frozen_def = get_node_definition("code")
    assert frozen_def is not None and frozen_def["frozen"] is True
    assert frozen_def["replacedBy"] == "tool-call"
    kept_def = get_node_definition("condition")
    assert kept_def is not None and not kept_def.get("frozen", False)
    listed = list_node_definitions()
    flagged = {d["type"] for d in listed if d.get("frozen")}
    assert flagged == EXPECTED_FROZEN


def test_all_catalog_types_classified() -> None:
    """每个节点类型必须显式归类为冻结或保留——防新类型静默夹带。"""
    known = EXPECTED_FROZEN | EXPECTED_KEPT
    unknown = set(NODE_CATALOG) - known
    assert not unknown, (
        f"未归类的节点类型：{sorted(unknown)}——按冻结登记逐类评审后归入 "
        "FROZEN_NODE_TYPES 或更新 EXPECTED_KEPT（守卫白名单）"
    )


def test_frozen_definitions_snapshot() -> None:
    """AC3★：冻结节点定义快照守卫（字段/端口定义变更 → 失败，须更新快照附理由）。"""
    canonical = {
        node_type: get_node_definition(node_type)
        for node_type in sorted(EXPECTED_FROZEN)
    }
    digest = hashlib.sha256(
        json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    snapshot = SNAPSHOT_PATH.read_text(encoding="utf-8").splitlines()[0].strip()
    assert digest == snapshot, (
        "冻结节点定义发生变化：细粒度节点已冻结废弃（停止新增能力），定义变更须"
        "附冻结登记理由并显式更新 snapshots/frozen_node_catalog_hash.txt；"
        f"当前={digest} 快照={snapshot}"
    )
