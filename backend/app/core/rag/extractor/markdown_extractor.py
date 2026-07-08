"""Markdown 提取器 - 按标题结构分段。

参考 RAGFlow deepdoc/parser/markdown_parser.py 的 MarkdownElementExtractor：
- 按标题（#/##/###）分段，保留标题层级信息
- 孤立标题自动附加到下一个 section（避免标题单独成块）
- 代码块和表格作为受保护区域不被分割
"""

import re
from pathlib import Path

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor
from app.libs.logging import get_logger

logger = get_logger("rag.extractor.markdown")

# 标题正则
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)

# 代码块边界
_CODE_FENCE_RE = re.compile(r"^```", re.MULTILINE)

# 表格行
_TABLE_ROW_RE = re.compile(r"^\|.*\|$", re.MULTILINE)


class MarkdownExtractor(BaseExtractor):
    """Markdown 文件提取器（.md/.markdown/.mdx）。

    参考 RAGFlow 的 MarkdownElementExtractor 设计：
    1. 按标题分割为 sections
    2. 每个 section 以标题开头（如果有），附带标题层级元数据
    3. 孤立标题自动合并到下一个 section
    4. 代码块和表格不被中间分割
    """

    def extract(self) -> list[Document]:
        content = self.file_path.read_text(encoding="utf-8")
        if not content.strip():
            return []

        sections = self._split_by_headings(content)

        if not sections:
            # 没有标题的 Markdown，作为单个 Document 返回
            return [Document(
                page_content=content,
                content_type="text",
                metadata={"source": self.source_name, "format": "markdown"},
            )]

        return sections

    def _split_by_headings(self, content: str) -> list[Document]:
        """按标题分割 Markdown 为 sections。

        参考 RAGFlow MarkdownElementExtractor 的分割逻辑：
        - 孤立标题自动附加到下一个 section
        - 代码块和表格内部不分割

        Returns:
            Document 列表
        """
        lines = content.split("\n")
        sections: list[Document] = []
        current_lines: list[str] = []
        current_heading: str = ""
        current_heading_level: int = 0

        in_code_block = False
        in_table = False

        def flush_section():
            """将当前积累的行作为一个 section 输出。"""
            nonlocal current_lines, current_heading, current_heading_level
            text = "\n".join(current_lines).strip()
            if not text:
                current_lines = []
                return

            metadata: dict = {"source": self.source_name, "format": "markdown"}
            if current_heading:
                metadata["heading"] = current_heading
                metadata["heading_level"] = current_heading_level

            sections.append(Document(
                page_content=text,
                content_type="text",
                metadata=metadata,
            ))
            current_lines = []

        for line in lines:
            # 代码块状态跟踪（代码块内不分割）
            if line.strip().startswith("```"):
                in_code_block = not in_code_block
                current_lines.append(line)
                continue

            if in_code_block:
                current_lines.append(line)
                continue

            # 表格状态跟踪
            if _TABLE_ROW_RE.match(line.strip()):
                in_table = True
                current_lines.append(line)
                continue
            elif in_table and line.strip() == "":
                in_table = False
                current_lines.append(line)
                continue
            elif in_table:
                current_lines.append(line)
                continue

            # 检测标题行
            heading_match = _HEADING_RE.match(line)
            if heading_match:
                level = len(heading_match.group(1))
                heading_text = heading_match.group(2).strip()

                if current_lines and current_heading:
                    # 有积累内容且有前一个标题，输出前一个 section
                    flush_section()
                elif current_lines and not current_heading:
                    # 有积累内容但无标题（文档开头的文本），先输出
                    flush_section()

                current_heading = heading_text
                current_heading_level = level
                current_lines.append(line)
            else:
                current_lines.append(line)

        # 输出最后一个 section
        flush_section()

        return sections
