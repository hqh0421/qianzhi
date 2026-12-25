"""内核消息类型（Phase 1b 自研）。

命名上刻意保留 ``AIMessage`` 等通用词——它们是行业通行概念，不属于上游私有
API。这是 Phase 1b：消息类型从上游类换成自有 dataclass。之所以此时才能换，
是因为消息的生死曾经由上游 checkpoint 的 msgpack 白名单决定（Phase 2 之前）；
自有序列化落地后，消息类只剩消费方需要维护的属性面：

* ``content``（str）、``id``、``name``；
* ``type``（``"ai"`` / ``"human"`` / ``"system"`` / ``"tool"``, 行业通用角色名）；
* AI：``tool_calls``（list[dict]，键 ``id`` / ``name`` / ``args``）与
  ``usage_metadata``（input/output/total + ``input_token_details``）;
* Tool：``tool_call_id`` / ``name`` / ``status``。

快照序列化也在本文件（``to_snapshot`` / ``message_from_snapshot``）：消息的生死
如今归自有快照表（Phase 2），不再经过任何上游 serde。报文序列化在
``engine/wire.py``（Phase 1a 自研），与消息类解耦。

不保留 ``AIMessageChunk``：流式分片在内核内没有消费方（中间件链只吃整条消息），
引入流式时再按需设计。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from qianzhi_harness.engine.wire import messages_to_openai as to_openai_messages
from qianzhi_harness.engine.wire import tool_to_openai as to_openai_tool

__all__ = [
    "AIMessage",
    "BaseMessage",
    "HumanMessage",
    "SystemMessage",
    "ToolMessage",
    "message_from_snapshot",
    "to_openai_messages",
    "to_openai_tool",
]


@dataclass
class BaseMessage:
    """所有消息的公共面：content / id / name，加一个行业角色名 ``type``。"""

    content: str = ""
    id: str | None = None
    name: str | None = None

    @property
    def type(self) -> str:
        return "generic"

    def to_snapshot(self) -> dict[str, Any]:
        data = asdict(self)
        data["t"] = self.type
        return data


@dataclass
class SystemMessage(BaseMessage):
    content: str = ""
    id: str | None = None
    name: str | None = None

    @property
    def type(self) -> str:
        return "system"


@dataclass
class HumanMessage(BaseMessage):
    content: str = ""
    id: str | None = None
    name: str | None = None

    @property
    def type(self) -> str:
        return "human"


@dataclass
class ToolMessage(BaseMessage):
    content: str = ""
    tool_call_id: str = ""
    name: str | None = None
    id: str | None = None
    status: str = "success"

    @property
    def type(self) -> str:
        return "tool"


@dataclass
class AIMessage(BaseMessage):
    """模型回复：文本 + 可选的工具调用与用量元数据。

    ``tool_calls`` 保持 list[dict]（键 ``id`` / ``name`` / ``args``）——全部消费方
    （路由、native_response、wire、RSI judge）都按 dict 形态读取，不引入第四种形态。
    ``usage_metadata`` 的形状与 wire 契约一致：input/output/total +
    ``input_token_details.cache_read``，由 ``usage.sum_usage`` 聚合。
    """

    content: str = ""
    id: str | None = None
    name: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    usage_metadata: dict[str, Any] | None = None
    response_metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def type(self) -> str:
        return "ai"


_TYPE_BY_NAME: dict[str, type[BaseMessage]] = {
    "system": SystemMessage,
    "human": HumanMessage,
    "tool": ToolMessage,
    "ai": AIMessage,
}


def message_from_snapshot(data: dict[str, Any]) -> BaseMessage:
    """从自有快照的序列化形态还原消息（``to_snapshot`` 的逆）。"""
    type_name = data.get("t")
    cls = _TYPE_BY_NAME.get(type_name)
    if cls is None:
        raise ValueError(f"Snapshot contains unknown message type: {type_name!r}")
    fields = {key: value for key, value in data.items() if key != "t"}
    return cls(**fields)


_ROLE_BY_KIND: dict[str, str] = {"assistant": "ai", "user": "human", "system": "system", "tool": "tool"}


def coerce_message(item: Any) -> BaseMessage:
    """把外部输入（dict / pydantic 消息 / 兼容属性面的消息对象）收敛成自有消息。

    上游 add_messages 曾在这里做同样的事：运行入口传进来的 ``messages`` 是
    schema dump 的 dict（role/content 形态），必须先收敛成消息对象才能进循环。
    """
    if isinstance(item, BaseMessage):
        return item
    if isinstance(item, dict):
        role = str(item.get("type") or item.get("role") or "")
        role = _ROLE_BY_KIND.get(role, role)
        cls = _TYPE_BY_NAME.get(role)
        if cls is None:
            raise ValueError(f"Unsupported message role: {role!r}")
        fields = {key: value for key, value in item.items() if key not in ("type", "role")}
        return cls(**fields)
    # 鸭子类型兼容：属性面与自有消息一致的上游消息对象（历史数据/测试桩），按
    # 属性抄写成自有消息。dict 分支处理不了的 pydantic 消息也走这里。
    type_name = str(getattr(item, "type", "") or "")
    cls = _TYPE_BY_NAME.get(type_name)
    if cls is None:
        raise ValueError(f"Unsupported message payload: {type(item).__name__}")
    fields: dict[str, Any] = {"content": getattr(item, "content", "")}
    for key in ("id", "name", "tool_calls", "usage_metadata", "response_metadata", "tool_call_id", "status"):
        if hasattr(item, key):
            fields[key] = getattr(item, key)
    return cls(**fields)
