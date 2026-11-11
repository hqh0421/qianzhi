"""Harness 装配点：全项目唯一的中间件栈拼装处。

为什么要有这一处
----------------
改之前，栈是在调用点手写的元组：生产在 ``workspace_agent/native_runtime_service``，
RSI 实验在 ``services/harness_experiment_executor``，两处的顺序、内容各不相同。
而三个已经写好、价值最高的能力（上下文预算、悬空调用修复、文件系统）**从来没有
被任何一处实例化过**——它们不是没写，是没有装配点可以挂。

顺序不是风格问题，每条相邻关系都有原因：

``repair``（悬空工具调用）
    必须最先。后续每一层都假设「工具调用与结果成对」——上下文层会按工具消息做
    截断，压缩层会按工具配对做摘要。历史本身不合法时，先修好再谈别的。
``structure``（计划契约、延迟工具加载）
    决定模型这一轮**看得见哪些工具**。放在上下文之前：上下文层要判断某条工具
    结果值不值得留，得先知道这一轮到底允许调什么。
``context``（静态记忆注入、超大结果截断）
    决定模型**看到多少内容**。必须是纯函数：同一份输入永远产生同一份字节，否则
    前缀缓存每轮失效。动态内容（预算提示等）由运行时的模型边界追加在末尾，不进这里。
``summarization``（上下文压缩）
    排在上下文之后：先靠截断把体积压下去，仍然超预算才值得调用模型做摘要——摘要
    要花钱，能省则省。当前未实现，位置先留出来。
``memory``（长期记忆写回）
    最后。它要读取这一轮完整的观察结果，必须看到前面所有层处理完的最终形态。

未注册的层名直接报错而不是排到末尾：一个能力被放进错误的层，可能几周后才以
「偶尔缓存失效」或「偶尔 400」的形式暴露，而那时已经很难回溯到装配顺序。
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from app.core.agent.harness.graph_hooks import HookMiddleware

__all__ = ["LAYER_ORDER", "build_harness_stack", "describe_stack"]

#: 层顺序即语义顺序，见模块文档。新增层必须先在这里登记。
LAYER_ORDER: tuple[str, ...] = ("repair", "structure", "context", "summarization", "memory")


def build_harness_stack(
    *,
    hooks: Iterable[Any] = (),
    graph: Iterable[Any] = (),
) -> tuple[Any, ...]:
    """把规范钩子与图内中间件拼成一个顺序确定的栈。

    ``hooks`` 是 ``HarnessHook`` 实现（自有协议），``graph`` 是原生 ``GraphMiddleware``
    （计划契约、延迟工具等已经绑定上游的能力）。

    同层内部：规范钩子先跑（按传入顺序，合成一个 ``HookMiddleware``），图内中间件
    随后。同层里如果需要「中间件夹在两个钩子之间」，那说明它们本就不该在同一层——
    请加一层，而不是在这里引入顺序微调。
    """
    layers: dict[str, list[Any]] = {name: [] for name in LAYER_ORDER}
    hook_layers: dict[str, list[Any]] = {name: [] for name in LAYER_ORDER}
    seen: set[tuple[str, str]] = set()

    for item in hooks:
        hook_layers[_layer_of(item, seen, "hook")].append(item)
    for item in graph:
        layers[_layer_of(item, seen, "middleware")].append(item)

    stack: list[Any] = []
    for name in LAYER_ORDER:
        if hook_layers[name]:
            stack.append(HookMiddleware(tuple(hook_layers[name])))
        stack.extend(layers[name])
    return tuple(stack)


def _layer_of(item: Any, seen: set[tuple[str, str]], kind: str) -> str:
    layer = getattr(item, "harness_layer", "")
    if layer not in LAYER_ORDER:
        raise ValueError(
            f"{kind} {type(item).__name__} declares unknown harness_layer {layer!r}; "
            f"register it in harness.stack.LAYER_ORDER first"
        )
    name = str(getattr(item, "name", "") or type(item).__name__)
    if (layer, name) in seen:
        raise ValueError(f"Duplicate {kind} {name!r} in layer {layer!r}")
    seen.add((layer, name))
    return layer


def describe_stack(stack: Sequence[Any]) -> list[str]:
    """人读的栈描述，用于日志与排查「线上到底挂了什么」。"""
    described: list[str] = []
    for item in stack:
        inner = ", ".join(hook.name for hook in getattr(item, "hooks", ())) or ""
        name = type(item).__name__
        described.append(f"{name}({inner})" if inner else name)
    return described
