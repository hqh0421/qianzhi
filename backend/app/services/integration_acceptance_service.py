"""Read-only acceptance checks for real integration tenants."""

from __future__ import annotations

from datetime import UTC, datetime

from app.core.agent.tools.registry import AgentToolRegistry
from app.repositories.integration_oauth_repository import IntegrationOAuthRepository
from app.services.github_mcp_connector_service import GitHubMcpConnectorService
from app.services.github_oauth_service import GITHUB_OAUTH_SCOPES, GitHubOAuthService
from app.services.gmail_connector_service import GmailConnectorService
from app.services.google_calendar_connector_service import GoogleCalendarConnectorService
from app.services.integration_action_binding_service import (
    GITHUB_GET_FILE_CONTENTS_ACTION,
    GITHUB_GET_ME_ACTION,
    GITHUB_LIST_ISSUES_ACTION,
    GITHUB_SEARCH_REPOSITORIES_ACTION,
    IntegrationActionBindingService,
)
from app.services.integration_oauth_service import (
    GMAIL_READONLY_SCOPE,
    GOOGLE_CALENDAR_SCOPES,
    OUTLOOK_REQUIRED_SCOPES,
    IntegrationOAuthService,
)
from app.services.integration_workspace_connection_service import IntegrationWorkspaceConnectionService
from app.services.notion_mcp_connector_service import NotionMcpConnectorService
from app.services.notion_oauth_service import NotionOAuthService
from app.services.outlook_connector_service import OutlookConnectorService


