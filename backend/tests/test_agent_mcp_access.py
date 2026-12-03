"""模块 07 §11 · 07/FR-V2-4：个人接入凭据与 MCP Server 鉴权/投影——离线测试。"""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from app.models.agent_access_token import AgentAccessToken
from app.models.agent_trigger import AgentTriggerRun
from app.services import agent_mcp_server as mcp_server
from app.services.agent_access_token_service import (
    TOKEN_PREFIX,
    AgentAccessTokenService,
    authenticate_access_token,
    hash_token,
)

TOKEN = "qat_live-token-1"


class _FakeResult:
    def __init__(self, row=None, rows=None):
        self._row = row
        self._rows = rows if rows is not None else ([row] if row is not None else [])

    def scalar_one_or_none(self):
        return self._row

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)


class _FakeStore(dict):
    pass


class _FakeSession:
    def __init__(self, store: _FakeStore):
        self._store = store
        self.added: list = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        import uuid as _uuid

        for obj in self.added:
            key_id = getattr(obj, "id", None)
            if key_id is None:
                key_id = str(_uuid.uuid4())
                try:
                    obj.id = key_id
                except Exception:
                    pass
            self._store[(type(obj).__name__, key_id)] = obj
        self.added.clear()

    async def refresh(self, obj):
        return None

    async def get(self, model, pk):
        return self._store.get((model.__name__, pk))

    async def execute(self, stmt):
        from sqlalchemy.dialects import postgresql

        sql = str(stmt)
        if "token_hash" in sql:
            # 哈希等值查询：literal_binds 编译后按哈希子串匹配（坏令牌哈希不在 SQL 中 → 不命中）
            rows = [v for k, v in self._store.items() if k[0] == AgentAccessToken.__name__]
            try:
                compiled = str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
            except Exception:
                compiled = sql
            rows = [r for r in rows if getattr(r, "token_hash", "") and r.token_hash in compiled]
            return _FakeResult(row=rows[0] if rows else None)
        if "agent_trigger_runs" in sql or "running" in sql:
            rows = [v for k, v in self._store.items() if k[0] == AgentTriggerRun.__name__]
            return _FakeResult(rows=rows)
        return _FakeResult()


class _FakeFactory:
    def __init__(self, store: _FakeStore):
        self._store = store

    def create_session(self):
        return _FakeSession(self._store)


@pytest.fixture()
def env(monkeypatch) -> _FakeStore:
    """patch 全局 session_factory（mcp_server 惰性 import 它）——三个失败同根。"""
    import app.db.session_factory  # noqa: F401 确保模块已加载进 sys.modules

    store = _FakeStore()
    monkeypatch.setattr(sys.modules["app.db.session_factory"], "session_factory", _FakeFactory(store))
    return store


def _credential_row(**over) -> AgentAccessToken:
    token = over.get("token", TOKEN)
    return AgentAccessToken(
        id=over.get("id", "cred-1"),
        workspace_id="ws-1",
        user_id=over.get("user_id", "user-a"),
        name="接入凭据",
        token_hash=hash_token(token),
        token_prefix=token[:10],
        status=over.get("status", "active"),
        created_by="user-a",
    )


# ── 鉴权矩阵 ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_authenticate_accepts_active_token():
    store = _FakeStore()
    store[(AgentAccessToken.__name__, "cred-1")] = _credential_row()
    row = await authenticate_access_token(_FakeSession(store), TOKEN)
    assert row is not None and row.id == "cred-1"


@pytest.mark.asyncio
async def test_authenticate_rejects_revoked_and_unknown():
    store = _FakeStore()
    store[(AgentAccessToken.__name__, "cred-1")] = _credential_row(status="revoked")
    assert await authenticate_access_token(_FakeSession(store), TOKEN) is None
    assert await authenticate_access_token(_FakeSession(store), "qat_unknown") is None


@pytest.mark.asyncio
async def test_authenticate_rejects_non_qat_prefix():
    assert await authenticate_access_token(_FakeSession({}), "sk-any-other-scheme") is None


# ── 签发：明文仅一次、哈希落库 ────────────────────────────────────────


@pytest.mark.asyncio
async def test_issue_returns_plaintext_once_and_stores_hash():
    store = _FakeStore()
    svc = AgentAccessTokenService(_FakeSession(store))
    row, token = await svc.issue("ws-1", actor_id="user-a", name="我的凭据")
    assert token.startswith(TOKEN_PREFIX)
    assert row.token_hash == hash_token(token)
    assert token not in str(store)
    data = mcp_server and __import__("app.services.agent_access_token_service", fromlist=["serialize_token"]).serialize_token(row)
    assert "token" not in data and "token_hash" not in data


