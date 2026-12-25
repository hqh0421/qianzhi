"""上下文压缩：超过窗口预算时，把早期轮次压成一份确定性摘录。

为什么先做「抽取式」而不是「模型摘要式」
------------------------------------
对标产品普遍让模型写一段状态摘要再裁历史。那需要一次额外的模型调用：要计入预算、
要处理它自己失败、还要保证摘要不引入幻觉事实。在证明它确实比抽取式更好之前就上，
等于把一个未验证的质量假设变成链路里多一个失败点。

所以第一版做**确定性抽取**：按 token 预算裁掉中段，把被裁消息压成一份带工具名的
摘录。三个好处——纯函数（同一份历史永远同一份字节，缓存稳定）、零成本、可解释
（模型看得到「什么被拿走了、怎么拿回来」）。模型摘要作为下一步增强，用 RSI 成对
盲评与本版对比，证明有效再替换。这也是本项目一贯的口径：别人的默认值不是我们的证据。

边界安全（这一段是全部难点）
----------------------------
裁历史最容易出的错不是裁多了，是**把工具调用和它的结果切断**：

* 起点落在 ``tool`` 消息上 → 它对应的 assistant 调用还留在上下文里，变成悬空调用；
* 终点落在 ``tool`` 消息之前 → 保留下来的尾部以一个没有调用方的结果开头。

两种都会被 provider 直接拒掉。所以两个边界都沿工具消息段做**外扩**：起点向后跳过
工具消息（少裁一点），终点向后吞掉整段工具消息（多裁一点）。宁可少压一点，也不
产生不合法历史。

还有一条更隐蔽的边界，实测踩到过：**当前这一步不能裁**。裁掉最近一次工具调用及其
结果后历史仍然「合法」，但模型看不到自己刚做过什么，于是把同一个调用原样重发——实测
会退化成无限重试直到步数预算耗尽。所以窗口终点硬性截在「最近一次带工具调用的助手
消息」之前，``keep_tail`` 只是额外的下限。

只在请求上动手
--------------
图状态保留完整历史（审计要看真东西）。压缩结果每次调用重新推导，字节一致，所以
不会出现「同一 thread 历史每轮不一样」导致的缓存反复失效。压缩后必然有一次缓存
重建——这是刻意的，比在消息序列中间挖洞（挖洞会让从洞开始之后的全部前缀失效）便宜。
"""

from __future__ import annotations

from qianzhi_harness.engine import HarnessHook, HookPatch, ModelCall
from qianzhi_harness.harness.tokens import estimate_tokens_for_call
import logging
get_logger = logging.getLogger

logger = get_logger("agent.harness.summarization")

__all__ = ["COMPACTION_MARKER", "SummarizationMiddleware"]

COMPACTION_MARKER = "<qianzhi_compacted>"

_TEMPLATE = """{marker}
为控制上下文长度，本请求已省略早期 {dropped} 条消息（其中工具调用 {tool_calls} 次）。
以下是被省略内容的摘录。需要完整数据时，请用相同或更窄的参数重新调用对应工具，
不要假设这些内容为空或不存在。
"""


