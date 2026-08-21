"""Tests for the file_analyze_docx_template tool."""

from __future__ import annotations

import io
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from docx import Document
from docx.shared import Pt

from app.core.agent.tools.file.docx_style_utils import set_east_asia_font
from app.core.agent.tools.file.file_analyze_docx_template import _file_analyze_docx_template_executor


class _FakeSession:
    def __init__(self):
        self.added = []
        self.flush = AsyncMock()

    def add(self, record):
        self.added.append(record)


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
    normal.paragraph_format.line_spacing = 1.5
    set_east_asia_font(normal.font, "宋体")

    doc.add_paragraph("小学讲义（教案）模板", style="Heading 1")
    doc.add_paragraph("正文字体：宋体，小四号（12pt）")

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


@pytest.fixture
def fake_file_service(monkeypatch):
    """Patch FileService in file_analyze_docx_template to return a template from memory."""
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
        "app.core.agent.tools.file.file_analyze_docx_template.FileService",
        _FakeFileService,
    )


@pytest.mark.asyncio
async def test_analyze_docx_template_success(fake_file_service):
    session = _FakeSession()
    result = await _file_analyze_docx_template_executor(
        {"file_id": "tpl-1", "workspace_id": "ws-1"},
        session=session,
    )

    assert result.ok is True
    assert result.summary.startswith("模板 template.docx 样式分析完成")
    assert result.data["file_id"] == "tpl-1"
    assert result.data["file_name"] == "template.docx"

    profile = result.data["profile"]
    assert "page" in profile
    assert "roles" in profile
    assert "available_styles" in profile
    assert "samples" in profile

    roles = profile["roles"]
    assert roles["heading1"]["font_name"] == "SimHei"
    assert roles["heading1"]["east_asia_font"] == "黑体"
    assert roles["heading1"]["bold"] is True
    assert roles["heading1"]["font_size_pt"] == 16.0

    assert roles["body"]["font_name"] == "SimSun"
    assert roles["body"]["east_asia_font"] == "宋体"
    assert roles["body"]["font_size_pt"] == 12.0
    assert roles["body"]["line_spacing"] == 1.5

    assert len(profile["samples"]) >= 1


@pytest.mark.asyncio
async def test_analyze_docx_template_missing_file_id():
    session = _FakeSession()
    result = await _file_analyze_docx_template_executor(
        {"workspace_id": "ws-1"},
        session=session,
    )

    assert result.ok is False
    assert "缺少 file_id" in result.summary


@pytest.mark.asyncio
async def test_analyze_docx_template_not_docx():
    session = _FakeSession()

    class _FakeFileService:
        def __init__(self, _session):
            pass

        async def get_file(self, file_id, workspace_id):
            return SimpleNamespace(
                id=file_id,
                name="template.txt",
                key="fake-key/template.txt",
                mime_type="text/plain",
            )

    import app.core.agent.tools.file.file_analyze_docx_template as analyze_module
    analyze_module.FileService = _FakeFileService

    result = await _file_analyze_docx_template_executor(
        {"file_id": "tpl-1", "workspace_id": "ws-1"},
        session=session,
    )

    assert result.ok is False
    assert "必须是 DOCX 格式" in result.summary
