"""文件解压工具 - 解压 zip 归档并提取所有文件。"""

from __future__ import annotations

import io
import uuid
import zipfile
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.file._ownership import actor_file_ownership
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.core.file_system.storage import FileStorageService
from app.libs.logging import get_logger
from app.models.workspace_file import WorkspaceFile

logger = get_logger("file_system.tools.file_decompress")


class _FileDecompressInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    file_id: str = Field(description="zip 文件的 ID")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")


async def _file_decompress_executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    """解压 zip 文件，将其中的所有文件提取并保存到工作区。"""
    file_id = payload.get("file_id", "")
    if not file_id:
        return AgentToolExecutionResult(ok=False, summary="缺少 file_id 参数")

    try:
        workspace_id = payload.get("workspace_id") or payload.get("workspaceId") or ""

        # 1. 获取文件记录
        file_service = FileService(session)
        zip_record = await file_service.get_file(file_id, workspace_id)
        if not zip_record:
            return AgentToolExecutionResult(ok=False, summary="文件不存在")

        # 2. 下载 zip 内容
        zip_bytes = await file_service.get_file_content(file_id, workspace_id)

        # 3. 解压所有文件
        storage = FileStorageService()
        created_files = []
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue

                # 解析文件名（处理中文编码）
                try:
                    entry_name = info.filename.encode("cp437").decode("utf-8")
                except (UnicodeDecodeError, UnicodeEncodeError):
                    entry_name = info.filename

                entry_bytes = zf.read(info)

                # 上传到存储
                entry_id = f"file_{uuid.uuid4().hex[:12]}"
                key = await storage.upload_file(
                    workspace_id, entry_id, entry_name,
                    entry_bytes, "application/octet-stream",
                )

                # 创建数据库记录
                record = WorkspaceFile(
                    id=entry_id,
                    workspace_id=workspace_id,
                    name=entry_name,
                    key=key,
                    mime_type="application/octet-stream",
                    size=len(entry_bytes),
                    metadata={
                        "type": "decompressed",
                        "source_zip_id": file_id,
                        "zip_path": info.filename,
                    },
    **actor_file_ownership(),
                )
                session.add(record)
                await session.flush()

                created_files.append({
                    "id": record.id,
                    "name": record.name,
                    "size": record.size,
                })

        return AgentToolExecutionResult(
            ok=True,
            summary=f"解压完成，共提取 {len(created_files)} 个文件",
            data={
                "file_count": len(created_files),
                "files": created_files,
            },
        )
    except zipfile.BadZipFile:
        return AgentToolExecutionResult(
            ok=False,
            summary="无效的 zip 文件格式",
            errors=["BadZipFile"],
        )
    except Exception as e:
        logger.error("文件解压失败: file_id=%s error=%s", file_id, str(e)[:200])
        return AgentToolExecutionResult(
            ok=False,
            summary=f"文件解压失败：{str(e)[:200]}",
            errors=[str(e)[:200]],
        )


def register_file_decompress_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_decompress",
        title="文件解压",
        description="解压 zip 归档文件，将所有内容文件提取并保存到当前工作区。返回创建的文件列表。",
        input_model=_FileDecompressInput,
        executor=_file_decompress_executor,
        category="file",
    ))
