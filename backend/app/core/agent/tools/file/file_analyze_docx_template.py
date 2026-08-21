"""DOCX 模板分析工具 - 提取模板文档的样式信息。"""

from __future__ import annotations

import asyncio
import io
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.file.docx_style_utils import extract_profile
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_analyze_docx_template")


class _FileAnalyzeDocxTemplateInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    file_id: str = Field(description="模板文件 ID")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")


async def _file_analyze_docx_template_executor(
    payload: dict[str, Any], session=None
) -> AgentToolExecutionResult:
    """读取工作区中的 DOCX 模板，提取结构化样式配置。"""
    file_id = payload.get("file_id", "").strip()
    workspace_id = payload.get("workspace_id") or payload.get("workspaceId") or ""

    if not file_id:
        return AgentToolExecutionResult(ok=False, summary="缺少 file_id 参数")

    try:
        file_service = FileService(session)
        file_record = await file_service.get_file(file_id, workspace_id)
        if not file_record:
            return AgentToolExecutionResult(ok=False, summary="模板文件不存在")
        if not file_record.key:
            return AgentToolExecutionResult(ok=False, summary="模板文件无存储 key，可能是文件夹")

        # 简单校验 DOCX 类型
        name = file_record.name or ""
        mime = file_record.mime_type or ""
        if not (name.lower().endswith(".docx") or name.lower().endswith(".doc") or
                "wordprocessingml" in mime or mime == "application/msword"):
            return AgentToolExecutionResult(ok=False, summary="模板文件必须是 DOCX 格式")

        content_bytes = await file_service.get_file_content(file_id, workspace_id)
        if not content_bytes:
            return AgentToolExecutionResult(ok=False, summary="模板文件内容为空")

        from docx import Document

        def _analyze():
            document = Document(io.BytesIO(content_bytes))
            return extract_profile(document).to_dict()

        profile = await asyncio.to_thread(_analyze)

        return AgentToolExecutionResult(
            ok=True,
            summary=f"模板 {file_record.name} 样式分析完成",
            data={
                "file_id": file_id,
                "file_name": file_record.name,
                "profile": profile,
            },
        )
    except Exception as e:
        logger.error("分析 DOCX 模板失败: file_id=%s error=%s", file_id, str(e)[:200])
        return AgentToolExecutionResult(
            ok=False,
            summary=f"分析 DOCX 模板失败：{str(e)[:200]}",
            errors=[str(e)[:200]],
        )


def register_file_analyze_docx_template_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_analyze_docx_template",
        title="分析 DOCX 模板样式",
        description="读取工作区中的 DOCX 模板文件，提取页面设置、字体、字号、加粗、行距、标题样式等结构化配置。",
        input_model=_FileAnalyzeDocxTemplateInput,
        executor=_file_analyze_docx_template_executor,
        category="file",
    ))
