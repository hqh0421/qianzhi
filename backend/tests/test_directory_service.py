"""模块 01 §9 · 01/FR-V2-3：目录服务缓存/降级 + 工作区绑定——离线测试。"""

from __future__ import annotations

import time

import pytest

import app.services.casdoor_directory_service as m
from app.services.casdoor_directory_service import CasdoorDirectoryService


def _service(monkeypatch, *, calls: list | None = None, org_payload=None, groups_payload=None, fail=False):
    calls = calls if calls is not None else []
    svc = CasdoorDirectoryService()
    monkeypatch.setattr(svc, "_is_enabled", lambda: True)

    async def fake_admin_call(endpoint, params=None):
        calls.append(endpoint)
        if fail:
            raise RuntimeError("casdoor unreachable")
        if endpoint == "get-organization":
            return org_payload or {"name": "edu-demo", "displayName": "示范学校"}
        if endpoint == "get-groups":
            return groups_payload or [
                {"name": "edu-demo/教研组", "displayName": "教研组", "parentId": ""},
                {"name": "edu-demo/教研组/数学组", "displayName": "数学组", "parentId": "edu-demo/教研组"},
            ]
        return []

    monkeypatch.setattr(m, "admin_call", fake_admin_call)
    return svc


# ── 缓存与降级 ────────────────────────────────────────────────────────


def test_disabled_without_admin_config(monkeypatch):
    svc = CasdoorDirectoryService()
    monkeypatch.setattr(svc, "_is_enabled", lambda: False)
    import asyncio

    result = asyncio.run(svc.get_directory_tree("edu-demo"))
    assert result["enabled"] is False
    assert result["reason"] == "casdoor_admin_not_configured"


def test_tree_fetch_and_ttl_cache(monkeypatch):
    calls: list = []
    svc = _service(monkeypatch, calls=calls)
    import asyncio

    first = asyncio.run(svc.get_directory_tree("edu-demo"))
    assert first["enabled"] is True
    assert first["stale"] is False
    assert first["orgDisplayName"] == "示范学校"
    assert len(first["groups"]) == 2
    before = len(calls)
    second = asyncio.run(svc.get_directory_tree("edu-demo"))
    assert second["groups"] == first["groups"]
    assert len(calls) == before  # TTL 缓存命中——不再调 Casdoor


def test_stale_cache_degradation(monkeypatch):
    calls: list = []
    svc = _service(monkeypatch, calls=calls)
    import asyncio

    asyncio.run(svc.get_directory_tree("edu-demo"))
    # 二轮强制刷新 + Casdoor 失败——按陈旧缓存降级并显式标注（force_refresh 越过 TTL）
    svc_fail = _service(monkeypatch, fail=True)
    svc_fail._cache = svc._cache
    svc_fail._cache_key = svc._cache_key
    result = asyncio.run(svc_fail.get_directory_tree("edu-demo", force_refresh=True))
    assert result["enabled"] is True
    assert result["stale"] is True
    assert len(result["groups"]) == 2  # 陈旧但可用


def test_no_cache_and_casdoor_down_reports_error(monkeypatch):
    svc = _service(monkeypatch, fail=True)
    import asyncio

    result = asyncio.run(svc.get_directory_tree("edu-demo"))
    assert result["enabled"] is True
    assert result["stale"] is True
    assert result["groups"] == []
    assert "casdoor unreachable" in result.get("error", "")


# ── 绑定路由（工作区 ↔ 组织） ────────────────────────────────────────


def test_binding_model_defaults():
    from app.models.workspace_directory_binding import WorkspaceDirectoryBinding

    row = WorkspaceDirectoryBinding(
        id="b1", workspace_id="ws-1", casdoor_org_name="edu-demo", enabled=True, created_by="user-a"
    )
    assert row.casdoor_org_name == "edu-demo"
    assert row.enabled is True
