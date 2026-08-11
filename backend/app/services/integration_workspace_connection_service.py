"""Workspace-owned application connections for enterprise SaaS providers."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx

from app.config import settings
from app.models.integration_connection import IntegrationConnection, IntegrationCredential
from app.repositories.integration_installation_repository import IntegrationInstallationRepository
from app.repositories.integration_oauth_repository import IntegrationOAuthRepository
from app.repositories.integration_provider_config_repository import IntegrationProviderConfigRepository
from app.services.integration_refresh_lock_service import with_integration_refresh_lock

FEISHU_TENANT_TOKEN_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
DINGTALK_APP_TOKEN_URL = "https://api.dingtalk.com/v1.0/oauth2/accessToken"
WORKSPACE_APP_PROVIDERS = frozenset({"feishu", "dingtalk"})
TOKEN_REFRESH_SKEW = timedelta(minutes=5)


class IntegrationWorkspaceConnectionService:
    """Own enterprise app tokens without exposing them to API clients or tools."""

    def __init__(self, session):
        self._repo = IntegrationOAuthRepository(session)
        self._installations = IntegrationInstallationRepository(session)
        self._provider_configs = IntegrationProviderConfigRepository(session)

    async def connect(
        self,
        *,
        workspace_id: str,
        provider: str,
        display_name: str,
    ) -> IntegrationConnection:
        provider = self._require_provider(provider)
        installation, provider_config = await self._require_configuration(workspace_id, provider)
        token_bundle, expires_at = await self._fetch_token(
            provider,
            provider_config.client_id,
            provider_config.client_secret,
        )
        now = datetime.now(UTC)
        connection = await self._repo.get_workspace_app_connection(workspace_id, provider)
        if connection is None:
            connection = await self._repo.create_connection(
                {
                    "id": uuid4().hex,
                    "workspace_id": workspace_id,
                    "installation_id": installation.id,
                    "owner_user_id": None,
                    "provider": provider,
                    "auth_mode": "workspace_app",
                    "display_name": display_name.strip() or self._default_display_name(provider),
                    "status": "active",
                    "granted_scopes": ["workspace_app"],
                    "expires_at": expires_at,
                    "last_verified_at": now,
                }
            )
            await self._repo.create_credential(
                {
                    "id": uuid4().hex,
                    "connection_id": connection.id,
                    "secret_payload": self._serialize_bundle(token_bundle),
                    "refresh_after": expires_at - TOKEN_REFRESH_SKEW,
                }
            )
            return connection

        credential = await self._repo.get_credential_for_update(connection.id)
        if credential is None:
            await self._repo.create_credential(
                {
                    "id": uuid4().hex,
                    "connection_id": connection.id,
                    "secret_payload": self._serialize_bundle(token_bundle),
                    "refresh_after": expires_at - TOKEN_REFRESH_SKEW,
                }
            )
        else:
            await self._repo.update_credential(
                credential,
                self._serialize_bundle(token_bundle),
                expires_at - TOKEN_REFRESH_SKEW,
            )
        connection.installation_id = installation.id
        connection.display_name = display_name.strip() or connection.display_name
        connection.status = "active"
        connection.granted_scopes = ["workspace_app"]
        connection.expires_at = expires_at
        connection.last_verified_at = now
        return connection

    async def get_access_token(
        self,
        *,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
        provider: str,
    ) -> tuple[IntegrationConnection, str]:
        provider = self._require_provider(provider)
        connection = await self._repo.get_connection_for_user(workspace_id, actor_user_id, connection_id)
        if (
            connection is None
            or connection.provider != provider
            or connection.auth_mode != "workspace_app"
            or connection.owner_user_id is not None
        ):
            raise ValueError(f"{self._provider_name(provider)} 工作区连接不存在或无权访问")
        if connection.status != "active":
            raise ValueError(f"{self._provider_name(provider)} 工作区连接需要管理员重新验证")

        credential = await self._repo.get_credential(connection.id)
        token_bundle = self._load_bundle(credential)
        expires_at = self._parse_expiry(token_bundle.get("expires_at"))
        if expires_at is None or expires_at <= datetime.now(UTC) + timedelta(seconds=60):
            connection = await self._refresh(connection, force=False)
            credential = await self._repo.get_credential(connection.id)
            token_bundle = self._load_bundle(credential)
        access_token = str(token_bundle.get("access_token") or "").strip()
        if not access_token:
            connection.status = "reauth_required"
            raise ValueError(f"{self._provider_name(provider)} 工作区连接需要管理员重新验证")
        return connection, access_token

    async def refresh(
        self,
        *,
        workspace_id: str,
        connection_id: str,
    ) -> IntegrationConnection:
        connection = await self._repo.get_connection(workspace_id, connection_id)
        if (
            connection is None
            or connection.provider not in WORKSPACE_APP_PROVIDERS
            or connection.auth_mode != "workspace_app"
            or connection.owner_user_id is not None
        ):
            raise ValueError("工作区应用连接不存在")
        return await self._refresh(connection, force=True)

    async def disconnect(
        self,
        *,
        workspace_id: str,
        connection_id: str,
    ) -> bool:
        connection = await self._repo.get_connection(workspace_id, connection_id)
        if (
            connection is None
            or connection.provider not in WORKSPACE_APP_PROVIDERS
            or connection.auth_mode != "workspace_app"
            or connection.owner_user_id is not None
        ):
            raise ValueError("工作区应用连接不存在")
        return await self._repo.delete_connection(connection.id)

    @with_integration_refresh_lock
    async def _refresh(self, connection: IntegrationConnection, *, force: bool) -> IntegrationConnection:
        credential = await self._repo.get_credential_for_update(connection.id)
        if credential is None:
            connection.status = "reauth_required"
            raise ValueError(f"{self._provider_name(connection.provider)} 工作区连接需要管理员重新验证")
        current_bundle = self._load_bundle(credential)
        current_expiry = self._parse_expiry(current_bundle.get("expires_at"))
        if not force and current_expiry is not None and current_expiry > datetime.now(UTC) + TOKEN_REFRESH_SKEW:
            return connection

        _, provider_config = await self._require_configuration(connection.workspace_id, connection.provider)
        try:
            token_bundle, expires_at = await self._fetch_token(
                connection.provider,
                provider_config.client_id,
                provider_config.client_secret,
            )
        except ValueError:
            connection.status = "reauth_required"
            connection.last_verified_at = datetime.now(UTC)
            raise
        await self._repo.update_credential(
            credential,
            self._serialize_bundle(token_bundle),
            expires_at - TOKEN_REFRESH_SKEW,
        )
        connection.status = "active"
        connection.expires_at = expires_at
        connection.last_verified_at = datetime.now(UTC)
        return connection

    async def _require_configuration(self, workspace_id: str, provider: str):
        if not settings.api_encryption_key.strip():
            raise ValueError(
                "服务端未配置 API_ENCRYPTION_KEY，不能建立企业应用连接；请在 backend/.env 配置密钥后重启后端"
            )
        installation = await self._installations.get_by_plugin(workspace_id, provider)
        if installation is None or not installation.enabled:
            raise ValueError(f"请先安装并启用 {self._provider_name(provider)} 插件")
        provider_config = await self._provider_configs.get(workspace_id, provider)
        if (
            provider_config is None
            or not provider_config.enabled
            or provider_config.authorization_mode != "workspace_app"
            or not provider_config.client_id
            or not provider_config.client_secret
        ):
            raise ValueError(f"请先完成 {self._provider_name(provider)} 企业应用配置")
        return installation, provider_config

    async def _fetch_token(
        self,
        provider: str,
        client_id: str,
        client_secret: str,
    ) -> tuple[dict[str, object], datetime]:
        if provider == "feishu":
            url = FEISHU_TENANT_TOKEN_URL
            body = {"app_id": client_id, "app_secret": client_secret}
        else:
            url = DINGTALK_APP_TOKEN_URL
            body = {"appKey": client_id, "appSecret": client_secret}
        try:
            async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
                response = await client.post(url, json=body)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ValueError(f"{self._provider_name(provider)} 应用凭据验证失败，请检查配置") from exc
        if not isinstance(payload, dict):
            raise ValueError(f"{self._provider_name(provider)} 令牌响应无效")

        if provider == "feishu":
            try:
                response_code = int(payload.get("code") or 0)
            except (TypeError, ValueError):
                response_code = -1
            if response_code != 0:
                raise ValueError("飞书应用凭据验证失败，请检查应用权限与发布状态")
            access_token = str(payload.get("tenant_access_token") or "").strip()
            expires_in = payload.get("expire")
        else:
            access_token = str(payload.get("accessToken") or "").strip()
            expires_in = payload.get("expireIn")
        if not access_token:
            raise ValueError(f"{self._provider_name(provider)} 未返回应用访问令牌")
        try:
            lifetime_seconds = max(300, int(expires_in))
        except (TypeError, ValueError):
            lifetime_seconds = 7200
        expires_at = datetime.now(UTC) + timedelta(seconds=lifetime_seconds)
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_at": expires_at.isoformat(),
        }, expires_at

    @staticmethod
    def _load_bundle(credential: IntegrationCredential | None) -> dict:
        if credential is None:
            return {}
        try:
            payload = json.loads(credential.secret_payload)
        except (TypeError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    @staticmethod
    def _serialize_bundle(payload: dict[str, object]) -> str:
        return json.dumps(payload, separators=(",", ":"))

    @staticmethod
    def _parse_expiry(value: object) -> datetime | None:
        if not isinstance(value, str) or not value:
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)

    @staticmethod
    def _require_provider(provider: str) -> str:
        normalized = provider.strip().casefold()
        if normalized not in WORKSPACE_APP_PROVIDERS:
            raise ValueError("仅飞书和钉钉支持工作区企业应用连接")
        return normalized

    @staticmethod
    def _provider_name(provider: str) -> str:
        return "飞书" if provider == "feishu" else "钉钉"

    @staticmethod
    def _default_display_name(provider: str) -> str:
        return "飞书企业应用" if provider == "feishu" else "钉钉企业应用"
