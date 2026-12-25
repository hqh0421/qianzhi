"""宿主工具（Phase 1 自研）。

``HostTool`` 是「能被内核调度、且由宿主持有实现与鉴权」的工具对象。它只承担四件
事：名字、描述、入参 schema、一个待调用的协程。校验、授权、审批、幂等账本都在
``framework.host_tools`` 里，不在这个类。

调用约定
--------
协程签名固定为 ``async def handler(arguments: dict, scope: ToolScope)``：

* ``arguments`` 是模型给出的原始入参，尚未校验——校验归具体工具（它知道自己的
  Pydantic 模型，也知道哪些字段是宿主保留字段）；
* ``scope`` 携带 ``tool_call_id`` 与当轮状态。调用 ID 由内核注入，模型不可见、
  不可伪造。

早期版本把调用 ID 做成 ``Annotated[str, InjectedToolCallId]`` 依赖上游反射注入，
代价是**工具 schema 里出现了一个必填的 ``qianzhi_call_id`` 参数**——模型会看到
它、试图编造它，而真实值由上游覆写。这类「模型看得见但改不了」的字段既浪费
前缀 token，也让模型把注意力放在无意义的参数上。改成显式参数后，schema 里只有
模型真正该填的东西。

工具也可能返回 :class:`app.core.agent.engine.middleware.StateUpdate`，表示「这次
调用改写了循环状态」；其余返回值一律当作工具结果的文本。
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from qianzhi_harness.engine.messages import ToolMessage
from qianzhi_harness.engine.middleware import ToolScope

__all__ = ["HostTool"]

#: 工具协程：``(arguments, scope) -> str | StateUpdate``。
ToolCoroutine = Callable[[dict[str, Any], ToolScope], Awaitable[Any]]


@dataclass(frozen=True)
class HostTool:
    """一个可被内核调度的工具。

    ``model_schema_override`` 用于「宿主想给出与 Pydantic 生成结果不同的 schema」
    的场景（例如刻意收窄或改造参数）。它在报文层优先于 ``args_schema``。
    """

    name: str
    description: str = ""
    args_schema: type[BaseModel] | None = None
    coroutine: ToolCoroutine | None = None
    model_schema_override: dict[str, Any] | None = None
    timeout_s: float | None = None
    auto_validate: bool = True

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("HostTool requires a non-empty name")

    @property
    def tool_call_schema(self) -> dict[str, Any]:
        """模型看到的完整工具定义（参数 + 描述）。

        与报文层同源：``model_schema_override`` 优先，其次 ``args_schema``。
        两者都按副本返回，调用方改它不会污染工具本身。
        """
        if self.model_schema_override is not None:
            return {**deepcopy(self.model_schema_override), "description": self.description}
        if self.args_schema is None:
            return {"type": "object", "properties": {}, "description": self.description}
        return {**self.args_schema.model_json_schema(), "description": self.description}

    async def ainvoke(self, arguments: dict[str, Any], *, scope: ToolScope) -> Any:
        if self.coroutine is None:
            raise ValueError(f"Tool {self.name!r} has no implementation")
        if "_raw" in arguments and len(arguments) == 1:
            return ToolMessage(
                content=(
                    f"Tool argument JSON parse error for {self.name}: "
                    f"invalid JSON {arguments['_raw']!r}. Retry with valid JSON object."
                ),
                tool_call_id=scope.tool_call_id,
                name=self.name,
                status="error",
            )
        call_args = dict(arguments)
        if self.auto_validate and self.args_schema is not None:
            try:
                parsed = self.args_schema.model_validate(arguments)
                call_args = {**parsed.model_dump(), **arguments}
            except ValidationError as exc:
                return ToolMessage(
                    content=(
                        f"Tool argument validation error for {self.name}: {exc}. "
                        "Correct the arguments and retry."
                    ),
                    tool_call_id=scope.tool_call_id,
                    name=self.name,
                    status="error",
                )
        coro = self.coroutine(call_args, scope)
        if self.timeout_s is not None and self.timeout_s > 0:
            try:
                return await asyncio.wait_for(coro, timeout=self.timeout_s)
            except TimeoutError:
                return ToolMessage(
                    content=f"Tool {self.name} timed out after {self.timeout_s}s.",
                    tool_call_id=scope.tool_call_id,
                    name=self.name,
                    status="error",
                )
        return await coro
