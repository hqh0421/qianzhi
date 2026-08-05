"""统一文件解析引擎 — 封装 RAG extractor 能力，供文件工具和 Agent 使用。

复用 rag/extractor 的全部解析能力（OCR、版面分析、表格识别、PDF 深度提取），
但不修改知识库代码。输入为字节流，输出为统一的解析结果。

支持的格式：
- PDF（含扫描件 OCR、混合型检测、表格结构识别）
- DOCX（段落 + 表格 HTML）
- XLSX（多 Sheet HTML 表格）
- TXT / MD / CSV / HTML
- PPTX（文本提取，复用旧逻辑）
- JSON / XML / RTF（复用旧逻辑）
"""

from __future__ import annotations

import asyncio
import json
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class FileParseResult:
    """文件解析结果。"""

    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class FileParser:
    """统一文件解析引擎。

    封装 rag/extractor 的 ExtractProcessor，支持深度提取（OCR + 版面分析 + 表格识别）。
    输入为字节流，自动写入临时文件后调用对应的提取器。
    """

    # 支持的格式 → 扩展名映射
    EXTENSION_MAP: dict[str, str] = {
        ".pdf": "pdf",
        ".docx": "docx",
        ".doc": "docx",
        ".xlsx": "xlsx",
        ".xls": "xlsx",
        ".txt": "text",
        ".md": "markdown",
        ".markdown": "markdown",
        ".csv": "csv",
        ".html": "html",
        ".htm": "html",
        ".png": "image",
        ".jpg": "image",
        ".jpeg": "image",
        ".gif": "image",
        ".webp": "image",
    }

    # 需要回退到旧解析器的格式（rag/extractor 不支持）
    FALLBACK_FORMATS = {".pptx", ".ppt", ".json", ".xml", ".rtf"}

    @classmethod
    async def parse(
        cls,
        buffer: bytes,
        filename: str = "",
        mime_type: str = "",
    ) -> FileParseResult:
        """解析文件内容。

        Args:
            buffer: 文件字节内容
            filename: 文件名（用于推断格式）
            mime_type: MIME 类型（辅助推断）

        Returns:
            FileParseResult: 解析结果
        """
        if not buffer:
            return FileParseResult(content="", error="文件内容为空")

        suffix = Path(filename).suffix.lower() if filename else ""

        # 尝试从 MIME 类型推断扩展名
        if not suffix and mime_type:
            suffix = cls._mime_to_extension(mime_type)

        try:
            # 优先使用 rag/extractor（支持深度提取）
            if suffix in cls.EXTENSION_MAP:
                return await cls._parse_with_rag_extractor(buffer, filename, suffix)

            # 回退到旧解析器（PPTX、JSON、XML、RTF）
            if suffix in cls.FALLBACK_FORMATS:
                return await cls._parse_with_legacy(buffer, filename, mime_type)

            # 尝试作为文本解析
            return await cls._parse_as_text(buffer, filename)

        except Exception as e:
            return FileParseResult(content="", error=f"解析失败：{e}")

    @classmethod
    async def _parse_with_rag_extractor(
        cls,
        buffer: bytes,
        filename: str,
        suffix: str,
    ) -> FileParseResult:
        """使用 rag/extractor 的 ExtractProcessor 解析。"""
        from app.core.rag.extractor.extract_processor import ExtractProcessor

        # 写入临时文件
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(buffer)
            tmp_path = tmp.name

        try:
            # 在线程池中执行同步提取（ExtractProcessor 是同步的）
            documents = await asyncio.to_thread(
                ExtractProcessor.extract,
                file_path=tmp_path,
                source_name=filename,
            )

            if not documents:
                return FileParseResult(content="", metadata={"document_count": 0})

            # 合并所有 Document 的内容
            parts = []
            table_count = 0
            for doc in documents:
                if doc.content_type == "table":
                    table_count += 1
                parts.append(doc.page_content)

            content = "\n\n".join(parts)

            # 提取元数据
            metadata: dict[str, Any] = {
                "document_count": len(documents),
                "source_format": suffix.lstrip("."),
            }
            if table_count > 0:
                metadata["table_count"] = table_count
            if documents and documents[0].metadata:
                metadata["page_count"] = documents[0].metadata.get("page_count")

            return FileParseResult(content=content, metadata=metadata)

        finally:
            # 清理临时文件
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except Exception:
                pass

    @classmethod
    async def _parse_with_legacy(
        cls,
        buffer: bytes,
        filename: str,
        mime_type: str,
    ) -> FileParseResult:
        """使用旧解析器处理 rag/extractor 不支持的格式（PPTX、JSON、XML、RTF）。"""
        suffix = Path(filename).suffix.lower() if filename else ""

        if suffix in (".pptx", ".ppt"):
            return await cls._parse_pptx(buffer, filename)
        elif suffix == ".json":
            return await cls._parse_json(buffer)
        elif suffix == ".xml":
            return await cls._parse_xml(buffer)
        elif suffix == ".rtf":
            return await cls._parse_as_text(buffer, filename)

        return await cls._parse_as_text(buffer, filename)

    @classmethod
    async def _parse_pptx(cls, buffer: bytes, filename: str) -> FileParseResult:
        """解析 PowerPoint 文件。"""
        try:
            import io

            from pptx import Presentation

            def _extract() -> str:
                prs = Presentation(io.BytesIO(buffer))
                parts = []
                for i, slide in enumerate(prs.slides, 1):
                    slide_text = []
                    for shape in slide.shapes:
                        if hasattr(shape, "text_frame"):
                            for paragraph in shape.text_frame.paragraphs:
                                text = paragraph.text.strip()
                                if text:
                                    slide_text.append(text)
                    if slide_text:
                        parts.append(f"[幻灯片 {i}]\n" + "\n".join(slide_text))
                return "\n\n".join(parts)

            content = await asyncio.to_thread(_extract)
            return FileParseResult(
                content=content,
                metadata={"format": "pptx", "source_format": "pptx"},
            )
        except ImportError:
            return FileParseResult(content="", error="缺少 python-pptx 库")
        except Exception as e:
            return FileParseResult(content="", error=f"PPTX 解析失败：{e}")

    @classmethod
    async def _parse_json(cls, buffer: bytes) -> FileParseResult:
        """解析 JSON 文件。"""
        try:
            text = buffer.decode("utf-8")
            data = json.loads(text)
            content = json.dumps(data, ensure_ascii=False, indent=2)
            return FileParseResult(
                content=content,
                metadata={"format": "json", "source_format": "json"},
            )
        except Exception as e:
            return FileParseResult(content="", error=f"JSON 解析失败：{e}")

    @classmethod
    async def _parse_xml(cls, buffer: bytes) -> FileParseResult:
        """解析 XML 文件。"""
        try:
            text = buffer.decode("utf-8")
            # 简单移除 XML 标签
            clean = re.sub(r"<[^>]+>", " ", text)
            clean = re.sub(r"\s+", " ", clean).strip()
            return FileParseResult(
                content=clean,
                metadata={"format": "xml", "source_format": "xml"},
            )
        except Exception as e:
            return FileParseResult(content="", error=f"XML 解析失败：{e}")

    @classmethod
    async def _parse_as_text(cls, buffer: bytes, filename: str) -> FileParseResult:
        """尝试作为文本文件解析（多编码尝试）。"""
        for encoding in ["utf-8", "gbk", "gb2312", "latin-1"]:
            try:
                content = buffer.decode(encoding)
                return FileParseResult(
                    content=content,
                    metadata={"format": "text", "encoding": encoding},
                )
            except (UnicodeDecodeError, LookupError):
                continue
        return FileParseResult(content="", error="无法识别文件编码")

    @classmethod
    def _mime_to_extension(cls, mime_type: str) -> str:
        """MIME 类型转扩展名。"""
        mime_map = {
            "application/pdf": ".pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
            "text/plain": ".txt",
            "text/html": ".html",
            "text/csv": ".csv",
            "application/json": ".json",
            "text/xml": ".xml",
            "text/markdown": ".md",
            "image/png": ".png",
            "image/jpeg": ".jpg",
            "image/gif": ".gif",
            "image/webp": ".webp",
        }
        return mime_map.get(mime_type.split(";")[0].strip(), "")

    @classmethod
    def is_supported(cls, filename: str) -> bool:
        """检查文件格式是否支持。"""
        suffix = Path(filename).suffix.lower()
        return suffix in cls.EXTENSION_MAP or suffix in cls.FALLBACK_FORMATS


# 便捷函数
async def parse_file(
    buffer: bytes,
    filename: str = "",
    mime_type: str = "",
) -> FileParseResult:
    """解析文件内容（便捷函数）。

    Args:
        buffer: 文件字节内容
        filename: 文件名
        mime_type: MIME 类型

    Returns:
        FileParseResult: 解析结果
    """
    return await FileParser.parse(buffer, filename, mime_type)
