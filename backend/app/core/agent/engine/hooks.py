"""钩子协议：规范协议（自有）+ 图内钩子的上游别名。

命名消歧
--------
``app.core.agent.framework.middleware.AgentMiddleware`` 是 Harness 早期那套
字典式钩子（``before_agent`` / ``on_model_request`` / ...），服务于 Legacy 链路；
``GraphMiddleware`` 是**图内**钩子（``awrap_model_call`` / ``after_model``），
服务于 Native 链路。两者形态、生命周期都不同，只是历史上共用了
``AgentMiddleware`` 这个名字。边界层把 Native 侧改名为 ``GraphMiddleware``，
grep 时不会混。

规范协议（``ModelCall`` / ``HookPatch`` / ``HarnessHook``）
----------------------------------------------------------
这是千智**自己的**钩子协议，零上游依赖，Phase 3 换掉执行循环后仍然有效。

三个设计决定，都是踩过坑之后定的：

1. **钩子看的是报文视图，不是消息对象。** 前缀缓存按连续字节匹配，所以「工具结果
   该不该卸载」必须在**即将发出去的字节**上判断，而不是在消息对象上判断。视图由
   :func:`app.core.agent.engine.wire.messages_to_openai` 生成，与消息列表严格
   一一对应（长度相等由适配层断言）。
2. **钩子不改消息，只提交补丁。** 返回 ``HookPatch``（丢弃 / 换 content / 插入），
   由适配层作用在**原始对象**上。这样消息上的 ``usage_metadata``、``tool_call_id``、
   消息 id 一个都不会丢——早期版本让钩子重建整个消息列表，一重建就把计费元数据
   丢光，缓存命中率随之归零。
3. **补丁按原始下标寻址，越界即报错。** 下标错位在上下文压缩里是灾难性的（会
   把工具结果配错到另一个 ``tool_call_id``），所以宁可抛异常也不猜。

只允许插入 ``system`` / ``user`` / ``tool`` 三种消息，且 ``tool`` 必须带非空
``tool_call_id``：补一条缺失的工具结果是合法修复（悬空调用会让 provider 直接 400），
但凭空造一条 ``assistant`` 消息会改写对话语义——那是伪造模型行为，不属于修复。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from langchain.agents.middleware import AgentMiddleware, TodoListMiddleware
from langchain.agents.middleware.todo import PlanningState
from langchain.agents.middleware.types import ExtendedModelResponse, ModelRequest, ModelResponse
from langchain.tools import ToolRuntime

__all__ = [
    "ExtendedModelResponse",
    "GraphMiddleware",
    "HarnessHook",
    "HookPatch",
    "ModelCall",
    "ModelRequest",
    "ModelResponse",
    "PlanMiddleware",
    "PlanState",
    "ToolScope",
    "apply_patch",
]

#: 钩子可以插入的消息角色。见模块文档第 3 段。
INSERTABLE_ROLES = frozenset({"system", "user", "tool"})


@dataclass(frozen=True)
class ModelCall:
    """一次模型调用的报文视图：``messages`` / ``tools`` 就是即将发送的内容。"""

    messages: tuple[dict[str, Any], ...]
    tools: tuple[dict[str, Any], ...] = ()

    def __len__(self) -> int:
        return len(self.messages)


@dataclass(frozen=True)
class HookPatch:
    """对消息列表的确定性修改，全部按**原始下标**寻址。

    - ``drop``：丢弃这些消息（上下文压缩用）；
    - ``contents``：把该下标的 ``content`` 换成新字符串，消息其余字段（含
      ``tool_call_id``）原样保留；
    - ``inserts``：在原始下标**之前**插入一条消息，``len(messages)`` 表示追加到末尾。
    """

    drop: frozenset[int] = frozenset()
    contents: Mapping[int, str] = field(default_factory=dict)
    inserts: tuple[tuple[int, dict[str, Any]], ...] = ()

    def __post_init__(self) -> None:
        if any(index < 0 for index in self.drop):
            raise ValueError("HookPatch.drop indices must be non-negative")
        if any(index < 0 for index in self.contents):
            raise ValueError("HookPatch.contents indices must be non-negative")
        for position, message in self.inserts:
            if position < 0:
                raise ValueError("HookPatch.inserts positions must be non-negative")
            role = message.get("role")
            if role not in INSERTABLE_ROLES:
                raise ValueError(f"Hooks may only insert system/user/tool messages, got {role!r}")
            if not isinstance(message.get("content"), str):
                raise ValueError("HookPatch.inserts require string content")
            if role == "tool" and not str(message.get("tool_call_id") or "").strip():
                raise ValueError("Inserted tool messages require a tool_call_id")

    @property
    def empty(self) -> bool:
        return not (self.drop or self.contents or self.inserts)


def apply_patch(
    items: Sequence[Any],
    patch: HookPatch,
    *,
    with_content: Callable[[Any, str], Any],
    make_message: Callable[[dict[str, Any]], Any],
) -> list[Any]:
    """把补丁作用到原始列表上，返回新列表；原对象除被改 content 的外一律复用。

    这是全项目唯一的补丁执行算法：报文视图（``dict``）与内核消息对象走同一条
    代码路径，只换 ``with_content`` / ``make_message`` 两个原语——补丁语义只写
    一遍，不存在两套实现悄悄分叉。
    """
    size = len(items)
    for index in (*patch.drop, *patch.contents):
        if index >= size:
            raise IndexError(f"HookPatch index {index} is out of range for {size} messages")
    for position, _ in patch.inserts:
        if position > size:
            raise IndexError(f"HookPatch insert position {position} exceeds {size} messages")

    inserted: dict[int, list[Any]] = {}
    for position, message in patch.inserts:
        inserted.setdefault(position, []).append(make_message(message))

    result: list[Any] = []
    for index, item in enumerate(items):
        result.extend(inserted.get(index, ()))
        if index in patch.drop:
            continue
        if index in patch.contents:
            item = with_content(item, patch.contents[index])
        result.append(item)
    result.extend(inserted.get(size, ()))
    return result


class HarnessHook(Protocol):
    """Harness 层钩子。实现方只依赖 ``ModelCall`` / ``HookPatch``，不碰上游类型。"""

    name: str
    harness_layer: str

    def before_model(self, call: ModelCall) -> HookPatch | None: ...


#: 图内钩子基类。Phase 3 替换为只声明 ``awrap_model_call`` / ``after_model`` 的协议。
GraphMiddleware = AgentMiddleware

#: 计划模式的图状态基类（携带 ``todos``）。Phase 3 收进我们自己的 state schema。
PlanState = PlanningState

#: 计划工具的运行时视图（读 state、取 tool_call_id）。Phase 3 换成结构化 Protocol。
ToolScope = ToolRuntime

#: 上游的 todo 工具实现，只作为 RequiredPlanMiddleware 的基类，行为已被我们全面
#: 覆写（见 ``framework/required_plan.py``）；Phase 3 直接不再继承它。
PlanMiddleware = TodoListMiddleware
