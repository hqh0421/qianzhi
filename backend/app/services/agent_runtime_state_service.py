"""Agent Runtime 状态服务 - 保存/恢复 agent 执行状态。"""

import time
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.libs.logging import get_logger
from app.models.agent_runtime_state import AgentRuntimeState
from app.models.conversation import Conversation

logger = get_logger("service.agent_runtime_state")


def generate_runtime_state_id() -> str:
    """生成 runtime state ID。"""
    return f"rs_{int(time.time() * 1000)}_{uuid.uuid4().hex[:12]}"


async def save_runtime_state(
    session: AsyncSession,
    conversation_id: str,
    messages: list[dict],
    current_step: int,
    status: str = "running",
    workflow_id: str | None = None,
    user_id: str | None = None,
    tool_results: dict | None = None,
    error_message: str | None = None,
    extra: dict | None = None,
    state_id: str | None = None,
) -> dict[str, Any]:
    """保存 agent runtime 状态。

    Args:
        session: 数据库 session
        conversation_id: 会话 ID
        messages: 当前消息历史
        current_step: 当前执行到第几步
        status: 状态 (running, completed, aborted, error)
        workflow_id: 工作流 ID（可选）
        user_id: 用户 ID（可选）
        tool_results: 工具执行结果（可选，用于恢复时跳过已执行的工具）
        error_message: 错误信息（可选）
        extra: 扩展数据（可选）

    Returns:
        保存的状态信息 dict
    """
    state_id = state_id or generate_runtime_state_id()
    from app.core.agent.framework.lifecycle import active_lifecycle

    lifecycle = active_lifecycle.get()
    if lifecycle:
        extra = {**(extra or {}), "agentLifecycle": lifecycle.checkpoint()}

    state = AgentRuntimeState(
        id=state_id,
        conversation_id=conversation_id,
        workflow_id=workflow_id,
        user_id=user_id,
        status=status,
        current_step=current_step,
        messages=messages,
        tool_results=tool_results or {},
        error_message=error_message,
        extra=extra or {},
    )

    session.add(state)
    await session.flush()

    logger.info(
        "save_runtime_state: id=%s conversation=%s step=%d status=%s messages=%d",
        state_id, conversation_id, current_step, status, len(messages)
    )

    return {
        "id": state.id,
        "conversation_id": state.conversation_id,
        "workflow_id": state.workflow_id,
        "status": state.status,
        "current_step": state.current_step,
        "message_count": len(state.messages),
        "created_at": state.created_at.isoformat() if state.created_at else None,
    }


async def get_latest_runtime_state(
    session: AsyncSession,
    conversation_id: str,
    workspace_id: str | None = None,
) -> AgentRuntimeState | None:
    """获取会话的最新 runtime 状态。

    Args:
        session: 数据库 session
        conversation_id: 会话 ID

    Returns:
        最新的 runtime 状态，如果不存在返回 None
    """
    stmt = select(AgentRuntimeState).where(AgentRuntimeState.conversation_id == conversation_id)
    if workspace_id:
        stmt = stmt.join(Conversation, Conversation.id == AgentRuntimeState.conversation_id).where(
            Conversation.workspace_id == workspace_id
        )
    result = await session.execute(stmt.order_by(AgentRuntimeState.created_at.desc()).limit(1))
    state = result.scalar_one_or_none()

    if state:
        logger.info(
            "get_latest_runtime_state: found id=%s step=%d status=%s",
            state.id, state.current_step, state.status
        )
    else:
        logger.info(
            "get_latest_runtime_state: not found for conversation=%s",
            conversation_id
        )

    return state


async def get_runtime_state(
    session: AsyncSession,
    state_id: str,
    *,
    workspace_id: str | None = None,
    for_update: bool = False,
) -> AgentRuntimeState | None:
    """按状态 ID 获取运行快照，并可在审批恢复时加行锁。"""
    stmt = select(AgentRuntimeState).where(AgentRuntimeState.id == state_id)
    if workspace_id:
        stmt = stmt.join(Conversation, Conversation.id == AgentRuntimeState.conversation_id).where(
            Conversation.workspace_id == workspace_id
        )
    if for_update:
        stmt = stmt.with_for_update()
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def update_runtime_state(
    session: AsyncSession,
    state_id: str,
    messages: list[dict] | None = None,
    current_step: int | None = None,
    status: str | None = None,
    tool_results: dict | None = None,
    error_message: str | None = None,
    extra: dict | None = None,
) -> bool:
    """更新 runtime 状态。

    Args:
        session: 数据库 session
        state_id: 状态 ID
        messages: 新的消息历史（可选）
        current_step: 新的步骤（可选）
        status: 新的状态（可选）
        tool_results: 新的工具结果（可选）
        error_message: 新的错误信息（可选）

    Returns:
        是否更新成功
    """
    result = await session.execute(
        select(AgentRuntimeState).where(AgentRuntimeState.id == state_id)
    )
    state = result.scalar_one_or_none()

    if not state:
        logger.warning("update_runtime_state: state not found id=%s", state_id)
        return False

    if messages is not None:
        state.messages = messages
    if current_step is not None:
        state.current_step = current_step
    if status is not None:
        state.status = status
    if tool_results is not None:
        state.tool_results = tool_results
    if error_message is not None:
        state.error_message = error_message
    if extra is not None:
        from app.core.agent.framework.lifecycle import active_lifecycle

        lifecycle = active_lifecycle.get()
        if lifecycle:
            extra = {**extra, "agentLifecycle": lifecycle.checkpoint()}
        state.extra = extra

    await session.flush()

    logger.info(
        "update_runtime_state: id=%s step=%d status=%s messages=%d",
        state_id,
        state.current_step,
        state.status,
        len(state.messages) if state.messages else 0
    )

    return True


async def cleanup_old_states(
    session: AsyncSession,
    conversation_id: str,
    keep_count: int = 1,
) -> int:
    """清理旧的 runtime 状态，只保留最新的几个。

    Args:
        session: 数据库 session
        conversation_id: 会话 ID
        keep_count: 保留的数量

    Returns:
        删除的数量
    """
    # 获取要删除的 ID
    result = await session.execute(
        select(AgentRuntimeState.id)
        .where(AgentRuntimeState.conversation_id == conversation_id)
        .order_by(AgentRuntimeState.created_at.desc())
        .offset(keep_count)
    )
    ids_to_delete = [row[0] for row in result.all()]

    if not ids_to_delete:
        return 0

    from sqlalchemy import delete
    await session.execute(
        delete(AgentRuntimeState).where(AgentRuntimeState.id.in_(ids_to_delete))
    )
    await session.flush()

    logger.info(
        "cleanup_old_states: conversation=%s deleted=%d kept=%d",
        conversation_id, len(ids_to_delete), keep_count
    )

    return len(ids_to_delete)
