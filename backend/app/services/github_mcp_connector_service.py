"""Managed adapter for GitHub's official remote MCP server."""

from __future__ import annotations

import json
from typing import Any

from app.core.agent.mcp_client import McpClient, McpError
from app.services.github_oauth_service import GitHubOAuthService
from app.services.mcp_compatibility_service import check_mcp_compatibility

GITHUB_REMOTE_MCP_ENDPOINT = "https://api.githubcopilot.com/mcp/"
GITHUB_MCP_ALLOWED_TOOLS = frozenset({"get_me", "search_repositories", "get_file_contents", "list_issues"})
GITHUB_MCP_OUTPUT_LIMIT = 30_000


class GitHubMcpConnectorService:
    """Call an allowlisted, read-only subset of the official GitHub MCP server."""

    def __init__(self, session):
        self._session = session

    async def get_me(self, *, workspace_id: str, user_id: str, connection_id: str) -> dict[str, Any]:
        return await self._call(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            tool_name="get_me",
            arguments={},
        )

    async def search_repositories(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        query: str,
        page: int = 1,
        per_page: int = 10,
    ) -> dict[str, Any]:
        query = query.strip()
        if not query:
            raise ValueError("GitHub 仓库搜索条件不能为空")
        return await self._call(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            tool_name="search_repositories",
            arguments={"query": query, "page": page, "perPage": per_page, "minimal_output": True},
        )

    async def get_file_contents(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        owner: str,
        repo: str,
        path: str,
        ref: str = "",
    ) -> dict[str, Any]:
        arguments = {
            "owner": self._required_slug(owner, "仓库 owner"),
            "repo": self._required_slug(repo, "仓库名称"),
            "path": path.strip(),
        }
        if not arguments["path"]:
            raise ValueError("GitHub 文件路径不能为空")
        if ref.strip():
            arguments["ref"] = ref.strip()
        return await self._call(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            tool_name="get_file_contents",
            arguments=arguments,
        )

    async def list_issues(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        owner: str,
        repo: str,
        state: str = "open",
        page: int = 1,
        per_page: int = 20,
    ) -> dict[str, Any]:
        if state not in {"open", "closed"}:
            raise ValueError("GitHub Issue 状态仅支持 open 或 closed")
        return await self._call(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            tool_name="list_issues",
            arguments={
                "owner": self._required_slug(owner, "仓库 owner"),
                "repo": self._required_slug(repo, "仓库名称"),
                "state": state,
                "page": page,
                "perPage": per_page,
            },
        )

    async def _call(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:
        if tool_name not in GITHUB_MCP_ALLOWED_TOOLS:
            raise ValueError("该 GitHub MCP 工具未被服务端允许")
        _, access_token = await GitHubOAuthService(self._session).get_access_token(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
        )
        headers = {
            "Authorization": f"Bearer {access_token}",
            "X-MCP-Toolsets": "context,repos,issues",
            "X-MCP-Readonly": "true",
            "X-MCP-Tools": ",".join(sorted(GITHUB_MCP_ALLOWED_TOOLS)),
        }
        client = McpClient.http(GITHUB_REMOTE_MCP_ENDPOINT, headers=headers, timeout_seconds=30.0)
        compatibility = None
        try:
            await client.connect()
            server_info = await client.initialize(
                client_name="qianzhi-github-connector",
                client_version="1.0.0",
            )
            tools = await client.list_tools()
            compatibility = check_mcp_compatibility(
                server_info,
                tools,
                {name: (name,) for name in GITHUB_MCP_ALLOWED_TOOLS},
            )
            result = await client.call_tool(compatibility.resolved_tools[tool_name], arguments)
        except McpError as exc:
            if exc.code in {401, 403}:
                raise ValueError("GitHub MCP 授权不足或已失效，请重新授权") from exc
            if exc.code == 429:
                raise ValueError("GitHub MCP 请求过于频繁，请稍后重试") from exc
            raise ValueError("GitHub MCP 服务暂时不可用") from exc
        finally:
            await client.close()
        if not result.ok:
            raise ValueError("GitHub MCP 工具返回失败")
        output = self._extract_output(result.content, result.structured_content)
        return {
            "toolName": tool_name,
            "output": output,
            "truncated": len(output) >= GITHUB_MCP_OUTPUT_LIMIT,
            "compatibility": compatibility.sanitized() if compatibility else {},
        }

    @staticmethod
    def _required_slug(value: str, label: str) -> str:
        normalized = value.strip()
        if not normalized or len(normalized) > 100:
            raise ValueError(f"{label}无效")
        return normalized

    @staticmethod
    def _extract_output(content: list[dict[str, Any]], structured: dict[str, Any]) -> str:
        chunks: list[str] = []
        for item in content:
            if item.get("type") == "text":
                chunks.append(str(item.get("text") or ""))
            elif item.get("type") == "resource":
                resource = item.get("resource")
                if isinstance(resource, dict) and isinstance(resource.get("text"), str):
                    chunks.append(resource["text"])
        if structured:
            chunks.append(json.dumps(structured, ensure_ascii=False, separators=(",", ":")))
        output = "\n".join(part for part in chunks if part).strip()
        if len(output) > GITHUB_MCP_OUTPUT_LIMIT:
            return output[:GITHUB_MCP_OUTPUT_LIMIT]
        return output
