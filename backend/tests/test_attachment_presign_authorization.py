"""回归测试: 附件预签名 URL 必须先通过归属校验才签发(2026-08-27 审计修复⑦)。

历史漏洞: parse_agent_attachments 先按客户端提供的 URL 签发 storageUrl,
之后才做归属校验;校验失败的错误响应里仍携带跨工作区对象的签名链接,
导致越权下载。本测试固化"先鉴权、后签发"的行为。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services import agent_attachment_service
from app.services.object_storage_service import object_belongs_to_workspace


class FakeStorage:
    """记录签发请求的假存储服务: 只接受对象名,不接触真实 MinIO。"""

    def __init__(self) -> None:
        self.signed: list[str] = []

    def is_minio_url(self, url: str) -> bool:
        return url.startswith("minio://")

    def extract_object_name_from_url(self, url: str) -> str | None:
        if not url.startswith("minio://"):
            return None
        parts = url[len("minio://"):].split("/", 1)
        return parts[1] if len(parts) > 1 else None

    def generate_presigned_url(self, object_name: str, expires_hours: int = 24) -> str:
        self.signed.append(object_name)
        return f"https://signed.local/{object_name}?expires={expires_hours}h"

    async def download_bytes(self, object_name: str):
        return b"legacy-content", object_name


class FakeFileService:
    def __init__(self, records: dict[str, SimpleNamespace] | None = None) -> None:
        self._records = records or {}

    async def get_file(self, file_id: str, workspace_id: str):
        record = self._records.get(file_id)
        if record is None or record.workspace_id != workspace_id:
            return None
        return record

    async def get_file_content(self, file_id: str) -> bytes:
        return b"workspace-file-content"


async def _fake_parse_file(buffer, *, filename="", mime_type=""):
    return SimpleNamespace(content="parsed-text", error=None, metadata={"mime": mime_type})


@pytest.fixture()
def patched(monkeypatch):
    """用假存储/假文件库替换依赖, 返回观察点。"""
    storage = FakeStorage()
    monkeypatch.setattr(agent_attachment_service, "ObjectStorageService", lambda: storage)
    # 归属校验使用真实实现(前缀匹配), 保证与生产同语义。
    monkeypatch.setattr(
        agent_attachment_service, "object_belongs_to_workspace", object_belongs_to_workspace
    )
    monkeypatch.setattr(agent_attachment_service, "parse_file", _fake_parse_file)
    return storage


def _set_file_service(monkeypatch, records):
    monkeypatch.setattr(
        agent_attachment_service, "FileService", lambda session: FakeFileService(records)
    )


@pytest.mark.asyncio
async def test_cross_workspace_legacy_url_rejected_without_presign(patched, monkeypatch):
    """攻击面: 传入其他工作区的对象 URL → 拒绝, 且响应绝不携带 storageUrl。"""
    _set_file_service(monkeypatch, {})
    other_ws_object = "workspace/ws_other/files/file_other/secret.txt"
    results = await agent_attachment_service.parse_agent_attachments(
        [{"id": "att1", "name": "secret.txt", "url": f"minio://qianzhi/{other_ws_object}"}],
        workspace_id="ws_mine",
    )
    assert len(results) == 1
    assert results[0]["error"] == "附件不属于当前工作区，请重新上传到文件库"
    assert "storageUrl" not in results[0]
    assert patched.signed == []  # 从未对跨工作区对象发起签发


@pytest.mark.asyncio
async def test_own_workspace_legacy_url_gets_presign(patched, monkeypatch):
    _set_file_service(monkeypatch, {})
    own_object = "workspace/ws_mine/files/file_1/notes.txt"
    results = await agent_attachment_service.parse_agent_attachments(
        [{"id": "att2", "name": "notes.txt", "url": f"minio://qianzhi/{own_object}"}],
        workspace_id="ws_mine",
    )
    assert results[0]["error"] is None
    assert results[0]["storageUrl"] == f"https://signed.local/{own_object}?expires=24h"
    assert patched.signed == [own_object]


@pytest.mark.asyncio
async def test_file_attachment_missing_in_workspace_leaks_nothing(patched, monkeypatch):
    """历史泄漏场景: file_ 附件不属于当前工作区, 错误响应不得携带 storageUrl。"""
    _set_file_service(monkeypatch, {})  # 文件库查无此记录
    malicious_url = "minio://qianzhi/workspace/ws_victim/files/file_v/data.xlsx"
    results = await agent_attachment_service.parse_agent_attachments(
        [{"id": "file_123", "name": "data.xlsx", "url": malicious_url}],
        session=object(),  # 仅用于触发 FileService 构造
        workspace_id="ws_attacker",
    )
    assert len(results) == 1
    assert results[0]["error"] == "文件库中不存在该附件或无权访问"
    assert "storageUrl" not in results[0]
    assert patched.signed == []


@pytest.mark.asyncio
async def test_file_attachment_signed_from_record_key_not_client_url(patched, monkeypatch):
    """file_ 附件必须按库内 record.key 签发, 客户端 URL 不参与。"""
    record = SimpleNamespace(
        id="file_123",
        workspace_id="ws_mine",
        name="report.pdf",
        mime_type="application/pdf",
        key="workspace/ws_mine/files/file_123/report.pdf",
    )
    _set_file_service(monkeypatch, {"file_123": record})
    # 客户端即便塞入跨工作区 URL, 也不得被签发。
    malicious_url = "minio://qianzhi/workspace/ws_victim/files/file_v/secret.xlsx"
    results = await agent_attachment_service.parse_agent_attachments(
        [{"id": "file_123", "name": "att.pdf", "url": malicious_url}],
        session=object(),
        workspace_id="ws_mine",
    )
    assert results[0]["error"] is None
    assert results[0]["name"] == "report.pdf"
    assert results[0]["storageUrl"].startswith(f"https://signed.local/{record.key}")
    assert patched.signed == [record.key]


@pytest.mark.asyncio
async def test_file_attachment_without_key_has_no_storage_url(patched, monkeypatch):
    """无存储 key 的库内记录(纯元数据)不应产生 storageUrl。"""
    record = SimpleNamespace(
        id="file_456",
        workspace_id="ws_mine",
        name="virtual.txt",
        mime_type="text/plain",
        key="",
    )
    _set_file_service(monkeypatch, {"file_456": record})
    results = await agent_attachment_service.parse_agent_attachments(
        [{"id": "file_456", "name": "virtual.txt", "url": ""}],
        session=object(),
        workspace_id="ws_mine",
    )
    assert results[0]["error"] is None
    assert "storageUrl" not in results[0]
    assert patched.signed == []
