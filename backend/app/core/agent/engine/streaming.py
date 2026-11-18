"""token 级流式通道（19/FR-6）：内核 → UI 的文本增量透传。

设计约束（对齐主流 harness 的 token streaming，协议面最小）：
* sink 是 contextvar——模型层拿不到 context/事件存储，由运行入口（GraphRuntime）
  在进入循环前设置、finally 清理；
* **只在无工具绑定的模型调用上启用流式**：provider 的流式端点只回传文本
  delta（不回 tool_calls），带工具的轮次走非流式保完整工具调用语义——
  收尾长答案正是用户最需要 token 粒度的场景，工具轮已有活动事件；
* sink 回调允许同步或协程；模型侧逐片段调用，异常不吞（与 ainvoke 同语义）。
"""

from __future__ import annotations

import contextvars
from collections.abc import Awaitable, Callable
from typing import Union

DeltaSink = Callable[[str], Union[None, Awaitable[None]]]

_sink_var: contextvars.ContextVar[DeltaSink | None] = contextvars.ContextVar("qianzhi_stream_sink", default=None)


def set_stream_sink(sink: DeltaSink | None) -> object | None:
    """设置当前上下文的流式 sink，返回 token 供 reset。"""
    return _sink_var.set(sink)


def reset_stream_sink(token: object) -> None:
    _sink_var.reset(token)  # type: ignore[arg-type]


def current_stream_sink() -> DeltaSink | None:
    return _sink_var.get()


async def emit_delta(text: str) -> None:
    """向当前 sink 推一个文本片段；无 sink 时零开销直返。"""
    sink = current_stream_sink()
    if sink is None or not text:
        return
    result = sink(text)
    if hasattr(result, "__await__"):
        await result
