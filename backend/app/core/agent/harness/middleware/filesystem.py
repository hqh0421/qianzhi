"""文件系统 middleware（V1 占位）。

当前 AgentRuntime 已内置 15 个 file_* 工具，harness 不再重复注册。
后续如需按场景注入受限文件路径，可在此扩展。
"""

from __future__ import annotations

from app.core.agent.harness.middleware.base import AgentMiddleware


class FilesystemMiddleware(AgentMiddleware):
    """文件系统能力占位 middleware。"""

    name = "filesystem"
