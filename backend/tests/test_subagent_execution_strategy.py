import asyncio

from pydantic import BaseModel

from app.core.agent.subagent import (
    SubAgentDefinition,
    SubAgentInput,
    _tool_result_invalidates_plan,
    run_subagent,
)
from app.core.agent.subagent_strategy import (
    build_subagent_planner_messages,
    normalize_subagent_execution_strategy,
    parse_subagent_plan,
    resolve_subagent_execution_strategy,
)
from app.core.agent.tools.registry import (
    AgentToolDefinition,
    AgentToolExecutionResult,
    AgentToolRegistry,
)


class _NoInput(BaseModel):
    pass


def _registry(*, ok: bool = True, tool_name: str = "work") -> AgentToolRegistry:
    registry = AgentToolRegistry()

    async def execute(_payload, _session):
        return AgentToolExecutionResult(
            ok=ok,
            summary="完成" if ok else "外部服务暂时失败",
            errors=None if ok else ["temporary_failure"],
        )

    registry.register(
        AgentToolDefinition(
            name=tool_name,
            title="执行",
            description="执行任务",
            category="test",
            input_model=_NoInput,
            executor=execute,
            defer_loading=False,
        )
    )
    return registry


def test_research_source_failure_is_partial_not_terminal(monkeypatch):
    model_calls = 0

    async def model(*_args, **_kwargs):
        nonlocal model_calls
        model_calls += 1
        if model_calls == 1:
            return "", {}, [{"id": "fetch-1", "name": "web_fetch", "arguments": {}}], "tool_calls"
        return "已跳过不可达来源，并基于其他可用信息返回结果。", {}, [], "stop"

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", model)
    result = asyncio.run(
        run_subagent(
            SubAgentDefinition(
                name="research",
                description="联网研究",
                system_prompt="研究公开信息",
                tools=["web_fetch"],
                max_steps=3,
            ),
            "研究主题",
            tool_registry=_registry(ok=False, tool_name="web_fetch"),
            model_name="test",
            model_config=None,
        )
    )

    assert result.ok is True
    assert result.errors == []
    assert result.execution_report["status"] == "partial"
    assert result.execution_report["failureCount"] == 1
    assert result.execution_report["warningCount"] == 1


def test_rpa_stops_after_one_retry_of_consecutive_tool_failures(monkeypatch):
    model_calls = 0
    executions = 0
    registry = AgentToolRegistry()

    async def execute(_payload, _session):
        nonlocal executions
        executions += 1
        return AgentToolExecutionResult(ok=False, summary="Steel unavailable", errors=["upstream_502"])

    registry.register(
        AgentToolDefinition(
            name="run_browser_task",
            title="RPA",
            description="Run browser task",
            category="test",
            input_model=_NoInput,
            executor=execute,
            defer_loading=False,
        )
    )

    async def model(*_args, **_kwargs):
        nonlocal model_calls
        model_calls += 1
        return "", {}, [
            {"id": f"rpa-{model_calls}", "name": "run_browser_task", "arguments": {}}
        ], "tool_calls"

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", model)
    result = asyncio.run(
        run_subagent(
            SubAgentDefinition(
                name="rpa",
                description="RPA",
                system_prompt="执行RPA",
                tools=["run_browser_task"],
                max_steps=8,
                max_parallel_tools=1,
            ),
            "打开网页",
            tool_registry=registry,
            model_name="test",
            model_config=None,
        )
    )

    assert executions == 2
    assert model_calls == 3
    assert result.ok is False
    assert result.tool_calls[-1]["result"]["data"]["retryBlocked"] is True


def test_strategy_selector_uses_react_for_simple_and_plan_for_complex_tasks():
    simple = resolve_subagent_execution_strategy("读取文件 file-1")
    complex_task = resolve_subagent_execution_strategy(
        "从零设计完整工作流，先读取多份资料，然后分别创建多个节点，最后运行并验收。"
    )

    assert simple.selected == "react"
    assert complex_task.selected == "plan_and_execute"
    assert complex_task.score >= 3


