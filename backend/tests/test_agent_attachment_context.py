from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO

from fastapi import UploadFile
from starlette.datastructures import Headers

from app.api.v1 import file as file_api
from app.core.agent.tools.file.parser import FileParser, FileParseResult
from app.core.file_system.service import FileService
from app.schemas.agent_session import AgentAttachmentSchema
from app.services import agent_attachment_service
from app.services.agent_attachment_service import format_agent_attachment_context
from app.services.workspace_agent.payload import build_workspace_agent_user_message


async def test_chat_attachment_upload_creates_workspace_file_asset(monkeypatch):
    calls: dict[str, object] = {}

    class FakeSession:
        async def commit(self):
            calls["committed"] = True

    class FakeSessionContext:
        async def __aenter__(self):
            return FakeSession()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    async def fake_upload_file(self, **kwargs):
        calls.update(kwargs)
        return {
            "id": "file_chat123",
            "key": "workspace/workspace-a/files/file_chat123_方案.pdf",
            "name": "方案.pdf",
            "size": len(kwargs["file_content"]),
        }

    monkeypatch.setattr(file_api.session_factory, "create_session", lambda: FakeSessionContext())
    monkeypatch.setattr(file_api, "current_workspace_id", lambda: "workspace-a")
    monkeypatch.setattr(FileService, "upload_file", fake_upload_file)

    upload = UploadFile(
        filename="方案.pdf",
        file=BytesIO(b"pdf-content"),
        headers=Headers({"content-type": "application/pdf"}),
    )
    result = await file_api.upload_attachment(upload)

    assert result["id"] == "file_chat123"
    assert result["url"].endswith("/workspace/workspace-a/files/file_chat123_方案.pdf")
    assert result["libraryFile"] is True
    assert calls["workspace_id"] == "workspace-a"
    assert calls["context"] == "chat_attachment"
    assert calls["metadata"] == {"source": "chat_attachment"}
    assert calls["committed"] is True


async def test_file_parser_uses_current_extract_processor_contract(monkeypatch):
    calls: dict[str, str] = {}

    @dataclass
    class FakeDocument:
        page_content: str
        content_type: str = "text"
        metadata: dict = field(default_factory=lambda: {"page_count": 1})

    def fake_extract(*, file_path, source_name, parser_id=None):
        calls["source_name"] = source_name
        calls["parser_id"] = str(parser_id)
        assert str(file_path).endswith(".pdf")
        return [FakeDocument(page_content="解析后的 PDF 正文")]

    from app.core.rag.extractor.extract_processor import ExtractProcessor

    monkeypatch.setattr(ExtractProcessor, "extract", fake_extract)

    result = await FileParser.parse(b"pdf-bytes", filename="回归测试.pdf", mime_type="application/pdf")

    assert result.error is None
    assert result.content == "解析后的 PDF 正文"
    assert calls == {"source_name": "回归测试.pdf", "parser_id": "None"}


async def test_parse_agent_attachments_downloads_pdf_from_minio(monkeypatch):
    calls: dict[str, str] = {}

    class FakeStorage:
        def is_minio_url(self, url: str) -> bool:
            return url.startswith("minio://")

        def extract_object_name_from_url(self, url: str) -> str:
            return url.split("/", 3)[-1]

        async def download_bytes(self, object_name: str):
            calls["object_name"] = object_name
            return b"pdf-bytes", object_name

    async def fake_parse_file(buffer: bytes, filename: str, mime_type: str):
        calls["filename"] = filename
        calls["mime_type"] = mime_type
        assert buffer == b"pdf-bytes"
        return FileParseResult(content="这是 PDF 中的关键正文", metadata={"page_count": 2})

    monkeypatch.setattr(agent_attachment_service, "ObjectStorageService", FakeStorage)
    monkeypatch.setattr(agent_attachment_service, "parse_file", fake_parse_file)

    attachment = AgentAttachmentSchema(
        id="file-1",
        url="minio://qianzhi/chat_attachments/2026/07/15/file-1.pdf",
        name="方案.pdf",
        size=128,
        contentType="application/pdf",
    )
    result = await agent_attachment_service.parse_agent_attachments([attachment])

    assert calls == {
        "object_name": "chat_attachments/2026/07/15/file-1.pdf",
        "filename": "方案.pdf",
        "mime_type": "application/pdf",
    }
    assert result[0]["content"] == "这是 PDF 中的关键正文"
    assert result[0]["chars"] == len("这是 PDF 中的关键正文")
    assert result[0]["error"] is None


