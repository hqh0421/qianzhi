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
        assert totals == {
            "prompt": 1500,
            "completion": 15,
            "total": 1515,
            "cached": 1100,
            "cached_reported": 2,
        }

    def test_messages_without_usage_are_ignored(self):
        totals = sum_usage([HumanMessage(content="hi"), _ai(100, 1, 0)])
        assert totals["prompt"] == 100

    def test_missing_details_counts_as_zero_and_not_reported(self):
        message = AIMessage(
            content="x",
            usage_metadata={"input_tokens": 10, "output_tokens": 1, "total_tokens": 11},
        )
        totals = sum_usage([message])
        assert totals["cached"] == 0
        # 没有这个字段，就无法区分「命中 0 次」与「供应商没报」。
        assert totals["cached_reported"] == 0

    def test_empty(self):
        assert sum_usage([]) == {
            "prompt": 0,
            "completion": 0,
            "total": 0,
            "cached": 0,
            "cached_reported": 0,
        }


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


class TestCacheDetail:
    """run 完成事件里的缓存三元组：没调模型 / 未上报 / 真实比值，三态不可混。"""

    def test_no_model_call_returns_empty_detail(self):
        from app.core.agent.graph_runtime import _cache_detail

        assert _cache_detail({"messages": [HumanMessage(content="hi")]}) == {}

    def test_vendor_without_cache_fields_is_unknown_not_zero(self):
        """小米 mimo 这类不回缓存字段的供应商：命中率必须是未知，不是 0。

        灰度 2026-11-12 把空 detail 归因成「供应商未回字段」，实际是落库白名单
        丢了字段；两者都要能分辨，所以这里同时锁住「未知」的表达方式。
        """
        from app.core.agent.graph_runtime import _cache_detail

        message = AIMessage(
            content="x",
            usage_metadata={"input_tokens": 1200, "output_tokens": 30, "total_tokens": 1230},
        )
        assert _cache_detail({"messages": [message]}) == {
            "cache_read_tokens": 0,
            "cache_hit_rate": None,
            "cache_usage_reported": False,
        }

    def test_reported_vendor_yields_ratio(self):
        from app.core.agent.graph_runtime import _cache_detail

        detail = _cache_detail({"messages": [_ai(1000, 10, 900)]})
        assert detail == {
            "cache_read_tokens": 900,
            "cache_hit_rate": 0.9,
            "cache_usage_reported": True,
        }