def test_strategy_selector_respects_explicit_override_and_normalizes_hyphens():
    decision = resolve_subagent_execution_strategy("读取一个文件", "plan-and-execute")

    assert normalize_subagent_execution_strategy("plan-and-execute") == "plan_and_execute"
    assert decision.selected == "plan_and_execute"
    assert decision.signals == ("explicit_override",)


def test_subagent_tool_contract_exposes_strategy_override():
    schema = SubAgentInput.model_json_schema(by_alias=True)

    assert "executionStrategy" in schema["properties"]


def test_explicit_observation_signal_invalidates_current_plan():
    assert _tool_result_invalidates_plan({"data": {"requiresReplan": True}}) is True
    assert _tool_result_invalidates_plan({"data": {"changedSincePlan": True}}) is True
    assert _tool_result_invalidates_plan({"data": {"requiresReplan": False}}) is False


def test_plan_parser_bounds_steps_and_has_safe_fallback():
    content = '{"objective":"测试","steps":[' + ",".join(
        f'{{"id":"P{index}","description":"步骤{index}","successCriteria":"完成"}}'
        for index in range(1, 12)
    ) + "]}"
    plan, source = parse_subagent_plan(content, "测试任务")
    fallback, fallback_source = parse_subagent_plan("not-json", "测试任务")

    assert source == "model"
    assert len(plan["steps"]) == 8
    assert fallback_source == "fallback"
    assert fallback["steps"][0]["id"] == "P1"


def test_auto_complex_subagent_runs_isolated_plan_then_execution(monkeypatch):
    calls: list[str] = []
    events: list[dict] = []

    async def model(messages, *_args, tools=None, **_kwargs):
        if "你现在只负责生成执行计划" in messages[0]["content"]:
            calls.append("plan")
            return (
                '{"objective":"完成复杂任务","steps":[{"id":"P1","description":"执行工作",'
                '"successCriteria":"工具成功"}],"successCriteria":["交付结果"]}',
                {"prompt": 2, "completion": 3, "total": 5},
                [],
                "stop",
            )
        if not calls or calls[-1] != "execute":
            calls.append("execute")
            return "", {"prompt": 1, "completion": 1, "total": 2}, [
                {"id": "work-1", "name": "work", "arguments": {}}
            ], "tool_calls"
        calls.append("finish")
        return "任务完成", {"prompt": 1, "completion": 1, "total": 2}, [], "stop"

    async def progress(event):
        events.append(event)

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", model)
    result = asyncio.run(
        run_subagent(
            SubAgentDefinition(
                name="test",
                description="测试",
                system_prompt="完成任务",
                tools=["work"],
                max_steps=4,
                execution_strategy="auto",
            ),
            "从零完成完整方案，先执行多个步骤，然后核验全部结果。",
            tool_registry=_registry(),
            model_name="test",
            model_config=None,
            progress_callback=progress,
        )
    )

    assert calls == ["plan", "execute", "finish"]
    assert result.ok is True
    assert result.content == "任务完成"
    assert result.execution_report["executionStrategy"]["selected"] == "plan_and_execute"
    assert result.execution_report["planSource"] == "model"
    assert result.execution_report["replanCount"] == 0
    assert any(event["type"] == "subagent_plan_created" for event in events)


