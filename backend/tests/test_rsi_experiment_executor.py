"""实验执行器：确认它跑的是 Native 内核，且结果映射如实。

为什么值得专门测这一层
----------------------
RSI 的全部结论都建立在「实验跑的就是线上那套内核」之上。这里如果把链路搞错
（回到 Legacy `run_subagent`，或者把预算耗尽当成成功），实验数据看起来依旧
正常，但优化结论会系统性失真——而且不会有任何报错提示。

所以这组测试守两件事：
1. 执行器**只能**走 Native，不能再引用 Legacy 循环（AST 静态守卫）；
2. 内核给的每种结束状态都被如实映射，尤其「预算耗尽」和「等待审批」不得被
   算成成功。
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from app.core.agent.framework.native_subagents import NativeSubAgentSpec
from app.services import harness_experiment_executor as executor_module
from app.services.harness_experiment_executor import CaseRequest, SubagentCaseExecutor

MODULE_PATH = Path(executor_module.__file__)


@dataclass
class _RunResult:
    status: str = "succeeded"
    stop_reason: str = ""
    content: str = "ok"
    state: dict = field(default_factory=dict)


@dataclass
class _Usage:
    prompt: int
    completion: int


class _Message:
    def __init__(self, prompt: int, completion: int) -> None:
        self.usage_metadata = {
            "input_tokens": prompt,
            "output_tokens": completion,
            "total_tokens": prompt + completion,
            "input_token_details": {"cache_read": 0},
        }


class _Runtime:
    def __init__(self, result: _RunResult) -> None:
        self.result = result
        self.calls: list = []

    async def run(self, messages, *, context):
        self.calls.append((messages, context))
        return self.result


class _ModelConfig:
    provider_id = "openai"
    api_key = "sk-test"
    model = "gpt-test"


@dataclass(frozen=True)
class _Definition:
    # 必须是 dataclass：apply_spec_override 用 dataclasses.replace 施加候选 spec。
    name: str = "research"
    description: str = "调研"
    system_prompt: str = "你是调研助手"
    tools: list = field(default_factory=lambda: ["web_search"])
    upfront_tools: list = field(default_factory=list)
    max_steps: int = 5
    max_parallel_tools: int = 1
    concurrency_mode: str = "serial"
    execution_strategy: str = "react"
    prompt_manifest: object = None


class _Registry:
    def __init__(self) -> None:
        self.requested: list[str] = []

    def get(self, name):
        self.requested.append(name)
        return object()


@pytest.fixture
def patched(monkeypatch):
    """把执行器依赖的装配层换掉，只留被测的编排与映射逻辑。"""
    seen: dict = {"runtime": None, "context": None, "spec": None, "middleware": None}

    class _RegistryHolder:
        @staticmethod
        def get(subagent_id):
            return _Definition() if subagent_id == "research" else None

    monkeypatch.setattr(
        "app.core.agent.agents.create_default_subagent_registry",
        lambda: _RegistryHolder(),
    )

    async def _load_registry(*, session, workspace_id):
        return _Registry()

    monkeypatch.setattr(
        "app.core.agent.dynamic_tools.registry_provider.load_agent_tool_registry",
        _load_registry,
    )

    async def _get_default_config(self, kind, workspace_id):
        return _ModelConfig()

    monkeypatch.setattr(
        "app.services.model_service.ModelConfigService.get_default_config",
        _get_default_config,
    )

    def _build_specs(definitions, registry):
        # 用真实的 NativeSubAgentSpec + AgentDefinition，而不是造替身：
        # 这里有真实陷阱——AgentDefinition 是 Pydantic 冻结模型，用
        # dataclasses.replace 会抛 TypeError，替身测不出来。
        from app.core.agent.framework.contracts import AgentDefinition

        spec = NativeSubAgentSpec(
            definition=AgentDefinition(
                name="research",
                system_prompt="你是调研助手",
                tools=("web_search",),
                max_steps=5,
                execution_mode="react",
            ),
            description="调研",
            tools=(),
            concurrency_mode="serial",
        )
        seen["spec"] = spec
        return (spec,)

    monkeypatch.setattr(
        "app.core.agent.framework.native_subagents.build_native_subagent_specs",
        _build_specs,
    )

    def _create_native_agent(definition, **kwargs):
        runtime = _Runtime(seen.get("result") or _RunResult())
        seen["runtime"] = runtime
        seen["definition"] = definition
        seen["middleware"] = kwargs.get("middleware")
        seen["hooks"] = kwargs.get("hooks")
        seen["checkpointer"] = kwargs.get("checkpointer")
        return runtime

    monkeypatch.setattr("app.core.agent.harness.create_native_agent", _create_native_agent)
    return seen


def _request(**overrides) -> CaseRequest:
    data = {
        "workspace_id": "ws-1",
        "subagent_id": "research",
        "case_id": "case-1",
        "user_message": "查一下今天的行业新闻",
        "spec": {},
    }
    data.update(overrides)
    return CaseRequest(**data)


class TestUsesNativeRuntime:
    def test_no_legacy_subagent_loop_is_referenced(self):
        # AST 而不是 grep：注释里提到 run_subagent 不算，真正 import 才算。
        tree = ast.parse(MODULE_PATH.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imported.update(f"{node.module}.{alias.name}" for alias in node.names)
            elif isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
        assert not any(name.endswith("run_subagent") for name in imported), (
            "实验执行器又回到 Legacy 循环了：实验与生产将不是同一个内核"
        )

    @pytest.mark.asyncio
    async def test_executes_through_native_runtime_with_in_memory_checkpoint(self, patched):
        patched["result"] = _RunResult(
            state={"messages": [_Message(120, 30)]}, content="调研结论"
        )
        outcome = await SubagentCaseExecutor(session=object()).execute(_request())

        assert outcome.ok is True
        assert outcome.input_tokens == 120 and outcome.output_tokens == 30
        assert outcome.output_excerpt == "调研结论"
        # 不落库：实验不能留半程状态，也不能和别的实验互相影响。
        assert patched["checkpointer"] is not None
        assert not hasattr(patched["checkpointer"], "connection")


class TestOutcomeMapping:
    @pytest.mark.asyncio
    async def test_budget_exhaustion_is_not_success(self, patched):
        patched["result"] = _RunResult(
            status="succeeded",
            stop_reason="budget_exhausted",
            content="做到一半",
            state={"messages": [_Message(90, 10)]},
        )
        outcome = await SubagentCaseExecutor(session=object()).execute(_request())
        # 已完成的工作有效，所以保留 token 与片段；但绝不能算成完成。
        assert outcome.ok is False
        assert outcome.error_code == "budget_exhausted"
        assert outcome.total_tokens == 100

    @pytest.mark.asyncio
    async def test_pending_approval_is_not_silently_bypassed(self, patched):
        patched["result"] = _RunResult(status="waiting_approval", state={"messages": [_Message(10, 1)]})
        outcome = await SubagentCaseExecutor(session=object()).execute(_request())
        assert outcome.ok is False
        assert outcome.error_code == "approval_required"

    @pytest.mark.asyncio
    async def test_failed_run_maps_to_status_code(self, patched):
        patched["result"] = _RunResult(status="failed", state={"messages": []})
        outcome = await SubagentCaseExecutor(session=object()).execute(_request())
        assert outcome.ok is False
        assert outcome.error_code == "subagent_failed"

    @pytest.mark.asyncio
    async def test_missing_case_message_short_circuits(self, patched):
        outcome = await SubagentCaseExecutor(session=object()).execute(_request(user_message="  "))
        assert outcome.ok is False
        assert outcome.error_code == "case_message_missing"
        assert patched["runtime"] is None


class TestStrategyIsHonoured:
    @pytest.mark.asyncio
    async def test_explicit_plan_strategy_switches_child_to_plan_mode(self, patched):
        patched["result"] = _RunResult(state={"messages": []})
        await SubagentCaseExecutor(session=object()).execute(
            _request(spec={"executionStrategy": "plan_and_execute"})
        )
        definition = patched["definition"]
        assert definition.execution_mode == "plan_and_execute"
        # Native 的计划模式是 fail-closed 契约：没有 write_todos 与中间件就直接报错，
        # 所以两者必须同时挂上。
        assert "write_todos" in definition.tools
        assert any(
            getattr(item, "qianzhi_required_plan", False) for item in patched["middleware"]
        )

    @pytest.mark.asyncio
    async def test_react_strategy_installs_no_plan_middleware(self, patched):
        patched["result"] = _RunResult(state={"messages": []})
        await SubagentCaseExecutor(session=object()).execute(_request(spec={"executionStrategy": "react"}))
        assert patched["definition"].execution_mode == "react"
        assert not any(
            getattr(item, "qianzhi_required_plan", False) for item in patched["middleware"]
        )
        # 与生产同一个装配点：即便没有计划契约，上下文与悬空调用修复两层也在。
        # Phase 3 之后钩子不再包在中间件里，装配点直接交出两条有序通道。
        assert [hook.harness_layer for hook in patched["hooks"]] == [
            "repair",
            "context",
            "summarization",
        ]
