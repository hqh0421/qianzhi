"""内核钩子协议（Phase 3 自研）。

注意命名冲突：``app.core.agent.framework.middleware.AgentMiddleware`` 是 Harness
自己那套字典式钩子（``before_agent`` / ``on_model_request`` / ...），服务于
Legacy 链路；这里的 ``GraphMiddleware`` 是**图内**钩子（``awrap_model_call`` /
``after_model``），服务于 Native 链路。两者形态不同、生命周期不同，只是历史
上共用了 ``AgentMiddleware`` 这个名字。在边界层把 Native 侧改名为
``GraphMiddleware``，后续 grep 时不会混。

Phase 3 自研循环只需要三个钩子点：调用模型前改写请求、模型返回后校验/纠偏、
工具执行包一层。这里的类型全部按这三个点定义，不追求覆盖上游的完整钩子矩阵。
"""

from __future__ import annotations

from langchain.agents.middleware import AgentMiddleware, TodoListMiddleware
from langchain.agents.middleware.todo import PlanningState
from langchain.agents.middleware.types import ExtendedModelResponse, ModelRequest, ModelResponse
from langchain.tools import ToolRuntime

__all__ = [
    "ExtendedModelResponse",
    "GraphMiddleware",
    "ModelRequest",
    "ModelResponse",
    "PlanMiddleware",
    "PlanState",
    "ToolScope",
]

#: 图内钩子基类。Phase 3 替换为只声明 ``awrap_model_call`` / ``after_model`` 的协议。
GraphMiddleware = AgentMiddleware

#: 计划模式的图状态基类（携带 ``todos``）。Phase 3 收进我们自己的 state schema。
PlanState = PlanningState

#: 计划工具的运行时视图（读 state、取 tool_call_id）。Phase 3 换成结构化 Protocol。
ToolScope = ToolRuntime

#: 上游的 todo 工具实现，只作为 RequiredPlanMiddleware 的基类，行为已被我们全面
#: 覆写（见 ``framework/required_plan.py``）；Phase 3 直接不再继承它。
PlanMiddleware = TodoListMiddleware