async def test_parse_agent_attachments_prefers_workspace_file_asset(monkeypatch):
    calls: dict[str, str] = {}

    @dataclass
    class FakeWorkspaceFile:
        id: str = "file_library123"
        name: str = "文件库方案.pdf"
        mime_type: str = "application/pdf"

    class FakeFileService:
        def __init__(self, session):
            calls["session"] = str(session)

        async def get_file(self, file_id: str, workspace_id: str):
            calls["file_id"] = file_id
            calls["workspace_id"] = workspace_id
            return FakeWorkspaceFile()

        async def get_file_content(self, file_id: str):
            calls["content_file_id"] = file_id
            return b"library-pdf"

    async def fake_parse_file(buffer: bytes, filename: str, mime_type: str):
        assert buffer == b"library-pdf"
        assert filename == "文件库方案.pdf"
        assert mime_type == "application/pdf"
        return FileParseResult(content="从工作区文件库读取的正文", metadata={"page_count": 3})

    monkeypatch.setattr(agent_attachment_service, "FileService", FakeFileService)
    monkeypatch.setattr(agent_attachment_service, "parse_file", fake_parse_file)

    attachment = AgentAttachmentSchema(
        id="file_library123",
        url="minio://qianzhi/client-supplied-path.pdf",
        name="客户端名称.pdf",
        size=256,
        contentType="application/pdf",
    )
    result = await agent_attachment_service.parse_agent_attachments(
        [attachment],
        session=object(),
        workspace_id="workspace-a",
    )

    assert calls["file_id"] == "file_library123"
    assert calls["workspace_id"] == "workspace-a"
    assert calls["content_file_id"] == "file_library123"
    assert result[0]["name"] == "文件库方案.pdf"
    assert result[0]["content"] == "从工作区文件库读取的正文"
    assert result[0]["metadata"]["source"] == "workspace_file"


def test_workspace_agent_user_message_contains_parsed_attachment_content():
    parsed = [
        {
            "id": "file-1",
            "name": "方案.pdf",
            "chars": 12,
            "error": None,
            "metadata": {"page_count": 1},
            "content": "PDF 正文中的验收标准",
            "truncated": False,
        }
    ]

    message, metadata = build_workspace_agent_user_message(
        "请总结验收标准",
        [{"id": "file-1", "name": "方案.pdf"}],
        [],
        parsed,
    )

    assert "请总结验收标准" in message
    assert "上传附件正文上下文" in message
    assert "PDF 正文中的验收标准" in message
    assert metadata["parsedAttachmentCount"] == 1
    assert metadata["parsedAttachmentChars"] == 12
    assert metadata["attachmentContextLen"] > 0


def test_attachment_context_keeps_parse_failures_visible():
    context = format_agent_attachment_context(
        [
            {
                "name": "损坏.pdf",
                "chars": 0,
                "error": "附件读取或解析失败",
                "content": "",
                "truncated": False,
            }
        ]
    )

    assert "损坏.pdf" in context
    assert "附件读取或解析失败" in context
    assert "未提取到可用文本" in context


async def test_parse_agent_attachments_rejects_cross_workspace_minio_key(monkeypatch):
    calls = {"downloaded": False}

    class FakeStorage:
        def is_minio_url(self, url: str) -> bool:
            return True

        def extract_object_name_from_url(self, url: str) -> str:
            return "workspace/workspace-b/files/file-secret.pdf"

        async def download_bytes(self, object_name: str):
            calls["downloaded"] = True
            return b"secret", object_name

    monkeypatch.setattr(agent_attachment_service, "ObjectStorageService", FakeStorage)
    attachment = AgentAttachmentSchema(
        id="legacy-client-id",
        url="minio://qianzhi/workspace/workspace-b/files/file-secret.pdf",
        name="secret.pdf",
        size=6,
        contentType="application/pdf",
    )

    result = await agent_attachment_service.parse_agent_attachments(
        [attachment], session=object(), workspace_id="workspace-a"
    )

    assert calls["downloaded"] is False
    assert result[0]["error"] == "附件不属于当前工作区，请重新上传到文件库"
