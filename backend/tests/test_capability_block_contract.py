"""能力块契约测试（V30-WP-CAP-2）——契约 schema 校验 + hash 快照守卫 + 范围守卫。

对照 AC（doc/product/v3-AgentOS-需求拆解与排期.md §2.5）：
- AC1★〔单测〕全部内置能力块声明通过 schema（0 失败）；缺必填声明（如幂等性）的块被拒；
- AC2★〔守卫〕契约 schema hash 快照：冻结字段变更未升版本号 → 测试失败；
- AC3〔守卫〕路由清单不含插件安装/卸载端点（安装期插拔，机制本体 v3.0 后立项）。
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from app.core.capability_blocks import (
    CONTRACT_VERSION,
    frozen_contract_hash,
    load_block_names,
    load_blocks,
    load_schema,
)

SNAPSHOT_PATH = Path(__file__).parent / "snapshots" / "capability_block_contract_hash.txt"

EXPECTED_V1_BLOCKS = {
    "agent-loop",
    "tool-call",
    "knowledge-recall",
    "skill",
    "human-approval",
    "wait-trigger",
}


def _validate(block: dict) -> None:
    jsonschema.Draft202012Validator.check_schema(load_schema())
    jsonschema.validate(instance=block, schema=load_schema())


def test_contract_version_is_v1() -> None:
    assert load_schema()["$id"] == CONTRACT_VERSION == "capability-block/v1"


def test_builtin_blocks_exist() -> None:
    assert set(load_block_names()) == EXPECTED_V1_BLOCKS
    assert set(load_blocks()) == EXPECTED_V1_BLOCKS


def test_all_builtin_blocks_pass_schema() -> None:
    """AC1：全部内置能力块声明通过 schema 校验（0 失败）。"""
    for block_id, manifest in load_blocks().items():
        _validate(manifest)  # 失败即 pytest 报错并指向具体块


def test_missing_required_field_rejected() -> None:
    """AC1：缺必填声明（幂等性）的块被拒。"""
    manifest = dict(load_blocks()["tool-call"])
    manifest.pop("idempotent")
    with pytest.raises(jsonschema.ValidationError, match="idempotent"):
        _validate(manifest)


def test_unknown_field_rejected() -> None:
    """冻结口径 fail-closed：未知字段拒绝（additionalProperties=false）。"""
    manifest = dict(load_blocks()["agent-loop"])
    manifest["unknown_free_field"] = "x"
    with pytest.raises(jsonschema.ValidationError):
        _validate(manifest)


def test_external_side_effects_must_be_idempotent() -> None:
    """契约 §3：external 副作用必须声明幂等（重试/续跑不重复副作用）。"""
    manifest = dict(load_blocks()["tool-call"])
    manifest["idempotent"] = False
    with pytest.raises(jsonschema.ValidationError):
        _validate(manifest)


def test_frozen_contract_hash_snapshot() -> None:
    """AC2★：冻结字段变更未走升版本流程 → 本守卫失败。

    处置：升契约版本（capability-block/v2）+ 映射表登记 + 显式更新快照附理由。
    """
    snapshot = SNAPSHOT_PATH.read_text(encoding="utf-8").splitlines()[0].strip()
    current = frozen_contract_hash()
    assert current == snapshot, (
        "capability-block 冻结契约指纹变化：冻结字段变更必须升契约版本 "
        f"（{CONTRACT_VERSION} → v2）并在映射表登记后，显式更新 "
        f"{SNAPSHOT_PATH.name} 并在提交说明附理由；当前={current} 快照={snapshot}"
    )


def test_no_plugin_install_routes() -> None:
    """AC3：路由清单不含插件安装/卸载端点（安装期插拔，非运行时热卸载）。"""
    from app.main import app

    forbidden_markers = ("capability-block", "capability_block", "plugin-install", "plugins/install")
    paths = {getattr(route, "path", "") for route in app.routes}
    hit = sorted(p for p in paths if any(marker in p for marker in forbidden_markers))
    assert not hit, f"发现禁用的插件安装/卸载端点：{hit}"


def test_schema_artifact_declares_freeze_rule() -> None:
    """schema 工件自描述冻结规则（变更必须升版本）。"""
    schema = load_schema()
    assert "冻结字段变更必须升版本" in schema.get("description", "")
    assert schema["additionalProperties"] is False
