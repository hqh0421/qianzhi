"""DOCX 生成工具 - 在工作区中创建 Word 文档。"""

from __future__ import annotations

import io
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.storage import FileStorageService
from app.libs.logging import get_logger
from app.models.workspace_file import WorkspaceFile

logger = get_logger("file_system.tools.file_generate_docx")


class _FileGenerateDocxInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(default="document.docx", description="文件名（如 report.docx），默认为 document.docx")
    title: str | None = Field(default=None, description="文档标题（可选，作为正文中的大标题）")
    content: str = Field(description="文档正文内容，按空行分段为多个段落")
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

        from docx import Document

        document = Document()

        if title:
            document.add_heading(str(title), level=1)

        # 按空行分段，忽略首尾空白
        paragraphs = [p.strip() for p in str(content).split("\n\n") if p.strip()]
        for paragraph_text in paragraphs:
            document.add_paragraph(paragraph_text)

        # 保存到内存缓冲区
        buffer = io.BytesIO()
        document.save(buffer)
        docx_bytes = buffer.getvalue()

        # 上传文件到存储
        file_id = f"file_{uuid.uuid4().hex[:12]}"
        mime_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        storage = FileStorageService()
        key = await storage.upload_file(workspace_id, file_id, name, docx_bytes, mime_type)

        # 创建数据库记录
        record = WorkspaceFile(
            id=file_id,
            workspace_id=workspace_id,
            name=name,
            key=key,
            mime_type=mime_type,
            size=len(docx_bytes),
            folder_id=folder_id,
            meta={
                "source": "file_generate_docx",
                "has_title": bool(title),
                "paragraph_count": len(paragraphs),
            },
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
        description="根据标题和正文内容在工作区中创建 DOCX 格式的 Word 文档。",
        input_model=_FileGenerateDocxInput,
        executor=_file_generate_docx_executor,
        category="file",
    ))
