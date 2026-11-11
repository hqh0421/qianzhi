"""模型用量的确定性归约。

两处需要同一份口径：响应映射（`native_response`）与运行事件（`graph_runtime`）。
不抽出来就会在两个地方各算一遍，缓存命中率迟早对不上。纯函数，不依赖
LangGraph 与数据库。
"""

from __future__ import annotations

from typing import Any, Iterable


def sum_usage(messages: Iterable[Any]) -> dict[str, int]:
    """把消息序列上的 usage_metadata 累加成四项计数。

    口径一律为「跨轮累计」：prompt 与 cached 同源，相除即命中率。缺字段按 0
    计，不做推断——推断出来的命中率比没有更糟。
    """
    totals = {"prompt": 0, "completion": 0, "total": 0, "cached": 0}
    for message in messages:
        usage = getattr(message, "usage_metadata", None) or {}
        prompt = int(usage.get("input_tokens") or 0)
        completion = int(usage.get("output_tokens") or 0)
        totals["prompt"] += prompt
        totals["completion"] += completion
        totals["total"] += int(usage.get("total_tokens") or prompt + completion)
        details = usage.get("input_token_details") or {}
        totals["cached"] += int(details.get("cache_read") or 0)
    return totals


def cache_hit_rate(totals: dict[str, int]) -> float | None:
    """命中率 = 缓存命中输入 / 输入总量。没有输入时返回 None，不返回 0。

    返回 0 会让「这次没调用模型」和「缓存完全没命中」看起来一样，而后者是需要
    排查的故障信号。
    """
    prompt = int(totals.get("prompt") or 0)
    if prompt <= 0:
        return None
    return round(int(totals.get("cached") or 0) / prompt, 4)
