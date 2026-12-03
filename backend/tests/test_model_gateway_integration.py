"""模块 06 §10 · 06/FR-2：模型网关（ZhiShu LiteLLM Proxy）适配层——离线测试。"""

from __future__ import annotations

import pytest

from app.models.identity import AuditLog
from app.services import model_gateway_service as gw


class _FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.content = b"{}"

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx

            raise httpx.HTTPStatusError("error", request=None, response=None)

    def json(self):
        return self._payload


class _FakeClient:
    last_request: dict = {}

    def __init__(self, payload=None, status_code=200, fail=False, **kwargs):
        self._payload = payload
        self._status = status_code
        self._fail = fail

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def request(self, method, url, json=None, headers=None, params=None):
        _FakeClient.last_request = {
            "method": method,
            "url": url,
            "json": json,
            "headers": headers,
        }
        if self._fail:
            raise RuntimeError("gateway unreachable")
        return _FakeResponse(self._payload, self._status)


@pytest.fixture()
def gw_env(monkeypatch):
    monkeypatch.setattr(
        gw.settings, "model_gateway_origin", "http://zhi-shu-gw.local"
    )
    monkeypatch.setattr(gw.settings, "model_gateway_master_key", "sk-master")
    monkeypatch.setattr(gw.settings, "model_gateway_default_models", "gpt-x,glm-y")


def test_disabled_without_config(monkeypatch):
    monkeypatch.setattr(gw.settings, "model_gateway_origin", "")
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        asyncio_run(_guarded_issue())
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "model_gateway_not_configured"


async def _guarded_issue():
    from app.api.v1.model_gateway import _require_enabled

    _require_enabled()
    return await gw.issue_gateway_key("ws-1", user_id="u1", name="n")


def test_issue_key_sends_litellm_generate_contract(gw_env, monkeypatch):
    captured = {}

    class _Client(_FakeClient):
        async def request(self, method, url, json=None, headers=None, params=None):
            await super().request(method, url, json=json, headers=headers)
            captured.update(_FakeClient.last_request)
            return _FakeResponse(
                {"key": "sk-gw-1", "token": "sk-gw-1", "expires": "2027-01-02", "max_budget": 5.0}
            )

    monkeypatch.setattr(gw.httpx, "AsyncClient", _Client)
    import asyncio

    result = asyncio_run(
        gw.issue_gateway_key(
            "ws-1",
            user_id="user-a",
            name="工单分诊",
            monthly_budget_usd=5.0,
            actor_id="user-a",
        )
    )
    req = captured
    assert req["method"] == "POST"
    assert req["url"] == "http://zhi-shu-gw.local/key/generate"
    assert req["headers"]["Authorization"] == "Bearer sk-master"
    # ①凭据生命周期：白名单（缺省模型）+ 预算 + 归属元数据一次下发
    assert req["json"]["models"] == ["gpt-x", "glm-y"]
    assert req["json"]["max_budget"] == 5.0
    assert req["json"]["budget_duration"] == "30d"
    assert req["json"]["metadata"]["workspace_id"] == "ws-1"
    assert result["key"] == "sk-gw-1"


def test_revoke_key_sends_delete_contract(gw_env, monkeypatch):
    captured = {}

    class _Client(_FakeClient):
        async def request(self, method, url, json=None, headers=None, params=None):
            await super().request(method, url, json=json, headers=headers)
            captured.update(_FakeClient.last_request)
            return _FakeResponse({"deleted_keys": ["sk-gw-1"]})

    monkeypatch.setattr(gw.httpx, "AsyncClient", _Client)
    import asyncio

    result = asyncio_run(gw.revoke_gateway_key("ws-1", key="sk-gw-1", actor_id="user-a"))
    assert captured["url"].endswith("/key/delete")
    assert captured["json"] == {"keys": ["sk-gw-1"], "key_aliases": []}
    assert "deleted_keys" in result


def test_usage_pull_uses_key_info(gw_env, monkeypatch):
    captured = {}

    class _Client(_FakeClient):
        async def request(self, method, url, json=None, headers=None, params=None):
            await super().request(method, url, json=json, headers=headers)
            captured.update({"method": method, "url": url, "params": params})
            return _FakeResponse({"key": "sk-gw-1", "spend": 1.23})

    monkeypatch.setattr(gw.httpx, "AsyncClient", _Client)
    import asyncio

    result = asyncio_run(gw.get_gateway_key_usage("sk-gw-1"))
    assert captured["method"] == "GET"
    assert captured["url"].endswith("/key/info")
    assert captured["params"]["key"] == "sk-gw-1"
    assert result["spend"] == 1.23


def test_policy_update_sends_models_whitelist(gw_env, monkeypatch):
    captured = {}

    class _Client(_FakeClient):
        async def request(self, method, url, json=None, headers=None, params=None):
            await super().request(method, url, json=json, headers=headers)
            captured.update(_FakeClient.last_request)
            return _FakeResponse({"key": "sk-gw-1", "models": ["gpt-x"]})

    monkeypatch.setattr(gw.httpx, "AsyncClient", _Client)
    import asyncio

    result = asyncio_run(
        gw.update_gateway_key_models("ws-1", key="sk-gw-1", allowed_models=["gpt-x"], actor_id="u")
    )
    assert captured["url"].endswith("/key/update")
    assert captured["json"] == {"key": "sk-gw-1", "models": ["gpt-x"]}
    assert result["models"] == ["gpt-x"]


def test_gateway_unreachable_raises_for_caller_to_decide(gw_env, monkeypatch):
    class _Client(_FakeClient):
        async def request(self, method, url, json=None, headers=None, params=None):
            raise RuntimeError("gateway unreachable")

    monkeypatch.setattr(gw.httpx, "AsyncClient", _Client)
    import asyncio

    with pytest.raises(RuntimeError, match="gateway unreachable"):
        asyncio_run(gw.issue_gateway_key("ws-1", user_id="u", name="n"))


def asyncio_run(coro):
    import asyncio

    return asyncio.run(coro)