class IntegrationAcceptanceService:
    """Run provider checks without sending, creating, or updating provider data."""

    def __init__(self, session):
        self._session = session
        self._repo = IntegrationOAuthRepository(session)

    async def run(
        self,
        *,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
        probe_config: dict[str, object] | None = None,
    ) -> dict:
        probe_config = probe_config or {}
        connection = await self._repo.get_connection_for_user(workspace_id, actor_user_id, connection_id)
        if connection is None:
            raise ValueError("集成连接不存在或无权访问")

        checked_at = datetime.now(UTC)
        checks = [
            {
                "id": "connection_active",
                "label": "连接状态",
                "status": "passed" if connection.status == "active" else "failed",
                "message": "连接状态正常" if connection.status == "active" else "连接需要重新授权",
            },
            {
                "id": "write_operations_not_executed",
                "label": "写操作保护",
                "status": "passed",
                "message": "本次验收未发送消息、未写入邮件、日程、表格或待办",
            },
        ]

        if connection.status != "active":
            return self._result(connection, checked_at, checks)

        try:
            if connection.provider == "gmail":
                checks.extend(await self._check_gmail(workspace_id, actor_user_id, connection_id))
            elif connection.provider == "google-calendar":
                checks.extend(await self._check_google_calendar(workspace_id, actor_user_id, connection_id))
            elif connection.provider == "outlook":
                checks.extend(await self._check_outlook(workspace_id, actor_user_id, connection_id))
            elif connection.provider == "github":
                checks.extend(
                    await self._check_github(
                        workspace_id,
                        actor_user_id,
                        connection_id,
                        probe_config,
                    )
                )
            elif connection.provider == "notion":
                checks.extend(await self._check_notion(workspace_id, actor_user_id, connection_id))
            elif connection.provider in {"feishu", "dingtalk"}:
                checks.extend(
                    await self._check_workspace_app(workspace_id, actor_user_id, connection_id, connection.provider)
                )
            else:
                raise ValueError("暂不支持该集成的租户验收")
            connection.last_verified_at = checked_at
        except ValueError as exc:
            checks.append(
                {
                    "id": "provider_probe",
                    "label": "服务端探针",
                    "status": "failed",
                    "message": str(exc),
                }
            )
        return self._result(connection, checked_at, checks)

    async def _check_gmail(self, workspace_id: str, actor_user_id: str, connection_id: str) -> list[dict]:
        connection, access_token = await IntegrationOAuthService(self._session).get_gmail_access_token(
            workspace_id=workspace_id,
            user_id=actor_user_id,
            connection_id=connection_id,
        )
        missing = [GMAIL_READONLY_SCOPE] if GMAIL_READONLY_SCOPE not in connection.granted_scopes else []
        checks = [
            {
                "id": "credential_available",
                "label": "Gmail 凭据",
                "status": "passed",
                "message": "服务端已取得有效访问令牌",
            },
            {
                "id": "scope_coverage",
                "label": "只读权限",
                "status": "failed" if missing else "passed",
                "message": "缺少 Gmail 只读权限，请重新授权" if missing else "已包含 Gmail 只读权限",
            },
        ]
        if missing:
            return checks
        try:
            payload = await GmailConnectorService(self._session)._request_json(access_token, "/profile", {})
        except ValueError as exc:
            checks.append(
                {
                    "id": "provider_probe",
                    "label": "Gmail 只读探针",
                    "status": "failed",
                    "message": str(exc),
                }
            )
            return checks
        if not payload.get("emailAddress"):
            checks.append(
                {
                    "id": "provider_probe",
                    "label": "Gmail 只读探针",
                    "status": "failed",
                    "message": "Gmail 只读探针返回无效账户信息",
                }
            )
            return checks
        checks.append(
            {
                "id": "provider_probe",
                "label": "Gmail 只读探针",
                "status": "passed",
                "message": "已成功读取当前 Gmail 账户概况",
            }
        )
        return checks

    async def _check_google_calendar(
        self,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
    ) -> list[dict]:
        connection, access_token = await IntegrationOAuthService(self._session).get_google_calendar_access_token(
            workspace_id=workspace_id,
            user_id=actor_user_id,
            connection_id=connection_id,
        )
        missing = [scope for scope in GOOGLE_CALENDAR_SCOPES if scope not in connection.granted_scopes]
        checks = [
            {
                "id": "credential_available",
                "label": "Google 日历凭据",
                "status": "passed",
                "message": "服务端已取得有效访问令牌",
            },
            {
                "id": "scope_coverage",
                "label": "Calendar 权限",
                "status": "failed" if missing else "passed",
                "message": "缺少 Calendar 权限，请重新授权" if missing else "已包含日程读取和事件写入权限",
            },
        ]
        if missing:
            return checks
        try:
            payload = await GoogleCalendarConnectorService(self._session)._request_json(
                access_token,
                "/calendars/primary",
                {},
            )
        except ValueError as exc:
            checks.append(
                {
                    "id": "provider_probe",
                    "label": "Calendar 只读探针",
                    "status": "failed",
                    "message": str(exc),
                }
            )
            return checks
        if not payload.get("id"):
            checks.append(
                {
                    "id": "provider_probe",
                    "label": "Calendar 只读探针",
                    "status": "failed",
                    "message": "Calendar 只读探针返回无效日历信息",
                }
            )
            return checks
        checks.append(
            {
                "id": "provider_probe",
                "label": "Calendar 只读探针",
                "status": "passed",
                "message": "已成功读取当前账号的主日历信息",
            }
        )
        return checks

    async def _check_outlook(
        self,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
    ) -> list[dict]:
        connection, access_token = await IntegrationOAuthService(self._session).get_outlook_access_token(
            workspace_id=workspace_id,
            user_id=actor_user_id,
            connection_id=connection_id,
        )
        missing = [scope for scope in OUTLOOK_REQUIRED_SCOPES if scope not in connection.granted_scopes]
        checks = [
            {
                "id": "credential_available",
                "label": "Outlook 凭据",
                "status": "passed",
                "message": "服务端已取得有效 Microsoft Graph 访问令牌",
            },
            {
                "id": "scope_coverage",
                "label": "Graph 邮件权限",
                "status": "failed" if missing else "passed",
                "message": "缺少 Outlook 邮件权限，请重新授权" if missing else "已包含读取、草稿和发送委托权限",
            },
        ]
        if missing:
            return checks
        try:
            payload = await OutlookConnectorService(self._session)._request_json(
                access_token,
                "/me/mailFolders/inbox",
                {"$select": "id,displayName,totalItemCount,unreadItemCount"},
            )
        except ValueError as exc:
            checks.append(
                {
                    "id": "provider_probe",
                    "label": "Outlook 只读探针",
                    "status": "failed",
                    "message": str(exc),
                }
            )
            return checks
        if not payload.get("id"):
            checks.append(
                {
                    "id": "provider_probe",
                    "label": "Outlook 只读探针",
                    "status": "failed",
                    "message": "Outlook 只读探针返回无效邮箱信息",
                }
            )
            return checks
        checks.append(
            {
                "id": "provider_probe",
                "label": "Outlook 只读探针",
                "status": "passed",
                "message": "已成功读取当前 Outlook 收件箱概况；未读取邮件正文",
            }
        )
        return checks

    async def _check_github(
        self,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
        probe_config: dict[str, object],
    ) -> list[dict]:
        connection, _ = await GitHubOAuthService(self._session).get_access_token(
            workspace_id=workspace_id,
            user_id=actor_user_id,
            connection_id=connection_id,
        )
        missing = [scope for scope in GITHUB_OAUTH_SCOPES if scope not in connection.granted_scopes]
        checks = [
            {
                "id": "credential_available",
                "label": "GitHub OAuth credential",
                "status": "passed",
                "message": "An encrypted GitHub OAuth access token is available to the server.",
            },
            {
                "id": "scope_coverage",
                "label": "GitHub OAuth scopes",
                "status": "failed" if missing else "passed",
                "message": (
                    "Required repo/read:user scopes are missing; authorize again."
                    if missing
                    else "Required repository and user scopes are present."
                ),
            },
        ]
        if missing:
            return checks

        owner = str(probe_config.get("repository_owner") or "").strip()
        repo = str(probe_config.get("repository_name") or "").strip()
        path = str(probe_config.get("test_file_path") or "").strip()
        query = str(probe_config.get("repository_search_query") or "").strip()
        ensure_bindings = bool(probe_config.get("ensure_action_bindings"))
        if not (owner and repo and path):
            try:
                payload = await GitHubMcpConnectorService(self._session).get_me(
                    workspace_id=workspace_id,
                    user_id=actor_user_id,
                    connection_id=connection_id,
                )
            except ValueError as exc:
                checks.append(
                    {
                        "id": "github_get_me",
                        "label": "GitHub MCP get_me",
                        "status": "failed",
                        "message": str(exc),
                    }
                )
                return checks
            checks.append(
                {
                    "id": "github_get_me",
                    "label": "GitHub MCP get_me",
                    "status": "passed" if payload.get("output") else "failed",
                    "message": "The current account probe returned a non-empty result."
                    if payload.get("output")
                    else "The current account probe returned an empty result.",
                }
            )
            checks.append(
                {
                    "id": "github_full_chain",
                    "label": "GitHub repository acceptance",
                    "status": "skipped",
                    "message": "A test repository owner, name and file path are required for the full chain.",
                }
            )
            return checks

        binding_service = IntegrationActionBindingService(self._session)
        action_ids = (
            GITHUB_GET_ME_ACTION,
            GITHUB_SEARCH_REPOSITORIES_ACTION,
            GITHUB_GET_FILE_CONTENTS_ACTION,
            GITHUB_LIST_ISSUES_ACTION,
        )
        if ensure_bindings:
            for action_id in action_ids:
                await binding_service.set_action_enabled(
                    workspace_id=workspace_id,
                    user_id=actor_user_id,
                    connection_id=connection_id,
                    action_id=action_id,
                    enabled=True,
                )

        definitions = await binding_service.build_agent_tools(workspace_id, actor_user_id)
        definitions_by_action = {
            str((definition.params or {}).get("integrationAction")): definition
            for definition in definitions
            if (definition.params or {}).get("connectionId") == connection_id
        }
        missing_bindings = [action_id for action_id in action_ids if action_id not in definitions_by_action]
        checks.append(
            {
                "id": "github_action_bindings",
                "label": "GitHub action bindings",
                "status": "failed" if missing_bindings else "passed",
                "message": "One or more required read-only action bindings are disabled."
                if missing_bindings
                else "All four read-only GitHub action bindings are enabled and exposed.",
            }
        )
        if missing_bindings:
            return checks

        registry = AgentToolRegistry()
        for definition in definitions_by_action.values():
            registry.register(definition)
        probes = (
            (GITHUB_GET_ME_ACTION, {}),
            (
                GITHUB_SEARCH_REPOSITORIES_ACTION,
                {"query": query or f"repo:{owner}/{repo}", "page": 1, "perPage": 5},
            ),
            (
                GITHUB_GET_FILE_CONTENTS_ACTION,
                {"owner": owner, "repo": repo, "path": path, "ref": ""},
            ),
            (
                GITHUB_LIST_ISSUES_ACTION,
                {"owner": owner, "repo": repo, "state": "open", "page": 1, "perPage": 5},
            ),
        )
        for action_id, payload in probes:
            definition = definitions_by_action[action_id]
            result = await registry.execute(
                definition.name,
                payload,
                self._session,
                runtime_context={"actor_user_id": actor_user_id},
            )
            checks.append(
                {
                    "id": f"action_{action_id.replace('.', '_').replace('-', '_')}",
                    "label": f"Action binding: {action_id}",
                    "status": "passed" if result.ok else "failed",
                    "message": "The read-only action completed; provider output was not retained."
                    if result.ok
                    else "The read-only action failed; provider output was not retained.",
                }
            )
        return checks

    async def _check_notion(
        self,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
    ) -> list[dict]:
        await NotionOAuthService(self._session).get_access_token(
            workspace_id=workspace_id,
            user_id=actor_user_id,
            connection_id=connection_id,
        )
        connector = NotionMcpConnectorService(self._session)
        try:
            compatibility = await connector.check_compatibility(
                workspace_id=workspace_id,
                user_id=actor_user_id,
                connection_id=connection_id,
            )
            payload = await connector.get_self(
                workspace_id=workspace_id,
                user_id=actor_user_id,
                connection_id=connection_id,
            )
        except ValueError as exc:
            return [
                {
                    "id": "notion_provider_probe",
                    "label": "Notion hosted MCP probe",
                    "status": "failed",
                    "message": str(exc),
                }
            ]
        protocol = str(compatibility.get("protocolVersion") or "")
        return [
            {
                "id": "credential_available",
                "label": "Notion Connection Token",
                "status": "passed",
                "message": "An encrypted Notion Connection Token is available to the server.",
            },
            {
                "id": "mcp_compatibility",
                "label": "Notion MCP compatibility",
                "status": "passed",
                "message": f"The upstream MCP protocol and managed tool allowlist are compatible ({protocol}).",
            },
            {
                "id": "notion_get_self",
                "label": "Notion MCP get_self",
                "status": "passed" if payload.get("output") else "failed",
                "message": "The current workspace identity probe returned a non-empty result."
                if payload.get("output")
                else "The current workspace identity probe returned an empty result.",
            },
        ]

    async def _check_workspace_app(
        self,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
        provider: str,
    ) -> list[dict]:
        await IntegrationWorkspaceConnectionService(self._session).get_access_token(
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            connection_id=connection_id,
            provider=provider,
        )
        provider_name = "飞书" if provider == "feishu" else "钉钉"
        return [
            {
                "id": "credential_available",
                "label": "企业应用凭据",
                "status": "passed",
                "message": f"{provider_name} 租户访问令牌获取成功",
            },
            {
                "id": "tenant_probe",
                "label": "租户令牌探针",
                "status": "passed",
                "message": f"{provider_name} 企业应用令牌链路正常；未调用写入接口",
            },
            {
                "id": "scope_coverage",
                "label": "企业应用授权",
                "status": "skipped",
                "message": "平台不在令牌响应中返回可比对的细粒度 Scope，需在开放平台控制台核对资源权限",
            },
        ]

    @staticmethod
    def _result(connection, checked_at: datetime, checks: list[dict]) -> dict:
        return {
            "connectionId": connection.id,
            "provider": connection.provider,
            "status": "passed" if all(item["status"] != "failed" for item in checks) else "failed",
            "checkedAt": checked_at,
            "checks": checks,
        }
