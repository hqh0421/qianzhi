"""Agent 内核边界层：全仓库唯一允许 import LangGraph / LangChain 的地方。

为什么要有这一层
----------------
Native 链路（``graph_runtime`` + ``framework/*``）过去把执行内核整体外包给
LangGraph：图的调度、checkpoint、interrupt/resume、middleware 钩子都由上游决定。
上游的版本节奏、序列化格式、恢复语义一旦变动，我们的运行时行为就跟着变；而这些
恰恰是平台最不该交出去的三件事（前缀缓存字节序、副作用幂等、审批挂起语义）。

目标不是「换一个框架」，而是把内核收回来自己实现。所以这里的每个模块都按
**未来要重写的那一块**切分，而不是按上游的包结构切分：

* ``wire`` —— 报文序列化。**已自研**，由金标准测试锁定字节。
* ``hooks`` —— 规范钩子协议（报文视图 + 补丁）。**已自研**，零上游依赖。
* ``middleware`` —— 循环内中间件协议（请求窄化、after_model、状态改写）。**已自研**。
* ``tools`` —— 宿主工具对象与调用约定。**已自研**。
* ``loop`` —— 执行循环。**已自研**：控制流、钩子顺序、工具派发、状态回写都是
  我们的；仍借上游做图调度，因为 checkpoint 与 interrupt 还没收回。
* ``messages`` —— 消息类型。仍用上游，**且必须在 Phase 2 之后**才能换：上游
  checkpointer 用 msgpack + 类型白名单序列化消息，先换类型等于同时接管序列化。
* ``model`` —— 模型基类。仍用上游，Phase 1b。
* ``checkpoint`` —— 快照存储。仍用上游，Phase 2。
* ``suspend`` —— 挂起与恢复。仍用上游，Phase 4。

一条实测结论与最初设想不同：**消息类型不能先于执行循环换掉**，而执行循环又不能
先于 checkpoint 换掉。真实依赖链是 ``message types ← checkpoint ← loop「完全独立」``。
所以 Phase 3 只能把循环的**决策权**收回来，把**持久化宿主**留给 Phase 2。

纪律
----
1. ``app/`` 下除本包外**禁止**直接 import ``langchain*`` / ``langgraph*``，
   由 ``tests/test_agent_engine_boundary.py`` 静态扫描守住。
2. 本包对外暴露的是**我们自己的词汇**：``LoopRequest`` / ``Middleware`` /
   ``ToolScope`` / ``ModelOutcome`` / ``build_agent_loop``。上游概念（``ModelRequest``、
   ``Command``、``ToolRuntime``、``AgentMiddleware``）不得出现在本包之外。
"""

from app.core.agent.engine.checkpoint import (
    DualWriteCheckpointStore,
    InMemoryCheckpointStore,
    PostgresCheckpointStore,
    QianzhiSnapshotStore,
)
from app.core.agent.engine.hooks import (
    INSERTABLE_ROLES,
    HarnessHook,
    HookPatch,
    ModelCall,
    apply_hooks,
    apply_patch,
)
from app.core.agent.engine.loop import AgentLoop, GraphCommand, LoopState, build_agent_loop
from app.core.agent.engine.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
    to_openai_messages,
    to_openai_tool,
)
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
from app.core.agent.engine.model import ChatGeneration, ChatGenerationChunk, ChatModelBase, ChatResult
from app.core.agent.engine.suspend import execution_identity, request_approval
from app.core.agent.engine.tools import HostTool

__all__ = [
    "AIMessage",
    "AIMessageChunk",
    "AgentLoop",
    "BaseMessage",
    "ChatGeneration",
    "ChatGenerationChunk",
    "ChatModelBase",
    "ChatResult",
    "DualWriteCheckpointStore",
    "GraphCommand",
    "HarnessHook",
    "HookPatch",
    "HostTool",
    "HumanMessage",
    "INSERTABLE_ROLES",
    "InMemoryCheckpointStore",
    "LoopRequest",
    "LoopState",
    "Middleware",
    "ModelCall",
    "ModelOutcome",
    "PostgresCheckpointStore",
    "QianzhiSnapshotStore",
    "StateUpdate",
    "SystemMessage",
    "ToolMessage",
    "ToolScope",
    "apply_hooks",
    "apply_patch",
    "build_agent_loop",
    "build_model_chain",
    "collect_after_model",
    "collect_tools",
    "execution_identity",
    "request_approval",
    "to_openai_messages",
    "to_openai_tool",
]
