"""文件工具集 — Agent 可调用的文件操作工具。"""

from app.core.agent.tools.file.file_append import register_file_append_tool
from app.core.agent.tools.file.file_compress import register_file_compress_tool
from app.core.agent.tools.file.file_decompress import register_file_decompress_tool
from app.core.agent.tools.file.file_fetch import register_file_fetch_tool
from app.core.agent.tools.file.file_get_content import register_file_get_content_tool
from app.core.agent.tools.file.file_manage_sharing import register_file_manage_sharing_tool
from app.core.agent.tools.file.file_read import register_file_read_tool
from app.core.agent.tools.file.file_write import register_file_write_tool

__all__ = [
    "register_file_read_tool",
    "register_file_get_content_tool",
    "register_file_write_tool",
    "register_file_fetch_tool",
    "register_file_append_tool",
    "register_file_compress_tool",
    "register_file_decompress_tool",
    "register_file_manage_sharing_tool",
]
