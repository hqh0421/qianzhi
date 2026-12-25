"""Agent 内核（Phase 1b/2/4/5 已收口）：零上游依赖的自研执行内核。

为什么要有这一层
----------------
Native 链路（``graph_runtime`` + ``framework/*``）过去把执行内核整体外包给
LangGraph：图的调度、checkpoint、interrupt/resume、middleware 钩子都由上游决定。
上游的版本节奏、序列化格式、恢复语义一旦变动，我们的运行时行为就跟着变；而这些
恰恰是平台最不该交出去的三件事（前缀缓存字节序、副作用幂等、审批挂起语义）。

目标不是「换一个框架」，而是把内核收回来自己实现。每个模块的落地状态
（2026-11-17 全部完成，上游依赖已随 18/FR-1 从 pyproject 摘除）：

* ``wire`` —— 报文序列化。**已自研**，由金标准测试锁定字节。
* ``hooks`` —— 规范钩子协议（报文视图 + 补丁）。**已自研**，零上游依赖。
* ``middleware`` —— 循环内中间件协议（请求窄化、after_model、状态改写）。**已自研**。
* ``tools`` —— 宿主工具对象与调用约定。**已自研**。
* ``loop`` —— 执行循环。**已自研**：控制流、钩子顺序、工具派发、状态回写。
* ``messages`` —— 消息类型。**已自研**（Phase 1b）：自有 dataclass + 自有快照序列化。
* ``model`` —— 模型基类。**已自研**（Phase 1b）：``ChatModelBase`` 最小契约。
* ``checkpoint`` —— 快照存储。**已自研**（Phase 2）：自有表 ``agent_graph_snapshots``。
* ``suspend`` —— 挂起与恢复。**已自研**（Phase 4）：``SuspendApproval`` + 决策重放。

一条实测结论与最初设想不同：**消息类型不能先于执行循环换掉**，而执行循环又不能
先于 checkpoint 换掉。真实依赖链是 ``message types ← checkpoint ← loop「完全独立」``。
所以 Phase 3 只能把循环的**决策权**收回来，把**持久化宿主**留给 Phase 2。

纪律
----
1. 全仓（``app/`` + ``tests/`` + ``examples/``）**禁止** import ``langchain*`` /
   ``langgraph*``——上游依赖已整体摘除，由 ``tests/test_agent_engine_boundary.py``
   静态扫描守住（``backend/evals/upstream_alignment`` 差分环境显式豁免）。
2. 本包对外暴露的是**我们自己的词汇**：``LoopRequest`` / ``Middleware`` /
   ``ToolScope`` / ``ModelOutcome`` / ``build_agent_loop``。上游概念（``ModelRequest``、
   ``Command``、``ToolRuntime``、``AgentMiddleware``）不得出现在本包之外。
"""

from qianzhi_harness.engine.checkpoint import InMemoryAgentStore, InMemoryCheckpointStore, QianzhiAgentStore
from qianzhi_harness.engine.hooks import (
    INSERTABLE_ROLES,
    HarnessHook,
    HookPatch,
    ModelCall,
    apply_hooks,
    apply_patch,
)
from qianzhi_harness.engine.loop import AgentLoop, LoopState, build_agent_loop
from qianzhi_harness.engine.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
    to_openai_messages,
    to_openai_tool,
)
from qianzhi_harness.engine.middleware import (
    LoopRequest,
    Middleware,
    ModelOutcome,
    StateUpdate,
    ToolScope,
    build_model_chain,
    collect_after_model,
    collect_tools,
)
from qianzhi_harness.engine.model import ChatModelBase
from qianzhi_harness.engine.streaming import current_stream_sink, emit_delta, reset_stream_sink, set_stream_sink
from qianzhi_harness.engine.suspend import (
    SuspendApproval,
    execution_identity,
    request_approval,
    reset_execution_context,
    set_execution_context,
)
from qianzhi_harness.engine.tools import HostTool

__all__ = [
    "AIMessage",
    "AgentLoop",
    "BaseMessage",
    "ChatModelBase",
    "HarnessHook",
    "HookPatch",
    "HostTool",
    "HumanMessage",
    "INSERTABLE_ROLES",
    "InMemoryAgentStore",
    "InMemoryCheckpointStore",
    "LoopRequest",
    "LoopState",
    "Middleware",
    "ModelCall",
    "ModelOutcome",
    "QianzhiAgentStore",
    "SuspendApproval",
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
    "current_stream_sink",
    "emit_delta",
    "execution_identity",
    "request_approval",
    "reset_execution_context",
    "reset_stream_sink",
    "set_stream_sink",
    "set_execution_context",
    "to_openai_messages",
    "to_openai_tool",
]
