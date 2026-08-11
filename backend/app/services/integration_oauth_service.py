"""OAuth flows for integrations that are authorized by an individual user."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import secrets
from base64 import urlsafe_b64encode
from datetime import UTC, datetime, timedelta
from urllib.parse import quote, urlencode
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

GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
MICROSOFT_LOGIN_BASE_URL = "https://login.microsoftonline.com"
OUTLOOK_MAIL_READ_SCOPE = "https://graph.microsoft.com/Mail.Read"
OUTLOOK_MAIL_READWRITE_SCOPE = "https://graph.microsoft.com/Mail.ReadWrite"
OUTLOOK_MAIL_SEND_SCOPE = "https://graph.microsoft.com/Mail.Send"
OUTLOOK_REQUIRED_SCOPES = (
    OUTLOOK_MAIL_READ_SCOPE,
    OUTLOOK_MAIL_READWRITE_SCOPE,
    OUTLOOK_MAIL_SEND_SCOPE,
)
OUTLOOK_OAUTH_SCOPES = ("openid", "profile", "offline_access", *OUTLOOK_REQUIRED_SCOPES)
GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_COMPOSE_SCOPE = "https://www.googleapis.com/auth/gmail.compose"
GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
GMAIL_SCOPES = (GMAIL_READONLY_SCOPE, GMAIL_COMPOSE_SCOPE, GMAIL_SEND_SCOPE)
GOOGLE_CALENDAR_READONLY_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
GOOGLE_CALENDAR_EVENTS_SCOPE = "https://www.googleapis.com/auth/calendar.events"
GOOGLE_CALENDAR_SCOPES = (GOOGLE_CALENDAR_READONLY_SCOPE, GOOGLE_CALENDAR_EVENTS_SCOPE)
OAUTH_STATE_TTL = timedelta(minutes=10)
logger = logging.getLogger(__name__)


class GmailTokenExchangeError(ValueError):
    """A token-exchange failure with a safe, user-facing reason code."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__("Gmail 授权码交换失败")


class GoogleCalendarTokenExchangeError(ValueError):
    """A Calendar token-exchange failure with a safe reason code."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__("Google 日历授权码交换失败")


class OutlookTokenExchangeError(ValueError):
    """A Microsoft token-exchange failure with a safe reason code."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__("Outlook 授权码交换失败")


