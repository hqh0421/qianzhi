from types import SimpleNamespace

import pytest

from app.config import settings
from app.services.integration_provider_config_service import IntegrationProviderConfigService


class FakeProviderConfigRepository:
    def __init__(self):
        self.rows: dict[tuple[str, str], SimpleNamespace] = {}

    async def list_all(self, workspace_id: str):
        return [row for (row_workspace_id, _), row in self.rows.items() if row_workspace_id == workspace_id]

    async def get(self, workspace_id: str, provider: str):
        return self.rows.get((workspace_id, provider))

    async def upsert(self, payload: dict):
        row = SimpleNamespace(**payload)
        self.rows[(row.workspace_id, row.provider)] = row
        return row


def build_service() -> IntegrationProviderConfigService:
    service = IntegrationProviderConfigService(None)
    service._repo = FakeProviderConfigRepository()
    return service


@pytest.fixture(autouse=True)
def configure_encryption_key(monkeypatch):
    monkeypatch.setattr(settings, "api_encryption_key", "test-integration-encryption-key")


@pytest.mark.asyncio
async def test_overview_exposes_only_configuration_state_and_default_modes() -> None:
    service = build_service()

    overview = await service.list_overview("workspace-a")

    assert len(overview) == 11
    assert [(item["provider"], item["configured"], item["authorization_mode"]) for item in overview[:3]] == [
        ("gmail", False, "user_oauth"),
        ("feishu", False, "workspace_app"),
        ("dingtalk", False, "workspace_app"),
    ]
    assert {item["provider"] for item in overview} == {
        "gmail",
        "feishu",
        "dingtalk",
        "google-calendar",
        "wecom",
        "wechat",
        "outlook",
        "github",
        "slack",
        "notion",
        "google-calendar",
        "microsoft-teams",
    }
    assert {item["provider"] for item in overview if item["runtime_ready"]} == {
        "gmail",
        "feishu",
        "dingtalk",
        "google-calendar",
        "outlook",
        "github",
        "notion",
    }


@pytest.mark.asyncio
async def test_first_configuration_requires_secret_and_later_update_preserves_it() -> None:
    service = build_service()

    with pytest.raises(ValueError, match="Client Secret"):
        await service.save_configuration(
            workspace_id="workspace-a",
            provider="gmail",
            client_id="gmail-client",
            client_secret=None,
            authorization_mode="user_oauth",
            enabled=True,
        )

    created = await service.save_configuration(
        workspace_id="workspace-a",
        provider="gmail",
        client_id="gmail-client",
        client_secret="gmail-secret",
        authorization_mode="user_oauth",
        enabled=True,
    )
    updated = await service.save_configuration(
        workspace_id="workspace-a",
        provider="gmail",
        client_id="gmail-client-next",
        client_secret=None,
        authorization_mode="user_oauth",
        enabled=True,
    )

    assert created.client_secret == "gmail-secret"
    assert updated.client_secret == "gmail-secret"
    assert updated.client_id == "gmail-client-next"
    assert (await service.list_overview("workspace-a"))[0]["configured"] is True


@pytest.mark.asyncio
async def test_configuration_rejects_secret_storage_without_an_encryption_key(monkeypatch) -> None:
    service = build_service()
    monkeypatch.setattr(settings, "api_encryption_key", "")

    with pytest.raises(ValueError, match="API_ENCRYPTION_KEY"):
        await service.save_configuration(
            workspace_id="workspace-a",
            provider="gmail",
            client_id="gmail-client",
            client_secret="gmail-secret",
            authorization_mode="user_oauth",
            enabled=True,
        )


@pytest.mark.asyncio
async def test_provider_configuration_is_isolated_per_workspace() -> None:
    service = build_service()
    await service.save_configuration(
        workspace_id="workspace-a",
        provider="feishu",
        client_id="feishu-app",
        client_secret="feishu-secret",
        authorization_mode="workspace_app",
        enabled=True,
    )

    workspace_a = await service.list_overview("workspace-a")
    workspace_b = await service.list_overview("workspace-b")

    assert next(item for item in workspace_a if item["provider"] == "feishu")["configured"] is True
    assert next(item for item in workspace_b if item["provider"] == "feishu")["configured"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provider", "authorization_mode"),
    [
        ("gmail", "workspace_app"),
        ("feishu", "user_oauth"),
        ("dingtalk", "user_oauth"),
    ],
)
async def test_provider_rejects_an_unsupported_authorization_mode(
    provider: str,
    authorization_mode: str,
) -> None:
    service = build_service()

    with pytest.raises(ValueError, match="仅支持"):
        await service.save_configuration(
            workspace_id="workspace-a",
            provider=provider,
            client_id=f"{provider}-client",
            client_secret=f"{provider}-secret",
            authorization_mode=authorization_mode,
            enabled=True,
        )


@pytest.mark.asyncio
async def test_outlook_structured_configuration_supports_three_fields_and_preserves_blanks() -> None:
    service = build_service()

    created = await service.save_configuration(
        workspace_id="workspace-a",
        provider="outlook",
        client_id="",
        client_secret=None,
        authorization_mode="user_oauth",
        enabled=True,
        credentials={
            "tenantId": "tenant-a",
            "clientId": "outlook-client",
            "clientSecret": "outlook-secret",
        },
    )
    updated = await service.save_configuration(
        workspace_id="workspace-a",
        provider="outlook",
        client_id="",
        client_secret=None,
        authorization_mode="user_oauth",
        enabled=True,
        credentials={
            "tenantId": "",
            "clientId": "outlook-client-next",
            "clientSecret": "",
        },
    )

    assert created.client_id == "__structured_credentials_v1__"
    assert "outlook-secret" in created.client_secret
    assert "tenant-a" in updated.client_secret
    assert "outlook-client-next" in updated.client_secret
    overview = next(item for item in await service.list_overview("workspace-a") if item["provider"] == "outlook")
    assert overview["configured"] is True
    assert "outlook-secret" not in str(overview)
    assert [field["key"] for field in overview["credential_fields"]] == [
        "tenantId",
        "clientId",
        "clientSecret",
    ]


@pytest.mark.asyncio
async def test_structured_configuration_rejects_unknown_fields() -> None:
    service = build_service()

    with pytest.raises(ValueError, match="不支持的凭据字段"):
        await service.save_configuration(
            workspace_id="workspace-a",
            provider="slack",
            client_id="",
            client_secret=None,
            authorization_mode="user_oauth",
            enabled=True,
            credentials={"password": "must-not-be-stored"},
        )
