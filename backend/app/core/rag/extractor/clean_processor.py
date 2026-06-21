"""文档清洗处理器（对标 Dify core/rag/cleaner/clean_processor.py）。"""

import re


class CleanProcessor:
    """文档内容清洗。"""

    @staticmethod
    def clean(text: str, rules: list[dict] | None = None) -> str:
        """根据规则清洗文本。

        Args:
            text: 原始文本
            rules: 预处理规则列表，如 [{"id": "remove_extra_spaces", "enabled": True}]

        Returns:
            清洗后的文本
        """
        if rules is None:
            # 默认只去除多余空白
            rules = [
                {"id": "remove_extra_spaces", "enabled": True},
            ]

        result = text
        for rule in rules:
            if not rule.get("enabled"):
                continue

            rule_id = rule.get("id")
            if rule_id == "remove_extra_spaces":
                result = CleanProcessor._remove_extra_spaces(result)
            elif rule_id == "remove_urls_emails":
                result = CleanProcessor._remove_urls_emails(result)
            elif rule_id == "remove_stopwords":
                result = CleanProcessor._remove_stopwords(result)

        return result

    @staticmethod
    def _remove_extra_spaces(text: str) -> str:
        """去除多余空白（保留单空格和换行）。"""
        # 将多个空格替换为单个空格
        text = re.sub(r"[^\S\n]+", " ", text)
        # 将三个以上换行替换为两个
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    @staticmethod
    def _remove_urls_emails(text: str) -> str:
        """去除 URL 和邮箱地址。"""
        text = re.sub(r"https?://\S+", "", text)
        text = re.sub(r"[\w.-]+@[\w.-]+\.\w+", "", text)
        return text

    @staticmethod
    def _remove_stopwords(text: str) -> str:
        """去除常见停用词（简化版）。"""
        stopwords = {
            "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都",
            "一", "一个", "上", "也", "很", "到", "说", "要", "去", "你",
            "会", "着", "没有", "看", "好", "自己", "这",
            "the", "a", "an", "is", "are", "was", "were", "be", "been",
            "to", "of", "and", "in", "that", "it", "for", "on", "with",
        }
        words = text.split()
        filtered = [w for w in words if w not in stopwords]
        return " ".join(filtered)
