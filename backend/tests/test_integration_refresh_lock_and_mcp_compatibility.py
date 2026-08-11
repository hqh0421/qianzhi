from types import SimpleNamespace

import pytest

import app.services.integration_refresh_lock_service as lock_module
from app.config import settings
from app.core.agent.mcp_client import McpServerInfo, McpToolInfo
from app.services.integration_refresh_lock_service import integration_refresh_lock
from app.services.mcp_compatibility_service import check_mcp_compatibility


class FakeRedis:
    def __init__(self, *, fail=False):
        self.fail = fail
        self.calls = []

    async def set(self, *args, **kwargs):
        self.calls.append(("set", args, kwargs))
        if self.fail:
            raise ConnectionError("redis unavailable")
        return True

    async def eval(self, *args):
        self.calls.append(("eval", args, {}))
        return 1

    async def aclose(self):
        self.calls.append(("close", (), {}))


@pytest.mark.asyncio
async def test_refresh_lock_uses_owner_checked_redis_release(monkeypatch):
    client = FakeRedis()
    monkeypatch.setattr(settings, "integration_oauth_refresh_lock_enabled", True)
    monkeypatch.setattr(lock_module.Redis, "from_url", lambda *_args, **_kwargs: client)
    async with integration_refresh_lock("connection-a"):
        pass
    assert client.calls[0][0] == "set"
    assert client.calls[0][1][0] == "qianzhi:integration:refresh:connection-a"
    assert client.calls[0][2]["nx"] is True
    assert [call[0] for call in client.calls][-2:] == ["eval", "close"]


@pytest.mark.asyncio
async def test_refresh_lock_falls_back_to_database_row_lock_when_redis_is_unavailable(monkeypatch):
    client = FakeRedis(fail=True)
    monkeypatch.setattr(settings, "integration_oauth_refresh_lock_enabled", True)
    monkeypatch.setattr(lock_module.Redis, "from_url", lambda *_args, **_kwargs: client)
    entered = False
    async with integration_refresh_lock("connection-a"):
        entered = True
    assert entered is True
    assert client.calls[-1][0] == "close"


def test_mcp_compatibility_accepts_aliases_and_rejects_protocol_drift():
    tools = [
        McpToolInfo(
            name="notion-search",
            title="",
            description="",
            input_schema={"type": "object"},
            output_schema={},
            annotations={},
        )
    ]
    info = McpServerInfo(
        name="notion",
        version="1",
        protocol_version="2025-11-25",
        server_info={},
        capabilities={},
    )
    report = check_mcp_compatibility(info, tools, {"search": ("notion-search", "search")})
    assert report.resolved_tools == {"search": "notion-search"}
    incompatible = SimpleNamespace(
        name="notion",
        version="2",
        protocol_version="2099-01-01",
    )
    with pytest.raises(ValueError, match="协议版本"):
        check_mcp_compatibility(incompatible, tools, {"search": ("notion-search",)})
