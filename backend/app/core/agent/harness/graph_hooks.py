"""规范钩子（``HarnessHook``）→ 图内中间件（``GraphMiddleware``）的适配层。

为什么要这一层
--------------
钩子协议定义在 ``engine.hooks``，与上游无关；而 Native 链路的执行循环目前仍由
``create_agent`` 驱动，只认图内钩子。适配层是这两者之间**唯一**的桥：业务能力
（上下文卸载、悬空调用修复、将来的压缩与记忆）只按规范协议写一遍，换执行循环时
删掉本文件即可，业务代码零改动。

两条不可退让的正确性约束，都在这里落实：

1. **视图与消息严格一一对应。** 补丁按原始下标寻址，一旦投影发生合并（例如把两条
   消息合成一条），下标就会错位，把工具结果配到另一个 ``tool_call_id`` 上。构造完
   视图后立刻断言长度相等，不等就抛错而不是继续跑。
2. **改 content 不重建消息。** ``model_copy(update={"content": ...})`` 保留
   ``usage_metadata`` / ``tool_call_id`` / 消息 id。早期实现重建整个消息列表，
   一次就把计费元数据丢干净，缓存命中率随之归零——这种错误不会报错，只会让账单
   变贵，所以必须由实现方式本身杜绝。
"""

from __future__ import annotations

from typing import Any

from app.core.agent.engine import (
    GraphMiddleware,
    HarnessHook,
    HumanMessage,
    ModelCall,
    SystemMessage,
    ToolMessage,
    apply_patch,
    to_openai_messages,
    to_openai_tool,
)

__all__ = ["HookMiddleware", "project_call"]


def project_call(request) -> ModelCall:
    """把图内模型请求投影成报文视图，并断言一一对应。"""
    messages = tuple(to_openai_messages(list(request.messages)))
    if len(messages) != len(request.messages):
        raise RuntimeError(
            "Wire projection must be one-to-one with messages; "
            f"got {len(messages)} wire items for {len(request.messages)} messages"
        )
    tools = tuple(to_openai_tool(tool) for tool in (request.tools or ()))
    return ModelCall(messages=messages, tools=tools)


def _replace_content(message, text: str):
    if isinstance(message, dict):
        return {**message, "content": text}
    if hasattr(message, "model_copy"):
        return message.model_copy(update={"content": text})
    raise TypeError(f"Cannot replace content on {type(message).__name__}")


def _message_from_wire(payload: dict[str, Any]):
    # 角色白名单由规范协议校验；这里按角色构造，不猜别的。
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


class HookMiddleware(GraphMiddleware):
    """把一个或多个规范钩子挂进图内中间件栈。

    钩子按传入顺序执行，后一个看到的是前一个改完之后重新投影的视图——所以补丁
    下标永远相对于「当前」消息列表，不存在两层补丁互相错位的可能。
    """

    def __init__(self, hooks: tuple[HarnessHook, ...]) -> None:
        if not hooks:
            raise ValueError("HookMiddleware requires at least one hook")
        self.hooks = hooks
        # 供装配层校验顺序与指纹使用；不含运行期状态。
        self.binding_fingerprint = {"hooks": [hook.name for hook in hooks]}

    def __repr__(self) -> str:
        return f"HookMiddleware({', '.join(hook.name for hook in self.hooks)})"

    async def awrap_model_call(self, request, handler):
        for hook in self.hooks:
            patch = hook.before_model(project_call(request))
            if patch is None or patch.empty:
                continue
            request = request.override(
                messages=apply_patch(
                    list(request.messages),
                    patch,
                    with_content=_replace_content,
                    make_message=_message_from_wire,
                )
            )
        return await handler(request)
