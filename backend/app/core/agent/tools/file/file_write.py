"""文件写入工具 - 创建新文件并保存内容。"""

from __future__ import annotations

import mimetypes
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.storage import FileStorageService
from app.libs.logging import get_logger
from app.models.workspace_file import WorkspaceFile

logger = get_logger("file_system.tools.file_write")


class _FileWriteInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(description="文件名（如 report.txt、data.json）")
    content: str = Field(description="文件文本内容")
    folder_id: str | None = Field(default=None, description="父文件夹 ID（可选，未指定时保存到根目录）")
    content_type: str | None = Field(default=None, description="MIME 类型（可选，未指定时自动推断）")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")


async def _file_write_executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    """创建新文件，将文本内容保存到工作区存储。"""
    name = payload.get("name", "").strip()
    content = payload.get("content", "")
    if not name:
        return AgentToolExecutionResult(ok=False, summary="缺少 name 参数")
    if not content:
        return AgentToolExecutionResult(ok=False, summary="缺少 content 参数")

    try:
        workspace_id = payload.get("workspace_id", "")
        folder_id = payload.get("folder_id")

        # 编码内容为字节
        content_bytes = content.encode("utf-8")

        # 推断或使用指定的 MIME 类型
        content_type = payload.get("content_type")
        if content_type:
            mime_type = content_type
        else:
            mime_type, _ = mimetypes.guess_type(name)
            if not mime_type:
                mime_type = "text/plain"

        # 生成 file_id 并上传到存储
        file_id = f"file_{uuid.uuid4().hex[:12]}"
        storage = FileStorageService()
        key = await storage.upload_file(workspace_id, file_id, name, content_bytes, mime_type)

        # 创建数据库记录
        from app.core.agent.tools.file._ownership import actor_file_ownership

        record = WorkspaceFile(
            id=file_id,
            workspace_id=workspace_id,
            name=name,
            key=key,
            mime_type=mime_type,
            size=len(content_bytes),
            folder_id=folder_id,
            metadata={"content_length": len(content)},
            **actor_file_ownership(),
        )
        session.add(record)
        await session.flush()

        return AgentToolExecutionResult(
            ok=True,
            summary=f"文件 {name} 创建成功",
            data={
                "id": record.id,
                "name": record.name,
                "size": record.size,
                "mime_type": record.mime_type,
                "created_at": str(record.created_at),
                "updated_at": str(record.updated_at),
                "metadata": record.metadata or {},
            },
        )
    except Exception as e:
        logger.error("创建文件失败: name=%s error=%s", name, str(e)[:200])
        return AgentToolExecutionResult(
            ok=False,
            summary=f"创建文件失败：{str(e)[:200]}",
            errors=[str(e)[:200]],
        )


def register_file_write_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_write",
        title="文件写入",
        description="创建新文件并写入文本内容。可指定文件夹 ID，未指定时保存到根目录。",
        input_model=_FileWriteInput,
        executor=_file_write_executor,
        category="file",
    ))
