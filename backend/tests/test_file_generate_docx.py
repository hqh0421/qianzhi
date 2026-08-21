"""Tests for the file_generate_docx tool."""

from __future__ import annotations

import io
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from docx import Document
from docx.shared import Pt

from app.core.agent.tools.file.docx_style_utils import set_east_asia_font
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


def _make_template_bytes():
    """构造一个带自定义字体的模板 DOCX bytes。"""
    doc = Document()

    h1 = doc.styles["Heading 1"]
    h1.font.name = "SimHei"
    h1.font.size = Pt(16)
    h1.font.bold = True
    set_east_asia_font(h1.font, "黑体")

    normal = doc.styles["Normal"]
    normal.font.name = "SimSun"
    normal.font.size = Pt(12)
    set_east_asia_font(normal.font, "宋体")

    doc.add_paragraph("一、教学目标", style="Heading 1")
    doc.add_paragraph("这是正文内容。")

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


@pytest.fixture
def fake_file_service(monkeypatch):
    """Patch FileService in file_generate_docx to return a template from memory."""
    template_bytes = _make_template_bytes()

    class _FakeFileService:
        def __init__(self, _session):
            pass

        async def get_file(self, file_id, workspace_id):
            return SimpleNamespace(
                id=file_id,
                name="template.docx",
                key="fake-key/template.docx",
                mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )

        async def get_file_content(self, file_id, workspace_id):
            return template_bytes

    monkeypatch.setattr(
        "app.core.agent.tools.file.file_generate_docx.FileService",
        _FakeFileService,
    )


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
    assert record.meta["template_file_id"] is None

    assert len(fake_storage) == 1
    upload = fake_storage[0]
    assert upload["filename"] == "report.docx"
    assert upload["mime_type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert upload["workspace_id"] == "ws-1"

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


@pytest.mark.asyncio
async def test_generate_docx_fallback_chinese_fonts(fake_storage):
    session = _FakeSession()
    result = await _file_generate_docx_executor(
        {
            "name": "report.docx",
            "title": "标题",
            "content": "一、教材分析\n这是正文内容。",
            "workspace_id": "ws-1",
        },
        session=session,
    )

    assert result.ok is True
    doc = Document(io.BytesIO(fake_storage[0]["data"]))

    # 标题应使用黑体
    title_para = doc.paragraphs[0]
    assert title_para.text == "标题"
    assert title_para.runs[0].font.name == "SimHei"

    # 一级标题应使用黑体且加粗
    heading_para = doc.paragraphs[1]
    assert heading_para.text == "一、教材分析"
    assert heading_para.runs[0].font.name == "SimHei"
    assert heading_para.runs[0].font.bold is True

    # 正文应使用宋体
    body_para = doc.paragraphs[2]
    assert body_para.text == "这是正文内容。"
    assert body_para.runs[0].font.name == "SimSun"


@pytest.mark.asyncio
async def test_generate_docx_with_template(fake_storage, fake_file_service):
    session = _FakeSession()
    result = await _file_generate_docx_executor(
        {
            "name": "lesson.docx",
            "content": "一、教学目标\n学生能够掌握基础知识。",
            "template_file_id": "tpl-1",
            "workspace_id": "ws-1",
        },
        session=session,
    )

    assert result.ok is True
    assert result.data["name"] == "lesson.docx"
    record = session.added[0]
    assert record.meta["template_file_id"] == "tpl-1"

    doc = Document(io.BytesIO(fake_storage[0]["data"]))
    texts = [p.text for p in doc.paragraphs if p.text.strip()]
    assert texts == ["一、教学目标", "学生能够掌握基础知识。"]

    # 模板 Heading 1 是 SimHei 16pt，这里一级标题应沿用该字体
    heading_para = doc.paragraphs[0]
    assert heading_para.text == "一、教学目标"
    assert heading_para.runs[0].font.name == "SimHei"
