from __future__ import annotations

from uuid import uuid4

from app.config import settings
from app.models.integration_provider_config import IntegrationProviderConfig
from app.repositories.integration_provider_config_repository import IntegrationProviderConfigRepository
from app.services.integration_catalog_service import list_catalog_items

PROVIDER_IDS = ("gmail", "feishu", "dingtalk")


class IntegrationProviderConfigService:
    """Manage provider application credentials without returning secret material."""

    def __init__(self, session):
        self._repo = IntegrationProviderConfigRepository(session)

    async def list_configurations(self, workspace_id: str) -> list[IntegrationProviderConfig]:
        return await self._repo.list_all(workspace_id)

    async def list_overview(self, workspace_id: str) -> list[dict[str, object]]:
        configurations = {item.provider: item for item in await self._repo.list_all(workspace_id)}
        catalog = {item.id: item for item in list_catalog_items()}
        overview: list[dict[str, object]] = []
        for provider in PROVIDER_IDS:
            config = configurations.get(provider)
            overview.append(
                {
                    "provider": provider,
                    "name": catalog[provider].name,
                    "configured": bool(config and config.enabled and config.client_id and config.client_secret),
                    "authorization_mode": config.authorization_mode
                    if config
                    else self.default_authorization_mode(provider),
                    "enabled": bool(config and config.enabled),
                }
            )
        return overview

    async def save_configuration(
        self,
        *,
        workspace_id: str,
        provider: str,
        client_id: str,
        client_secret: str | None,
        authorization_mode: str,
        enabled: bool,
    ) -> IntegrationProviderConfig:
        if provider not in PROVIDER_IDS:
            raise ValueError("不支持配置该应用")
        expected_mode = self.default_authorization_mode(provider)
        if authorization_mode != expected_mode:
            raise ValueError("Gmail 仅支持个人 OAuth，飞书和钉钉仅支持工作区企业应用连接")
        if not settings.api_encryption_key.strip():
            raise ValueError(
                "服务端未配置 API_ENCRYPTION_KEY，不能保存第三方应用 Secret；"
                "请在 backend/.env 配置密钥后重启后端"
            )
        existing = await self._repo.get(workspace_id, provider)
        normalized_client_id = client_id.strip()
        if not normalized_client_id and existing is not None:
            normalized_client_id = existing.client_id
        if not normalized_client_id:
            raise ValueError("应用 Client ID 不能为空")
        normalized_secret = (client_secret or "").strip()
        if not normalized_secret and existing is not None:
            normalized_secret = existing.client_secret
        if not normalized_secret:
            raise ValueError("首次配置必须填写应用 Client Secret")
        return await self._repo.upsert(
            {
                "id": existing.id if existing else uuid4().hex,
                "workspace_id": workspace_id,
                "provider": provider,
                "client_id": normalized_client_id,
                "client_secret": normalized_secret,
                "authorization_mode": authorization_mode,
                "enabled": enabled,
            }
        )

    @staticmethod
    def default_authorization_mode(provider: str) -> str:
        return "user_oauth" if provider == "gmail" else "workspace_app"
