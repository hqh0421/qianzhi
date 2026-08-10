"""Read-only acceptance checks for real integration tenants."""

from __future__ import annotations

from datetime import UTC, datetime

from app.repositories.integration_oauth_repository import IntegrationOAuthRepository
from app.services.gmail_connector_service import GmailConnectorService
from app.services.google_calendar_connector_service import GoogleCalendarConnectorService
from app.services.integration_oauth_service import (
    GMAIL_READONLY_SCOPE,
    GOOGLE_CALENDAR_SCOPES,
    IntegrationOAuthService,
)
from app.services.integration_workspace_connection_service import IntegrationWorkspaceConnectionService


class IntegrationAcceptanceService:
    """Run provider checks without sending, creating, or updating provider data."""

    def __init__(self, session):
        self._session = session
        self._repo = IntegrationOAuthRepository(session)

    async def run(self, *, workspace_id: str, actor_user_id: str, connection_id: str) -> dict:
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
