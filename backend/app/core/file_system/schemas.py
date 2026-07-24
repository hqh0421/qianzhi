"""文件系统相关的 Pydantic 模式定义。"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class FileUploadResponse(BaseModel):
    """文件上传响应。"""

    id: str
    name: str
    size: int
    mime_type: str
    key: str
    created_at: datetime
    url: Optional[str] = Field(default=None, description="Presigned URL（可选）")


class FileListItem(BaseModel):
    """文件列表项。"""

    id: str
    name: str
    size: int
    mime_type: str
    folder_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    metadata: dict = Field(default_factory=dict)
    created_by: str | None = None
    resource_scope: str = "team"


class FileListResponse(BaseModel):
    """文件列表响应。"""

    files: list[FileListItem]
    total: int


class FileRenameRequest(BaseModel):
    """文件重命名请求。"""

    name: str


class FileMoveRequest(BaseModel):
    """文件移动请求。"""

    folder_id: Optional[str] = None


class FileCreateRequest(BaseModel):
    """文本文件创建请求。"""

    name: str
    content: str
    mime_type: str = "text/plain"


class FileFolderCreateRequest(BaseModel):
    """文件夹创建请求。"""

    name: str


class UserFile(BaseModel):
    """Sim 兼容的文件对象，用于节点间传递。"""

    id: str
    name: str
    url: str
    size: int
    type: str = Field(description="MIME type")
    key: str
