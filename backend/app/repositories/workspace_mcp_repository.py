from __future__ import annotations

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workspace_mcp import WorkspaceMcpServer, WorkspaceMcpTool


class WorkspaceMcpRepository:
    _schema_checked = False

    def __init__(self, session: AsyncSession):
        self._session = session

    async def _ensure_schema(self) -> None:
        if WorkspaceMcpRepository._schema_checked:
            return
        await self._session.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS workspace_mcp_servers (
                    id VARCHAR(64) PRIMARY KEY,
                    workspace_id VARCHAR(64) NOT NULL,
                    name VARCHAR(128) NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    endpoint VARCHAR(1000) NOT NULL DEFAULT '',
                    headers JSONB NOT NULL DEFAULT '{}'::jsonb,
                    enabled BOOLEAN NOT NULL DEFAULT true,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        )
        await self._session.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS workspace_mcp_tools (
                    id VARCHAR(64) PRIMARY KEY,
                    server_id VARCHAR(64) NOT NULL REFERENCES workspace_mcp_servers(id) ON DELETE CASCADE,
                    workspace_id VARCHAR(64) NOT NULL,
                    name VARCHAR(128) NOT NULL,
                    title VARCHAR(200) NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    tool_name VARCHAR(128) NOT NULL DEFAULT '',
                    input_schema JSONB NOT NULL DEFAULT '{}'::jsonb,
                    config JSONB NOT NULL DEFAULT '{}'::jsonb,
                    enabled BOOLEAN NOT NULL DEFAULT true,
                    exposed BOOLEAN NOT NULL DEFAULT true,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        )
        await self._session.execute(
            text(
                """
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'uq_workspace_mcp_servers_workspace_name'
                    ) THEN
                        ALTER TABLE workspace_mcp_servers
                        ADD CONSTRAINT uq_workspace_mcp_servers_workspace_name UNIQUE (workspace_id, name);
                    END IF;
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'uq_workspace_mcp_tools_server_name'
                    ) THEN
                        ALTER TABLE workspace_mcp_tools
                        ADD CONSTRAINT uq_workspace_mcp_tools_server_name UNIQUE (server_id, name);
                    END IF;
                END $$;
                """
            )
        )
        for ddl in (
            "CREATE INDEX IF NOT EXISTS idx_workspace_mcp_servers_workspace_id ON workspace_mcp_servers(workspace_id)",
            "CREATE INDEX IF NOT EXISTS idx_workspace_mcp_servers_enabled ON workspace_mcp_servers(workspace_id, enabled)",
            "CREATE INDEX IF NOT EXISTS idx_workspace_mcp_tools_server_id ON workspace_mcp_tools(server_id)",
            "CREATE INDEX IF NOT EXISTS idx_workspace_mcp_tools_workspace_id ON workspace_mcp_tools(workspace_id)",
            "CREATE INDEX IF NOT EXISTS idx_workspace_mcp_tools_enabled ON workspace_mcp_tools(workspace_id, enabled, exposed)",
        ):
            await self._session.execute(text(ddl))
        WorkspaceMcpRepository._schema_checked = True

    async def list_servers(self, workspace_id: str, enabled_only: bool = False) -> list[WorkspaceMcpServer]:
        await self._ensure_schema()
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
        await self._ensure_schema()
        result = await self._session.execute(
            select(WorkspaceMcpServer).where(
                WorkspaceMcpServer.workspace_id == workspace_id,
                WorkspaceMcpServer.id == server_id,
            )
        )
        return result.scalars().first()

    async def upsert_server(self, payload: dict) -> WorkspaceMcpServer:
        await self._ensure_schema()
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
        await self._ensure_schema()
        result = await self._session.execute(
            delete(WorkspaceMcpServer).where(
                WorkspaceMcpServer.workspace_id == workspace_id,
                WorkspaceMcpServer.id == server_id,
            )
        )
        await self._session.flush()
        return (result.rowcount or 0) > 0

    async def list_tools(self, workspace_id: str, enabled_only: bool = False) -> list[tuple[WorkspaceMcpTool, WorkspaceMcpServer]]:
        await self._ensure_schema()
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
        await self._ensure_schema()
        result = await self._session.execute(
            select(WorkspaceMcpTool).where(
                WorkspaceMcpTool.workspace_id == workspace_id,
                WorkspaceMcpTool.id == tool_id,
            )
        )
        return result.scalars().first()

    async def upsert_tool(self, payload: dict) -> WorkspaceMcpTool:
        await self._ensure_schema()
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
        await self._ensure_schema()
        result = await self._session.execute(
            delete(WorkspaceMcpTool).where(
                WorkspaceMcpTool.workspace_id == workspace_id,
                WorkspaceMcpTool.id == tool_id,
            )
        )
        await self._session.flush()
        return (result.rowcount or 0) > 0
