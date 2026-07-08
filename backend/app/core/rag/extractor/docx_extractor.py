"""Word 文档提取器（.docx）。

对标 RAGFlow deepdoc/parser/docx_parser.py：
- 文本和表格作为独立的 Document 返回
- 表格输出为 HTML 格式（content_type="table"）
- 提取标题层级信息（参考 RAGFlow __get_nearest_title）
- 表格单元格做 HTML 实体转义
"""

import html as html_module
from pathlib import Path

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor
from app.libs.logging import get_logger

logger = get_logger("rag.extractor.docx")


class DocxExtractor(BaseExtractor):
    """Word 文档提取器（.docx）。

    使用 python-docx 库解析 Word 文档，支持：
    - 段落文本提取
    - 表格提取（HTML 格式）
    - 图片占位符
    """

    def extract(self) -> list[Document]:
        from docx import Document as DocxDoc

        doc = DocxDoc(str(self.file_path))
        text_blocks: list[str] = []  # 累积文本块
        result: list[Document] = []

        # 标题层级追踪（参考 RAGFlow __get_nearest_title）
        heading_hierarchy: list[str] = []
        last_heading_level: int = 0

        # 标题样式名称映射
        heading_style_map = {
            "heading 1": 1, "heading 2": 2, "heading 3": 3,
            "heading 4": 4, "heading 5": 5, "heading 6": 6,
            "标题 1": 1, "标题 2": 2, "标题 3": 3,
            "标题 4": 4, "标题 5": 5, "标题 6": 6,
            "title": 0,
        }

        def _get_heading_level(style_name: str) -> int | None:
            """从样式名获取标题层级。"""
            if not style_name:
                return None
            return heading_style_map.get(style_name.lower().strip())

        def _update_heading_hierarchy(level: int, text: str):
            """更新标题层级栈。"""
            nonlocal heading_hierarchy, last_heading_level
            if level == 0:
                # Title 样式，清空层级
                heading_hierarchy = [text]
            else:
                # 裁剪到对应层级
                heading_hierarchy = heading_hierarchy[:level - 1]
                heading_hierarchy.append(text)
            last_heading_level = level

        def _get_heading_path() -> str:
            """获取当前标题路径，如 '文件名 > 章 > 节'。"""
            if not heading_hierarchy:
                return ""
            return " > ".join(heading_hierarchy)

        # 遍历文档的所有元素（段落和表格交错）
        body = doc.element.body
        for child in body:
            tag = child.tag

            # 段落
            if tag.endswith('}p') or tag.endswith('}para'):
                para = None
                for p in doc.paragraphs:
                    if p._element is child:
                        para = p
                        break
                if para and para.text.strip():
                    # 检测是否为标题
                    style_name = para.style.name if para.style else ""
                    heading_level = _get_heading_level(style_name)

                    if heading_level is not None:
                        # 是标题：flush 之前积累的文本，更新标题层级
                        if text_blocks:
                            result.append(Document(
                                page_content="\n\n".join(text_blocks),
                                content_type="text",
                                metadata={"element_type": "text_block"},
                            ))
                            text_blocks = []
                        _update_heading_hierarchy(heading_level, para.text.strip())
                    else:
                        text_blocks.append(para.text.strip())

            # 表格：先 flush 累积的文本
            elif tag.endswith('}tbl'):
                if text_blocks:
                    result.append(Document(
                        page_content="\n\n".join(text_blocks),
                        content_type="text",
                        metadata={"element_type": "text_block"},
                    ))
                    text_blocks = []

                table_doc = None
                for tb in doc.tables:
                    if tb._element is child:
                        table_doc = tb
                        break
                if table_doc:
                    html = self._table_to_html(table_doc)
                    if html:
                        metadata: dict = {"element_type": "table"}
                        heading_path = _get_heading_path()
                        if heading_path:
                            metadata["heading_path"] = heading_path
                        result.append(Document(
                            page_content=html,
                            content_type="table",
                            metadata=metadata,
                        ))

        # flush 剩余文本
        if text_blocks:
            result.append(Document(
                page_content="\n\n".join(text_blocks),
                content_type="text",
                metadata={"element_type": "text_block"},
            ))

        # 如果没有通过 body 遍历到内容（兼容模式），回退到传统方式
        if not result:
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            if paragraphs:
                result.append(Document(
                    page_content="\n\n".join(paragraphs),
                    content_type="text",
                    metadata={"source": self.source_name, "format": "docx"},
                ))

            # 提取表格
            for tb in doc.tables:
                html = self._table_to_html(tb)
                if html:
                    result.append(Document(
                        page_content=html,
                        content_type="table",
                        metadata={"element_type": "table"},
                    ))

        logger.info("Extracted %d elements from %s (%d tables)",
                     len(result), self.source_name,
                     len([d for d in result if d.content_type == "table"]))

        return result

    @staticmethod
    def _escape(text: str) -> str:
        """HTML 实体转义，防止单元格内容破坏 HTML 结构。"""
        return html_module.escape(str(text)) if text else ""

    @staticmethod
    def _table_to_html(table) -> str | None:
        """将 docx 表格转换为 HTML（单元格内容做 HTML 实体转义）。

        Args:
            table: python-docx Table 对象

        Returns:
            HTML 字符串，如果表格为空则返回 None
        """
        rows = table.rows
        if not rows:
            return None

        # 检查表格是否有内容
        has_content = any(cell.text.strip() for row in rows for cell in row.cells)
        if not has_content:
            return None

        esc = DocxExtractor._escape
        html_lines = ['<table>']

        for row_idx, row in enumerate(rows):
            cells = [esc(cell.text.strip()) for cell in row.cells]
            tag = "th" if row_idx == 0 else "td"
            html_lines.append("<tr>")
            for cell in cells:
                html_lines.append(f"<{tag}>{cell}</{tag}>")
            html_lines.append("</tr>")

        html_lines.append("</table>")
        return "\n".join(html_lines)
