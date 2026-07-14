"""工作流检查点服务 - 保存/恢复工作流状态快照。

对齐 Sim: POST /api/copilot/checkpoints 和 POST /api/copilot/checkpoints/revert
"""

import time
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.libs.logging import get_logger
from app.models.workflow_checkpoint import WorkflowCheckpoint
from app.repositories.workflow_repository import WorkflowRepository

logger = get_logger("service.checkpoint")


def _generate_checkpoint_id() -> str:
    """生成 checkpoint ID。"""
    return f"cp_{int(time.time() * 1000)}_{id(object())}"


async def create_checkpoint(
    session: AsyncSession,
    workflow_id: str,
    conversation_id: str | None = None,
    message_id: str | None = None,
    user_id: str | None = None,
    label: str = "",
) -> dict[str, Any]:
    """创建工作流状态检查点。

    保存当前工作流的完整快照（nodes、edges、name、description），
    用于后续回滚。

    Returns:
        检查点信息 dict，包含 id、workflow_id、created_at 等
    """
    repo = WorkflowRepository(session)
    workflow = await repo.get(workflow_id)
    if not workflow:
        logger.warning("create_checkpoint: workflow not found id=%s", workflow_id)
        return {"ok": False, "error": "工作流不存在"}

    nodes = await repo.get_nodes(workflow_id)
    edges = await repo.get_edges(workflow_id)

    # 构建完整的工作流状态快照
    workflow_state = {
        "id": workflow.id,
        "name": workflow.name,
        "description": workflow.description,
        "prompt": workflow.prompt,
        "nodes": [
            {
                "id": n.id,
                "type": n.node_type,
                "title": n.title,
                "description": n.description,
                "config": n.config,
                "position": {"x": n.position_x, "y": n.position_y},
                "enabled": n.enabled,
                "outputs": n.outputs,
                "data": n.data,
            }
            for n in nodes
        ],
        "edges": [
            {
                "id": e.id,
                "source": e.source_node_id,
                "target": e.target_node_id,
                "sourceHandle": e.source_handle,
                "targetHandle": e.target_handle,
            }
            for e in edges
        ],
    }

    checkpoint_id = _generate_checkpoint_id()
    checkpoint = WorkflowCheckpoint(
        id=checkpoint_id,
        workflow_id=workflow_id,
        conversation_id=conversation_id,
        message_id=message_id,
        user_id=user_id,
        label=label or f"检查点 {workflow.name}",
        workflow_state=workflow_state,
    )
    session.add(checkpoint)
    await session.flush()

    logger.info(
        "Checkpoint created: id=%s workflow=%s conversation=%s nodes=%d edges=%d",
        checkpoint_id, workflow_id, conversation_id or "-",
        len(workflow_state["nodes"]), len(workflow_state["edges"]),
    )

    return {
        "ok": True,
        "checkpoint": {
            "id": checkpoint.id,
            "workflowId": checkpoint.workflow_id,
            "conversationId": checkpoint.conversation_id,
            "messageId": checkpoint.message_id,
            "label": checkpoint.label,
            "createdAt": checkpoint.created_at.isoformat() if checkpoint.created_at else None,
        },
    }


