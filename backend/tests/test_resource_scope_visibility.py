"""v2.9.2 资源归属与用户级隔离——离线回归（12 §4.2b 五条硬规则的自动化证据）。

五条硬规则 → 本文件测试映射：
① 写入留归属   → test_create_defaults_*（默认 personal）+ test_get_file_falls_back_to_request_actor
② 读取判归属   → test_visible_matrix_*（可见集合口径）+ test_file_service_filters_by_actor
③ 统一 404     → test_retrieve_gate_raises_uniform_not_found + test_get_document_rejects_cross_kb_doc_id（跨库 doc_id 回归）
④ 文案即契约   → test_create_defaults_*（默认值与契约一致；前端文案见 05/FR-3）
⑤ 管理员口径显式化 → test_admin_viewed_matrix_*（admin_viewed 标记，审计由调用方落）

跨工作区隔离（IDOR）另有真实 PG 矩阵：test_idor_workspace_integration.py（opt-in）。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.api.v1.identity import set_actor_context
from app.core.file_system.service import FileService
from app.core.file_system.visibility import admin_viewed, is_admin_level, is_visible
from app.schemas.knowledge import CreateKnowledgeBaseRequest


# ── 测试替身 ──────────────────────────────────────────────────────────


class _FakeResult:
    def __init__(self, record):
        self._record = record

    def scalar_one_or_none(self):
        return self._record


class _FakeSession:
    def __init__(self, record=None):
        self._record = record

    async def execute(self, _stmt):
        return _FakeResult(self._record)


def _file_record(*, scope="personal", creator="user-a", file_id="file-1"):
    return SimpleNamespace(
        id=file_id,
        workspace_id="ws-1",
        deleted_at=None,
        resource_scope=scope,
        created_by=creator,
    )


def _bare_file_service(record) -> FileService:
    svc = FileService.__new__(FileService)
    svc._session = _FakeSession(record)
    svc._storage = None
    return svc


# ── ② 读取判归属：可见集合口径（纯逻辑矩阵） ──────────────────────────


@pytest.mark.parametrize(
    ("role", "scope", "creator", "viewer", "expected"),
    [
        # team 全员可见
        ("member", "team", "user-a", "user-b", True),
        # personal：创建者可见
        ("member", "personal", "user-a", "user-a", True),
        # personal：普通成员互不可见（05/FR-2 已定口径）
        ("member", "personal", "user-a", "user-b", False),
        # personal：Owner/Admin 可读成员 personal（已定口径，读取须留审计）
        ("owner", "personal", "user-a", "user-b", True),
        ("admin", "personal", "user-a", "user-b", True),
        # 未知 scope 一律不可见（fail-closed）
        ("owner", "unknown", "user-a", "user-a", False),
    ],
)
def test_visible_matrix_is_visible(role, scope, creator, viewer, expected):
    record = _file_record(scope=scope, creator=creator)
    assert is_visible(record, user_id=viewer, admin_level=is_admin_level(role)) is expected


def test_visible_matrix_editor_is_not_admin_level():
    # Editor/Member 不是管理员级——即使角色拼写漂移也不放行 personal
    assert is_admin_level("editor") is False
    assert is_admin_level("member") is False
    assert is_admin_level(None) is False
    assert is_admin_level("ADMIN") is True  # 大小写不敏感，但只认 owner/admin


# ── ⑤ 管理员口径显式化：admin_viewed 标记（审计由调用方落） ────────────


@pytest.mark.parametrize(
    ("role", "scope", "creator", "viewer", "expected"),
    [
        ("admin", "personal", "user-a", "user-b", True),  # 管理员看他人 personal → 需审计
        ("owner", "personal", "user-a", "user-b", True),
        ("member", "personal", "user-a", "user-a", False),  # 自己看自己 → 无需审计
        ("admin", "team", "user-a", "user-b", False),  # team 资源 → 无需审计
        ("admin", "personal", "user-a", "user-a", False),  # 管理员看自己 → 无需审计
    ],
)
def test_admin_viewed_matrix(role, scope, creator, viewer, expected):
    record = _file_record(scope=scope, creator=creator)
    assert admin_viewed(record, user_id=viewer) is expected


# ── ② 读取判归属：FileService.get_file actor 过滤（fake session） ──────


@pytest.mark.asyncio
async def test_file_service_filters_other_member_personal_file():
    """B（普通成员）读 A 的 personal 文件 → None，与不存在一致（12 §4.2b ③）。"""
    svc = _bare_file_service(_file_record())
    assert await svc.get_file("file-1", "ws-1", actor_user_id="user-b") is None


@pytest.mark.asyncio
async def test_file_service_allows_creator_and_admin():
    svc = _bare_file_service(_file_record())
    assert await svc.get_file("file-1", "ws-1", actor_user_id="user-a") is not None
    assert await svc.get_file("file-1", "ws-1", actor_user_id="user-b", actor_is_owner_admin=True) is not None


@pytest.mark.asyncio
async def test_file_service_allows_team_scope_to_everyone():
    svc = _bare_file_service(_file_record(scope="team"))
    assert await svc.get_file("file-1", "ws-1", actor_user_id="user-b") is not None


@pytest.mark.asyncio
async def test_get_file_falls_back_to_request_actor():
    """①/②：未显式传 actor 时回退请求上下文（与 KnowledgeService 同口径）。"""
    record = _file_record()
    svc = _bare_file_service(record)
    try:
        set_actor_context("user-b", role="member")
        assert await svc.get_file("file-1", "ws-1") is None  # B → A 的 personal → None
        set_actor_context("user-a", role="member")
        assert await svc.get_file("file-1", "ws-1") is not None  # A 本人 → 可见
    finally:
        set_actor_context(None)  # 清理，避免污染同进程其他测试


@pytest.mark.asyncio
async def test_get_file_without_any_actor_is_system_view():
    """无请求上下文 = 系统视角不过滤（后台任务/治理接管口径）。"""
    svc = _bare_file_service(_file_record())
    assert await svc.get_file("file-1", "ws-1") is not None


# ── ③ 统一 404：检索门禁按不存在处理 ──────────────────────────────────


@pytest.mark.asyncio
async def test_retrieve_gate_raises_uniform_not_found(monkeypatch: pytest.MonkeyPatch):
    """04/FR-2：不可见知识库检索 → 统一 not found（不泄露存在性）。"""
    from app.services.knowledge_service import KnowledgeService

    captured: dict = {}

    async def fake_get_kb(self, kb_id, workspace_id, *, actor_user_id=None, actor_is_owner_admin=False):
        captured["actor_user_id"] = actor_user_id
        captured["actor_is_owner_admin"] = actor_is_owner_admin
        return None

    monkeypatch.setattr(KnowledgeService, "get_kb", fake_get_kb)
    svc = KnowledgeService.__new__(KnowledgeService)
    from app.schemas.knowledge import RetrieveRequest

    with pytest.raises(ValueError, match="not found"):
        await svc.retrieve(
            "kb-1",
            "ws-1",
            RetrieveRequest(query="q"),
            actor_user_id="user-b",
            actor_is_owner_admin=False,
        )
    # actor 参数确实透传到了可见性判定
    assert captured == {"actor_user_id": "user-b", "actor_is_owner_admin": False}


def test_request_actor_resolves_context_for_retrieve_fallback():
    """04/FR-2：retrieve→get_kb 未显式传 actor 时回退请求上下文（HTTP 检索腿缺省防线）。

    回退逻辑在 KnowledgeService.get_kb 内（actor_user_id=None → _request_actor()），
    故此处直接测回退函数的接线；retrieve 门禁见上一个测试。
    """
    from app.services.knowledge_service import _request_actor

    try:
        set_actor_context("user-b", role="member")
        assert _request_actor() == ("user-b", False)
        set_actor_context("user-owner", role="owner")
        assert _request_actor() == ("user-owner", True)
        set_actor_context(None)
        assert _request_actor() == (None, False)
    finally:
        set_actor_context(None)


# ── ①/④ 写入留归属 + 文案即契约：创建默认 personal ────────────────────


def test_create_kb_defaults_to_personal():
    """04/FR-3：知识库创建未显式选择时默认 personal。"""
    req = CreateKnowledgeBaseRequest(name="测试库")
    assert req.resource_scope == "personal"


def test_create_kb_explicit_team_is_honored():
    req = CreateKnowledgeBaseRequest(name="测试库", resource_scope="team")
    assert req.resource_scope == "team"


def test_file_create_bodies_default_to_personal():
    """05/FR-3：文件/文件夹创建未显式选择时默认 personal。"""
    from app.api.v1.file import FileCreateBody, FolderCreateBody

    assert FileCreateBody(name="f", content="").resource_scope == "personal"
    assert FolderCreateBody(name="d").resource_scope == "personal"


def test_workspace_upload_defaults_to_personal_scope():
    """05/FR-3：工作区文件库上传未显式选择时默认 personal（路由查询参数缺省值）。"""
    import inspect

    from app.api.v1.file import workspace_upload

    params = inspect.signature(workspace_upload).parameters
    default = params["resource_scope"].default
    if hasattr(default, "default"):  # FastAPI Query 包装：取内层缺省值
        default = default.default
    assert default == "personal"


# ── ②/③ 读取判归属：文档必须归属 URL 中的知识库（跨库 IDOR 回归） ──────


@pytest.mark.asyncio
async def test_get_document_rejects_cross_kb_doc_id(monkeypatch: pytest.MonkeyPatch):
    """可见库 URL + 不可见库的 doc_id → 404；文档归属必须与 kb_id 绑定。

    `_visible_kb_gate` 只校验 URL 中的 kb_id；若函数体按 doc_id 查到别库的文档
    便直接返回全文，构成跨库读取。此处用可见库 ID 传 A 个人库文档 ID 复现。
    """
    from fastapi import HTTPException

    from app.api.v1 import knowledge as knowledge_api
    from app.services.knowledge_service import KnowledgeService

    doc = SimpleNamespace(knowledge_base_id="kb-a-personal", content="secret")
    captured: dict = {}

    async def fake_get_document(self, doc_id, workspace_id):
        captured["doc_id"] = doc_id
        captured["workspace_id"] = workspace_id
        return doc

    monkeypatch.setattr(KnowledgeService, "get_document", fake_get_document)

    with pytest.raises(HTTPException) as exc:
        await knowledge_api.get_document("kb-visible-to-b", "doc-of-a")
    assert exc.value.status_code == 404
    assert exc.value.detail == "Document not found"
    assert captured == {"doc_id": "doc-of-a", "workspace_id": "default"}


@pytest.mark.asyncio
async def test_get_document_returns_own_kb_document(monkeypatch: pytest.MonkeyPatch):
    """同库文档仍可正常读取——确认绑定校验未误伤正常路径。"""
    from app.api.v1 import knowledge as knowledge_api
    from app.services.knowledge_service import KnowledgeService

    doc = SimpleNamespace(
        id="doc-ok",
        knowledge_base_id="kb-visible-to-b",
        content="hello",
        name="ok.txt",
        path="",
        source_type="upload",
        status="completed",
        word_count=1,
        token_count=1,
        error_message=None,
        graph_extraction_config={},
        enabled=True,
        created_at=None,
        updated_at=None,
    )

    async def fake_get_document(self, doc_id, workspace_id):
        return doc

    monkeypatch.setattr(KnowledgeService, "get_document", fake_get_document)

    result = await knowledge_api.get_document("kb-visible-to-b", "doc-ok")
    assert result["content"] == "hello"
    assert result["knowledge_base_id"] == "kb-visible-to-b"