# ── ASGI 鉴权包装：401 拒绝 + 上下文注入 ──────────────────────────────


class _EchoApp:
    def __init__(self):
        self.scope = None

    async def __call__(self, scope, receive, send):
        self.scope = scope
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})


@pytest.mark.asyncio
async def test_auth_wrapper_rejects_invalid_token_with_401(env, monkeypatch):
    from app.api.v1.identity import set_actor_context, set_workspace_context

    set_actor_context(None)
    set_workspace_context("default")
    store = env
    store[(AgentAccessToken.__name__, "cred-1")] = _credential_row()
    sent: list = []

    async def receive():
        return {"type": "http.request"}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "headers": [(b"authorization", b"Bearer qat_bad-token")]}
    await mcp_server._auth_asgi_wrapper(_EchoApp())(scope, receive, send)
    assert sent[0]["status"] == 401  # 无效凭据 401，不进入内层应用
    assert not [k for k in store if k[0] == AgentTriggerRun.__name__]


@pytest.mark.asyncio
async def test_auth_wrapper_injects_actor_and_workspace(env):
    from app.api.v1.identity import (
        current_actor_context,
        current_workspace_id,
        set_actor_context,
        set_workspace_context,
    )

    set_actor_context(None)
    set_workspace_context("default")
    store = env
    store[(AgentAccessToken.__name__, "cred-1")] = _credential_row()
    echo = _EchoApp()

    async def receive():
        return {"type": "http.request"}

    async def send(message):
        return None

    scope = {"type": "http", "headers": [(b"authorization", f"Bearer {TOKEN}".encode())]}
    await mcp_server._auth_asgi_wrapper(echo)(scope, receive, send)
    assert current_actor_context().user_id == "user-a"
    assert current_workspace_id() == "ws-1"
    assert echo.scope["state"]["access_token_id"] == "cred-1"
    set_actor_context(None)
    set_workspace_context("default")


# ── 工具投影：可见集合过滤（FR-V2-4 最小权限投影） ────────────────────


@pytest.mark.asyncio
async def test_search_knowledge_projected_tool_skips_invisible_kb(env, monkeypatch):
    from app.api.v1.identity import set_actor_context, set_workspace_context

    set_actor_context(None)
    set_workspace_context("ws-1")
    store = env
    captured: dict = {}

    class _FakeKBService:
        async def list_kbs(self, workspace_id, page=1, page_size=20, **kwargs):
            rows = [
                SimpleNamespace(id="kb-visible", workspace_id="ws-1", name="可见库", created_by="user-a", resource_scope="team"),
                SimpleNamespace(id="kb-hidden", workspace_id="ws-1", name="他人个人库", created_by="user-b", resource_scope="personal"),
            ]
            return [{"kb": r, "document_count": 0} for r in rows], len(rows)

        async def retrieve(self, kb_id, workspace_id, req, **kwargs):
            captured["kbs_called"] = captured.get("kbs_called", []) + [kb_id]
            if kb_id == "kb-hidden":
                raise ValueError("Knowledge base kb-hidden not found")
            from app.schemas.knowledge import RetrieveResponse, RetrieveResultItem

            item = RetrieveResultItem(
                content="命中内容",
                score=0.9,
                document_id="d1",
                document_name="文档",
                metadata={},
            )
            return RetrieveResponse(
                query=req.query,
                results=[item],
                total=1,
                retrieval_route="vector",
                route_confidence=0.9,
                route_reasons=[],
                context="",
                citations=[],
                graph_results=[],
                graph_timed_out=False,
                graph_latency_ms=0,
                context_truncated=False,
                context_token_estimate=0,
                context_budget_tokens=0,
            )

    monkeypatch.setattr("app.services.knowledge_service.KnowledgeService", _FakeKBService)

    tools: dict = {}

    class _FakeMCP:
        def tool(self):
            def deco(fn):
                tools[fn.__name__] = fn
                return fn

            return deco

    mcp_server._register_tools(_FakeMCP())
    result = await tools["search_knowledge"]("查询", top_k=5)

    # 不可见库的检索被拒（ValueError not found → continue），其内容不出现在结果中
    assert "kb-visible" in captured.get("kbs_called", [])
    assert "kb-hidden" not in {r["knowledge_base_id"] for r in result["results"]}
    assert result["results"][0]["document_name"] == "文档"
    set_actor_context(None)
    set_workspace_context("default")