async def list_checkpoints(
    session: AsyncSession,
    workflow_id: str | None = None,
    conversation_id: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """列出工作流或对话的检查点。

    按创建时间倒序排列。
    """
    stmt = select(WorkflowCheckpoint).order_by(WorkflowCheckpoint.created_at.desc()).limit(limit)

    if workflow_id:
        stmt = stmt.where(WorkflowCheckpoint.workflow_id == workflow_id)
    if conversation_id:
        stmt = stmt.where(WorkflowCheckpoint.conversation_id == conversation_id)

    result = await session.execute(stmt)
    checkpoints = list(result.scalars().all())

    logger.info(
        "Checkpoints listed: workflow=%s conversation=%s count=%d",
        workflow_id or "-", conversation_id or "-", len(checkpoints),
    )

    return {
        "ok": True,
        "checkpoints": [
            {
                "id": cp.id,
                "workflowId": cp.workflow_id,
                "conversationId": cp.conversation_id,
                "messageId": cp.message_id,
                "label": cp.label,
                "createdAt": cp.created_at.isoformat() if cp.created_at else None,
            }
            for cp in checkpoints
        ],
    }


async def get_checkpoint(
    session: AsyncSession,
    checkpoint_id: str,
) -> dict[str, Any]:
    """获取单个检查点的详细信息。"""
    result = await session.execute(
        select(WorkflowCheckpoint).where(WorkflowCheckpoint.id == checkpoint_id)
    )
    checkpoint = result.scalars().first()

    if not checkpoint:
        return {"ok": False, "error": "检查点不存在"}

    return {
        "ok": True,
        "checkpoint": {
            "id": checkpoint.id,
            "workflowId": checkpoint.workflow_id,
            "conversationId": checkpoint.conversation_id,
            "messageId": checkpoint.message_id,
            "label": checkpoint.label,
            "workflowState": checkpoint.workflow_state,
            "createdAt": checkpoint.created_at.isoformat() if checkpoint.created_at else None,
        },
    }


async def revert_checkpoint(
    session: AsyncSession,
    checkpoint_id: str,
    delete_after_revert: bool = True,
) -> dict[str, Any]:
    """回滚工作流到指定检查点的状态。

    加载检查点中的 workflow_state，用 upsert_definition 覆盖当前工作流。
    对齐 Sim: 回滚成功后删除该检查点。

    Args:
        session: 数据库会话
        checkpoint_id: 检查点 ID
        delete_after_revert: 回滚成功后是否删除检查点（Sim 默认删除）

    Returns:
        操作结果 dict
    """
    # 获取检查点
    result = await session.execute(
        select(WorkflowCheckpoint).where(WorkflowCheckpoint.id == checkpoint_id)
    )
    checkpoint = result.scalars().first()

    if not checkpoint:
        return {"ok": False, "error": "检查点不存在"}

    workflow_state = checkpoint.workflow_state
    if not workflow_state:
        return {"ok": False, "error": "检查点状态为空"}

    # 使用 upsert_definition 恢复工作流状态
    repo = WorkflowRepository(session)
    await repo.upsert_definition(workflow_state)

    logger.info(
        "Checkpoint reverted: id=%s workflow=%s nodes=%d edges=%d",
        checkpoint_id, checkpoint.workflow_id,
        len(workflow_state.get("nodes", [])),
        len(workflow_state.get("edges", [])),
    )

    # 回滚成功后删除检查点（对齐 Sim 行为）
    if delete_after_revert:
        await session.execute(
            delete(WorkflowCheckpoint).where(WorkflowCheckpoint.id == checkpoint_id)
        )
        await session.flush()
        logger.info("Checkpoint deleted after revert: id=%s", checkpoint_id)

    return {
        "ok": True,
        "workflowId": checkpoint.workflow_id,
        "checkpointId": checkpoint_id,
        "revertedAt": checkpoint.created_at.isoformat() if checkpoint.created_at else None,
    }


async def delete_checkpoint(
    session: AsyncSession,
    checkpoint_id: str,
) -> dict[str, Any]:
    """删除指定检查点。"""
    result = await session.execute(
        delete(WorkflowCheckpoint).where(WorkflowCheckpoint.id == checkpoint_id)
    )
    await session.flush()

    if result.rowcount == 0:
        return {"ok": False, "error": "检查点不存在"}

    logger.info("Checkpoint deleted: id=%s", checkpoint_id)
    return {"ok": True}


async def auto_checkpoint_before_edit(
    session: AsyncSession,
    workflow_id: str,
    conversation_id: str | None = None,
    message_id: str | None = None,
) -> dict[str, Any]:
    """在工作流编辑前自动创建检查点。

    用于 copilot 编辑工作流前保存当前状态，以便回滚。

    Returns:
        检查点信息 dict
    """
    return await create_checkpoint(
        session=session,
        workflow_id=workflow_id,
        conversation_id=conversation_id,
        message_id=message_id,
        label="编辑前自动检查点",
    )
