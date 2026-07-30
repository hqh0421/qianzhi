"""Workflow 仓储层：持久化 workflow、nodes、edges。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.libs.logging import get_logger
from app.models.workflow import Workflow, WorkflowEdge, WorkflowNode

logger = get_logger("repo.workflow")


class WorkflowRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def list(self, tenant_id: str | None = None) -> list[Workflow]:
        stmt = (
            select(Workflow)
            .options(selectinload(Workflow.nodes), selectinload(Workflow.edges))
            .order_by(Workflow.pinned_at.desc().nullslast(), Workflow.updated_at.desc())
        )
        if tenant_id:
            stmt = stmt.where(Workflow.tenant_id == tenant_id)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get(self, workflow_id: str, tenant_id: str | None = None) -> Workflow | None:
        stmt = select(Workflow).where(Workflow.id == workflow_id)
        if tenant_id:
            stmt = stmt.where(Workflow.tenant_id == tenant_id)
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def get_nodes(self, workflow_id: str) -> list[WorkflowNode]:
        result = await self._session.execute(
            select(WorkflowNode).where(WorkflowNode.workflow_id == workflow_id).order_by(WorkflowNode.created_at.asc())
        )
        return list(result.scalars().all())

    async def get_edges(self, workflow_id: str) -> list[WorkflowEdge]:
        result = await self._session.execute(select(WorkflowEdge).where(WorkflowEdge.workflow_id == workflow_id))
        return list(result.scalars().all())

    async def delete(self, workflow_id: str, tenant_id: str | None = None) -> bool:
        """删除工作流及其关联的 nodes、edges（CASCADE 由 DB 级联删除）。"""
        row = await self.get(workflow_id, tenant_id)
        if not row:
            return False
        await self._session.delete(row)
        await self._session.flush()
        logger.info("Workflow deleted: id=%s", workflow_id)
        return True

    async def update_list_entry(
        self,
        workflow: Workflow,
        *,
        name: str | None = None,
        pinned: bool | None = None,
    ) -> Workflow:
        if name is not None:
            workflow.name = name.strip()[:200]
        if pinned is not None:
            workflow.pinned_at = datetime.now(UTC) if pinned else None
        self._session.add(workflow)
        await self._session.flush()
        await self._session.refresh(workflow)
        logger.info(
            "Workflow list entry updated: id=%s nameChanged=%s pinned=%s",
            workflow.id,
            name is not None,
            workflow.pinned_at is not None,
        )
        return workflow

    async def update_pinned(self, workflow: Workflow, pinned: bool) -> Workflow:
        return await self.update_list_entry(workflow, pinned=pinned)

    async def upsert_definition(self, workflow: dict, tenant_id: str | None = None) -> Workflow:
        # An existing ID must be resolved within the caller's workspace.  Looking
        # it up globally here would let a save request reassign another
        # workspace's workflow by reusing its ID.
        existing = await self.get(workflow["id"], tenant_id=tenant_id)
        if not existing and tenant_id:
            conflicting = await self.get(workflow["id"])
            if conflicting:
                raise ValueError("Workflow not found in current workspace")
        if existing:
            existing.name = workflow.get("name", existing.name)
            existing.description = workflow.get("description", "")
            existing.prompt = workflow.get("prompt", "")
            existing.nodes_snapshot = workflow.get("nodes", [])
            existing.edges_snapshot = workflow.get("edges", [])
            existing.settings = workflow.get("settings", existing.settings or {})
            existing.tenant_id = tenant_id
            row = existing
        else:
            row = Workflow(
                id=workflow["id"],
                name=workflow.get("name", "未命名工作流"),
                description=workflow.get("description", ""),
                prompt=workflow.get("prompt", ""),
                nodes_snapshot=workflow.get("nodes", []),
                edges_snapshot=workflow.get("edges", []),
                settings=workflow.get("settings", {}),
                tenant_id=tenant_id,
            )
            self._session.add(row)

        await self._session.flush()
        await self._replace_nodes_and_edges(workflow)
        logger.info(
            "Workflow upserted: id=%s nodes=%d edges=%d",
            workflow["id"],
            len(workflow.get("nodes", [])),
            len(workflow.get("edges", [])),
        )
        return row

    async def _replace_nodes_and_edges(self, workflow: dict) -> None:
        workflow_id = workflow["id"]
        await self._session.execute(delete(WorkflowEdge).where(WorkflowEdge.workflow_id == workflow_id))
        await self._session.execute(delete(WorkflowNode).where(WorkflowNode.workflow_id == workflow_id))
        await self._session.flush()

        # 先添加并 flush nodes，确保外键引用的节点已入库
        for node in workflow.get("nodes", []):
            position = node.get("position") or {}
            self._session.add(
                WorkflowNode(
                    id=node["id"],
                    workflow_id=workflow_id,
                    node_type=node.get("type", "llm"),
                    title=node.get("title") or node.get("name") or node.get("type", "节点"),
                    description=node.get("description", ""),
                    config=node.get("config", {}),
                    position_x=float(position.get("x", 0)),
                    position_y=float(position.get("y", 0)),
                    enabled=node.get("enabled", True),
                    outputs=node.get("outputs", {}),
                    data=node.get("data", {}),
                )
            )
        await self._session.flush()

        # nodes 已入库，再添加 edges（过滤掉引用不存在节点的边，ON CONFLICT 忽略重复）
        node_ids = {n["id"] for n in workflow.get("nodes", [])}
        for edge in workflow.get("edges", []):
            src = edge.get("source") or edge.get("sourceNodeId")
            tgt = edge.get("target") or edge.get("targetNodeId")
            if src not in node_ids or tgt not in node_ids:
                raise ValueError(
                    f"Invalid workflow edge {edge.get('id')}: source={src} or target={tgt} is not in workflow nodes"
                )
            stmt = (
                pg_insert(WorkflowEdge)
                .values(
                    id=edge["id"],
                    workflow_id=workflow_id,
                    source_node_id=src,
                    target_node_id=tgt,
                    source_handle=edge.get("sourceHandle"),
                    target_handle=edge.get("targetHandle"),
                )
                .on_conflict_do_nothing(index_elements=["id"])
            )
            await self._session.execute(stmt)
        await self._session.flush()
