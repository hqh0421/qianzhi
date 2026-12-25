"""FRZ-2 存量只读兼容闸门测试（V30-WP-FRZ-2 后端拒绝面）。

对照 AC（docs/product/v3-AgentOS-需求拆解与排期.md §2.4）：
- AC1〔集成〕存量含冻结节点的流程运行路径不受冻结影响——闸门只挂 save_workflow_db
  （图写路径唯一闸口），执行路径零改动；既有 test_workflow_*.py 全绿为回归证据；
- AC3★〔集成〕向流程新增冻结节点的保存请求返回 legacy_node_frozen；
  存量冻结节点实例参数编辑（同 id 保存）放行（C6 缺省口径）。
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.nodes.catalog import FROZEN_NODE_TYPES
from app.core.workflow.guardrails import WorkflowGateError
from app.services.workflow_service import _reject_new_frozen_nodes

ROOT = Path(__file__).resolve().parents[1]


def _make_repo(existing_node_rows: list[tuple[str, str]] | None) -> SimpleNamespace:
    """repo.get → None 表示新建流程；repo.get_nodes 返回 (id, type) 元组列表。"""
    row = SimpleNamespace(id="wf-1") if existing_node_rows is not None else None

    async def get(workflow_id: str, tenant_id: str | None = None):
        return row

    async def get_nodes(workflow_id: str):
        return [SimpleNamespace(id=nid, node_type=ntype) for nid, ntype in (existing_node_rows or [])]

    return SimpleNamespace(get=get, get_nodes=get_nodes)


def _incoming(nodes: list[tuple[str, str]], start_end: bool = True) -> dict:
    payload: dict = {"id": "wf-1", "nodes": [{"id": nid, "type": ntype} for nid, ntype in nodes]}
    if start_end:
        payload["nodes"] = [{"id": "n-start", "type": "start"}, *payload["nodes"], {"id": "n-end", "type": "end"}]
    return payload


async def test_new_workflow_with_frozen_node_rejected() -> None:
    """新建流程（存量不存在）含冻结节点 → legacy_node_frozen。"""
    repo = _make_repo(None)
    workflow = _incoming([("n-code", "code")])
    with pytest.raises(WorkflowGateError) as exc:
        await _reject_new_frozen_nodes(repo, "wf-1", workflow, tenant_id="ws-1")
    assert "legacy_node_frozen" in str(exc.value)
    assert "n-code(code)" in str(exc.value)


async def test_existing_frozen_node_param_edit_allowed() -> None:
    """存量冻结节点实例（同 id）参数编辑保存放行（C6 缺省口径）。"""
    repo = _make_repo([("n-start", "start"), ("n-code", "code"), ("n-end", "end")])
    workflow = _incoming([("n-code", "code")])
    # 不抛错即通过
    await _reject_new_frozen_nodes(repo, "wf-1", workflow, tenant_id="ws-1")


async def test_new_frozen_instance_in_existing_workflow_rejected() -> None:
    """存量流程新增一个冻结节点实例（新 id）→ 拒绝。"""
    repo = _make_repo([("n-start", "start"), ("n-code", "code"), ("n-end", "end")])
    workflow = _incoming([("n-code", "code"), ("n-template-2", "template")])
    with pytest.raises(WorkflowGateError) as exc:
        await _reject_new_frozen_nodes(repo, "wf-1", workflow, tenant_id="ws-1")
    assert "n-template-2(template)" in str(exc.value)
    # 存量实例不误报
    assert "n-code(code)" not in str(exc.value)


async def test_new_unfrozen_node_allowed() -> None:
    """新增保留类节点（condition）不受闸门影响。"""
    repo = _make_repo([("n-start", "start"), ("n-end", "end")])
    workflow = _incoming([("n-cond", "condition")])
    await _reject_new_frozen_nodes(repo, "wf-1", workflow, tenant_id="ws-1")


async def test_empty_nodes_noop() -> None:
    repo = _make_repo(None)
    await _reject_new_frozen_nodes(repo, "wf-1", {"id": "wf-1", "nodes": []}, tenant_id="ws-1")


def test_gate_wired_into_save_workflow_db() -> None:
    """守卫：闸门必须挂在 save_workflow_db（图写路径唯一闸口）内。"""
    source = (ROOT / "app" / "services" / "workflow_service.py").read_text(encoding="utf-8")
    assert "_reject_new_frozen_nodes(repo" in source, "save_workflow_db 必须调用冻结节点闸门"


def test_frozen_catalog_referenced() -> None:
    """守卫：闸门依据 catalog 的 FROZEN_NODE_TYPES（单一冻结事实源）。"""
    source = (ROOT / "app" / "services" / "workflow_service.py").read_text(encoding="utf-8")
    assert "FROZEN_NODE_TYPES" in source
    assert FROZEN_NODE_TYPES, "冻结集合不得为空"
