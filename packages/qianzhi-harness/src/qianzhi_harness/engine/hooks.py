"""规范钩子协议：报文视图 + 补丁。零上游依赖。

三个设计决定，都是踩过坑之后定的：

1. **钩子看的是报文视图，不是消息对象。** 前缀缓存按连续字节匹配，所以「工具结果
   该不该卸载」必须在**即将发出去的字节**上判断，而不是在消息对象上判断。视图由
   :func:`app.core.agent.engine.wire.messages_to_openai` 生成，与消息列表严格
   一一对应（长度相等由 :func:`apply_hooks` 断言）。
2. **钩子不改消息，只提交补丁。** 返回 ``HookPatch``（丢弃 / 换 content / 插入），
   由 :func:`apply_patch` 作用在**原始对象**上。这样消息上的 ``usage_metadata``、
   ``tool_call_id``、消息 id 一个都不会丢——早期版本让钩子重建整个消息列表，一重建
   就把计费元数据丢光，缓存命中率随之归零。
3. **补丁按原始下标寻址，越界即报错。** 下标错位在上下文压缩里是灾难性的（会
   把工具结果配错到另一个 ``tool_call_id``），所以宁可抛异常也不猜。

视图不含 system 消息
--------------------
``ModelCall.messages`` 是「除 system 之外的消息」。system 提示词由循环单独持有、
发送时才拼在最前（见 ``engine.middleware.LoopRequest``）。钩子因此无法改写
system 开头——这既保住了「前缀第一段字节永不变化」，也让压缩层的下标空间与历史
消息一一对应，不会因为多了一条 system 而整体右移。

只允许插入 ``system`` / ``user`` / ``tool`` 三种消息，且 ``tool`` 必须带非空
``tool_call_id``：补一条缺失的工具结果是合法修复（悬空调用会让 provider 直接 400），
但凭空造一条 ``assistant`` 消息会改写对话语义——那是伪造模型行为，不属于修复。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from qianzhi_harness.engine.middleware import LoopRequest
from qianzhi_harness.engine.wire import messages_to_openai, tool_to_openai

__all__ = [
    "HarnessHook",
    "HookPatch",
    "INSERTABLE_ROLES",
    "ModelCall",
    "apply_hooks",
    "apply_patch",
    "message_from_wire",
    "replace_content",
]

#: 钩子可以插入的消息角色。见模块文档最后一段。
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


def replace_content(message: Any, text: str) -> Any:
    """只换 content，消息其余字段（含计费元数据）原样保留。

    不能用「重建消息」实现：消息构造若丢字段，``usage_metadata``（一轮对话里
    唯一能算出缓存命中率的来源）就没了。两条支持面：自有消息 dataclass 走
    ``dataclasses.replace``（Phase 1b 后的主路径）；仍带 pydantic ``model_copy``
    的对象（历史数据/外部桩）走原通道。
    """
    import dataclasses

    if isinstance(message, dict):
        return {**message, "content": text}
    if dataclasses.is_dataclass(message) and not isinstance(message, type):
        return dataclasses.replace(message, content=text)
    if hasattr(message, "model_copy"):
        return message.model_copy(update={"content": text})
    raise TypeError(f"Cannot replace content on {type(message).__name__}")


def message_from_wire(payload: dict[str, Any]) -> Any:
    """把钩子插入的报文消息还原成内核消息对象。

    ``assistant`` 走不到这里（补丁校验已拒绝），所以不需要构造模型发言。
    """
    from qianzhi_harness.engine.messages import HumanMessage, SystemMessage, ToolMessage

    role = payload["role"]
    if role == "system":
        return SystemMessage(content=payload["content"])
    if role == "tool":
        return ToolMessage(
            content=payload["content"],
            tool_call_id=payload["tool_call_id"],
            name=payload.get("name"),
        )
    return HumanMessage(content=payload["content"])


def apply_hooks(request: LoopRequest, hooks: Sequence[HarnessHook]) -> LoopRequest:
    """按顺序执行钩子链，返回补丁作用之后的新请求。

    后一个钩子看到的是前一个改完之后**重新投影**的视图，所以补丁下标永远相对于
    「当前」消息列表，不存在两层补丁互相错位的可能。

    视图与消息必须一一对应：投影若发生合并（例如把两条消息并成一条），下标就会
    错位，把工具结果配到另一个 ``tool_call_id`` 上。长度不等直接抛错，不继续跑。
    """
    messages = list(request.messages)
    tools = tuple(tool_to_openai(tool) for tool in request.tools)
    for hook in hooks:
        view = tuple(messages_to_openai(messages))
        if len(view) != len(messages):
            raise RuntimeError(
                "Wire projection must be one-to-one with messages; "
                f"got {len(view)} wire items for {len(messages)} messages"
            )
        patch = hook.before_model(ModelCall(messages=view, tools=tools))
        if patch is None or patch.empty:
            continue
        messages = apply_patch(
            messages,
            patch,
            with_content=replace_content,
            make_message=message_from_wire,
        )
    if not hooks:
        return request
    return request.override(messages=messages)
