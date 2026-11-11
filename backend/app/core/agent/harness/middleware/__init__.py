"""Agent Harness 中间件。

分两类：

* **规范钩子**（``HarnessHook``，见 ``engine.hooks``）：不依赖上游类型，由执行循环
  直接消费（``engine.hooks.apply_hooks``），没有任何适配层。``PatchToolCallsMiddleware``、
  ``ContextMiddleware``、``SummarizationMiddleware`` 属于这一类。
* **Legacy 字典式中间件**（``AgentMiddleware``）：服务于待退役的 Legacy 链路，
  只在 ``harness.create_agent`` 里使用。

原本还有一个 ``FilesystemMiddleware``，是个 15 行的空壳——仓库里没有任何地方实例化
它，而 Native 链路的文件能力由宿主工具提供。留着一个「看起来有文件系统能力」的空类，
比没有更糟：它会让架构评审以为这一层已经覆盖。已删除。

同样删掉的还有 ``graph_hooks.HookMiddleware``：那是「规范钩子 → 图内中间件」的适配
层，Phase 3 把循环收回自研之后，钩子由循环自己按顺序执行，适配层失去了存在理由。
"""

from app.core.agent.harness.middleware.base import AgentMiddleware
from app.core.agent.harness.middleware.context import ContextMiddleware
from app.core.agent.harness.middleware.mock_backend import MockBackendMiddleware
from app.core.agent.harness.middleware.patch_tool_calls import PatchToolCallsMiddleware
from app.core.agent.harness.middleware.subagents import SubAgentMiddleware
from app.core.agent.harness.middleware.summarization import SummarizationMiddleware

__all__ = [
    "AgentMiddleware",
    "ContextMiddleware",
    "MockBackendMiddleware",
    "PatchToolCallsMiddleware",
    "SubAgentMiddleware",
    "SummarizationMiddleware",
]
