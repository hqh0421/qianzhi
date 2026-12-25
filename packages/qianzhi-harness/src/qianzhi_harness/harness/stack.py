"""Harness 装配点：全项目唯一的钩子与中间件拼装处。

为什么要有这一处
----------------
改之前，栈是在调用点手写的元组：生产在 ``workspace_agent/native_runtime_service``，
RSI 实验在 ``services/harness_experiment_executor``，两处的顺序、内容各不相同。
而三个已经写好、价值最高的能力（上下文预算、悬空调用修复、压缩）**从来没有被任何
一处实例化过**——它们不是没写，是没有装配点可以挂。

两类能力，两条通道
------------------
``hooks``（``HarnessHook``）是纯函数：只看报文、只提交补丁，不改状态、不改工具可见性。
``middleware`` 参与循环决策：窄化工具、追加契约、校验、写状态。装配点同时返回两者，
调用点仍然只声明「要哪些能力」，不必知道它们分别走哪条通道。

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
    排在上下文之后：先靠截断把体积压下去，仍然超预算才值得丢历史——压缩不可逆，
    能省则省。
``memory``（长期记忆写回）
    最后。它要读取这一轮完整的观察结果，必须看到前面所有层处理完的最终形态。

未注册的层名直接报错而不是排到末尾：一个能力被放进错误的层，可能几周后才以
「偶尔缓存失效」或「偶尔 400」的形式暴露，而那时已经很难回溯到装配顺序。
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from qianzhi_harness.engine import HarnessHook, Middleware

__all__ = ["HarnessStack", "LAYER_ORDER", "build_harness_stack", "describe_stack"]

#: 层顺序即语义顺序，见模块文档。新增层必须先在这里登记。
LAYER_ORDER: tuple[str, ...] = ("repair", "structure", "context", "summarization", "memory")


@dataclass(frozen=True)
class HarnessStack:
    """装配结果：两条通道各自有序，且都按 ``LAYER_ORDER`` 排好。"""

    hooks: tuple[HarnessHook, ...] = ()
    middleware: tuple[Middleware, ...] = ()

    def describe(self) -> list[str]:
        return describe_stack(self)


def build_harness_stack(
    *,
    hooks: Iterable[Any] = (),
    middleware: Iterable[Any] = (),
) -> HarnessStack:
    """把规范钩子与循环中间件拼成一份顺序确定的装配结果。

    同层内部：钩子先跑（按传入顺序），中间件随后。同层里如果需要「中间件夹在两个
    钩子之间」，那说明它们本就不该在同一层——请加一层，而不是在这里引入顺序微调。
    """
    hook_layers: dict[str, list[Any]] = {name: [] for name in LAYER_ORDER}
    middleware_layers: dict[str, list[Any]] = {name: [] for name in LAYER_ORDER}
    seen: set[tuple[str, str]] = set()

    for item in hooks:
        hook_layers[_layer_of(item, seen, "hook")].append(item)
    for item in middleware:
        middleware_layers[_layer_of(item, seen, "middleware")].append(item)

    ordered_hooks: list[Any] = []
    ordered_middleware: list[Any] = []
    for name in LAYER_ORDER:
        ordered_hooks.extend(hook_layers[name])
        ordered_middleware.extend(middleware_layers[name])
    return HarnessStack(hooks=tuple(ordered_hooks), middleware=tuple(ordered_middleware))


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


def describe_stack(stack: HarnessStack | Sequence[Any]) -> list[str]:
    """人读的栈描述，用于日志与排查「线上到底挂了什么」。

    按层重新交错输出，而不是「先列钩子再列中间件」：排查顺序问题时，``context``
    层的钩子与 ``structure`` 层的中间件谁先跑，正是第一个要回答的问题。
    """
    if not isinstance(stack, HarnessStack):
        return [f"{type(item).__name__}" for item in stack]
    described: list[str] = []
    for layer in LAYER_ORDER:
        described.extend(
            f"hook:{getattr(item, 'name', type(item).__name__)}"
            for item in stack.hooks
            if getattr(item, "harness_layer", "") == layer
        )
        described.extend(
            type(item).__name__ for item in stack.middleware if getattr(item, "harness_layer", "") == layer
        )
    return described
