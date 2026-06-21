"""HTML 文档提取器。"""

import re
from pathlib import Path

from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor


class HtmlExtractor(BaseExtractor):
    """HTML 文档提取器（.htm/.html）。

    简单的 HTML → 纯文本转换。
    """

    def extract(self) -> list[Document]:
        html = self.file_path.read_text(encoding="utf-8")
        content = self._html_to_text(html)

        return [Document(
            page_content=content,
            metadata={"source": self.file_path.name, "format": "html"},
        )]

    @staticmethod
    def _html_to_text(html: str) -> str:
        """简单 HTML → 纯文本。"""
        # 移除 script 和 style 标签及其内容
        html = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
        html = re.sub(r"<style[^>]*>.*?</style>", "", html, flags=re.DOTALL | re.IGNORECASE)

        # 将 br/p/div/li 转换为换行
        html = re.sub(r"<br\s*/?>|</p>|</div>|</li>", "\n", html, flags=re.IGNORECASE)

        # 移除所有其他 HTML 标签
        text = re.sub(r"<[^>]+>", "", html)

        # 解码常见 HTML 实体
        text = text.replace("&nbsp;", " ")
        text = text.replace("&amp;", "&")
        text = text.replace("&lt;", "<")
        text = text.replace("&gt;", ">")
        text = text.replace("&quot;", '"')

        # 清理多余空白
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r"[^\S\n]+", " ", text)

        return text.strip()