class IntegrationOAuthService:
    """Create one-time OAuth states and persist encrypted credential bundles."""

    def __init__(self, session):
        self._repo = IntegrationOAuthRepository(session)
        self._installations = IntegrationInstallationRepository(session)
        self._provider_configs = IntegrationProviderConfigRepository(session)

    @staticmethod
    def gmail_redirect_uri() -> str:
        return f"{settings.integration_oauth_callback_base_url.rstrip('/')}/api/v1/integrations/oauth/gmail/callback"

    @staticmethod
    def google_calendar_redirect_uri() -> str:
        return (
            f"{settings.integration_oauth_callback_base_url.rstrip('/')}"
            "/api/v1/integrations/oauth/google-calendar/callback"
        )

    @staticmethod
    def outlook_redirect_uri() -> str:
        return f"{settings.integration_oauth_callback_base_url.rstrip('/')}/api/v1/integrations/oauth/outlook/callback"

    @staticmethod
    def _state_hash(state: str) -> str:
        return hashlib.sha256(state.encode("utf-8")).hexdigest()

    @staticmethod
    def _pkce_challenge(code_verifier: str) -> str:
        digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
        return urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")

    async def start_gmail_authorization(
        self,
        *,
        workspace_id: str,
        user_id: str,
        display_name: str,
    ) -> str:
        if not settings.api_encryption_key.strip():
            raise ValueError(
                "服务端未配置 API_ENCRYPTION_KEY，不能发起 Gmail 授权；请在 backend/.env 配置密钥后重启后端"
            )
        installation = await self._installations.get_by_plugin(workspace_id, "gmail")
        if installation is None or not installation.enabled:
            raise ValueError("请先安装并启用 Gmail 插件")
        provider_config = await self._provider_configs.get(workspace_id, "gmail")
        if (
            provider_config is None
            or not provider_config.enabled
            or provider_config.authorization_mode != "user_oauth"
            or not provider_config.client_id
            or not provider_config.client_secret
        ):
            raise ValueError("请先由工作区管理员完成 Gmail 应用配置")

        raw_state = secrets.token_urlsafe(32)
        code_verifier = secrets.token_urlsafe(64)
        now = datetime.now(UTC)
        await self._repo.create_state(
            {
                "id": uuid4().hex,
                "workspace_id": workspace_id,
                "user_id": user_id,
                "provider": "gmail",
                "state_hash": self._state_hash(raw_state),
                "code_verifier": code_verifier,
                "display_name": display_name.strip() or "我的 Gmail",
                "expires_at": now + OAUTH_STATE_TTL,
                "used_at": None,
            }
        )
        query = urlencode(
            {
                "client_id": provider_config.client_id,
                "redirect_uri": self.gmail_redirect_uri(),
                "response_type": "code",
                "scope": " ".join(GMAIL_SCOPES),
                "state": raw_state,
                "code_challenge": self._pkce_challenge(code_verifier),
                "code_challenge_method": "S256",
                "access_type": "offline",
                "include_granted_scopes": "true",
                "prompt": "select_account",
            }
        )
        return f"{GOOGLE_AUTHORIZE_URL}?{query}"

    async def reject_gmail_authorization(self, raw_state: str) -> IntegrationConnection | None:
        state = await self._consume_gmail_state(raw_state)
        if state is None:
            return None
        return None

    async def complete_gmail_authorization(self, *, code: str, raw_state: str) -> IntegrationConnection:
        state = await self._consume_gmail_state(raw_state)
        if state is None:
            raise ValueError("Gmail 授权已失效或已被使用，请重新发起连接")

        provider_config = await self._provider_configs.get(state.workspace_id, "gmail")
        installation = await self._installations.get_by_plugin(state.workspace_id, "gmail")
        if (
            provider_config is None
            or not provider_config.enabled
            or provider_config.authorization_mode != "user_oauth"
            or installation is None
            or not installation.enabled
        ):
            raise ValueError("Gmail 插件或应用配置已变更，请重新发起连接")

        token_payload = await self._exchange_gmail_code(
            code,
            provider_config.client_id,
            provider_config.client_secret,
            state.code_verifier,
        )
        access_token = str(token_payload.get("access_token") or "").strip()
        if not access_token:
            raise ValueError("Gmail 未返回访问令牌，请重新授权")
        now = datetime.now(UTC)
        expires_in = token_payload.get("expires_in")
        expires_at = now + timedelta(seconds=int(expires_in)) if isinstance(expires_in, int | float) else None
        scopes = str(token_payload.get("scope") or " ".join(GMAIL_SCOPES)).split()
        connection = await self._repo.create_connection(
            {
                "id": uuid4().hex,
                "workspace_id": state.workspace_id,
                "installation_id": installation.id,
                "owner_user_id": state.user_id,
                "provider": "gmail",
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

    async def start_google_calendar_authorization(
        self,
        *,
        workspace_id: str,
        user_id: str,
        display_name: str,
    ) -> str:
        if not settings.api_encryption_key.strip():
            raise ValueError(
                "服务端未配置 API_ENCRYPTION_KEY，不能发起 Google 日历授权；请在 backend/.env 配置密钥后重启后端"
            )
        installation = await self._installations.get_by_plugin(workspace_id, "google-calendar")
        catalog_item = get_catalog_item("google-calendar")
        if installation is None or not installation.enabled:
            raise ValueError("请先安装并启用 Google 日历插件")
        if catalog_item is None or installation.version != catalog_item.version:
            raise ValueError("请先将 Google 日历插件升级到最新版本")
        provider_config = await self._provider_configs.get(workspace_id, "google-calendar")
        credentials = (
            IntegrationProviderConfigService._load_credentials(provider_config, "google-calendar")
            if provider_config
            else {}
        )
        client_id = credentials.get("clientId", "").strip()
        client_secret = credentials.get("clientSecret", "").strip()
        if (
            provider_config is None
            or not provider_config.enabled
            or provider_config.authorization_mode != "user_oauth"
            or not client_id
            or not client_secret
        ):
            raise ValueError("请先由工作区管理员完成 Google 日历应用配置")

        raw_state = secrets.token_urlsafe(32)
        code_verifier = secrets.token_urlsafe(64)
        now = datetime.now(UTC)
        await self._repo.create_state(
            {
                "id": uuid4().hex,
                "workspace_id": workspace_id,
                "user_id": user_id,
                "provider": "google-calendar",
                "state_hash": self._state_hash(raw_state),
                "code_verifier": code_verifier,
                "display_name": display_name.strip() or "我的 Google 日历",
                "expires_at": now + OAUTH_STATE_TTL,
                "used_at": None,
            }
        )
        query = urlencode(
            {
                "client_id": client_id,
                "redirect_uri": self.google_calendar_redirect_uri(),
                "response_type": "code",
                "scope": " ".join(GOOGLE_CALENDAR_SCOPES),
                "state": raw_state,
                "code_challenge": self._pkce_challenge(code_verifier),
                "code_challenge_method": "S256",
                "access_type": "offline",
                "include_granted_scopes": "true",
                "prompt": "select_account consent",
            }
        )
        return f"{GOOGLE_AUTHORIZE_URL}?{query}"

    async def reject_google_calendar_authorization(self, raw_state: str) -> None:
        await self._consume_google_calendar_state(raw_state)

    async def complete_google_calendar_authorization(
        self,
        *,
        code: str,
        raw_state: str,
    ) -> IntegrationConnection:
        state = await self._consume_google_calendar_state(raw_state)
        if state is None:
            raise ValueError("Google 日历授权已失效或已被使用，请重新发起连接")

        provider_config = await self._provider_configs.get(state.workspace_id, "google-calendar")
        installation = await self._installations.get_by_plugin(state.workspace_id, "google-calendar")
        catalog_item = get_catalog_item("google-calendar")
        credentials = (
            IntegrationProviderConfigService._load_credentials(provider_config, "google-calendar")
            if provider_config
            else {}
        )
        client_id = credentials.get("clientId", "").strip()
        client_secret = credentials.get("clientSecret", "").strip()
        if (
            provider_config is None
            or not provider_config.enabled
            or provider_config.authorization_mode != "user_oauth"
            or installation is None
            or not installation.enabled
            or catalog_item is None
            or installation.version != catalog_item.version
            or not client_id
            or not client_secret
        ):
            raise ValueError("Google 日历插件或应用配置已变更，请重新发起连接")

        token_payload = await self._exchange_google_calendar_code(
            code,
            client_id,
            client_secret,
            state.code_verifier,
        )
        access_token = str(token_payload.get("access_token") or "").strip()
        if not access_token:
            raise ValueError("Google 日历未返回访问令牌，请重新授权")
        now = datetime.now(UTC)
        expires_in = token_payload.get("expires_in")
        expires_at = now + timedelta(seconds=int(expires_in)) if isinstance(expires_in, int | float) else None
        scopes = str(token_payload.get("scope") or " ".join(GOOGLE_CALENDAR_SCOPES)).split()
        connection = await self._repo.create_connection(
            {
                "id": uuid4().hex,
                "workspace_id": state.workspace_id,
                "installation_id": installation.id,
                "owner_user_id": state.user_id,
                "provider": "google-calendar",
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

    async def start_outlook_authorization(
        self,
        *,
        workspace_id: str,
        user_id: str,
        display_name: str,
    ) -> str:
        if not settings.api_encryption_key.strip():
            raise ValueError(
                "服务端未配置 API_ENCRYPTION_KEY，不能发起 Outlook 授权；请在 backend/.env 配置密钥后重启后端"
            )
        installation = await self._installations.get_by_plugin(workspace_id, "outlook")
        catalog_item = get_catalog_item("outlook")
        if installation is None or not installation.enabled:
            raise ValueError("请先安装并启用 Outlook 插件")
        if catalog_item is None or installation.version != catalog_item.version:
            raise ValueError("请先将 Outlook 插件升级到最新版本")
        provider_config = await self._provider_configs.get(workspace_id, "outlook")
        tenant_id, client_id, client_secret = self._outlook_credentials(provider_config)
        if (
            provider_config is None
            or not provider_config.enabled
            or provider_config.authorization_mode != "user_oauth"
            or not tenant_id
            or not client_id
            or not client_secret
        ):
            raise ValueError("请先由工作区管理员完成 Outlook 应用配置")

        raw_state = secrets.token_urlsafe(32)
        code_verifier = secrets.token_urlsafe(64)
        now = datetime.now(UTC)
        await self._repo.create_state(
            {
                "id": uuid4().hex,
                "workspace_id": workspace_id,
                "user_id": user_id,
                "provider": "outlook",
                "state_hash": self._state_hash(raw_state),
                "code_verifier": code_verifier,
                "display_name": display_name.strip() or "我的 Outlook",
                "expires_at": now + OAUTH_STATE_TTL,
                "used_at": None,
            }
        )
        query = urlencode(
            {
                "client_id": client_id,
                "redirect_uri": self.outlook_redirect_uri(),
                "response_type": "code",
                "response_mode": "query",
                "scope": " ".join(OUTLOOK_OAUTH_SCOPES),
                "state": raw_state,
                "code_challenge": self._pkce_challenge(code_verifier),
                "code_challenge_method": "S256",
                "prompt": "select_account",
            }
        )
        tenant_segment = quote(tenant_id, safe="")
        return f"{MICROSOFT_LOGIN_BASE_URL}/{tenant_segment}/oauth2/v2.0/authorize?{query}"

    async def reject_outlook_authorization(self, raw_state: str) -> None:
        await self._consume_outlook_state(raw_state)

    async def complete_outlook_authorization(
        self,
        *,
        code: str,
        raw_state: str,
    ) -> IntegrationConnection:
        state = await self._consume_outlook_state(raw_state)
        if state is None:
            raise ValueError("Outlook 授权已失效或已被使用，请重新发起连接")

        provider_config = await self._provider_configs.get(state.workspace_id, "outlook")
        installation = await self._installations.get_by_plugin(state.workspace_id, "outlook")
        catalog_item = get_catalog_item("outlook")
        tenant_id, client_id, client_secret = self._outlook_credentials(provider_config)
        if (
            provider_config is None
            or not provider_config.enabled
            or provider_config.authorization_mode != "user_oauth"
            or installation is None
            or not installation.enabled
            or catalog_item is None
            or installation.version != catalog_item.version
            or not tenant_id
            or not client_id
            or not client_secret
        ):
            raise ValueError("Outlook 插件或应用配置已变更，请重新发起连接")

        token_payload = await self._exchange_outlook_code(
            code,
            tenant_id,
            client_id,
            client_secret,
            state.code_verifier,
        )
        access_token = str(token_payload.get("access_token") or "").strip()
        if not access_token:
            raise ValueError("Outlook 未返回访问令牌，请重新授权")
        now = datetime.now(UTC)
        expires_in = token_payload.get("expires_in")
        expires_at = now + timedelta(seconds=int(expires_in)) if isinstance(expires_in, int | float) else None
        scopes = str(token_payload.get("scope") or " ".join(OUTLOOK_REQUIRED_SCOPES)).split()
        connection = await self._repo.create_connection(
            {
                "id": uuid4().hex,
                "workspace_id": state.workspace_id,
                "installation_id": installation.id,
                "owner_user_id": state.user_id,
                "provider": "outlook",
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

    async def list_user_connections(self, workspace_id: str, user_id: str) -> list[IntegrationConnection]:
        return await self._repo.list_connections_for_user(workspace_id, user_id)

    async def get_gmail_access_token(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        required_scopes: tuple[str, ...] = (),
    ) -> tuple[IntegrationConnection, str]:
        """Lease a short-lived access token to trusted server-side adapters only."""
        connection = await self._require_gmail_connection(workspace_id, user_id, connection_id)
        if connection.status != "active":
            raise ValueError("Gmail 连接需要重新授权")
        missing_scopes = [scope for scope in required_scopes if scope not in connection.granted_scopes]
        if missing_scopes:
            raise ValueError("Gmail 连接缺少该动作所需权限，请断开后重新授权")
        credential = await self._repo.get_credential(connection.id)
        if credential is None:
            await self._mark_reauth_required(connection)
            raise ValueError("Gmail 连接需要重新授权")
        try:
            token_bundle = json.loads(credential.secret_payload)
        except (TypeError, json.JSONDecodeError):
            await self._mark_reauth_required(connection)
            raise ValueError("Gmail 连接需要重新授权") from None

        expires_at = self._parse_expiry(token_bundle.get("expires_at"))
        if expires_at is not None and expires_at <= datetime.now(UTC) + timedelta(seconds=60):
            connection = await self.refresh_gmail_connection(
                workspace_id=workspace_id,
                user_id=user_id,
                connection_id=connection_id,
            )
            if connection.status != "active":
                raise ValueError("Gmail 连接需要重新授权")
            credential = await self._repo.get_credential(connection.id)
            if credential is None:
                raise ValueError("Gmail 连接需要重新授权")
            token_bundle = json.loads(credential.secret_payload)

        access_token = str(token_bundle.get("access_token") or "").strip()
        if not access_token:
            await self._mark_reauth_required(connection)
            raise ValueError("Gmail 连接需要重新授权")
        return connection, access_token

    @with_integration_refresh_lock
    async def refresh_gmail_connection(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
    ) -> IntegrationConnection:
        connection = await self._require_gmail_connection(workspace_id, user_id, connection_id)
        credential = await self._repo.get_credential(connection.id)
        if credential is None:
            return await self._mark_reauth_required(connection)
        try:
            token_bundle = json.loads(credential.secret_payload)
        except (TypeError, json.JSONDecodeError):
            return await self._mark_reauth_required(connection)
        refresh_token = str(token_bundle.get("refresh_token") or "").strip()
        if not refresh_token:
            return await self._mark_reauth_required(connection)
        provider_config = await self._provider_configs.get(workspace_id, "gmail")
        if provider_config is None or not provider_config.enabled or provider_config.authorization_mode != "user_oauth":
            raise ValueError("Gmail 应用配置不可用，无法刷新连接")

        refreshed = await self._refresh_gmail_token(
            refresh_token, provider_config.client_id, provider_config.client_secret
        )
        if refreshed is None:
            return await self._mark_reauth_required(connection)
        access_token = str(refreshed.get("access_token") or "").strip()
        if not access_token:
            raise ValueError("Gmail 刷新响应无效")
        now = datetime.now(UTC)
        expires_in = refreshed.get("expires_in")
        expires_at = now + timedelta(seconds=int(expires_in)) if isinstance(expires_in, int | float) else None
        scopes = str(refreshed.get("scope") or " ".join(connection.granted_scopes)).split()
        updated_bundle = {
            "access_token": access_token,
            "refresh_token": str(refreshed.get("refresh_token") or refresh_token),
            "token_type": str(refreshed.get("token_type") or token_bundle.get("token_type") or "Bearer"),
            "scope": scopes,
            "expires_at": expires_at.isoformat() if expires_at else None,
        }
        await self._repo.update_credential(
            credential,
            json.dumps(updated_bundle, separators=(",", ":")),
            expires_at,
        )
        connection.status = "active"
        connection.granted_scopes = scopes
        connection.expires_at = expires_at
        connection.last_verified_at = now
        return connection

    async def disconnect_gmail_connection(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
    ) -> bool:
        connection = await self._require_gmail_connection(workspace_id, user_id, connection_id)
        credential = await self._repo.get_credential(connection.id)
        if credential is not None:
            try:
                token_bundle = json.loads(credential.secret_payload)
            except (TypeError, json.JSONDecodeError):
                token_bundle = {}
            revoke_token = str(token_bundle.get("refresh_token") or token_bundle.get("access_token") or "").strip()
            if revoke_token:
                await self._revoke_gmail_token(revoke_token)
        return await self._repo.delete_connection(connection.id)

    async def get_google_calendar_access_token(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        required_scopes: tuple[str, ...] = (),
    ) -> tuple[IntegrationConnection, str]:
        """Lease a Calendar access token to trusted server-side adapters only."""
        connection = await self._require_google_calendar_connection(workspace_id, user_id, connection_id)
        if connection.status != "active":
            raise ValueError("Google 日历连接需要重新授权")
        missing_scopes = [scope for scope in required_scopes if scope not in connection.granted_scopes]
        if missing_scopes:
            raise ValueError("Google 日历连接缺少该动作所需权限，请断开后重新授权")
        credential = await self._repo.get_credential(connection.id)
        if credential is None:
            await self._mark_reauth_required(connection)
            raise ValueError("Google 日历连接需要重新授权")
        try:
            token_bundle = json.loads(credential.secret_payload)
        except (TypeError, json.JSONDecodeError):
            await self._mark_reauth_required(connection)
            raise ValueError("Google 日历连接需要重新授权") from None

        expires_at = self._parse_expiry(token_bundle.get("expires_at"))
        if expires_at is not None and expires_at <= datetime.now(UTC) + timedelta(seconds=60):
            connection = await self.refresh_google_calendar_connection(
                workspace_id=workspace_id,
                user_id=user_id,
                connection_id=connection_id,
            )
            if connection.status != "active":
                raise ValueError("Google 日历连接需要重新授权")
            credential = await self._repo.get_credential(connection.id)
            if credential is None:
                raise ValueError("Google 日历连接需要重新授权")
            token_bundle = json.loads(credential.secret_payload)

        access_token = str(token_bundle.get("access_token") or "").strip()
        if not access_token:
            await self._mark_reauth_required(connection)
            raise ValueError("Google 日历连接需要重新授权")
        return connection, access_token

    @with_integration_refresh_lock
    async def refresh_google_calendar_connection(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
    ) -> IntegrationConnection:
        connection = await self._require_google_calendar_connection(workspace_id, user_id, connection_id)
        credential = await self._repo.get_credential(connection.id)
        if credential is None:
            return await self._mark_reauth_required(connection)
        try:
            token_bundle = json.loads(credential.secret_payload)
        except (TypeError, json.JSONDecodeError):
            return await self._mark_reauth_required(connection)
        refresh_token = str(token_bundle.get("refresh_token") or "").strip()
        if not refresh_token:
            return await self._mark_reauth_required(connection)

        provider_config = await self._provider_configs.get(workspace_id, "google-calendar")
        credentials = (
            IntegrationProviderConfigService._load_credentials(provider_config, "google-calendar")
            if provider_config
            else {}
        )
        client_id = credentials.get("clientId", "").strip()
        client_secret = credentials.get("clientSecret", "").strip()
        if (
            provider_config is None
            or not provider_config.enabled
            or provider_config.authorization_mode != "user_oauth"
            or not client_id
            or not client_secret
        ):
            raise ValueError("Google 日历应用配置不可用，无法刷新连接")

        refreshed = await self._refresh_google_calendar_token(refresh_token, client_id, client_secret)
        if refreshed is None:
            return await self._mark_reauth_required(connection)
        access_token = str(refreshed.get("access_token") or "").strip()
        if not access_token:
            raise ValueError("Google 日历刷新响应无效")
        now = datetime.now(UTC)
        expires_in = refreshed.get("expires_in")
        expires_at = now + timedelta(seconds=int(expires_in)) if isinstance(expires_in, int | float) else None
        scopes = str(refreshed.get("scope") or " ".join(connection.granted_scopes)).split()
        updated_bundle = {
            "access_token": access_token,
            "refresh_token": str(refreshed.get("refresh_token") or refresh_token),
            "token_type": str(refreshed.get("token_type") or token_bundle.get("token_type") or "Bearer"),
            "scope": scopes,
            "expires_at": expires_at.isoformat() if expires_at else None,
        }
        await self._repo.update_credential(
            credential,
            json.dumps(updated_bundle, separators=(",", ":")),
            expires_at,
        )
        connection.status = "active"
        connection.granted_scopes = scopes
        connection.expires_at = expires_at
        connection.last_verified_at = now
        return connection

    async def disconnect_google_calendar_connection(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
    ) -> bool:
        connection = await self._require_google_calendar_connection(workspace_id, user_id, connection_id)
        credential = await self._repo.get_credential(connection.id)
        if credential is not None:
            try:
                token_bundle = json.loads(credential.secret_payload)
            except (TypeError, json.JSONDecodeError):
                token_bundle = {}
            revoke_token = str(token_bundle.get("refresh_token") or token_bundle.get("access_token") or "").strip()
            if revoke_token:
                await self._revoke_google_calendar_token(revoke_token)
        return await self._repo.delete_connection(connection.id)

    async def get_outlook_access_token(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        required_scopes: tuple[str, ...] = (),
    ) -> tuple[IntegrationConnection, str]:
        """Lease an Outlook access token to trusted server-side adapters only."""
        connection = await self._require_outlook_connection(workspace_id, user_id, connection_id)
        if connection.status != "active":
            raise ValueError("Outlook 连接需要重新授权")
        missing_scopes = [scope for scope in required_scopes if scope not in connection.granted_scopes]
        if missing_scopes:
            raise ValueError("Outlook 连接缺少该动作所需权限，请断开后重新授权")
        credential = await self._repo.get_credential(connection.id)
        if credential is None:
            await self._mark_reauth_required(connection)
            raise ValueError("Outlook 连接需要重新授权")
        try:
            token_bundle = json.loads(credential.secret_payload)
        except (TypeError, json.JSONDecodeError):
            await self._mark_reauth_required(connection)
            raise ValueError("Outlook 连接需要重新授权") from None

        expires_at = self._parse_expiry(token_bundle.get("expires_at"))
        if expires_at is not None and expires_at <= datetime.now(UTC) + timedelta(seconds=60):
            connection = await self.refresh_outlook_connection(
                workspace_id=workspace_id,
                user_id=user_id,
                connection_id=connection_id,
            )
            if connection.status != "active":
                raise ValueError("Outlook 连接需要重新授权")
            credential = await self._repo.get_credential(connection.id)
            if credential is None:
                raise ValueError("Outlook 连接需要重新授权")
            token_bundle = json.loads(credential.secret_payload)

        access_token = str(token_bundle.get("access_token") or "").strip()
        if not access_token:
            await self._mark_reauth_required(connection)
            raise ValueError("Outlook 连接需要重新授权")
        return connection, access_token

    @with_integration_refresh_lock
    async def refresh_outlook_connection(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
    ) -> IntegrationConnection:
        connection = await self._require_outlook_connection(workspace_id, user_id, connection_id)
        credential = await self._repo.get_credential(connection.id)
        if credential is None:
            return await self._mark_reauth_required(connection)
        try:
            token_bundle = json.loads(credential.secret_payload)
        except (TypeError, json.JSONDecodeError):
            return await self._mark_reauth_required(connection)
        refresh_token = str(token_bundle.get("refresh_token") or "").strip()
        if not refresh_token:
            return await self._mark_reauth_required(connection)

        provider_config = await self._provider_configs.get(workspace_id, "outlook")
        tenant_id, client_id, client_secret = self._outlook_credentials(provider_config)
        if (
            provider_config is None
            or not provider_config.enabled
            or provider_config.authorization_mode != "user_oauth"
            or not tenant_id
            or not client_id
            or not client_secret
        ):
            raise ValueError("Outlook 应用配置不可用，无法刷新连接")

        refreshed = await self._refresh_outlook_token(refresh_token, tenant_id, client_id, client_secret)
        if refreshed is None:
            return await self._mark_reauth_required(connection)
        access_token = str(refreshed.get("access_token") or "").strip()
        if not access_token:
            raise ValueError("Outlook 刷新响应无效")
        now = datetime.now(UTC)
        expires_in = refreshed.get("expires_in")
        expires_at = now + timedelta(seconds=int(expires_in)) if isinstance(expires_in, int | float) else None
        scopes = str(refreshed.get("scope") or " ".join(connection.granted_scopes)).split()
        updated_bundle = {
            "access_token": access_token,
            "refresh_token": str(refreshed.get("refresh_token") or refresh_token),
            "token_type": str(refreshed.get("token_type") or token_bundle.get("token_type") or "Bearer"),
            "scope": scopes,
            "expires_at": expires_at.isoformat() if expires_at else None,
        }
        await self._repo.update_credential(
            credential,
            json.dumps(updated_bundle, separators=(",", ":")),
            expires_at,
        )
        connection.status = "active"
        connection.granted_scopes = scopes
        connection.expires_at = expires_at
        connection.last_verified_at = now
        return connection

    async def disconnect_outlook_connection(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
    ) -> bool:
        connection = await self._require_outlook_connection(workspace_id, user_id, connection_id)
        # Microsoft does not expose an application-scoped single-token revocation endpoint.
        # Delete the encrypted local token bundle; tenant/user policy may revoke all sessions separately.
        return await self._repo.delete_connection(connection.id)

    async def _require_outlook_connection(
        self,
        workspace_id: str,
        user_id: str,
        connection_id: str,
    ) -> IntegrationConnection:
        connection = await self._repo.get_connection_for_user(workspace_id, user_id, connection_id)
        if connection is None or connection.provider != "outlook":
            raise ValueError("Outlook 连接不存在或无权访问")
        return connection

    async def _require_google_calendar_connection(
        self,
        workspace_id: str,
        user_id: str,
        connection_id: str,
    ) -> IntegrationConnection:
        connection = await self._repo.get_connection_for_user(workspace_id, user_id, connection_id)
        if connection is None or connection.provider != "google-calendar":
            raise ValueError("Google 日历连接不存在或无权访问")
        return connection

    async def _require_gmail_connection(
        self, workspace_id: str, user_id: str, connection_id: str
    ) -> IntegrationConnection:
        connection = await self._repo.get_connection_for_user(workspace_id, user_id, connection_id)
        if connection is None or connection.provider != "gmail":
            raise ValueError("Gmail 连接不存在或无权访问")
        return connection

    async def _mark_reauth_required(self, connection: IntegrationConnection) -> IntegrationConnection:
        connection.status = "reauth_required"
        connection.last_verified_at = datetime.now(UTC)
        return connection

    @staticmethod
    def _parse_expiry(value: object) -> datetime | None:
        if not isinstance(value, str) or not value:
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)

    async def _consume_gmail_state(self, raw_state: str):
        if not raw_state or len(raw_state) > 512:
            return None
        state = await self._repo.consume_state(self._state_hash(raw_state), datetime.now(UTC))
        if state is None or state.provider != "gmail":
            return None
        return state

    async def _consume_google_calendar_state(self, raw_state: str):
        if not raw_state or len(raw_state) > 512:
            return None
        state = await self._repo.consume_state(self._state_hash(raw_state), datetime.now(UTC))
        if state is None or state.provider != "google-calendar":
            return None
        return state

    async def _consume_outlook_state(self, raw_state: str):
        if not raw_state or len(raw_state) > 512:
            return None
        state = await self._repo.consume_state(self._state_hash(raw_state), datetime.now(UTC))
        if state is None or state.provider != "outlook":
            return None
        return state

    @staticmethod
    def _outlook_credentials(provider_config) -> tuple[str, str, str]:
        if provider_config is None:
            return "", "", ""
        credentials = IntegrationProviderConfigService._load_credentials(provider_config, "outlook")
        tenant_id = credentials.get("tenantId", "").strip()
        client_id = credentials.get("clientId", "").strip()
        client_secret = credentials.get("clientSecret", "").strip()
        if tenant_id and (len(tenant_id) > 255 or ".." in tenant_id or not re.fullmatch(r"[A-Za-z0-9.-]+", tenant_id)):
            raise ValueError("Outlook Tenant ID 格式无效")
        return tenant_id, client_id, client_secret

    async def _exchange_outlook_code(
        self,
        code: str,
        tenant_id: str,
        client_id: str,
        client_secret: str,
        code_verifier: str,
    ) -> dict:
        if not code.strip():
            raise ValueError("Outlook 未返回授权码")
        token_url = f"{MICROSOFT_LOGIN_BASE_URL}/{quote(tenant_id, safe='')}/oauth2/v2.0/token"
        try:
            async with httpx.AsyncClient(
                timeout=15,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.post(
                    token_url,
                    data={
                        "code": code,
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "code_verifier": code_verifier,
                        "redirect_uri": self.outlook_redirect_uri(),
                        "grant_type": "authorization_code",
                        "scope": " ".join(OUTLOOK_OAUTH_SCOPES),
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPStatusError as exc:
            error_code = ""
            try:
                error_payload = exc.response.json()
                if isinstance(error_payload, dict):
                    error_code = str(error_payload.get("error") or "").strip().casefold()
            except (TypeError, ValueError):
                pass
            logger.warning(
                "Outlook token exchange rejected: status=%s error=%s",
                exc.response.status_code,
                error_code or "unknown",
            )
            reason = {
                "invalid_client": "token_invalid_client",
                "invalid_grant": "token_invalid_grant",
                "interaction_required": "token_interaction_required",
                "consent_required": "token_consent_required",
            }.get(error_code, "token_exchange_failed")
            raise OutlookTokenExchangeError(reason) from exc
        except httpx.HTTPError as exc:
            logger.warning("Outlook token exchange request failed: %s", type(exc).__name__)
            raise OutlookTokenExchangeError("token_network_error") from exc
        except ValueError as exc:
            raise OutlookTokenExchangeError("token_response_invalid") from exc
        if not isinstance(payload, dict):
            raise OutlookTokenExchangeError("token_response_invalid")
        return payload

    async def _refresh_outlook_token(
        self,
        refresh_token: str,
        tenant_id: str,
        client_id: str,
        client_secret: str,
    ) -> dict | None:
        token_url = f"{MICROSOFT_LOGIN_BASE_URL}/{quote(tenant_id, safe='')}/oauth2/v2.0/token"
        try:
            async with httpx.AsyncClient(
                timeout=15,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.post(
                    token_url,
                    data={
                        "refresh_token": refresh_token,
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "grant_type": "refresh_token",
                        "scope": " ".join(OUTLOOK_OAUTH_SCOPES),
                    },
                )
        except httpx.HTTPError as exc:
            raise ValueError("Outlook 令牌刷新失败，请稍后重试") from exc
        if response.status_code == 400:
            try:
                error = str(response.json().get("error") or "").casefold()
            except ValueError:
                error = ""
            if error in {"invalid_grant", "invalid_token", "interaction_required"}:
                return None
        try:
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ValueError("Outlook 令牌刷新失败，请稍后重试") from exc
        if not isinstance(payload, dict):
            raise ValueError("Outlook 刷新响应无效")
        return payload

    async def _exchange_google_calendar_code(
        self,
        code: str,
        client_id: str,
        client_secret: str,
        code_verifier: str,
    ) -> dict:
        if not code.strip():
            raise ValueError("Google 日历未返回授权码")
        try:
            async with httpx.AsyncClient(
                timeout=15,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.post(
                    GOOGLE_TOKEN_URL,
                    data={
                        "code": code,
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "code_verifier": code_verifier,
                        "redirect_uri": self.google_calendar_redirect_uri(),
                        "grant_type": "authorization_code",
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPStatusError as exc:
            error_code = ""
            try:
                error_payload = exc.response.json()
                if isinstance(error_payload, dict):
                    error_code = str(error_payload.get("error") or "").strip().lower()
            except (TypeError, ValueError):
                pass
            logger.warning(
                "Google Calendar token exchange rejected: status=%s error=%s",
                exc.response.status_code,
                error_code or "unknown",
            )
            reason = {
                "invalid_client": "token_invalid_client",
                "invalid_grant": "token_invalid_grant",
                "redirect_uri_mismatch": "token_redirect_uri_mismatch",
            }.get(error_code, "token_exchange_failed")
            raise GoogleCalendarTokenExchangeError(reason) from exc
        except httpx.HTTPError as exc:
            logger.warning("Google Calendar token exchange request failed: %s", type(exc).__name__)
            raise GoogleCalendarTokenExchangeError("token_network_error") from exc
        except ValueError as exc:
            raise GoogleCalendarTokenExchangeError("token_response_invalid") from exc
        if not isinstance(payload, dict):
            raise ValueError("Google 日历授权响应无效")
        return payload

    async def _exchange_gmail_code(self, code: str, client_id: str, client_secret: str, code_verifier: str) -> dict:
        if not code.strip():
            raise ValueError("Gmail 未返回授权码")
        try:
            async with httpx.AsyncClient(
                timeout=15,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.post(
                    GOOGLE_TOKEN_URL,
                    data={
                        "code": code,
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "code_verifier": code_verifier,
                        "redirect_uri": self.gmail_redirect_uri(),
                        "grant_type": "authorization_code",
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPStatusError as exc:
            error_code = ""
            try:
                error_payload = exc.response.json()
                if isinstance(error_payload, dict):
                    error_code = str(error_payload.get("error") or "").strip().lower()
            except (TypeError, ValueError):
                pass
            logger.warning(
                "Gmail token exchange rejected by Google: status=%s error=%s",
                exc.response.status_code,
                error_code or "unknown",
            )
            reason = {
                "invalid_client": "token_invalid_client",
                "invalid_grant": "token_invalid_grant",
                "redirect_uri_mismatch": "token_redirect_uri_mismatch",
            }.get(error_code, "token_exchange_failed")
            raise GmailTokenExchangeError(reason) from exc
        except httpx.HTTPError as exc:
            logger.warning("Gmail token exchange request failed: %s", type(exc).__name__)
            raise GmailTokenExchangeError("token_network_error") from exc
        except ValueError as exc:
            raise GmailTokenExchangeError("token_response_invalid") from exc
        if not isinstance(payload, dict):
            raise ValueError("Gmail 授权响应无效")
        return payload

    async def _refresh_google_calendar_token(
        self,
        refresh_token: str,
        client_id: str,
        client_secret: str,
    ) -> dict | None:
        try:
            async with httpx.AsyncClient(
                timeout=15,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.post(
                    GOOGLE_TOKEN_URL,
                    data={
                        "refresh_token": refresh_token,
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "grant_type": "refresh_token",
                    },
                )
        except httpx.HTTPError as exc:
            raise ValueError("Google 日历令牌刷新失败，请稍后重试") from exc
        if response.status_code == 400:
            try:
                error = response.json().get("error")
            except ValueError:
                error = ""
            if error in {"invalid_grant", "invalid_token"}:
                return None
        try:
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ValueError("Google 日历令牌刷新失败，请稍后重试") from exc
        if not isinstance(payload, dict):
            raise ValueError("Google 日历刷新响应无效")
        return payload

    async def _refresh_gmail_token(self, refresh_token: str, client_id: str, client_secret: str) -> dict | None:
        try:
            async with httpx.AsyncClient(
                timeout=15,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.post(
                    GOOGLE_TOKEN_URL,
                    data={
                        "refresh_token": refresh_token,
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "grant_type": "refresh_token",
                    },
                )
        except httpx.HTTPError as exc:
            raise ValueError("Gmail 令牌刷新失败，请稍后重试") from exc
        if response.status_code == 400:
            try:
                error = response.json().get("error")
            except ValueError:
                error = ""
            if error in {"invalid_grant", "invalid_token"}:
                return None
        try:
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ValueError("Gmail 令牌刷新失败，请稍后重试") from exc
        if not isinstance(payload, dict):
            raise ValueError("Gmail 刷新响应无效")
        return payload

    async def _revoke_google_calendar_token(self, token: str) -> None:
        try:
            async with httpx.AsyncClient(
                timeout=15,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.post(GOOGLE_REVOKE_URL, data={"token": token})
        except httpx.HTTPError as exc:
            raise ValueError("Google 日历令牌撤销失败，请稍后重试") from exc
        if response.status_code == 400:
            try:
                error = response.json().get("error")
            except ValueError:
                error = ""
            if error == "invalid_token":
                return
        try:
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ValueError("Google 日历令牌撤销失败，请稍后重试") from exc

    async def _revoke_gmail_token(self, token: str) -> None:
        try:
            async with httpx.AsyncClient(
                timeout=15,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.post(GOOGLE_REVOKE_URL, data={"token": token})
        except httpx.HTTPError as exc:
            raise ValueError("Gmail 令牌撤销失败，请稍后重试") from exc
        if response.status_code == 400:
            try:
                error = response.json().get("error")
            except ValueError:
                error = ""
            if error == "invalid_token":
                return
        try:
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ValueError("Gmail 令牌撤销失败，请稍后重试") from exc
