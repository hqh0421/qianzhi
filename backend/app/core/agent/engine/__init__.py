"""Agent 内核边界层：全仓库唯一允许 import LangGraph / LangChain 的地方。

为什么要有这一层
----------------
Native 链路（``graph_runtime`` + ``framework/*``）目前把执行内核外包给 LangGraph：
图的调度、checkpoint、interrupt/resume、middleware 钩子都由上游决定。上游的
版本节奏、序列化格式、恢复语义一旦变动，我们的运行时行为就跟着变；而这些恰恰
是平台最不该交出去的三件事（前缀缓存字节序、副作用幂等、审批挂起语义）。

目标不是「换一个框架」，而是把内核收回来自己实现。所以这里的每个模块都按
**未来要重写的那一块**切分，而不是按上游的包结构切分：

===================  ==========================================  ==============
模块                 今天由谁实现                                  计划替换阶段
===================  ==========================================  ==============
``messages``          langchain_core.messages / function_calling   Phase 1
``model``             langchain_core.language_models               Phase 1
``tools``             langchain_core.tools                         Phase 1
``checkpoint``        langgraph.checkpoint.postgres                Phase 2
``loop``              langchain.agents.create_agent                Phase 3
``hooks``             langchain.agents.middleware                  Phase 3
``suspend``           langgraph.types.interrupt / runtime          Phase 4
===================  ==========================================  ==============

纪律
----
1. ``app/`` 下除本包外**禁止**直接 import ``langchain*`` / ``langgraph*``，
   由 ``tests/test_agent_engine_boundary.py`` 静态扫描守住。
2. 本包只做「改名字 + 收口」，不改行为：Phase 0 结束后测试数量与结果必须与改造
   前逐条一致。任何语义调整都必须在对应阶段单独做，单独验证。
3. 本包对外暴露的是**我们自己的词汇**。``GraphCommand`` / ``request_approval`` /
   ``build_agent_loop`` 这些名字不绑定任何上游概念，Phase 3 换实现时调用方无需改动。

风险最大的两处，按此顺序推进
----------------------------
* ``suspend.request_approval``：LangGraph 的 ``interrupt`` 依赖「节点重放」——
  挂起时抛异常回滚到节点开头，恢复时把整段函数重跑一遍。我们自己的实现必须证明
  重放安全（审批发生在副作用账本落库**之前**，所以重放不会重复扣费/重复下单）。
* ``loop.build_agent_loop``：ReAct 循环是我们唯一真正需要的图能力，其余都是
  持久化与事件。自研内核只需要「模型 → 工具 → 观察」三段，不必引入通用状态机。
"""

from app.core.agent.engine.checkpoint import PostgresCheckpointStore
from app.core.agent.engine.hooks import (
    ExtendedModelResponse,
    GraphMiddleware,
    ModelRequest,
    ModelResponse,
    PlanMiddleware,
    PlanState,
    ToolScope,
)
from app.core.agent.engine.loop import GraphCommand, LoopState, build_agent_loop
from app.core.agent.engine.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    SystemMessage,
    ToolMessage,
    to_openai_messages,
    to_openai_tool,
)
from app.core.agent.engine.model import ChatGeneration, ChatGenerationChunk, ChatModelBase, ChatResult
from app.core.agent.engine.suspend import execution_identity, request_approval
from app.core.agent.engine.tools import CallId, HostTool

__all__ = [
    "AIMessage",
    "AIMessageChunk",
    "BaseMessage",
    "CallId",
    "ChatGeneration",
    "ChatGenerationChunk",
    "ChatModelBase",
    "ChatResult",
    "ExtendedModelResponse",
    "GraphCommand",
    "GraphMiddleware",
    "HostTool",
    "LoopState",
    "ModelRequest",
    "ModelResponse",
    "PlanMiddleware",
    "PlanState",
    "PostgresCheckpointStore",
    "SystemMessage",
    "ToolMessage",
    "ToolScope",
    "build_agent_loop",
    "execution_identity",
    "request_approval",
    "to_openai_messages",
    "to_openai_tool",
]
