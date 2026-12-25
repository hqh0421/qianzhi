"""组合 Creator 聚合入口测试（V30-WP-CR-1）。

对照 AC（docs/product/v3-AgentOS-需求拆解与排期.md §2.8）：
- AC1：聚合端点返回 server 列表与计划列表（按工作区可见性过滤）；
- AC2：无 integration.manage 成员——列表可见、canManage=false（凭据零出，
  headers 不在响应里；写路径仍由 /mcp/servers 的 403 兜底）。
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

from app.api.v1 import creator as creator_api


def _server(sid: str = "srv-1") -> SimpleNamespace:
    return SimpleNamespace(
        id=sid,
        workspace_id="ws-1",
        name="crm-mcp",
        description="客户关系 MCP",
        endpoint="https://mcp.example.com/mcp",
        headers={"Authorization": "Bearer secret"},
        enabled=True,
    )


class _FakeMcpService:
    instances: list["_FakeMcpService"] = []

    def __init__(self, session):
        self.session = session
        _FakeMcpService.instances.append(self)

    async def list_servers(self, workspace_id: str):
        assert workspace_id == "ws-1"
        return [_server(), _server("srv-2")]


def _plan(pid: str, status: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=pid,
        workspace_id="ws-1",
        conversation_id="c-1",
        plan_revision=2,
        status=status,
        title=f"计划 {pid}",
        steps=[],
        pinned_schedule=None,
        created_by="u-1",
        created_at=datetime(2026, 12, 9, tzinfo=UTC),
        updated_at=datetime(2026, 12, 9, tzinfo=UTC),
    )


def _install(monkeypatch, *, can_manage: bool, plans):
    monkeypatch.setattr(creator_api, "WorkspaceMcpService", _FakeMcpService)
    monkeypatch.setattr(creator_api.session_factory, "create_session", lambda: _NullSession())

    async def fake_list_plans(workspace_id: str, *, limit: int = 50):
        assert workspace_id == "ws-1"
        return plans, len(plans)

    monkeypatch.setattr(creator_api.agent_plan_service, "list_plans", fake_list_plans)
    monkeypatch.setattr(
        creator_api.identity_service,
        "has_capability",
        lambda role, cap: can_manage if cap == "integration.manage" else True,
    )


class _NullSession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def close(self):
        return None


def _context() -> SimpleNamespace:
    return SimpleNamespace(workspace_id="ws-1", role="member", user=SimpleNamespace(id="u-1"))


async def test_entry_lists_servers_and_plans(monkeypatch) -> None:
    """AC1：server + 计划聚合返回；headers 凭据零出。"""
    plans = [_plan("p-1", "pinned"), _plan("p-2", "retired")]
    _install(monkeypatch, can_manage=True, plans=plans)
    data = await creator_api.creator_entry(_context())
    assert data["canManage"] is True
    assert [s["id"] for s in data["servers"]] == ["srv-1", "srv-2"]
    for server in data["servers"]:
        assert "headers" not in server, "凭据不得出现在聚合响应"
        assert "Authorization" not in str(server)
    plan_ids = {p["id"] for p in data["plans"]}
    assert "p-1" in plan_ids and "p-2" not in plan_ids, "retired 不出现在创作入口"


async def test_entry_without_manage_capability(monkeypatch) -> None:
    """AC2：无 integration.manage——列表可见、canManage=false。"""
    plans = [_plan("p-1", "draft")]
    _install(monkeypatch, can_manage=False, plans=plans)
    data = await creator_api.creator_entry(_context())
    assert data["canManage"] is False
    assert len(data["servers"]) == 2, "列表仍可见"
    assert data["plans"][0]["id"] == "p-1"


async def test_entry_caps_plan_list(monkeypatch) -> None:
    plans = [_plan(f"p-{index}", "approved") for index in range(30)]
    _install(monkeypatch, can_manage=True, plans=plans)
    data = await creator_api.creator_entry(_context())
    assert len(data["plans"]) <= 20
