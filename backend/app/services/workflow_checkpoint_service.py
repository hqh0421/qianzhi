"""工作流检查点服务：保存和恢复工作流状态快照。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.libs.logging import get_logger
from app.repositories.workflow_checkpoint_repository import WorkflowCheckpointRepository
from app.repositories.workflow_repository import WorkflowRepository

logger = get_logger("service.workflow_checkpoint")


class WorkflowCheckpointService:
    """管理工作流检查点的创建和恢复。"""

    def __init__(self, session: AsyncSession):
        self._session = session
        self._checkpoint_repo = WorkflowCheckpointRepository(session)
        self._workflow_repo = WorkflowRepository(session)

    def _build_workflow_state(
        self,
        workflow,
        nodes: list,
        edges: list,
    ) -> dict:
        """从工作流对象构建完整的状态快照。"""
        return {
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
            "tenant_id": workflow.tenant_id,
            "captured_at": datetime.now().isoformat(),
        }

    async def create_checkpoint(
        self,
        workflow_id: str,
        conversation_id: str | None = None,
        message_id: str | None = None,
        user_id: str | None = None,
        label: str = "",
        tenant_id: str | None = None,
    ) -> dict | None:
        """创建一个新的检查点。

        Args:
            workflow_id: 工作流 ID
            conversation_id: 关联的会话 ID（可选）
            message_id: 关联的消息 ID（可选）
            user_id: 用户 ID（可选）
            label: 检查点标签（可选）

        Returns:
            检查点信息字典，如果工作流不存在则返回 None
        """
        workflow = await self._workflow_repo.get(workflow_id, tenant_id=tenant_id)
        if not workflow:
            logger.warning("Cannot create checkpoint: workflow not found: %s", workflow_id)
            return None

        nodes = await self._workflow_repo.get_nodes(workflow_id)
        edges = await self._workflow_repo.get_edges(workflow_id)

        state = self._build_workflow_state(workflow, nodes, edges)

        checkpoint = await self._checkpoint_repo.create(
            workflow_id=workflow_id,
            workflow_state=state,
            conversation_id=conversation_id,
            message_id=message_id,
            user_id=user_id,
            label=label or f"Checkpoint {datetime.now().strftime('%H:%M:%S')}",
        )

        return {
            "id": checkpoint.id,
            "workflowId": checkpoint.workflow_id,
            "conversationId": checkpoint.conversation_id,
            "messageId": checkpoint.message_id,
            "label": checkpoint.label,
            "nodeCount": len(nodes),
            "edgeCount": len(edges),
            "createdAt": checkpoint.created_at.isoformat() if checkpoint.created_at else None,
        }

    async def list_checkpoints(
        self,
        conversation_id: str | None = None,
        workflow_id: str | None = None,
        limit: int = 50,
        tenant_id: str | None = None,
    ) -> list[dict]:
        """列出检查点。

        可以按 conversation_id 或 workflow_id 过滤。
        """
        if conversation_id:
            checkpoints = await self._checkpoint_repo.list_by_conversation(
                conversation_id, limit, tenant_id=tenant_id
            )
        elif workflow_id:
            checkpoints = await self._checkpoint_repo.list_by_workflow(workflow_id, limit, tenant_id=tenant_id)
        else:
            logger.warning("list_checkpoints called without conversation_id or workflow_id")
            return []

        return [
            {
                "id": ckpt.id,
                "workflowId": ckpt.workflow_id,
                "conversationId": ckpt.conversation_id,
                "messageId": ckpt.message_id,
                "label": ckpt.label,
                "createdAt": ckpt.created_at.isoformat() if ckpt.created_at else None,
            }
            for ckpt in checkpoints
        ]

    async def revert_to_checkpoint(self, checkpoint_id: str, tenant_id: str | None = None) -> dict | None:
        """恢复到指定的检查点。

        将工作流状态恢复到检查点保存的状态。

        Returns:
            恢复后的工作流信息，如果检查点不存在则返回 None
        """
        checkpoint = await self._checkpoint_repo.get(checkpoint_id, tenant_id=tenant_id)
        if not checkpoint:
            logger.warning("Cannot revert: checkpoint not found: %s", checkpoint_id)
            return None

        state = checkpoint.workflow_state
        workflow_id = checkpoint.workflow_id

        # 构建工作流字典，用于 upsert_definition
        workflow_dict = {
            "id": workflow_id,
            "name": state.get("name", "Recovered Workflow"),
            "description": state.get("description", ""),
            "prompt": state.get("prompt", ""),
            "nodes": state.get("nodes", []),
            "edges": state.get("edges", []),
        }

        # 使用 upsert_definition 更新工作流（包括 nodes 和 edges）
        workflow = await self._workflow_repo.upsert_definition(
            workflow_dict,
            tenant_id=tenant_id,
        )

        logger.info(
            "Workflow reverted to checkpoint: checkpoint=%s workflow=%s",
            checkpoint_id, workflow_id,
        )

        # 删除已使用的检查点（Sim 的行为）
        await self._checkpoint_repo.delete(checkpoint_id, tenant_id=tenant_id)

        return {
            "workflowId": workflow_id,
            "checkpointId": checkpoint_id,
            "revertedAt": datetime.now().isoformat(),
            "nodeCount": len(workflow_dict["nodes"]),
            "edgeCount": len(workflow_dict["edges"]),
        }

    async def delete_checkpoint(self, checkpoint_id: str, tenant_id: str | None = None) -> bool:
        """删除指定的检查点。"""
        return await self._checkpoint_repo.delete(checkpoint_id, tenant_id=tenant_id)
