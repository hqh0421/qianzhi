"""GitHub OAuth lifecycle for the managed remote GitHub MCP connector."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
from base64 import urlsafe_b64encode
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import uuid4

import httpx

from app.config import settings
from app.models.integration_connection import IntegrationConnection
from app.repositories.integration_installation_repository import IntegrationInstallationRepository
from app.repositories.integration_oauth_repository import IntegrationOAuthRepository
from app.repositories.integration_provider_config_repository import IntegrationProviderConfigRepository
from app.services.integration_catalog_service import get_catalog_item
from app.services.integration_provider_config_service import IntegrationProviderConfigService
from app.services.integration_refresh_lock_service import with_integration_refresh_lock

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_API_URL = "https://api.github.com"
GITHUB_REPO_SCOPE = "repo"
GITHUB_READ_USER_SCOPE = "read:user"
GITHUB_OAUTH_SCOPES = (GITHUB_REPO_SCOPE, GITHUB_READ_USER_SCOPE)
GITHUB_STATE_TTL = timedelta(minutes=10)


class GitHubTokenExchangeError(ValueError):
    """A safe GitHub token exchange failure."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__("GitHub 授权码交换失败")


class GitHubOAuthService:
    """Create personal GitHub OAuth connections with encrypted token storage."""

    def __init__(self, session):
        self._repo = IntegrationOAuthRepository(session)
        self._installations = IntegrationInstallationRepository(session)
        self._provider_configs = IntegrationProviderConfigRepository(session)

    @staticmethod
    def redirect_uri() -> str:
        return f"{settings.integration_oauth_callback_base_url.rstrip('/')}/api/v1/integrations/oauth/github/callback"

    @staticmethod
    def _state_hash(state: str) -> str:
        return hashlib.sha256(state.encode("utf-8")).hexdigest()

    @staticmethod
    def _pkce_challenge(code_verifier: str) -> str:
        digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
        return urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")

    async def start_authorization(self, *, workspace_id: str, user_id: str, display_name: str) -> str:
        if not settings.api_encryption_key.strip():
            raise ValueError(
                "服务端未配置 API_ENCRYPTION_KEY，不能发起 GitHub 授权；请在 backend/.env 配置密钥后重启后端"
            )
        installation = await self._installations.get_by_plugin(workspace_id, "github")
        catalog_item = get_catalog_item("github")
        if installation is None or not installation.enabled:
            raise ValueError("请先安装并启用 GitHub 插件")
        if catalog_item is None or installation.version != catalog_item.version:
            raise ValueError("请先将 GitHub 插件升级到最新版本")

        provider_config = await self._provider_configs.get(workspace_id, "github")
        client_id, client_secret = self._credentials(provider_config)
        if (
            provider_config is None
            or not provider_config.enabled
            or provider_config.authorization_mode != "user_oauth"
            or not client_id
            or not client_secret
        ):
            raise ValueError("请先由工作区管理员完成 GitHub OAuth App 配置")

        raw_state = secrets.token_urlsafe(32)
        code_verifier = secrets.token_urlsafe(64)
        now = datetime.now(UTC)
        await self._repo.create_state(
            {
                "id": uuid4().hex,
                "workspace_id": workspace_id,
                "user_id": user_id,
                "provider": "github",
                "state_hash": self._state_hash(raw_state),
                "code_verifier": code_verifier,
                "display_name": display_name.strip() or "我的 GitHub",
                "expires_at": now + GITHUB_STATE_TTL,
                "used_at": None,
            }
        )
        query = urlencode(
            {
                "client_id": client_id,
                "redirect_uri": self.redirect_uri(),
                "scope": " ".join(GITHUB_OAUTH_SCOPES),
                "state": raw_state,
                "code_challenge": self._pkce_challenge(code_verifier),
                "code_challenge_method": "S256",
                "allow_signup": "false",
            }
        )
        return f"{GITHUB_AUTHORIZE_URL}?{query}"

    async def reject_authorization(self, raw_state: str) -> None:
        await self._consume_state(raw_state)

    async def complete_authorization(self, *, code: str, raw_state: str) -> IntegrationConnection:
        state = await self._consume_state(raw_state)
        if state is None:
            raise ValueError("GitHub 授权已失效或已被使用，请重新发起连接")

        installation = await self._installations.get_by_plugin(state.workspace_id, "github")
        catalog_item = get_catalog_item("github")
        provider_config = await self._provider_configs.get(state.workspace_id, "github")
        client_id, client_secret = self._credentials(provider_config)
        if (
            installation is None
            or not installation.enabled
            or catalog_item is None
            or installation.version != catalog_item.version
            or provider_config is None
            or not provider_config.enabled
            or provider_config.authorization_mode != "user_oauth"
            or not client_id
            or not client_secret
        ):
            raise ValueError("GitHub 插件或 OAuth App 配置已变更，请重新发起连接")

        token_payload = await self._exchange_code(code, client_id, client_secret, state.code_verifier)
        access_token = str(token_payload.get("access_token") or "").strip()
        if not access_token:
            raise GitHubTokenExchangeError("missing_access_token")

        now = datetime.now(UTC)
        expires_at = self._token_expiry(token_payload, now)
        scopes = self._normalize_scopes(token_payload.get("scope")) or list(GITHUB_OAUTH_SCOPES)
        connection = await self._repo.create_connection(
            {
                "id": uuid4().hex,
                "workspace_id": state.workspace_id,
                "installation_id": installation.id,
                "owner_user_id": state.user_id,
                "provider": "github",
                "auth_mode": "user_oauth",
                "display_name": state.display_name,
                "status": "active",
                "granted_scopes": scopes,
                "expires_at": expires_at,
                "last_verified_at": now,
            }
        )
        secret_payload = {
            "access_token": access_token,
            "refresh_token": str(token_payload.get("refresh_token") or ""),
            "token_type": str(token_payload.get("token_type") or "Bearer"),
            "scope": scopes,
            "expires_at": expires_at.isoformat() if expires_at else None,
        }
        await self._repo.create_credential(
            {
                "id": uuid4().hex,
                "connection_id": connection.id,
                "secret_payload": json.dumps(secret_payload, separators=(",", ":")),
                "refresh_after": expires_at,
            }
        )
        return connection

    async def get_access_token(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
    ) -> tuple[IntegrationConnection, str]:
        connection = await self._require_connection(workspace_id, user_id, connection_id)
        if connection.status != "active":
            raise ValueError("GitHub 连接需要重新授权")

        credential = await self._repo.get_credential(connection.id)
        payload = self._decode_credential(credential)
        access_token = str(payload.get("access_token") or "").strip()
        if not access_token:
            connection.status = "reauth_required"
            raise ValueError("GitHub 访问令牌不存在，请重新授权")

        now = datetime.now(UTC)
        if connection.expires_at and connection.expires_at <= now + timedelta(minutes=2):
            refresh_token = str(payload.get("refresh_token") or "").strip()
            if not refresh_token:
                connection.status = "reauth_required"
                raise ValueError("GitHub 访问令牌已过期，请重新授权")
            connection = await self.refresh_connection(
                workspace_id=workspace_id,
                user_id=user_id,
                connection_id=connection_id,
            )
            credential = await self._repo.get_credential(connection.id)
            payload = self._decode_credential(credential)
            access_token = str(payload.get("access_token") or "").strip()
        return connection, access_token

    @with_integration_refresh_lock
    async def refresh_connection(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
    ) -> IntegrationConnection:
        connection = await self._require_connection(workspace_id, user_id, connection_id)
        credential = await self._repo.get_credential_for_update(connection.id)
        payload = self._decode_credential(credential)
        refresh_token = str(payload.get("refresh_token") or "").strip()
        if not refresh_token:
            if connection.expires_at is None:
                connection.last_verified_at = datetime.now(UTC)
                return connection
            connection.status = "reauth_required"
            raise ValueError("GitHub 连接不包含 refresh token，请重新授权")

        provider_config = await self._provider_configs.get(workspace_id, "github")
        client_id, client_secret = self._credentials(provider_config)
        refreshed = await self._refresh_token(refresh_token, client_id, client_secret)
        access_token = str(refreshed.get("access_token") or "").strip()
        if not access_token:
            connection.status = "reauth_required"
            raise GitHubTokenExchangeError("missing_access_token")

        now = datetime.now(UTC)
        expires_at = self._token_expiry(refreshed, now)
        scopes = self._normalize_scopes(refreshed.get("scope")) or list(connection.granted_scopes)
        next_payload = {
            "access_token": access_token,
            "refresh_token": str(refreshed.get("refresh_token") or refresh_token),
            "token_type": str(refreshed.get("token_type") or "Bearer"),
            "scope": scopes,
            "expires_at": expires_at.isoformat() if expires_at else None,
        }
        await self._repo.update_credential(
            credential,
            json.dumps(next_payload, separators=(",", ":")),
            expires_at,
        )
        connection.status = "active"
        connection.expires_at = expires_at
        connection.granted_scopes = scopes
        connection.last_verified_at = now
        return connection

    async def disconnect_connection(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
    ) -> bool:
        connection = await self._require_connection(workspace_id, user_id, connection_id)
        credential = await self._repo.get_credential(connection.id)
        payload = self._decode_credential(credential)
        token = str(payload.get("access_token") or "").strip()
        provider_config = await self._provider_configs.get(workspace_id, "github")
        client_id, client_secret = self._credentials(provider_config)
        if token and client_id and client_secret:
            try:
                await self._revoke_token(token, client_id, client_secret)
            except ValueError:
                pass
        return await self._repo.delete_connection(connection.id)

    async def _require_connection(
        self,
        workspace_id: str,
        user_id: str,
        connection_id: str,
    ) -> IntegrationConnection:
        connection = await self._repo.get_connection_for_user(workspace_id, user_id, connection_id)
        if connection is None or connection.provider != "github" or connection.owner_user_id != user_id:
            raise ValueError("GitHub 连接不存在或无权访问")
        return connection

    async def _consume_state(self, raw_state: str):
        if not raw_state.strip():
            return None
        state = await self._repo.consume_state(self._state_hash(raw_state), datetime.now(UTC))
        if state is None or state.provider != "github":
            return None
        return state

    @staticmethod
    def _credentials(provider_config) -> tuple[str, str]:
        if provider_config is None:
            return "", ""
        credentials = IntegrationProviderConfigService._load_credentials(provider_config, "github")
        return credentials.get("clientId", "").strip(), credentials.get("clientSecret", "").strip()

    @staticmethod
    def _decode_credential(credential) -> dict:
        if credential is None:
            return {}
        try:
            payload = json.loads(credential.secret_payload)
        except (TypeError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    @staticmethod
    def _normalize_scopes(value) -> list[str]:
        if isinstance(value, list):
            parts = [str(item).strip() for item in value]
        else:
            parts = re.split(r"[\s,]+", str(value or ""))
        return list(dict.fromkeys(part for part in parts if part))

    @staticmethod
    def _token_expiry(payload: dict, now: datetime) -> datetime | None:
        expires_in = payload.get("expires_in")
        if isinstance(expires_in, int | float) and int(expires_in) > 0:
            return now + timedelta(seconds=int(expires_in))
        return None

    async def _exchange_code(
        self,
        code: str,
        client_id: str,
        client_secret: str,
        code_verifier: str,
    ) -> dict:
        try:
            async with httpx.AsyncClient(timeout=20.0, follow_redirects=False) as client:
                response = await client.post(
                    GITHUB_TOKEN_URL,
                    headers={"Accept": "application/json"},
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "code": code,
                        "redirect_uri": self.redirect_uri(),
                        "code_verifier": code_verifier,
                    },
                )
        except httpx.RequestError as exc:
            raise GitHubTokenExchangeError("network") from exc
        return self._parse_token_response(response)

    async def _refresh_token(self, refresh_token: str, client_id: str, client_secret: str) -> dict:
        if not client_id or not client_secret:
            raise ValueError("GitHub OAuth App 配置缺失，请重新配置")
        try:
            async with httpx.AsyncClient(timeout=20.0, follow_redirects=False) as client:
                response = await client.post(
                    GITHUB_TOKEN_URL,
                    headers={"Accept": "application/json"},
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "grant_type": "refresh_token",
                        "refresh_token": refresh_token,
                    },
                )
        except httpx.RequestError as exc:
            raise GitHubTokenExchangeError("network") from exc
        return self._parse_token_response(response)

    @staticmethod
    def _parse_token_response(response: httpx.Response) -> dict:
        try:
            payload = response.json()
        except ValueError as exc:
            raise GitHubTokenExchangeError("invalid_response") from exc
        if response.status_code >= 400 or not isinstance(payload, dict) or payload.get("error"):
            reason = (
                str(payload.get("error") or f"http_{response.status_code}") if isinstance(payload, dict) else "error"
            )
            safe_reason = reason if re.fullmatch(r"[a-zA-Z0-9_\-]{1,80}", reason) else "rejected"
            raise GitHubTokenExchangeError(safe_reason)
        return payload

    @staticmethod
    async def _revoke_token(access_token: str, client_id: str, client_secret: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=20.0, follow_redirects=False) as client:
                response = await client.delete(
                    f"{GITHUB_API_URL}/applications/{client_id}/token",
                    auth=(client_id, client_secret),
                    headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
                    json={"access_token": access_token},
                )
        except httpx.RequestError as exc:
            raise ValueError("GitHub Token 撤销请求失败") from exc
        if response.status_code not in {204, 404}:
            raise ValueError("GitHub Token 撤销失败")
