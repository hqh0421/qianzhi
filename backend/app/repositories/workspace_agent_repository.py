from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workspace_agent import WorkspaceAgent, WorkspaceAgentBinding, WorkspaceAgentRevision


class WorkspaceAgentRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def list(self, workspace_id: str) -> list[WorkspaceAgent]:
        result = await self._session.execute(
            select(WorkspaceAgent)
            .where(WorkspaceAgent.workspace_id == workspace_id)
            .order_by(WorkspaceAgent.updated_at.desc())
        )
        return list(result.scalars().all())

    async def get(self, workspace_id: str, agent_id: str) -> WorkspaceAgent | None:
        result = await self._session.execute(
            select(WorkspaceAgent).where(
                WorkspaceAgent.workspace_id == workspace_id,
                WorkspaceAgent.id == agent_id,
            )
        )
        return result.scalars().first()

    async def get_by_name(self, workspace_id: str, name: str) -> WorkspaceAgent | None:
        result = await self._session.execute(
            select(WorkspaceAgent).where(
                WorkspaceAgent.workspace_id == workspace_id,
                WorkspaceAgent.name == name,
            )
        )
        return result.scalars().first()

    async def add(self, row: WorkspaceAgent) -> WorkspaceAgent:
        self._session.add(row)
        await self._session.flush()
        return row

    async def add_revision(self, row: WorkspaceAgentRevision) -> WorkspaceAgentRevision:
        self._session.add(row)
        await self._session.flush()
        return row

    async def get_revision(self, workspace_id: str, agent_id: str, revision: int) -> WorkspaceAgentRevision | None:
        result = await self._session.execute(
            select(WorkspaceAgentRevision).where(
                WorkspaceAgentRevision.workspace_id == workspace_id,
                WorkspaceAgentRevision.agent_id == agent_id,
                WorkspaceAgentRevision.revision == revision,
            )
        )
        return result.scalars().first()

    async def list_bindings(self, workspace_id: str, enabled_only: bool = False) -> list[WorkspaceAgentBinding]:
        stmt = select(WorkspaceAgentBinding).where(WorkspaceAgentBinding.workspace_id == workspace_id)
        if enabled_only:
            stmt = stmt.where(WorkspaceAgentBinding.enabled.is_(True))
        result = await self._session.execute(stmt.order_by(WorkspaceAgentBinding.updated_at.desc()))
        return list(result.scalars().all())

    async def get_binding(self, workspace_id: str, agent_id: str) -> WorkspaceAgentBinding | None:
        result = await self._session.execute(select(WorkspaceAgentBinding).where(
            WorkspaceAgentBinding.workspace_id == workspace_id,
            WorkspaceAgentBinding.agent_id == agent_id,
        ))
        return result.scalars().first()

    async def add_binding(self, row: WorkspaceAgentBinding) -> WorkspaceAgentBinding:
        self._session.add(row)
        await self._session.flush()
        return row