def test_auto_simple_subagent_skips_planner_for_lower_latency(monkeypatch):
    calls = 0

    async def model(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        return "读取完成", {"prompt": 1, "completion": 1, "total": 2}, [], "stop"

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", model)
    result = asyncio.run(
        run_subagent(
            SubAgentDefinition(
                name="file",
                description="文件",
                system_prompt="读取文件",
                tools=[],
                execution_strategy="auto",
            ),
            "读取 file-1",
            tool_registry=AgentToolRegistry(),
            model_name="test",
            model_config=None,
        )
    )

    assert calls == 1
    assert result.execution_report["executionStrategy"]["selected"] == "react"
    assert result.execution_report["plan"] is None


def test_plan_mode_replans_at_most_once_after_tool_failure(monkeypatch):
    planner_calls = 0
    executor_calls = 0

    async def model(messages, *_args, tools=None, **_kwargs):
        nonlocal planner_calls, executor_calls
        if "你现在只负责生成执行计划" in messages[0]["content"]:
            planner_calls += 1
            return (
                '{"objective":"修复任务","steps":[{"id":"P1","description":"尝试执行",'
                '"successCriteria":"得到结果"}]}',
                {},
                [],
                "stop",
            )
        executor_calls += 1
        if executor_calls == 1:
            return "", {}, [{"id": "work-1", "name": "work", "arguments": {}}], "tool_calls"
        return "已根据修订计划收敛", {}, [], "stop"

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", model)
    result = asyncio.run(
        run_subagent(
            SubAgentDefinition(
                name="test",
                description="测试",
                system_prompt="执行任务",
                tools=["work"],
                max_steps=4,
                execution_strategy="plan_and_execute",
            ),
            "执行任务",
            tool_registry=_registry(ok=False),
            model_name="test",
            model_config=None,
        )
    )

    assert planner_calls == 2
    assert executor_calls == 2
    assert result.execution_report["replanCount"] == 1


def test_plan_stage_clarification_stops_before_tools(monkeypatch):
    async def model(*_args, **_kwargs):
        return "[需要澄清]\n待用户确认：目标资源。", {}, [], "stop"

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", model)
    result = asyncio.run(
        run_subagent(
            SubAgentDefinition(
                name="test",
                description="测试",
                system_prompt="执行任务",
                tools=["work"],
                execution_strategy="plan_and_execute",
            ),
            "处理一下这个资源",
            tool_registry=_registry(),
            model_name="test",
            model_config=None,
        )
    )

    assert result.ok is True
    assert result.tool_calls == []
    assert result.content.startswith("[需要澄清]")
    assert result.execution_report["planSource"] == "clarification"


def test_plan_mode_accepts_conclusion_after_one_forced_continuation(monkeypatch):
    """计划未完成时最多顶回一次；第二次无工具调用的收敛必须被接受，不能烧完步数。"""
    planner_calls = 0
    executor_calls = 0

    async def model(messages, *_args, tools=None, **_kwargs):
        nonlocal planner_calls, executor_calls
        if "你现在只负责生成执行计划" in messages[0]["content"]:
            planner_calls += 1
            return (
                '{"objective":"两步任务","steps":['
                '{"id":"P1","description":"执行工作","successCriteria":"工具成功"},'
                '{"id":"P2","description":"再次执行","successCriteria":"工具成功"}]}',
                {},
                [],
                "stop",
            )
        executor_calls += 1
        if executor_calls == 1:
            return "", {}, [{"id": "work-1", "name": "work", "arguments": {}}], "tool_calls"
        return f"基于已有结果的收敛总结-{executor_calls}", {}, [], "stop"

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", model)
    result = asyncio.run(
        run_subagent(
            SubAgentDefinition(
                name="test",
                description="测试",
                system_prompt="执行任务",
                tools=["work"],
                max_steps=8,
                execution_strategy="plan_and_execute",
            ),
            "执行任务",
            tool_registry=_registry(),
            model_name="test",
            model_config=None,
        )
    )

    # 1 次工具步 + 最多 2 次纯文本收敛（1 次顶回 + 1 次接受），而不是跑满 8 步
    assert planner_calls == 1
    assert executor_calls == 3
    assert result.content.startswith("基于已有结果的收敛总结-3")
    assert result.needs_continuation is False
    # 计划确实未完成：终审如实标记未通过步骤，交回主智能体决策
    final_judge = result.execution_report["finalJudge"]
    assert final_judge["passed"] is False
    assert any("plan_final_judge" in error for error in result.errors)


def test_budget_capped_tool_stops_loop_when_model_repeats_after_limit(monkeypatch):
    """模型在收到"预算已耗尽"后仍重复调用同一工具时，循环必须终止而不是打转到步数耗尽。"""
    model_calls = 0
    executions = 0

    async def execute(_payload, _session):
        nonlocal executions
        executions += 1
        return AgentToolExecutionResult(ok=True, summary="完成")

    registry = AgentToolRegistry()
    registry.register(
        AgentToolDefinition(
            name="work",
            title="执行",
            description="执行任务",
            category="test",
            input_model=_NoInput,
            executor=execute,
            defer_loading=False,
        )
    )

    async def model(*_args, **_kwargs):
        nonlocal model_calls
        model_calls += 1
        return "", {}, [{"id": f"work-{model_calls}", "name": "work", "arguments": {}}], "tool_calls"

    monkeypatch.setattr("app.core.agent.subagent.SUBAGENT_TOOL_CALL_LIMITS", {"work": 1})
    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", model)
    result = asyncio.run(
        run_subagent(
            SubAgentDefinition(
                name="test",
                description="测试",
                system_prompt="执行任务",
                tools=["work"],
                max_steps=8,
                max_parallel_tools=1,
            ),
            "执行任务",
            tool_registry=registry,
            model_name="test",
            model_config=None,
        )
    )

    assert executions == 1  # 预算内只真实执行一次
    assert model_calls == 3  # 第 2 次撞预算收到提示，第 3 次再撞即终止
    assert len(result.tool_calls) == 3
    assert result.tool_calls[1]["result"]["data"]["limitReached"] is True
    assert "调用预算已耗尽" in result.content
    assert result.needs_continuation is True  # 按"有进展但资源耗尽"交回主智能体
    assert result.ok is True


def test_forced_continuation_nudge_mentions_exhausted_budget(monkeypatch):
    """预算耗尽后的顶回提示应引导模型直接收敛，而不是继续催它调用已被禁用的工具。"""
    seen_messages: list[list[dict]] = []
    executor_calls = 0

    async def model(messages, *_args, tools=None, **_kwargs):
        nonlocal executor_calls
        seen_messages.append(list(messages))
        if "你现在只负责生成执行计划" in messages[0]["content"]:
            return (
                '{"objective":"两步任务","steps":['
                '{"id":"P1","description":"执行工作","successCriteria":"工具成功"},'
                '{"id":"P2","description":"汇总结果","successCriteria":"给出总结"}]}',
                {},
                [],
                "stop",
            )
        executor_calls += 1
        if executor_calls == 1:
            return "", {}, [{"id": "work-1", "name": "work", "arguments": {}}], "tool_calls"
        return "收敛总结", {}, [], "stop"

    monkeypatch.setattr("app.core.agent.subagent.SUBAGENT_TOOL_CALL_LIMITS", {"work": 1})
    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", model)
    asyncio.run(
        run_subagent(
            SubAgentDefinition(
                name="test",
                description="测试",
                system_prompt="执行任务",
                tools=["work"],
                max_steps=8,
                execution_strategy="plan_and_execute",
            ),
            "执行任务",
            tool_registry=_registry(),
            model_name="test",
            model_config=None,
        )
    )

    nudges = [
        message["content"]
        for messages in seen_messages
        for message in messages
        if message.get("role") == "system" and "调用预算已耗尽" in str(message.get("content"))
    ]
    assert nudges, "预算耗尽后的顶回提示应告知模型工具不会再被执行"
    assert executor_calls == 3  # 顶回一次后接受收敛，而不是反复催促


def test_planner_prompt_constrains_step_granularity():
    prompt = build_subagent_planner_messages(system_prompt="系统提示", task="任务")[0]["content"]

    assert "一次工具调用能完成的连续动作不要拆成多步" in prompt
    assert "检查、确认、读取类任务通常 1-2 步即可完成" in prompt
    assert "不要预先展开所有分支" in prompt
