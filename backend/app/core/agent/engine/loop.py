"""图执行循环与图状态（Phase 3 自研，迁移里工作量最大的一块）。

当前 ``build_agent_loop`` 直接返回上游预制的 ReAct 图。自研时要复刻的只有三件事：

1. 一轮 = 调模型 → 若有 ``tool_calls`` 则并发执行 → 结果作为 ``ToolMessage``
   追加 → 再调模型；无 ``tool_calls`` 即收尾。
2. 每轮前后写 checkpoint（Phase 2 已换成我们自己的表）。
3. ``qianzhi_model_calls`` 这类自增计数由内核在状态更新里回写，避免中途崩溃
   丢失计数。

**不需要复刻的**：任意拓扑的图、边条件、子图、map-reduce。千智的 Agent 只有
一条线性循环，图能力是过度供给。
"""

from __future__ import annotations

from typing import Any

from langchain.agents import AgentState, create_agent
from langgraph.types import Command

__all__ = ["GraphCommand", "LoopState", "build_agent_loop"]

#: 图状态基类（``messages`` 等）。Phase 3 换成我们自己的 TypedDict。
LoopState = AgentState

#: 图指令：既用于「回写状态」（``update=``），也用于「恢复挂起」（``resume=``）。
#: 一个类型承担两种语义是上游的设计，Phase 3 会拆成 ``StateUpdate`` 与
#: ``ResumeDecisions`` 两个，调用点语义也随之显式化。
GraphCommand = Command


def build_agent_loop(
    *,
    model,
    tools,
    system_prompt: str | None,
    middleware: list,
    state_schema: type,
    checkpointer,
) -> Any:
    """装配一次可执行的 Agent 循环。

    返回对象需支持 ``ainvoke`` / ``aget_state`` / ``aget_state_history`` ——这三个
    就是 ``GraphRuntime`` 真正用到的全部图能力，Phase 3 的自研实现按此最小面
    设计接口即可。
    """
    return create_agent(
        model=model,
        tools=tools,
        system_prompt=system_prompt,
        middleware=middleware,
        state_schema=state_schema,
        checkpointer=checkpointer,
    )
