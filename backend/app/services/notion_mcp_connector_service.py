"""Managed read-only adapter for Notion's official hosted MCP server."""

from __future__ import annotations

import json
from typing import Any

from app.core.agent.mcp_client import McpClient, McpError
from app.services.mcp_compatibility_service import McpCompatibilityReport, check_mcp_compatibility
from app.services.notion_oauth_service import NOTION_MCP_ENDPOINT, NotionOAuthService

NOTION_MCP_TOOL_ALIASES = {
    "search": ("notion-search", "search"),
    "fetch": ("notion-fetch", "fetch"),
    "get_self": ("notion-get-self", "get-self", "notion-fetch", "fetch"),
}
NOTION_MCP_OUTPUT_LIMIT = 30_000


class NotionMcpConnectorService:
    def __init__(self, session):
        self._session = session

    async def get_self(self, **context) -> dict[str, Any]:
        return await self._call("get_self", {}, context)

    async def search(self, *, query: str, **context) -> dict[str, Any]:
        if not query.strip():
            raise ValueError("Notion 搜索条件不能为空")
        return await self._call("search", {"query": query.strip()}, context)

    async def fetch(self, *, entity_id: str, **context) -> dict[str, Any]:
        if not entity_id.strip():
            raise ValueError("Notion 页面、数据库或数据源 ID 不能为空")
        return await self._call("fetch", {"id": entity_id.strip()}, context)

    async def check_compatibility(self, **context) -> dict[str, object]:
        report, client = await self._open(context)
        try:
            return report.sanitized()
        finally:
            await client.close()

    async def _call(self, semantic_name: str, arguments: dict[str, Any], context: dict[str, str]):
        report, client = await self._open(context)
        tool_name = report.resolved_tools[semantic_name]
        if semantic_name == "get_self":
            arguments = {"id": "self"} if tool_name in {"notion-fetch", "fetch"} else {}
        try:
            result = await client.call_tool(tool_name, arguments)
        except McpError as exc:
            if exc.code in {401, 403}:
                raise ValueError("Notion MCP 授权不足或已失效，请重新授权") from exc
            if exc.code == 429:
                raise ValueError("Notion MCP 请求过于频繁，请稍后重试") from exc
            raise ValueError("Notion MCP 服务暂时不可用") from exc
        finally:
            await client.close()
        if not result.ok:
            raise ValueError("Notion MCP 工具返回失败")
        output = self._extract_output(result.content, result.structured_content)
        return {
            "toolName": semantic_name,
            "output": output,
            "truncated": len(output) >= NOTION_MCP_OUTPUT_LIMIT,
            "compatibility": report.sanitized(),
        }

    async def _open(self, context: dict[str, str]) -> tuple[McpCompatibilityReport, McpClient]:
        _, token = await NotionOAuthService(self._session).get_access_token(
            workspace_id=context["workspace_id"],
            user_id=context["user_id"],
            connection_id=context["connection_id"],
        )
        client = McpClient.http(NOTION_MCP_ENDPOINT, headers={"Authorization": f"Bearer {token}"}, timeout_seconds=30.0)
        try:
            await client.connect()
            info = await client.initialize(client_name="qianzhi-notion-connector", client_version="1.0.0")
            report = check_mcp_compatibility(info, await client.list_tools(), NOTION_MCP_TOOL_ALIASES)
        except Exception:
            await client.close()
            raise
        return report, client

    @staticmethod
    def _extract_output(content: list[dict[str, Any]], structured: dict[str, Any]) -> str:
        chunks = [str(item.get("text") or "") for item in content if item.get("type") == "text"]
        if structured:
            chunks.append(json.dumps(structured, ensure_ascii=False, separators=(",", ":")))
        return "\n".join(part for part in chunks if part).strip()[:NOTION_MCP_OUTPUT_LIMIT]
