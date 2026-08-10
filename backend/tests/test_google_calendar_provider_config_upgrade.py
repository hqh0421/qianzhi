import json
from types import SimpleNamespace

from app.services.integration_provider_config_service import (
    STRUCTURED_CONFIG_MARKER,
    IntegrationProviderConfigService,
)


def test_calendar_runtime_upgrade_reads_existing_configuration_only_credentials() -> None:
    legacy_config = SimpleNamespace(
        client_id=STRUCTURED_CONFIG_MARKER,
        client_secret=json.dumps(
            {
                "clientId": "legacy-calendar-client",
                "clientSecret": "legacy-calendar-secret",
            }
        ),
    )

    credentials = IntegrationProviderConfigService._load_credentials(
        legacy_config,
        "google-calendar",
    )

    assert credentials == {
        "clientId": "legacy-calendar-client",
        "clientSecret": "legacy-calendar-secret",
    }
