"""多解析器路由 - 按文件类型自动选择最佳解析器。

参考 RAGFlow naive.py PARSERS 设计，提供：
1. 按文件扩展名自动选择解析器
2. 支持自定义解析器注册
3. 解析器降级机制
4. 解析器工厂
"""

import re
from typing import Any, Protocol

from app.core.rag.entities.document import Document
from app.libs.logging import get_logger

logger = get_logger("rag.extractor.parser_router")


class BaseParser(Protocol):
    """解析器协议。"""

    async def parse(self, file_path: str, **kwargs: Any) -> list[Document]:
        """解析文件。"""
        ...


class ParserRegistry:
    """解析器注册表。

    管理文件类型到解析器的映射。
    """

    def __init__(self):
        self._parsers: dict[str, type] = {}
        self._fallback_parser: type | None = None
        self._extension_mapping: dict[str, str] = {}

    def register(
        self,
        parser: type,
        extensions: list[str],
        priority: int = 0,
    ) -> None:
        """注册解析器。

        Args:
            parser: 解析器类
            extensions: 支持的文件扩展名列表
            priority: 优先级（数字越大优先级越高）
        """
        for ext in extensions:
            ext_key = ext.lower().lstrip(".")
            if ext_key in self._extension_mapping:
                # 同扩展名只保留优先级最高的解析器
                current = self._parsers.get(ext_key)
                if priority > getattr(current, "_priority", 0):
                    self._parsers[ext_key] = parser
                    self._extension_mapping[ext_key] = ext_key
            else:
                self._parsers[ext_key] = parser
                self._extension_mapping[ext_key] = ext_key

        # 设置解析器优先级属性
        parser._priority = priority  # type: ignore

    def set_fallback(self, parser: type) -> None:
        """设置默认回退解析器。"""
        self._fallback_parser = parser

    def get_parser(self, file_path: str) -> type | None:
        """根据文件路径获取最佳解析器。

        Args:
            file_path: 文件路径

        Returns:
            解析器类，如果没有匹配的则返回 fallback
        """
        ext = self._extract_extension(file_path)
        if ext in self._parsers:
            return self._parsers[ext]
        return self._fallback_parser

    def get_supported_extensions(self) -> list[str]:
        """获取所有支持的扩展名。"""
        return list(self._extension_mapping.keys())

    @staticmethod
    def _extract_extension(file_path: str) -> str:
        """提取文件扩展名。"""
        match = re.search(r"\.(\w+)$", file_path)
        if match:
            return match.group(1).lower()
        return ""


# 全局解析器注册表
parser_registry = ParserRegistry()


def register_parser(extensions: list[str], priority: int = 0):
    """解析器注册装饰器。

    Usage:
        @register_parser(["pdf"], priority=10)
        class PDFParser:
            ...
    """
    def decorator(cls: type) -> type:
        parser_registry.register(cls, extensions, priority)
        return cls
    return decorator


class ParserRouter:
    """解析器路由。

    根据文件类型自动选择解析器并解析文件。
    """

    def __init__(self, registry: ParserRegistry | None = None):
        self.registry = registry or parser_registry

    async def parse(
        self,
        file_path: str,
        source_name: str | None = None,
        **kwargs: Any,
    ) -> list[Document]:
        """解析文件。

        Args:
            file_path: 文件路径
            source_name: 来源名称
            **kwargs: 解析器额外参数

        Returns:
            解析后的文档列表

        Raises:
            ValueError: 不支持的文件类型
        """
        parser_class = self.registry.get_parser(file_path)
        if parser_class is None:
            ext = self.registry._extract_extension(file_path)
            raise ValueError(f"Unsupported file format: .{ext}")

        try:
            parser = parser_class()
            return await parser.parse(file_path, source_name=source_name, **kwargs)
        except Exception as e:
            logger.warning(
                "Parser %s failed for %s: %s",
                parser_class.__name__,
                file_path,
                e,
            )
            raise

    async def parse_with_fallback(
        self,
        file_path: str,
        source_name: str | None = None,
        **kwargs: Any,
    ) -> list[Document]:
        """解析文件，失败时尝试回退解析器。

        Args:
            file_path: 文件路径
            source_name: 来源名称
            **kwargs: 解析器额外参数

        Returns:
            解析后的文档列表
        """
        try:
            return await self.parse(file_path, source_name, **kwargs)
        except Exception as e:
            logger.warning(
                "Primary parser failed, trying fallback: %s",
                e,
            )
            # 尝试使用 ExtractProcessor 作为回退
            # v3.0.1 P1（A1）：解析重操作出事件循环线程。
            import asyncio

            from app.core.rag.extractor.extract_processor import ExtractProcessor

            return await asyncio.to_thread(ExtractProcessor.extract, file_path, source_name=source_name)


# 默认解析器注册
def register_default_parsers() -> None:
    """注册默认解析器。"""
    from app.core.rag.extractor.extract_processor import ExtractProcessor

    # 使用 ExtractProcessor 作为通用解析器
    parser_registry.set_fallback(ExtractProcessor)

    # 注册各类型解析器（优先级从高到低）
    parser_registry.register(ExtractProcessor, [
        "pdf", "txt", "md", "markdown",
        "docx", "doc",
        "xlsx", "xls",
        "csv",
        "html", "htm",
    ], priority=0)


# 初始化默认解析器
register_default_parsers()
