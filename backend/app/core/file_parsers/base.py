"""文件解析器基础接口。

对齐 Sim 的 FileParser 接口，每个解析器实现 parse_buffer 方法。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class FileParseResult:
    """文件解析结果。"""

    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class FileParser(Protocol):
    """文件解析器接口。"""

    async def parse_buffer(self, buffer: bytes, filename: str = "") -> FileParseResult:
        """从字节缓冲区解析文件内容。

        Args:
            buffer: 文件字节内容
            filename: 文件名（用于格式检测）

        Returns:
            FileParseResult: 解析结果，包含文本内容和元数据
        """
        ...
