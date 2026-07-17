from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workspace_mcp import WorkspaceMcpServer, WorkspaceMcpTool


class WorkspaceMcpRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def list_servers(self, workspace_id: str, enabled_only: bool = False) -> list[WorkspaceMcpServer]:
        stmt = (
            select(WorkspaceMcpServer)
            .where(WorkspaceMcpServer.workspace_id == workspace_id)
            .order_by(WorkspaceMcpServer.updated_at.desc())
        )
        if enabled_only:
            stmt = stmt.where(WorkspaceMcpServer.enabled.is_(True))
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_server(self, workspace_id: str, server_id: str) -> WorkspaceMcpServer | None:
        result = await self._session.execute(
            select(WorkspaceMcpServer).where(
                WorkspaceMcpServer.workspace_id == workspace_id,
                WorkspaceMcpServer.id == server_id,
            )
        )
        return result.scalars().first()

    async def upsert_server(self, payload: dict) -> WorkspaceMcpServer:
        row = None
        if payload.get("id"):
            row = await self.get_server(str(payload["workspace_id"]), str(payload["id"]))
        if row is None:
            result = await self._session.execute(
                select(WorkspaceMcpServer).where(
                    WorkspaceMcpServer.workspace_id == str(payload["workspace_id"]),
                    WorkspaceMcpServer.name == str(payload["name"]),
                )
            )
            row = result.scalars().first()
        if row:
            row.name = payload.get("name", row.name)
            row.description = payload.get("description", row.description)
            row.endpoint = payload.get("endpoint", row.endpoint)
            row.headers = payload.get("headers", row.headers)
            row.enabled = payload.get("enabled", row.enabled)
        else:
            row = WorkspaceMcpServer(**payload)
            self._session.add(row)
        await self._session.flush()
        return row

    async def delete_server(self, workspace_id: str, server_id: str) -> bool:
        result = await self._session.execute(
            delete(WorkspaceMcpServer).where(
                WorkspaceMcpServer.workspace_id == workspace_id,
                WorkspaceMcpServer.id == server_id,
            )
        )
        await self._session.flush()
        return (result.rowcount or 0) > 0

    async def list_tools(
        self, workspace_id: str, enabled_only: bool = False
    ) -> list[tuple[WorkspaceMcpTool, WorkspaceMcpServer]]:
        stmt = (
            select(WorkspaceMcpTool, WorkspaceMcpServer)
            .join(WorkspaceMcpServer, WorkspaceMcpTool.server_id == WorkspaceMcpServer.id)
            .where(WorkspaceMcpTool.workspace_id == workspace_id)
            .order_by(WorkspaceMcpServer.name.asc(), WorkspaceMcpTool.name.asc())
        )
        if enabled_only:
            stmt = stmt.where(
                WorkspaceMcpTool.enabled.is_(True),
                WorkspaceMcpTool.exposed.is_(True),
                WorkspaceMcpServer.enabled.is_(True),
            )
        result = await self._session.execute(stmt)
        return [(tool, server) for tool, server in result.all()]

    async def get_tool(self, workspace_id: str, tool_id: str) -> WorkspaceMcpTool | None:
        result = await self._session.execute(
            select(WorkspaceMcpTool).where(
                WorkspaceMcpTool.workspace_id == workspace_id,
                WorkspaceMcpTool.id == tool_id,
            )
        )
        return result.scalars().first()

    async def upsert_tool(self, payload: dict) -> WorkspaceMcpTool:
        row = None
        if payload.get("id"):
            row = await self.get_tool(str(payload["workspace_id"]), str(payload["id"]))
        if row is None:
            result = await self._session.execute(
                select(WorkspaceMcpTool).where(
                    WorkspaceMcpTool.server_id == str(payload["server_id"]),
                    WorkspaceMcpTool.name == str(payload["name"]),
                )
            )
            row = result.scalars().first()
        if row:
            row.name = payload.get("name", row.name)
            row.title = payload.get("title", row.title)
            row.description = payload.get("description", row.description)
            row.tool_name = payload.get("tool_name", row.tool_name)
            row.input_schema = payload.get("input_schema", row.input_schema)
            row.config = payload.get("config", row.config)
            row.enabled = payload.get("enabled", row.enabled)
            row.exposed = payload.get("exposed", row.exposed)
        else:
            row = WorkspaceMcpTool(**payload)
            self._session.add(row)
        await self._session.flush()
        return row

    async def delete_tool(self, workspace_id: str, tool_id: str) -> bool:
        result = await self._session.execute(
            delete(WorkspaceMcpTool).where(
                WorkspaceMcpTool.workspace_id == workspace_id,
                WorkspaceMcpTool.id == tool_id,
            )
        )
        await self._session.flush()
        return (result.rowcount or 0) > 0
