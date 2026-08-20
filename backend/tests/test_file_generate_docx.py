"""Tests for the file_generate_docx tool."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from app.core.agent.tools.file.file_generate_docx import _file_generate_docx_executor


class _FakeSession:
    def __init__(self):
        self.added = []
        self.flush = AsyncMock()

    def add(self, record):
        self.added.append(record)


@pytest.fixture
def fake_storage(monkeypatch):
    """Patch FileStorageService.upload_file to capture uploaded bytes and return a stable key."""
    calls = []

    async def _fake_upload(self, workspace_id, file_id, filename, data, mime_type, subfolder=""):
        calls.append({
            "workspace_id": workspace_id,
            "file_id": file_id,
            "filename": filename,
            "data": data,
            "mime_type": mime_type,
            "subfolder": subfolder,
        })
        return f"fake-key/{filename}"

    monkeypatch.setattr(
        "app.core.agent.tools.file.file_generate_docx.FileStorageService.upload_file",
        _fake_upload,
    )
    return calls


@pytest.mark.asyncio
async def test_generate_docx_success(fake_storage):
    session = _FakeSession()
    result = await _file_generate_docx_executor(
        {
            "name": "report.docx",
            "title": "Test Report",
            "content": "First paragraph.\n\nSecond paragraph.",
            "workspace_id": "ws-1",
            "folder_id": "folder-1",
        },
        session=session,
    )

    assert result.ok is True
    assert result.summary.startswith("Word 文档 report.docx 创建成功")
    assert result.data["mime_type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert result.data["name"] == "report.docx"
    assert result.data["size"] > 0

    assert len(session.added) == 1
    record = session.added[0]
    assert record.name == "report.docx"
    assert record.mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert record.workspace_id == "ws-1"
    assert record.folder_id == "folder-1"
    assert record.meta["source"] == "file_generate_docx"
    assert record.meta["has_title"] is True
    assert record.meta["paragraph_count"] == 2

    assert len(fake_storage) == 1
    upload = fake_storage[0]
    assert upload["filename"] == "report.docx"
    assert upload["mime_type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert upload["workspace_id"] == "ws-1"

    # Verify the produced bytes are a valid DOCX by re-reading them.
    import io

    from docx import Document

    doc = Document(io.BytesIO(upload["data"]))
    texts = [p.text for p in doc.paragraphs if p.text.strip()]
    assert texts == ["Test Report", "First paragraph.", "Second paragraph."]


@pytest.mark.asyncio
async def test_generate_docx_missing_content(fake_storage):
    session = _FakeSession()
    result = await _file_generate_docx_executor(
        {"name": "report.docx", "workspace_id": "ws-1"},
        session=session,
    )

    assert result.ok is False
    assert "缺少 content" in result.summary
    assert len(fake_storage) == 0
    assert len(session.added) == 0


@pytest.mark.asyncio
async def test_generate_docx_adds_extension(fake_storage):
    session = _FakeSession()
    result = await _file_generate_docx_executor(
        {
            "name": "report",
            "content": "Body text.",
            "workspace_id": "ws-1",
        },
        session=session,
    )

    assert result.ok is True
    assert result.data["name"] == "report.docx"
    assert fake_storage[0]["filename"] == "report.docx"
