"""Word 文档提取器（.docx）。

对标 RAGFlow deepdoc/parser/docx_parser.py：
- 文本和表格作为独立的 Document 返回
- 表格输出为 HTML 格式（content_type="table"）
"""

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
                        result.append(Document(
                            page_content=html,
                            content_type="table",
                            metadata={"element_type": "table"},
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
    def _table_to_html(table) -> str | None:
        """将 docx 表格转换为 HTML。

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

        html_lines = ['<table>']

        for row_idx, row in enumerate(rows):
            cells = [cell.text.strip() for cell in row.cells]
            if row_idx == 0:
                # 表头
                html_lines.append("<tr>")
                for cell in cells:
                    html_lines.append(f"<th>{cell}</th>")
                html_lines.append("</tr>")
            else:
                # 数据行
                html_lines.append("<tr>")
                for cell in cells:
                    html_lines.append(f"<td>{cell}</td>")
                html_lines.append("</tr>")

        html_lines.append("</table>")
        return "\n".join(html_lines)
