"""通用辅助函数。"""

from __future__ import annotations

import copy
import hashlib
import time
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.nodes import create_default_node_registry
from app.core.workflow import GraphPlanner
from app.libs.logging import get_logger
from app.services import workflow_service

logger = get_logger("agent.tools.edit_workflow.helpers")


async def _load_workflow(
    session: AsyncSession | None, workflow_id: str, workspace_id: str | None
) -> dict[str, Any]:
    workflow = (
        await workflow_service.get_workflow_db(session, workflow_id, tenant_id=workspace_id)
        if session
        else workflow_service.get_workflow(workflow_id)
    )
    if not workflow:
        raise ValueError(f"工作流 {workflow_id} 不存在")
    return copy.deepcopy(workflow)


async def _persist_workflow(
    session: AsyncSession | None, workflow: dict[str, Any], workspace_id: str | None
) -> dict[str, Any]:
    """保存已完成校验和 targeted autolayout 的工具中间态。"""
    if session:
        # 与 Sim 一致：DAG/schema 是硬门禁；lint 是诊断，可跨 edit 批次修复。
        return await workflow_service.save_workflow_db(
            session, workflow, tenant_id=workspace_id, reject_lint=False
        )
    return workflow_service.save_workflow(workflow)


def _validate_node_type(node_type: str) -> dict[str, Any]:
    registry = create_default_node_registry()
    definition = registry.definition(node_type)
    if not definition or not definition.get("handlerAvailable"):
        raise ValueError(f"节点类型 {node_type} 当前不可用")
    return definition


def _node_id(workflow_id: str, node_type: str) -> str:
    ts = int(time.time() * 1000)
    nonce = uuid.uuid4().hex[:10]
    digest = hashlib.sha1(f"{workflow_id}:{node_type}:{ts}:{nonce}".encode("utf-8")).hexdigest()[:10]
    return f"{workflow_id}_{node_type}_{digest}"


def _edge_id(
    workflow_id: str,
    source: str,
    target: str,
    source_handle: str | None,
    target_handle: str | None,
) -> str:
    payload = f"{workflow_id}:{source}:{source_handle or ''}:{target}:{target_handle or ''}"
    digest = hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]
    return f"e_{digest}"


def _find_node(workflow: dict[str, Any], node_id: str) -> dict[str, Any] | None:
    for node in workflow.get("nodes", []):
        if node.get("id") == node_id:
            return node
    return None


def _normalize_start_variables_config(config: dict[str, Any]) -> dict[str, Any]:
    variables = config.get("variables")
    if not isinstance(variables, list):
        return config

    normalized_variables: list[dict[str, Any]] = []
    changed = False
    for item in variables:
        if not isinstance(item, dict):
            normalized_variables.append(item)
            continue
        next_item = dict(item)
        # LLM 生成的变量可能用 ``name``（或 Dify 风格 ``variable``）作键名，
        # 统一改写为前端/运行时使用的 ``id``，避免运行弹窗静默丢变量。
        if not str(next_item.get("id") or "").strip():
            alias = str(next_item.get("name") or next_item.get("variable") or "").strip()
            if alias:
                next_item["id"] = alias
                changed = True
        if next_item.get("type") == "select" and isinstance(next_item.get("options"), list):
            raw_options = next_item["options"]
            compact_options: list[str] = []
            for option in raw_options:
                if isinstance(option, str):
                    compact_options.append(option)
                elif isinstance(option, dict):
                    value = option.get("value")
                    label = option.get("label")
                    if isinstance(value, str) and value.strip():
                        compact_options.append(value.strip())
                    elif isinstance(label, str) and label.strip():
                        compact_options.append(label.strip())
            if compact_options and compact_options != raw_options:
                next_item["options"] = compact_options
                changed = True
        normalized_variables.append(next_item)

    if changed:
        logger.info("Normalized start variables config: aliased variable keys to id, compacted select options")
        return {**config, "variables": normalized_variables}
    return config


def _validate_workflow_definition(workflow: dict[str, Any]) -> None:
    registry = create_default_node_registry()
    planner = GraphPlanner(registry)
    planner.build_plan(workflow.get("nodes", []), workflow.get("edges", []))


def _log_skipped(skipped: list[dict[str, Any]], item: dict[str, Any]) -> None:
    """记录 skipped item（对齐 Sim types.ts logSkippedItem）。"""
    logger.warning("Skipped %s operation: %s", item.get("operationType"), item.get("reason"))
    skipped.append(item)
