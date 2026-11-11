"""Native 模型边界中间件：预算判定、软限提示位置、硬限优雅收尾。"""

from __future__ import annotations

import pytest
from langchain.agents.middleware.types import ExtendedModelResponse
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.core.agent.framework.contracts import AgentDefinition, AgentExecutionContext
from app.core.agent.framework.host_tools import HostInvocation, host_invocation
from app.core.agent.graph_runtime import HostModelBoundary


class _Request:
    """最小 ModelRequest 替身：只需要 messages 与 override。"""

    def __init__(self, messages):
        self.messages = list(messages)

    def override(self, **kwargs):
        return _Request(kwargs.get("messages", self.messages))


def _host(*, max_steps: int, tools=("search",), model_calls: int = 0, run_model_calls: int = 0):
    definition = AgentDefinition(name="probe", tools=tuple(tools), max_steps=max_steps)
    context = AgentExecutionContext(workspace_id="w", conversation_id="c", actor_user_id="u")
    return HostInvocation(
        context,
        definition,
        "binding",
        "thread",
        model_calls=model_calls,
        run_model_calls=run_model_calls,
    )


@pytest.fixture
def bind_host():
    """把 host 绑到当前协程的 ContextVar。

    刻意不在 teardown 里 reset：ContextVar 的 token 绑定到创建它的协程上下文，
    在同步 teardown 中 reset 会抛 "Token was created in a different Context"。
    每个用例都会重新绑定，残留值不会串到下一个用例。
    """

    def _bind(host: HostInvocation) -> HostInvocation:
        host_invocation.set(host)
        return host

    return _bind


class TestNormalCall:
    async def test_delegates_and_counts(self, bind_host):
        host = bind_host(_host(max_steps=6))
        seen = {}

        async def handler(request):
            seen["messages"] = request.messages
            return AIMessage(content="done")

        result = await HostModelBoundary().awrap_model_call(_Request([HumanMessage(content="hi")]), handler)
        assert isinstance(result, ExtendedModelResponse)
        assert result.model_response.content == "done"
        assert host.run_model_calls == 1
        assert host.model_calls == 1
        # 未到软限时不得往消息里塞提示
        assert [m.type for m in seen["messages"]] == ["human"]


class TestSoftLimit:
    async def test_nudge_appended_at_tail_not_front(self, bind_host):
        # search 工具 → research 档（典型 14 步）；20 步上限不算 undersized，
        # 软限 16，从第 16 步起进入收尾提示，此时剩余 4 步。
        host = bind_host(_host(max_steps=20, run_model_calls=16))
        seen = {}

        async def handler(request):
            seen["messages"] = request.messages
            return AIMessage(content="done")

        await HostModelBoundary().awrap_model_call(_Request([HumanMessage(content="hi")]), handler)
        messages = seen["messages"]
        assert messages[0].type == "human", "提示只能追加在末尾，改开头会让前缀缓存全部失效"
        assert messages[-1].type == "system"
        assert "剩余 4 步" in messages[-1].content
        assert host.budget_nudged is True

    async def test_nudge_only_once(self, bind_host):
        # 20 步预算、软限 16：连续两次调用都未触硬限，可验证提示只注入一次。
        bind_host(_host(max_steps=20, run_model_calls=16))
        calls = []

        async def handler(request):
            calls.append(len(request.messages))
            return AIMessage(content="done")

        boundary = HostModelBoundary()
        await boundary.awrap_model_call(_Request([HumanMessage(content="hi")]), handler)
        await boundary.awrap_model_call(_Request([HumanMessage(content="hi")]), handler)
        assert calls == [2, 1], "第二次不应再追加提示"


class TestHardLimit:
    async def test_returns_message_instead_of_raising(self, bind_host):
        host = bind_host(_host(max_steps=4, run_model_calls=4))
        called = []

        async def handler(request):
            called.append(1)
            return AIMessage(content="should not run")

        result = await HostModelBoundary().awrap_model_call(_Request([HumanMessage(content="hi")]), handler)
        assert not called, "预算耗尽后不得再调用模型"
        assert isinstance(result, AIMessage)
        assert "未完整完成" in result.content
        assert not result.tool_calls, "必须无工具调用，图才会按模型主动结束收尾"
        assert host.run_model_calls == 4

    async def test_emits_stop_reason(self, bind_host):
        host = bind_host(_host(max_steps=2, run_model_calls=2))

        async def handler(request):
            return AIMessage(content="unused")

        await HostModelBoundary().awrap_model_call(_Request([]), handler)
        assert host.events[-1].detail["stop_reason"] == "budget_exhausted"


class TestCrossTurn:
    async def test_accumulated_history_does_not_block_new_run(self, bind_host):
        # 跨轮累计已用 99 次，但本轮是第 0 步：必须能正常跑，
        # 否则长会话会在第 N 轮被永久卡死。
        host = bind_host(_host(max_steps=4, model_calls=99, run_model_calls=0))

        async def handler(request):
            return AIMessage(content="ok")

        result = await HostModelBoundary().awrap_model_call(_Request([HumanMessage(content="hi")]), handler)
        assert isinstance(result, ExtendedModelResponse)
        assert host.run_model_calls == 1
        assert host.model_calls == 100, "累计值仍要递增，用于展示与配额"


class TestBudgetDerivation:
    async def test_browser_tools_get_browser_class(self, bind_host):
        host = bind_host(_host(max_steps=20, tools=("browser",)))
        host.step_budget  # 触发惰性推导

        async def handler(request):
            return AIMessage(content="ok")

        await HostModelBoundary().awrap_model_call(_Request([]), handler)
        assert host.step_budget.task_class == "browser"
        assert host.step_budget.total == 20

    async def test_system_prompt_is_not_rewritten(self, bind_host):
        # 软限注入不得触碰 system 开头，只允许尾部追加。
        bind_host(_host(max_steps=2, run_model_calls=2))
        original = SystemMessage(content="原始系统提示")

        async def handler(request):
            return AIMessage(content="unused")

        await HostModelBoundary().awrap_model_call(_Request([original]), handler)
        assert original.content == "原始系统提示"
