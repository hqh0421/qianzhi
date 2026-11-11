"""执行循环（Phase 3 自研）。

这个文件替换的是上游的 ``create_agent``：一步 = 调模型 → 有工具调用就并发执行 →
结果作为 ``ToolMessage`` 追加 → 再调模型；没有工具调用即收尾。

不做的部分，以及为什么
----------------------
**不自研图调度器。** 千智的 Agent 只有一条线性循环，任意拓扑、边条件、子图、
map-reduce 都是过度供给；但 LangGraph 仍然承担着两件我们**还没收回**的事：
checkpoint 持久化（Phase 2）与 ``interrupt`` 挂起恢复（Phase 4）。这两件事都要求
「节点级重放」——挂起时把当前节点从头重跑。若把整个循环塞进一个节点，重放会把
已经发生的模型调用与工具副作用一起重做一遍，那是灾难。所以循环仍然拆成
``agent`` / ``tools`` 两个节点，由上游调度：**控制流归我们，持久化与挂起暂时借用**。

**不换消息类型。** 上游 checkpointer 用 msgpack + 类型白名单序列化消息，换掉消息
类型就得同时接管序列化（Phase 2）。因此本阶段仍然复用上游消息类，只把「谁决定
循环怎么走」收回来。

钩子与中间件的执行顺序
----------------------
1. 先跑 ``HarnessHook`` 链（纯函数，只看报文，见 ``engine.hooks``）；
2. 再跑中间件模型链（首元素最外层），最内层是真正的 provider 调用；
3. 模型返回后跑 ``after_model``，它可以往里塞消息（计划契约用它把违规的工具调用
   就地结掉）；
4. 依据**最后一条消息**是否带 ``tool_calls`` 决定去 ``tools`` 还是收尾。

第 3 步的顺序是刻意的：``after_model`` 注入的工具结果必须让路由看到「最后一个
消息是工具结果」，否则违规调用还是会进 ``tools`` 节点，被真的执行一次。
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import Command

from app.core.agent.engine.hooks import HarnessHook, apply_hooks
from app.core.agent.engine.messages import SystemMessage, ToolMessage
from app.core.agent.engine.middleware import (
    LoopRequest,
    Middleware,
    ModelOutcome,
    StateUpdate,
    ToolScope,
    build_model_chain,
    collect_after_model,
    collect_tools,
)

__all__ = ["AgentLoop", "GraphCommand", "LoopState", "build_agent_loop"]

#: 恢复挂起时传给图的指令。``interrupt`` 仍是上游实现（Phase 4 才收回），
#: 所以这里保留同义别名，等挂起自研后换成 ``ResumeDecisions``。
GraphCommand = Command


class LoopState(TypedDict, total=False):
    """循环状态的最小通道集合。

    ``messages`` 用 ``add_messages`` 归并（追加 + 按 id 去重），其余通道都是覆盖写。
    ``todos`` 与两个 ``qianzhi_plan_*`` 是计划契约的通道——它们过去由上游
    ``TodoListMiddleware`` 的 state_schema 带上，现在由我们显式声明：通道不存在时
    写入会直接抛 ``InvalidUpdateError``，而那种错误只有在线上跑到计划模式才暴露。
    """

    messages: Annotated[list, add_messages]
    todos: list
    qianzhi_binding: str
    qianzhi_model_calls: int
    qianzhi_plan_replans: int
    qianzhi_plan_start_message_index: int


def _schema_for(state_schema: type | None) -> type:
    """在基础通道之上并入调用方声明的附加通道。"""
    if state_schema is None:
        return LoopState
    channels: dict[str, Any] = dict(LoopState.__annotations__)
    for name, annotation in (getattr(state_schema, "__annotations__", {}) or {}).items():
        channels.setdefault(name, annotation)
    return TypedDict("AgentLoopState", channels, total=False)  # type: ignore[misc]


class AgentLoop:
    """把模型、工具、中间件与钩子装配成一次可执行的循环。"""

    def __init__(
        self,
        *,
        model: Any,
        tools: Sequence[Any],
        system_prompt: str | None,
        middleware: Sequence[Middleware],
        hooks: Sequence[HarnessHook] = (),
        state_schema: type | None = None,
        checkpointer: Any,
    ) -> None:
        if checkpointer is None:
            raise ValueError("AgentLoop requires a checkpointer")
        self.model = model
        # 中间件自带的工具（例如计划契约的 ``write_todos``）也要能被调度：
        # ``tools`` 是「谁可以被执行」，不是「模型这一轮看得见谁」——后者由
        # ``awrap_model_call`` 在每轮收窄，这两件事混在一起会让计划模式永远
        # 调不到自己的工具。
        self.tools = (*tools, *collect_tools(middleware))
        self.tools_by_name = {tool.name: tool for tool in self.tools}
        if len(self.tools_by_name) != len(self.tools):
            raise ValueError("Duplicate tool names in AgentLoop")
        self.system_message = SystemMessage(content=system_prompt) if system_prompt else None
        self.middleware = tuple(middleware)
        self.hooks = tuple(hooks)
        self.checkpointer = checkpointer
        self._tool_node_name = "tools"
        self._handler = build_model_chain(self.middleware, self._call_provider)
        self.graph = self._assemble(_schema_for(state_schema))

    # ------------------------------------------------------------------ 装配

    def _assemble(self, schema: type):
        builder = StateGraph(schema)
        builder.add_node("agent", self._agent_node)
        builder.add_node(self._tool_node_name, self._tool_node)
        builder.add_edge(START, "agent")
        builder.add_conditional_edges(
            "agent",
            self._route_after_agent,
            {self._tool_node_name: self._tool_node_name, END: END},
        )
        builder.add_edge(self._tool_node_name, "agent")
        return builder.compile(checkpointer=self.checkpointer)

    # -------------------------------------------------------------- 模型一步

    def _request_for(self, state: dict[str, Any]) -> LoopRequest:
        """构造这一轮的循环视图。

        ``messages`` 不含**循环自己持有的** system 提示词——那份单独走
        ``system_message``，发送时才拼在最前，因此钩子永远改不到它，前缀第一段
        字节也就永远稳定。

        历史里若本来就有 system 消息（调用方自己塞的），照原样留在列表里：
        它们属于对话的一部分，而不是循环的提示词。``ContextMiddleware`` 正是按
        「首条是否 system」决定注入位置的，所以这里绝不能悄悄搬走它们。
        """
        return LoopRequest(
            messages=tuple(state.get("messages") or ()),
            tools=self.tools,
            system_message=self.system_message,
            state=state,
        )

    async def _call_provider(self, request: LoopRequest) -> Any:
        """真正发出去的那一步：拼 system + 消息，绑工具，调用模型。"""
        payload: list[Any] = []
        if request.system_message is not None:
            payload.append(request.system_message)
        payload.extend(request.messages)
        model = self.model.bind_tools(list(request.tools)) if request.tools else self.model
        return await model.ainvoke(payload)

    async def _agent_node(self, state: dict[str, Any]) -> dict[str, Any]:
        request = apply_hooks(self._request_for(state), self.hooks)
        result = await self._handler(request)
        if not isinstance(result, ModelOutcome):
            result = ModelOutcome(message=result)

        update: dict[str, Any] = {**dict(result.state), "messages": [result.message]}
        intermediate = {**state, **update, "messages": [*(state.get("messages") or ()), result.message]}
        after = await collect_after_model(self.middleware, intermediate)
        if after:
            update = _merge_updates(update, after)
        return update

    @staticmethod
    def _route_after_agent(state: dict[str, Any]) -> str:
        messages = state.get("messages") or ()
        last = messages[-1] if messages else None
        if getattr(last, "tool_calls", None):
            return "tools"
        return END

    # -------------------------------------------------------------- 工具一步

    async def _tool_node(self, state: dict[str, Any]) -> dict[str, Any]:
        messages = state.get("messages") or ()
        last = messages[-1] if messages else None
        calls = list(getattr(last, "tool_calls", None) or ())
        if not calls:
            return {}
        results = await asyncio.gather(
            *(self._invoke_tool(call, state) for call in calls),
        )
        out: dict[str, Any] = {}
        emitted: list[Any] = []
        for item in results:
            if isinstance(item, StateUpdate):
                emitted.extend(item.messages)
                _merge_into(out, dict(item.state))
            else:
                emitted.append(item)
        out["messages"] = emitted
        return out

    async def _invoke_tool(self, call: dict[str, Any], state: dict[str, Any]) -> Any:
        name = str(call.get("name") or "")
        call_id = str(call.get("id") or "")
        tool = self.tools_by_name.get(name)
        if tool is None:
            raise ValueError(f"Model requested an unknown tool: {name!r}")
        arguments = call.get("args")
        if not isinstance(arguments, dict):
            arguments = {}
        outcome = await tool.ainvoke(arguments, scope=ToolScope(tool_call_id=call_id, state=state))
        if isinstance(outcome, StateUpdate):
            return outcome
        if isinstance(outcome, ToolMessage):
            return StateUpdate(messages=(outcome,))
        return ToolMessage(content=_content_text(outcome), tool_call_id=call_id, name=name)

    # -------------------------------------------------------------- 对外接口

    async def ainvoke(self, value, config, *, durability: str = "async"):
        return await self.graph.ainvoke(value, config, durability=durability)

    async def aget_state(self, config):
        return await self.graph.aget_state(config)

    async def aupdate_state(self, config, values):
        return await self.graph.aupdate_state(config, values)

    def aget_state_history(self, config):
        return self.graph.aget_state_history(config)


def build_agent_loop(
    *,
    model,
    tools,
    system_prompt: str | None,
    middleware,
    hooks=(),
    state_schema: type | None = None,
    checkpointer,
) -> AgentLoop:
    """装配一次可执行的 Agent 循环。

    返回对象需支持 ``ainvoke`` / ``aget_state`` / ``aget_state_history``——这三个
    就是 ``GraphRuntime`` 真正用到的全部能力。
    """
    return AgentLoop(
        model=model,
        tools=tools,
        system_prompt=system_prompt,
        middleware=middleware,
        hooks=hooks,
        state_schema=state_schema,
        checkpointer=checkpointer,
    )


def _content_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    import json

    return json.dumps(value, ensure_ascii=False)


def _merge_into(target: dict[str, Any], update: dict[str, Any]) -> None:
    for key, value in update.items():
        if key == "messages" and key in target:
            target[key] = [*target[key], *value]
        else:
            target[key] = value


def _merge_updates(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    _merge_into(merged, extra)
    return merged
