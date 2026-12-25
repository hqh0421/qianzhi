"""能力块契约资产（capability-block/v1）——V30-WP-CAP-2。

本包只承载契约资产与零依赖加载器：
- ``schema/capability-block-v1.schema.json``：冻结契约 schema（字段见
  ``docs/tech/workflow/CAPABILITY_BLOCK_CONTRACT.md`` §3，冻结字段变更必须升版本）；
- ``blocks/*.json``：初始能力块集合（v1 六块，reuse-only 实现落点见契约 §2）。

校验执行方在测试侧（``tests/test_capability_block_contract.py``，jsonschema）；
本包不做运行时插件安装/卸载（契约 §1 边界：安装期插拔，机制本体 v3.0 后独立立项）。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

_PKG_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = _PKG_DIR / "schema" / "capability-block-v1.schema.json"
BLOCKS_DIR = _PKG_DIR / "blocks"
CONTRACT_VERSION = "capability-block/v1"


def load_schema() -> dict:
    """加载冻结契约 schema。"""
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def load_block_names() -> list[str]:
    """列出全部内置能力块 id（按文件名稳定排序）。"""
    return sorted(p.stem for p in BLOCKS_DIR.glob("*.json"))


def load_blocks() -> dict[str, dict]:
    """加载全部内置能力块声明（id → manifest）。"""
    blocks: dict[str, dict] = {}
    for path in sorted(BLOCKS_DIR.glob("*.json")):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        blocks[manifest["id"]] = manifest
    return blocks


def frozen_contract_hash() -> str:
    """冻结契约指纹：schema 全文 + 全部块声明的 canonical JSON 的 sha256。

    快照守卫的基准（tests/snapshots/capability_block_contract_hash.txt）：
    指纹变化 = 冻结字段变更，必须升契约版本并显式更新快照附理由。
    """
    digest = hashlib.sha256()
    # 行尾归一化（v3.0.1 补）：Windows core.autocrlf checkout 把工作区转成
    # CRLF，原始字节哈希会把「平台检出差异」误判成「冻结字段变更」——schema
    # 全文按 LF 归一后进哈希（blocks 侧经 json.loads 归一，不受影响）。
    schema_text = SCHEMA_PATH.read_text(encoding="utf-8").replace("\r\n", "\n")
    digest.update(schema_text.encode("utf-8"))
    for path in sorted(BLOCKS_DIR.glob("*.json")):
        canonical = json.dumps(json.loads(path.read_text(encoding="utf-8")), sort_keys=True, ensure_ascii=False)
        digest.update(canonical.encode("utf-8"))
    return digest.hexdigest()


__all__ = [
    "CONTRACT_VERSION",
    "SCHEMA_PATH",
    "frozen_contract_hash",
    "load_block_names",
    "load_blocks",
    "load_schema",
]