class SummarizationMiddleware(HarnessHook):
    """按输入 token 预算压缩早期轮次。

    ``max_input_tokens`` 为 0 时整层关闭。触发条件是「估算输入超过预算」，不做比例
    渐变：低于预算时任何裁剪都是净损失。
    """

    name = "summarization"
    harness_layer = "summarization"

    def __init__(
        self,
        *,
        max_input_tokens: int,
        keep_tail: int = 8,
        digest_chars: int = 160,
        max_digest_chars: int = 3000,
        min_dropped: int = 2,
    ) -> None:
        if max_input_tokens < 0:
            raise ValueError("max_input_tokens must be zero (disabled) or positive")
        if keep_tail < 1:
            raise ValueError("keep_tail must keep at least one message")
        self.max_input_tokens = max_input_tokens
        self.keep_tail = keep_tail
        self.digest_chars = digest_chars
        self.max_digest_chars = max_digest_chars
        self.min_dropped = min_dropped
        self.binding_fingerprint = {
            "summarization": 1,
            "keep_tail": keep_tail,
            "digest_chars": digest_chars,
        }

    def before_model(self, call: ModelCall) -> HookPatch | None:
        if not self.max_input_tokens:
            return None
        used = estimate_tokens_for_call(call.messages, call.tools)
        if used <= self.max_input_tokens:
            return None
        window = self._plan(call.messages)
        if window is None:
            logger.warning(
                "harness.compaction_skipped used=%s budget=%s reason=no_safe_window",
                used,
                self.max_input_tokens,
            )
            return None
        start, end = window
        dropped = call.messages[start:end]
        notice = _TEMPLATE.format(
            marker=COMPACTION_MARKER,
            dropped=len(dropped),
            tool_calls=sum(len(message.get("tool_calls") or ()) for message in dropped),
        ) + self._digest(dropped)
        logger.info(
            "harness.compacted used=%s budget=%s dropped=%s kept_tail=%s",
            used,
            self.max_input_tokens,
            len(dropped),
            len(call.messages) - end,
        )
        return HookPatch(
            drop=frozenset(range(start, end)),
            inserts=((start, {"role": "system", "content": notice}),),
        )

    def _plan(self, messages: tuple[dict, ...]) -> tuple[int, int] | None:
        """返回可安全裁掉的 ``[start, end)``；没有安全窗口时返回 None。"""
        size = len(messages)
        start = self._head_size(messages)
        # ``keep_tail`` 只是下限；真正的硬边界是「最近一次带工具调用的助手消息」。
        # 从那里往后的内容一个都不许裁：模型看不到自己刚做过什么，就会把同一个调用
        # 原样再来一次——实测会直接退化成无限重试，直到步数预算耗尽。
        end = min(size - self.keep_tail, self._tail_floor(messages))
        if end <= start:
            return None
        # 边界外扩，见模块文档「边界安全」。
        while start < end and messages[start].get("role") == "tool":
            start += 1
        while end < size and messages[end].get("role") == "tool":
            end += 1
        if end - start < self.min_dropped:
            return None
        return start, end

    @staticmethod
    def _tail_floor(messages: tuple[dict, ...]) -> int:
        """最近一次工具调用轮次的起点；它及其之后的消息必须整体保留。"""
        for index in range(len(messages) - 1, -1, -1):
            if messages[index].get("role") == "assistant" and messages[index].get("tool_calls"):
                return index
        return len(messages)

    @staticmethod
    def _head_size(messages: tuple[dict, ...]) -> int:
        """保留开头的系统消息与第一条用户消息：任务目标不能随历史一起消失。"""
        head = 0
        while head < len(messages) and messages[head].get("role") == "system":
            head += 1
        if head < len(messages):
            head += 1
        return head

    def _digest(self, dropped: tuple[dict, ...]) -> str:
        lines: list[str] = []
        used = 0
        for index, message in enumerate(dropped):
            line = self._digest_line(message)
            if not line:
                continue
            if used + len(line) > self.max_digest_chars:
                remaining = len(dropped) - index
                lines.append(f"- （另有 {remaining} 条消息未列出）")
                break
            lines.append(line)
            used += len(line)
        return "\n".join(lines) if lines else "- （被省略的消息没有可摘录的文本）"

    def _digest_line(self, message: dict) -> str:
        role = message.get("role") or "?"
        content = message.get("content")
        text = content if isinstance(content, str) else str(content or "")
        text = " ".join(text.split())
        if not text and message.get("tool_calls"):
            text = "调用工具：" + ", ".join(
                str((call.get("function") or {}).get("name") or "?") for call in message["tool_calls"]
            )
        if not text:
            return ""
        label = f"tool:{message['name']}" if role == "tool" and message.get("name") else role
        return f"- [{label}] {text[: self.digest_chars]}"
