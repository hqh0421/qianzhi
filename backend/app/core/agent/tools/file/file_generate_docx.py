"""DOCX 生成工具 - 在工作区中创建 Word 文档。

支持两种模式：
1. 基于模板生成：传入 template_file_id，工具会读取模板样式并应用到新文档。
2. 无模板生成：使用中文友好的默认样式（宋体正文、黑体标题、1.5 倍行距）。
"""

from __future__ import annotations

import asyncio
import io
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.file._ownership import actor_file_ownership
from app.core.agent.tools.file.docx_style_utils import (
    apply_profile_to_document,
    build_fallback_profile,
    document_to_bytes,
    extract_profile,
)
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.core.file_system.storage import FileStorageService
from app.libs.logging import get_logger
from app.models.workspace_file import WorkspaceFile

logger = get_logger("file_system.tools.file_generate_docx")


class _FileGenerateDocxInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(default="document.docx", description="文件名（如 report.docx），默认为 document.docx")
    title: str | None = Field(default=None, description="文档标题（可选，作为正文中的大标题）")
    content: str = Field(description="文档正文内容，按行拆分为段落；工具会根据行首特征自动识别标题/正文")
    template_file_id: str | None = Field(
        default=None,
        alias="templateFileId",
        description="用作样式模板的 DOCX 文件 ID（可选）",
    )
    folder_id: str | None = Field(default=None, description="父文件夹 ID（可选，未指定时保存到根目录）")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")


async def _file_generate_docx_executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    """使用 python-docx 在内存中生成 DOCX 文件并保存到工作区。"""
    name = (payload.get("name") or "document.docx").strip() or "document.docx"
    if not name.endswith(".docx"):
        name += ".docx"

    content = payload.get("content", "")
    if not content:
        return AgentToolExecutionResult(ok=False, summary="缺少 content 参数")

    try:
        workspace_id = payload.get("workspace_id") or payload.get("workspaceId") or ""
        folder_id = payload.get("folder_id")
        title = payload.get("title")
        template_file_id = payload.get("template_file_id") or payload.get("templateFileId")

        from docx import Document

        if template_file_id:
            file_service = FileService(session)
            template_record = await file_service.get_file(template_file_id, workspace_id)
            if not template_record:
                return AgentToolExecutionResult(ok=False, summary="模板文件不存在")
            if not template_record.key:
                return AgentToolExecutionResult(ok=False, summary="模板文件无存储 key，可能是文件夹")
            template_bytes = await file_service.get_file_content(template_file_id, workspace_id)
            if not template_bytes:
                return AgentToolExecutionResult(ok=False, summary="模板文件内容为空")

            def _build_from_template():
                document = Document(io.BytesIO(template_bytes))
                profile = extract_profile(document)
                apply_profile_to_document(document, content, title, profile)
                return document_to_bytes(document)

            docx_bytes = await asyncio.to_thread(_build_from_template)
        else:
            def _build_blank():
                document = Document()
                profile = build_fallback_profile(document)
                apply_profile_to_document(document, content, title, profile)
                return document_to_bytes(document)

            docx_bytes = await asyncio.to_thread(_build_blank)

        # 上传文件到存储
        file_id = f"file_{uuid.uuid4().hex[:12]}"
        mime_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        storage = FileStorageService()
        key = await storage.upload_file(workspace_id, file_id, name, docx_bytes, mime_type)

        paragraph_count = len([line for line in content.split("\n") if line.strip()])
        meta = {
            "source": "file_generate_docx",
            "has_title": bool(title),
            "paragraph_count": paragraph_count,
            "template_file_id": template_file_id,
        }

        # 创建数据库记录
        record = WorkspaceFile(
            id=file_id,
            workspace_id=workspace_id,
            name=name,
            key=key,
            mime_type=mime_type,
            size=len(docx_bytes),
            folder_id=folder_id,
            meta=meta,
    **actor_file_ownership(),
        )
        session.add(record)
        await session.flush()

        return AgentToolExecutionResult(
            ok=True,
            summary=f"Word 文档 {name} 创建成功",
            data={
                "id": record.id,
                "name": record.name,
                "size": record.size,
                "mime_type": record.mime_type,
                "created_at": str(record.created_at),
                "updated_at": str(record.updated_at),
                "metadata": record.meta or {},
            },
        )
    except Exception as e:
        logger.error("生成 DOCX 失败: name=%s error=%s", name, str(e)[:200])
        return AgentToolExecutionResult(
            ok=False,
            summary=f"生成 DOCX 失败：{str(e)[:200]}",
            errors=[str(e)[:200]],
        )


def register_file_generate_docx_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_generate_docx",
        title="生成 Word 文档",
        description=(
            "根据标题和正文内容在工作区中创建 DOCX 格式的 Word 文档。"
            "可指定模板文件 ID，让生成结果沿用模板样式。"
        ),
        input_model=_FileGenerateDocxInput,
        executor=_file_generate_docx_executor,
        category="file",
    ))
