"""OAuth 2.1 lifecycle for Notion's official hosted MCP server."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
from base64 import urlsafe_b64encode
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode, urlparse
from uuid import uuid4

import httpx

from app.config import settings
from app.repositories.integration_installation_repository import IntegrationInstallationRepository
from app.repositories.integration_oauth_repository import IntegrationOAuthRepository
from app.services.integration_catalog_service import get_catalog_item
from app.services.integration_refresh_lock_service import with_integration_refresh_lock

NOTION_MCP_ENDPOINT = "https://mcp.notion.com/mcp"
NOTION_RESOURCE_METADATA_URLS = (
    "https://mcp.notion.com/.well-known/oauth-protected-resource",
    "https://mcp.notion.com/mcp/.well-known/oauth-protected-resource",
)
NOTION_STATE_TTL = timedelta(minutes=10)


class NotionOAuthError(ValueError):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__("Notion OAuth 请求失败")


class NotionOAuthService:
    def __init__(self, session):
        self._repo = IntegrationOAuthRepository(session)
        self._installations = IntegrationInstallationRepository(session)

    @staticmethod
    def redirect_uri() -> str:
        base = settings.integration_oauth_callback_base_url.rstrip("/")
        return f"{base}/api/v1/integrations/oauth/notion/callback"

    @staticmethod
    def _state_hash(state: str) -> str:
        return hashlib.sha256(state.encode()).hexdigest()

    @staticmethod
    def _pkce_challenge(verifier: str) -> str:
        return urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode()

    async def start_authorization(self, *, workspace_id: str, user_id: str, display_name: str) -> str:
        if not settings.api_encryption_key.strip():
            raise ValueError("服务端未配置 API_ENCRYPTION_KEY，不能发起 Notion 授权")
        installation = await self._installations.get_by_plugin(workspace_id, "notion")
        item = get_catalog_item("notion")
        if installation is None or not installation.enabled:
            raise ValueError("请先安装并启用 Notion 插件")
        if item is None or installation.version != item.version:
            raise ValueError("请先将 Notion 插件升级到最新版本")
        metadata = await self._discover_oauth_metadata()
        registration = await self._register_client(metadata)
        client_id = str(registration.get("client_id") or "").strip()
        if not client_id:
            raise NotionOAuthError("missing_client_id")
        raw_state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        scopes = self._normalize_scopes(metadata.get("scopes_supported"))
        state_metadata = {
            "client_id": client_id,
            "client_secret": str(registration.get("client_secret") or ""),
            "authorization_endpoint": metadata["authorization_endpoint"],
            "token_endpoint": metadata["token_endpoint"],
            "revocation_endpoint": str(metadata.get("revocation_endpoint") or ""),
            "scopes": scopes,
            "resource": NOTION_MCP_ENDPOINT,
        }
        await self._repo.create_state(
            {
                "id": uuid4().hex,
                "workspace_id": workspace_id,
                "user_id": user_id,
                "provider": "notion",
                "state_hash": self._state_hash(raw_state),
                "code_verifier": verifier,
                "oauth_metadata": json.dumps(state_metadata, separators=(",", ":")),
                "display_name": display_name.strip() or "我的 Notion",
                "expires_at": datetime.now(UTC) + NOTION_STATE_TTL,
                "used_at": None,
            }
        )
        query = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": self.redirect_uri(),
            "state": raw_state,
            "code_challenge": self._pkce_challenge(verifier),
            "code_challenge_method": "S256",
            "resource": NOTION_MCP_ENDPOINT,
            "prompt": "consent",
        }
        if scopes:
            query["scope"] = " ".join(scopes)
        return f"{metadata['authorization_endpoint']}?{urlencode(query)}"

    async def reject_authorization(self, raw_state: str) -> None:
        await self._consume_state(raw_state)

    async def complete_authorization(self, *, code: str, raw_state: str):
        state = await self._consume_state(raw_state)
        if state is None:
            raise ValueError("Notion 授权已失效或已被使用，请重新发起连接")
        metadata = self._decode_json(getattr(state, "oauth_metadata", ""))
        installation = await self._installations.get_by_plugin(state.workspace_id, "notion")
        item = get_catalog_item("notion")
        if installation is None or not installation.enabled or item is None or installation.version != item.version:
            raise ValueError("Notion 插件状态已变化，请重新发起连接")
        token_payload = await self._request_token(
            metadata,
            {
                "grant_type": "authorization_code",
                "code": code,
                "client_id": metadata.get("client_id", ""),
                "redirect_uri": self.redirect_uri(),
                "code_verifier": state.code_verifier,
                "resource": NOTION_MCP_ENDPOINT,
            },
        )
        access_token = str(token_payload.get("access_token") or "").strip()
        if not access_token:
            raise NotionOAuthError("missing_access_token")
        now = datetime.now(UTC)
        expires_at = self._token_expiry(token_payload, now)
        scopes = self._normalize_scopes(token_payload.get("scope")) or list(metadata.get("scopes") or [])
        connection = await self._repo.create_connection(
            {
                "id": uuid4().hex,
                "workspace_id": state.workspace_id,
                "installation_id": installation.id,
                "owner_user_id": state.user_id,
                "provider": "notion",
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
            "oauth_client_id": metadata.get("client_id", ""),
            "oauth_client_secret": metadata.get("client_secret", ""),
            "token_endpoint": metadata.get("token_endpoint", ""),
            "revocation_endpoint": metadata.get("revocation_endpoint", ""),
            "resource": NOTION_MCP_ENDPOINT,
            "notion_workspace_id": str(token_payload.get("workspace_id") or ""),
            "notion_user_id": str(token_payload.get("user_id") or ""),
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

    async def get_access_token(self, *, workspace_id: str, user_id: str, connection_id: str):
        connection = await self._require_connection(workspace_id, user_id, connection_id)
        if connection.status != "active":
            raise ValueError("Notion 连接需要重新授权")
        credential = await self._repo.get_credential(connection.id)
        payload = self._decode_credential(credential)
        token = str(payload.get("access_token") or "").strip()
        if not token:
            connection.status = "reauth_required"
            raise ValueError("Notion 访问令牌不存在，请重新授权")
        if connection.expires_at and connection.expires_at <= datetime.now(UTC) + timedelta(minutes=2):
            connection = await self.refresh_connection(
                workspace_id=workspace_id, user_id=user_id, connection_id=connection_id
            )
            payload = self._decode_credential(await self._repo.get_credential(connection.id))
            token = str(payload.get("access_token") or "").strip()
        return connection, token

    @with_integration_refresh_lock
    async def refresh_connection(self, *, workspace_id: str, user_id: str, connection_id: str):
        connection = await self._require_connection(workspace_id, user_id, connection_id)
        credential = await self._repo.get_credential_for_update(connection.id)
        payload = self._decode_credential(credential)
        refresh_token = str(payload.get("refresh_token") or "").strip()
        if not refresh_token:
            connection.status = "reauth_required"
            raise ValueError("Notion 连接缺少 refresh token，请重新授权")
        metadata = {
            "client_id": payload.get("oauth_client_id", ""),
            "client_secret": payload.get("oauth_client_secret", ""),
            "token_endpoint": payload.get("token_endpoint", ""),
        }
        refreshed = await self._request_token(
            metadata,
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": metadata["client_id"],
                "resource": NOTION_MCP_ENDPOINT,
            },
        )
        access_token = str(refreshed.get("access_token") or "").strip()
        if not access_token:
            connection.status = "reauth_required"
            raise NotionOAuthError("missing_access_token")
        now = datetime.now(UTC)
        expires_at = self._token_expiry(refreshed, now)
        scopes = self._normalize_scopes(refreshed.get("scope")) or list(connection.granted_scopes)
        payload.update(
            {
                "access_token": access_token,
                "refresh_token": str(refreshed.get("refresh_token") or refresh_token),
                "token_type": str(refreshed.get("token_type") or "Bearer"),
                "scope": scopes,
                "expires_at": expires_at.isoformat() if expires_at else None,
            }
        )
        await self._repo.update_credential(credential, json.dumps(payload, separators=(",", ":")), expires_at)
        connection.status, connection.expires_at = "active", expires_at
        connection.granted_scopes, connection.last_verified_at = scopes, now
        return connection

    async def disconnect_connection(self, *, workspace_id: str, user_id: str, connection_id: str) -> bool:
        connection = await self._require_connection(workspace_id, user_id, connection_id)
        payload = self._decode_credential(await self._repo.get_credential(connection.id))
        endpoint, token = str(payload.get("revocation_endpoint") or ""), str(payload.get("access_token") or "")
        if endpoint and token and self._trusted_notion_url(endpoint):
            try:
                async with httpx.AsyncClient(timeout=15.0, follow_redirects=False) as client:
                    await client.post(
                        endpoint,
                        data={
                            "token": token,
                            "client_id": payload.get("oauth_client_id", ""),
                            "client_secret": payload.get("oauth_client_secret", ""),
                        },
                    )
            except httpx.RequestError:
                pass
        return await self._repo.delete_connection(connection.id)

    async def _consume_state(self, raw_state: str):
        if not raw_state.strip():
            return None
        row = await self._repo.consume_state(self._state_hash(raw_state), datetime.now(UTC))
        return row if row is not None and row.provider == "notion" else None

    async def _require_connection(self, workspace_id: str, user_id: str, connection_id: str):
        row = await self._repo.get_connection_for_user(workspace_id, user_id, connection_id)
        if row is None or row.provider != "notion" or row.owner_user_id != user_id:
            raise ValueError("Notion 连接不存在或无权访问")
        return row

    async def _discover_oauth_metadata(self) -> dict:
        protected = None
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=False, trust_env=False) as client:
            for url in NOTION_RESOURCE_METADATA_URLS:
                response = await client.get(url, headers={"Accept": "application/json"})
                if response.status_code == 200:
                    try:
                        protected = response.json()
                    except ValueError:
                        protected = None
                    if isinstance(protected, dict):
                        break
            servers = protected.get("authorization_servers") if isinstance(protected, dict) else None
            if not isinstance(servers, list) or not servers:
                raise NotionOAuthError("missing_authorization_server")
            auth_server = str(servers[0]).rstrip("/")
            if not self._trusted_notion_url(auth_server):
                raise NotionOAuthError("untrusted_authorization_server")
            response = await client.get(
                f"{auth_server}/.well-known/oauth-authorization-server",
                headers={"Accept": "application/json"},
            )
            if response.status_code != 200:
                raise NotionOAuthError("metadata_unavailable")
            try:
                metadata = response.json()
            except ValueError as exc:
                raise NotionOAuthError("invalid_metadata") from exc
        if not isinstance(metadata, dict):
            raise NotionOAuthError("invalid_metadata")
        for key in ("authorization_endpoint", "token_endpoint", "registration_endpoint"):
            if not self._trusted_notion_url(str(metadata.get(key) or "")):
                raise NotionOAuthError(f"invalid_{key}")
        if "S256" not in (metadata.get("code_challenge_methods_supported") or []):
            raise NotionOAuthError("pkce_s256_not_supported")
        return metadata

    async def _register_client(self, metadata: dict) -> dict:
        body = {
            "client_name": "Qianzhi Notion MCP Connector",
            "client_uri": settings.integration_oauth_callback_base_url.rstrip("/"),
            "redirect_uris": [self.redirect_uri()],
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
        }
        try:
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=False, trust_env=False) as client:
                response = await client.post(
                    metadata["registration_endpoint"], headers={"Accept": "application/json"}, json=body
                )
        except httpx.RequestError as exc:
            raise NotionOAuthError("registration_network") from exc
        return self._parse_response(response, "registration")

    async def _request_token(self, metadata: dict, data: dict) -> dict:
        endpoint = str(metadata.get("token_endpoint") or "")
        if not self._trusted_notion_url(endpoint):
            raise NotionOAuthError("invalid_token_endpoint")
        if metadata.get("client_secret"):
            data["client_secret"] = metadata["client_secret"]
        try:
            async with httpx.AsyncClient(timeout=20.0, follow_redirects=False, trust_env=False) as client:
                response = await client.post(
                    endpoint,
                    headers={"Accept": "application/json", "User-Agent": "Qianzhi-Notion-MCP/1.0"},
                    data=data,
                )
        except httpx.RequestError as exc:
            raise NotionOAuthError("token_network") from exc
        return self._parse_response(response, "token")

    @staticmethod
    def _parse_response(response: httpx.Response, prefix: str) -> dict:
        try:
            payload = response.json()
        except ValueError as exc:
            raise NotionOAuthError(f"{prefix}_invalid_response") from exc
        if response.status_code >= 400 or not isinstance(payload, dict) or payload.get("error"):
            reason = str(payload.get("error") or f"http_{response.status_code}")
            safe = reason if re.fullmatch(r"[a-zA-Z0-9_\-]{1,80}", reason) else "rejected"
            raise NotionOAuthError(f"{prefix}_{safe}")
        return payload

    @staticmethod
    def _trusted_notion_url(value: str) -> bool:
        parsed = urlparse(value)
        host = (parsed.hostname or "").casefold()
        return parsed.scheme == "https" and (host == "notion.com" or host.endswith(".notion.com"))

    @staticmethod
    def _normalize_scopes(value) -> list[str]:
        parts = [str(v).strip() for v in value] if isinstance(value, list) else re.split(r"[\s,]+", str(value or ""))
        return list(dict.fromkeys(part for part in parts if part))

    @staticmethod
    def _token_expiry(payload: dict, now: datetime):
        value = payload.get("expires_in")
        return now + timedelta(seconds=int(value)) if isinstance(value, int | float) and int(value) > 0 else None

    @staticmethod
    def _decode_json(value: str) -> dict:
        try:
            payload = json.loads(value)
        except (TypeError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    @classmethod
    def _decode_credential(cls, credential) -> dict:
        return cls._decode_json(credential.secret_payload if credential is not None else "")
