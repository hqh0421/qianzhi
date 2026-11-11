"""缓存命中度量：三家字段归一、用量归约、命中率口径。"""

from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage

from app.core.agent.usage import cache_hit_rate, sum_usage
from app.core.model.openai_provider import _extract_cached_tokens


class TestExtractCachedTokens:
    def test_openai_nested_details(self):
        usage = {"prompt_tokens": 1000, "prompt_tokens_details": {"cached_tokens": 900}}
        assert _extract_cached_tokens(usage) == 900

    def test_deepseek_flat_field(self):
        assert _extract_cached_tokens({"prompt_cache_hit_tokens": 640}) == 640

    def test_anthropic_field(self):
        assert _extract_cached_tokens({"cache_read_input_tokens": 1024}) == 1024

    def test_sdk_object(self):
        class Usage:
            prompt_tokens_details = type("D", (), {"cached_tokens": 128})()

        assert _extract_cached_tokens(Usage()) == 128

    def test_missing_returns_zero(self):
        assert _extract_cached_tokens({}) == 0
        assert _extract_cached_tokens(None) == 0

    def test_garbage_value_does_not_raise(self):
        assert _extract_cached_tokens({"prompt_cache_hit_tokens": "n/a"}) == 0

    def test_negative_is_clamped(self):
        assert _extract_cached_tokens({"prompt_cache_hit_tokens": -5}) == 0


def _ai(prompt: int, completion: int, cached: int = 0):
    return AIMessage(
        content="x",
        usage_metadata={
            "input_tokens": prompt,
            "output_tokens": completion,
            "total_tokens": prompt + completion,
            "input_token_details": {"cache_read": cached},
        },
    )


class TestSumUsage:
    def test_accumulates_across_messages(self):
        totals = sum_usage([_ai(1000, 10, 900), _ai(500, 5, 200)])
        assert totals == {"prompt": 1500, "completion": 15, "total": 1515, "cached": 1100}

    def test_messages_without_usage_are_ignored(self):
        totals = sum_usage([HumanMessage(content="hi"), _ai(100, 1, 0)])
        assert totals["prompt"] == 100

    def test_missing_details_counts_as_zero(self):
        message = AIMessage(
            content="x",
            usage_metadata={"input_tokens": 10, "output_tokens": 1, "total_tokens": 11},
        )
        assert sum_usage([message])["cached"] == 0

    def test_empty(self):
        assert sum_usage([]) == {"prompt": 0, "completion": 0, "total": 0, "cached": 0}


class TestHitRate:
    def test_ratio(self):
        assert cache_hit_rate({"prompt": 1000, "cached": 900}) == 0.9

    def test_no_input_returns_none_not_zero(self):
        # 「没调用模型」与「缓存全没命中」必须可区分，后者是要排查的故障。
        assert cache_hit_rate({"prompt": 0, "cached": 0}) is None

    def test_full_miss_is_zero(self):
        assert cache_hit_rate({"prompt": 800, "cached": 0}) == 0.0

    def test_rounding(self):
        assert cache_hit_rate({"prompt": 3, "cached": 1}) == 0.3333
