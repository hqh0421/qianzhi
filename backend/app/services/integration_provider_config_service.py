from __future__ import annotations

import json
from uuid import uuid4

from app.config import settings
from app.models.integration_provider_config import IntegrationProviderConfig
from app.repositories.integration_provider_config_repository import IntegrationProviderConfigRepository
from app.services.integration_catalog_service import list_catalog_items
from app.services.integration_provider_registry import PROVIDER_IDS, PROVIDER_SPECS, get_provider_spec

STRUCTURED_CONFIG_MARKER = "__structured_credentials_v1__"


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
            spec = PROVIDER_SPECS[provider]
            config = configurations.get(provider)
            credentials = self._load_credentials(config, provider) if config else {}
            managed_remote_oauth = spec.authorization_mode == "user_oauth" and not spec.credential_fields
            configured = managed_remote_oauth or bool(
                config
                and config.enabled
                and all(
                    not field.required or credentials.get(field.key, "").strip() for field in spec.credential_fields
                )
            )
            overview.append(
                {
                    "provider": provider,
                    "name": catalog[provider].name,
                    "configured": configured,
                    "authorization_mode": config.authorization_mode if config else spec.authorization_mode,
                    "enabled": managed_remote_oauth or bool(config and config.enabled),
                    "credential_fields": [
                        {
                            "key": field.key,
                            "label": field.label,
                            "secret": field.secret,
                            "required": field.required,
                            "placeholder": field.placeholder,
                        }
                        for field in spec.credential_fields
                    ],
                    "summary": spec.summary,
                    "setup_steps": list(spec.setup_steps),
                    "runtime_ready": spec.runtime_ready,
                    "runtime_kind": spec.runtime_kind,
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
        credentials: dict[str, str] | None = None,
    ) -> IntegrationProviderConfig:
        normalized_provider = provider.strip().casefold()
        spec = get_provider_spec(normalized_provider)
        if spec is None:
            raise ValueError("不支持配置该应用")
        if authorization_mode != spec.authorization_mode:
            raise ValueError(f"{normalized_provider} 仅支持 {spec.authorization_mode} 授权模式")
        if not settings.api_encryption_key.strip():
            raise ValueError(
                "服务端未配置 API_ENCRYPTION_KEY，不能保存第三方应用凭据；请在 backend/.env 配置密钥后重启后端"
            )

        existing = await self._repo.get(workspace_id, normalized_provider)
        merged = self._load_credentials(existing, normalized_provider) if existing else {}
        submitted = dict(credentials or {})
        uses_native_pair_storage = spec.runtime_ready and len(spec.credential_fields) == 2
        if not submitted and uses_native_pair_storage:
            submitted = {
                spec.credential_fields[0].key: client_id,
                spec.credential_fields[1].key: client_secret or "",
            }
        allowed_keys = {field.key for field in spec.credential_fields}
        unknown_keys = sorted(set(submitted) - allowed_keys)
        if unknown_keys:
            raise ValueError(f"包含不支持的凭据字段：{', '.join(unknown_keys)}")
        for key, value in submitted.items():
            normalized_value = value.strip()
            if normalized_value:
                merged[key] = normalized_value

        missing_labels = [
            field.label for field in spec.credential_fields if field.required and not merged.get(field.key, "").strip()
        ]
        if missing_labels:
            raise ValueError(f"首次配置必须填写：{'、'.join(missing_labels)}")

        if uses_native_pair_storage:
            stored_client_id = merged[spec.credential_fields[0].key]
            stored_client_secret = merged[spec.credential_fields[1].key]
        else:
            stored_client_id = STRUCTURED_CONFIG_MARKER
            stored_client_secret = json.dumps(merged, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            if len(stored_client_secret) > 1200:
                raise ValueError("应用凭据内容过长，请减少不必要内容")

        return await self._repo.upsert(
            {
                "id": existing.id if existing else uuid4().hex,
                "workspace_id": workspace_id,
                "provider": normalized_provider,
                "client_id": stored_client_id,
                "client_secret": stored_client_secret,
                "authorization_mode": authorization_mode,
                "enabled": enabled,
            }
        )

    @staticmethod
    def default_authorization_mode(provider: str) -> str:
        spec = get_provider_spec(provider)
        return spec.authorization_mode if spec else "workspace_app"

    @staticmethod
    def _load_credentials(config: IntegrationProviderConfig, provider: str) -> dict[str, str]:
        spec = get_provider_spec(provider)
        if spec is None:
            return {}
        if spec.runtime_ready and len(spec.credential_fields) == 2 and config.client_id != STRUCTURED_CONFIG_MARKER:
            return {
                spec.credential_fields[0].key: config.client_id,
                spec.credential_fields[1].key: config.client_secret,
            }
        if config.client_id != STRUCTURED_CONFIG_MARKER:
            return {}
        try:
            payload = json.loads(config.client_secret)
        except (TypeError, json.JSONDecodeError):
            return {}
        if not isinstance(payload, dict):
            return {}
        allowed_keys = {field.key for field in spec.credential_fields}
        return {
            str(key): str(value) for key, value in payload.items() if key in allowed_keys and isinstance(value, str)
        }
