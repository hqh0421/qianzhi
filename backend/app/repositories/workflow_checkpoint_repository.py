"""Workflow Checkpoint 仓储层：管理工作流状态检查点。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.libs.logging import get_logger
from app.models.workflow import Workflow
from app.models.workflow_checkpoint import WorkflowCheckpoint

logger = get_logger("repo.workflow_checkpoint")


class WorkflowCheckpointRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def create(
        self,
        workflow_id: str,
        workflow_state: dict,
        conversation_id: str | None = None,
        message_id: str | None = None,
        user_id: str | None = None,
        label: str = "",
    ) -> WorkflowCheckpoint:
        """创建新的检查点。"""
        checkpoint_id = f"ckpt_{workflow_id}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
        checkpoint = WorkflowCheckpoint(
            id=checkpoint_id,
            workflow_id=workflow_id,
            conversation_id=conversation_id,
            message_id=message_id,
            user_id=user_id,
            label=label,
            workflow_state=workflow_state,
        )
        self._session.add(checkpoint)
        await self._session.flush()
        logger.info(
            "Checkpoint created: id=%s workflow=%s conversation=%s",
            checkpoint_id, workflow_id, conversation_id,
        )
        return checkpoint

    async def get(self, checkpoint_id: str, tenant_id: str | None = None) -> WorkflowCheckpoint | None:
        """根据 ID 获取检查点。"""
        stmt = select(WorkflowCheckpoint).where(WorkflowCheckpoint.id == checkpoint_id)
        if tenant_id:
            stmt = stmt.join(Workflow, Workflow.id == WorkflowCheckpoint.workflow_id).where(Workflow.tenant_id == tenant_id)
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def list_by_conversation(
        self,
        conversation_id: str,
        limit: int = 50,
        tenant_id: str | None = None,
    ) -> list[WorkflowCheckpoint]:
        """获取指定会话的所有检查点。"""
        stmt = select(WorkflowCheckpoint).where(WorkflowCheckpoint.conversation_id == conversation_id)
        if tenant_id:
            stmt = stmt.join(Workflow, Workflow.id == WorkflowCheckpoint.workflow_id).where(Workflow.tenant_id == tenant_id)
        result = await self._session.execute(stmt.order_by(WorkflowCheckpoint.created_at.desc()).limit(limit))
        return list(result.scalars().all())

    async def list_by_workflow(
        self,
        workflow_id: str,
        limit: int = 20,
        tenant_id: str | None = None,
    ) -> list[WorkflowCheckpoint]:
        """获取指定工作流的所有检查点。"""
        stmt = select(WorkflowCheckpoint).where(WorkflowCheckpoint.workflow_id == workflow_id)
        if tenant_id:
            stmt = stmt.join(Workflow, Workflow.id == WorkflowCheckpoint.workflow_id).where(Workflow.tenant_id == tenant_id)
        result = await self._session.execute(stmt.order_by(WorkflowCheckpoint.created_at.desc()).limit(limit))
        return list(result.scalars().all())

    async def delete(self, checkpoint_id: str, tenant_id: str | None = None) -> bool:
        """删除检查点。"""
        checkpoint = await self.get(checkpoint_id, tenant_id=tenant_id)
        if not checkpoint:
            return False
        await self._session.execute(
            delete(WorkflowCheckpoint).where(WorkflowCheckpoint.id == checkpoint_id)
        )
        await self._session.flush()
        logger.info("Checkpoint deleted: id=%s", checkpoint_id)
        return True

    async def delete_by_workflow(self, workflow_id: str) -> int:
        """删除指定工作流的所有检查点。"""
        result = await self._session.execute(
            delete(WorkflowCheckpoint).where(WorkflowCheckpoint.workflow_id == workflow_id)
        )
        await self._session.flush()
        count = result.rowcount
        if count > 0:
            logger.info("Checkpoints deleted: workflow=%s count=%d", workflow_id, count)
        return count
