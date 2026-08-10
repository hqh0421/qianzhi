from __future__ import annotations

from app.services.integration_catalog_service import list_catalog_items
from app.services.integration_installation_service import IntegrationInstallationService
from app.services.integration_oauth_service import IntegrationOAuthService
from app.services.integration_provider_config_service import IntegrationProviderConfigService
from app.services.integration_provider_registry import NATIVE_CONNECTOR_PROVIDERS


class IntegrationSetupStatusService:
    """Build one consistent, non-sensitive setup status view for the integrations UI."""

    def __init__(self, session):
        self._session = session

    async def list_for_user(self, workspace_id: str, user_id: str) -> list[dict[str, object]]:
        installations = await IntegrationInstallationService(self._session).list_installations(workspace_id)
        configs = await IntegrationProviderConfigService(self._session).list_overview(workspace_id)
        connections = await IntegrationOAuthService(self._session).list_user_connections(workspace_id, user_id)
        installation_by_plugin = {item.plugin_id: item for item in installations}
        configured_by_provider = {str(item["provider"]): bool(item["configured"]) for item in configs}
        connections_by_provider: dict[str, list[object]] = {}
        for connection in connections:
            connections_by_provider.setdefault(connection.provider, []).append(connection)

        result: list[dict[str, object]] = []
        for plugin in list_catalog_items():
            installation = installation_by_plugin.get(plugin.id)
            provider = plugin.id
            runtime_ready = provider in NATIVE_CONNECTOR_PROVIDERS and (
                installation is None or installation.version == plugin.version
            )
            provider_connections = connections_by_provider.get(provider, []) if runtime_ready else []
            active_count = sum(connection.status == "active" for connection in provider_connections)
            reauth_count = sum(connection.status == "reauth_required" for connection in provider_connections)
            configured = configured_by_provider.get(provider, False)
            status = self._status(
                installed=installation is not None,
                enabled=bool(installation and installation.enabled),
                is_connector=runtime_ready,
                configured=configured,
                active_count=active_count,
                reauth_count=reauth_count,
            )
            result.append(
                {
                    "plugin_id": plugin.id,
                    "installed": installation is not None,
                    "enabled": bool(installation and installation.enabled),
                    "version": installation.version if installation else None,
                    "configured": configured,
                    "runtime_ready": runtime_ready,
                    "runtime_kind": "native_connector" if runtime_ready else "configuration_only",
                    "connection_count": len(provider_connections),
                    "active_connection_count": active_count,
                    "reauth_connection_count": reauth_count,
                    "status": status,
                }
            )
        return result

    @staticmethod
    def _status(
        *,
        installed: bool,
        enabled: bool,
        is_connector: bool,
        configured: bool,
        active_count: int,
        reauth_count: int,
    ) -> str:
        if not installed:
            return "not_installed"
        if not enabled:
            return "disabled"
        if not is_connector:
            return "configuration_saved" if configured else "needs_configuration"
        if not configured:
            return "needs_configuration"
        if reauth_count and not active_count:
            return "reauth_required"
        if not active_count:
            return "needs_connection"
        return "connected"
