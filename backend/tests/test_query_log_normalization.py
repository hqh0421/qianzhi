import unittest

from app.services.knowledge_service import normalize_query_log_content


class QueryLogNormalizationTests(unittest.TestCase):
    def test_whitespace_variants_share_one_normalized_query(self) -> None:
        self.assertEqual(
            normalize_query_log_content("  杭州  创业\n补贴\t政策  "),
            "杭州 创业 补贴 政策",
        )

    def test_meaningful_query_content_is_preserved(self) -> None:
        self.assertEqual(
            normalize_query_log_content("毕业生创业补贴 2026"),
            "毕业生创业补贴 2026",
        )
