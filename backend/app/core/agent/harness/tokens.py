"""上下文 token 估算：确定性、零依赖、只用于触发压缩的判断。

为什么不用上游 tokenizer
------------------------
它要么带一个几十兆的词表，要么得在请求前额外跑一次编码；而我们只需要回答一个问题：
「这份历史是不是快到窗口上限了」。为此引入跨模型的精确分词没有收益——不同 provider
的分词器本来就不一样，估准一个也估不准另一个。

估算规则（宁高勿低）
--------------------
* 中日韩文字等宽字符按 **1 token / 字** 计：这是 OpenAI / DeepSeek 一类分词器对中文的
  实际量级，偏高一点点是安全的——压缩晚触发一次，比请求被 provider 顶回来好。
* 其余字符按 **1 token / 4 字符**（英文与代码的经验值）。
* 每条消息加固定开销（角色、分隔符），每个工具定义按序列化长度估。
* 只算将要发送的字节，不算状态里的完整历史：前缀缓存与窗口限制针对的都是发出去了什么。
"""

from __future__ import annotations

import json
from typing import Any

__all__ = [
    "estimate_message_tokens",
    "estimate_tokens",
    "estimate_tokens_for_call",
    "input_token_budget",
]

#: 每条消息的角色/分隔符开销。上游模板逐条拼接，量级是个位数。
_MESSAGE_OVERHEAD = 8


def _is_wide(char: str) -> bool:
    code = ord(char)
    return (
        0x3040 <= code <= 0x30FF  # 日文假名
        or 0x3400 <= code <= 0x4DBF  # 扩展 A
        or 0x4E00 <= code <= 0x9FFF  # 基本汉字
        or 0xAC00 <= code <= 0xD7AF  # 谚文
        or 0xF900 <= code <= 0xFAFF  # 兼容汉字
        or 0xFF00 <= code <= 0xFFEF  # 全角标点
    )


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    wide = sum(1 for char in text if _is_wide(char))
    narrow = len(text) - wide
    return wide + (narrow + 3) // 4


def _content_tokens(content: Any) -> int:
    if isinstance(content, str):
        return estimate_tokens(content)
    if isinstance(content, list):
        return sum(
            estimate_tokens(str(block.get("text") or "")) if isinstance(block, dict) else estimate_tokens(str(block))
            for block in content
        )
    if content is None:
        return 0
    return estimate_tokens(json.dumps(content, ensure_ascii=False))


def estimate_message_tokens(message: dict[str, Any]) -> int:
    total = _content_tokens(message.get("content")) + _MESSAGE_OVERHEAD
    for call in message.get("tool_calls") or ():
        function = call.get("function") or {}
        total += estimate_tokens(str(function.get("name") or ""))
        total += estimate_tokens(str(function.get("arguments") or ""))
    return total


def estimate_tokens_for_call(messages, tools=()) -> int:
    """一次模型调用的输入 token 估算值。"""
    total = sum(estimate_message_tokens(message) for message in messages)
    for tool in tools:
        total += estimate_tokens(json.dumps(tool, ensure_ascii=False))
    return total


def input_token_budget(*, context_window: int, max_output_tokens: int, ratio: float) -> int:
    """可用输入预算 = (上下文窗口 - 最大输出) × 触发比例；返回 0 表示关闭压缩。

    窗口必须来自模型配置而不是写死：不同 provider 的窗口差一个数量级，写死会让小窗口
    模型在触发之前就被顶回来。配置缺失时返回 0——宁可不压，也不要按错误的预算误裁历史。
    """
    if not ratio or context_window <= max_output_tokens:
        return 0
    return int((context_window - max_output_tokens) * ratio)
