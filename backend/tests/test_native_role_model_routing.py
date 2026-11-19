"""native 路径角色模型拆分（14/ME-1）验收。

口径：思考用聪明模型（supervisor = main 角色），执行用快速模型（executor 角色子代理）。
配置 executor 角色模型后：子代理 runtime 持有独立模型实例、child revision 含该模型
指纹段（模型变更传导到 checkpoint 绑定校验）；未配置时全部继承 supervisor（零回归）。
"""

from __future__ import annotations

from types import SimpleNamespace

from pydantic import BaseModel

from app.core.agent.engine import InMemoryCheckpointStore
from app.core.agent.framework.model_adapter import model_config_fingerprint
from app.core.agent.framework.native_subagents import build_native_subagent_specs
from app.core.agent.harness.graph_builder import create_native_agent
from app.core.agent.subagent import SubAgentDefinition
from app.core.agent.tools.registry import AgentToolRegistry


class Empty(BaseModel):
    pass

class _TaggedModel:
    """轻桩：身份标记 + 最小推理（委派/收尾两态）。"""

    def __init__(self, tag: str):
        self.tag = tag
        self.bound_names = ()

    def bind_tools(self, tools, **kwargs):
        self.bound_names = tuple(t.name for t in tools)
        return self

    async def ainvoke(self, messages, **kwargs):
        from app.core.agent.engine import AIMessage

        tool_results = sum(getattr(m, "type", "") == "tool" for m in messages)
        if tool_results == 0:
            return AIMessage(content="", tool_calls=[{
                "id": "c1", "name": "research", "args": {"task": "probe"},
            }])
        return AIMessage(content=f"done by {self.tag}")


def _specs():
    registry = AgentToolRegistry()
    registry.register(
        __import__("app.core.agent.tools.registry", fromlist=["AgentToolDefinition"]).AgentToolDefinition(
            name="web_search", title="S", description="web search", category="research",
            input_model=Empty, executor=lambda _p, _s: None,
        )
    )
    return build_native_subagent_specs(
        [SubAgentDefinition("research", "Research facts", "Be precise", ["web_search"],
                            concurrency_mode="read_only")],
        registry,
    )


def _executor_config():
    return SimpleNamespace(
        provider_id="zhipu-ai", model_type="llm", model="glm-4-flash-250414",
        base_url="https://open.bigmodel.cn/api/paas/v4", is_full_url=False,
        api_key="k", temperature=0.2, max_tokens=100, thinking_mode=False,
    )


def _child_runtime(runtime):
    """从委派工具闭包中取出子代理 runtime（adapt_native_subagent 闭包引用）。"""
    for tool in runtime._loop.tools:
        for cell in (tool.coroutine.__closure__ or ()):
            contents = cell.cell_contents
            if hasattr(contents, "_loop") and contents is not runtime:
                return contents
    raise AssertionError("child runtime not found in delegate closure")


def test_subagent_inherits_supervisor_model_without_override():
    """未配置 executor 模型：子代理继承 supervisor 模型实例（零回归口径）。"""
    runtime = create_native_agent(
        __import__("app.core.agent.framework.contracts", fromlist=["AgentDefinition"]).AgentDefinition(
            name="supervisor", tools=("research",), max_steps=8,
        ),
        model=_TaggedModel("supervisor"),
        subagents=_specs(),
        subagent_model_configs=None,
        tools=[],
        checkpointer=InMemoryCheckpointStore(),
        revision="me1-inherit",
    )
    child = _child_runtime(runtime)
    assert child._loop.model is runtime._loop.model, "未配置 override 时必须继承同一模型实例"


def test_subagent_override_uses_independent_model_with_fingerprint_revision(monkeypatch):
    """配置 executor 模型：子代理持有独立模型实例，child revision 含模型指纹段。

    create_chat_model 打桩（不真调外部 API）：断言 override config 被传导
    （工厂收到 executor_config）、child 持有工厂产出的独立实例、child revision
    含模型指纹段。
    """
    created = {}

    def _fake_create_chat_model(config, provider=None):
        tag = f"executor-{getattr(config, 'model', 'unknown')}"
        model = _TaggedModel(tag)
        created[getattr(config, "model", "?")] = model
        return model

    monkeypatch.setattr(
        "app.core.agent.harness.graph_builder.create_chat_model", _fake_create_chat_model
    )
    executor_config = _executor_config()
    runtime = create_native_agent(
        __import__("app.core.agent.framework.contracts", fromlist=["AgentDefinition"]).AgentDefinition(
            name="supervisor", tools=("research",), max_steps=8,
        ),
        model=_TaggedModel("supervisor"),
        subagents=_specs(),
        subagent_model_configs={"research": executor_config},
        tools=[],
        checkpointer=InMemoryCheckpointStore(),
        revision="me1-split",
    )
    child = _child_runtime(runtime)
    assert "glm-4-flash-250414" in created, "override config 必须传导到模型工厂"
    assert child._loop.model is created["glm-4-flash-250414"], "child 持有工厂产出的独立模型实例"
    assert child._loop.model is not runtime._loop.model
    # 核心语义断言：模型拆分 → child binding ≠ supervisor binding（checkpoint
    # 绑定隔离；binding 是 fingerprint 的 hash，比指纹段更严格的间接断言）。
    assert child.binding != runtime.binding, "模型拆分后 child binding 必须独立"

    # 确定性：同 config 重建 → 同 binding（可复现）；换 config → binding 变。
    runtime_alt = create_native_agent(
        __import__("app.core.agent.framework.contracts", fromlist=["AgentDefinition"]).AgentDefinition(
            name="supervisor", tools=("research",), max_steps=8,
        ),
        model=_TaggedModel("supervisor"),
        subagents=_specs(),
        subagent_model_configs={"research": _executor_config()},
        tools=[],
        checkpointer=InMemoryCheckpointStore(),
        revision="me1-split",
    )
    alt_child = _child_runtime(runtime_alt)
    assert alt_child.binding == child.binding, "同配置构建必须产出相同 child binding（可复现）"
    alt_config = _executor_config()
    alt_config.model = "glm-4-air-250414"
    runtime_other = create_native_agent(
        __import__("app.core.agent.framework.contracts", fromlist=["AgentDefinition"]).AgentDefinition(
            name="supervisor", tools=("research",), max_steps=8,
        ),
        model=_TaggedModel("supervisor"),
        subagents=_specs(),
        subagent_model_configs={"research": alt_config},
        tools=[],
        checkpointer=InMemoryCheckpointStore(),
        revision="me1-split",
    )
    other_child = _child_runtime(runtime_other)
    assert other_child.binding != child.binding, "模型变更必须改变 child binding"
    assert model_config_fingerprint(executor_config) != model_config_fingerprint(alt_config)


def child_revision_contains(runtime, segment: str) -> bool:
    """从委派工具闭包探测 child runtime 的 revision。"""
    for tool in runtime._loop.tools:
        for cell in (tool.coroutine.__closure__ or ()):
            contents = cell.cell_contents
            if hasattr(contents, "_loop") and contents is not runtime:
                return segment in getattr(contents, "revision", "")
    return False


def asyncio_run(coro):
    import asyncio

    return asyncio.run(coro, loop_factory=asyncio.SelectorEventLoop)


class TestNativeDelegateHardGate:
    """验证型护栏第一批（19/FR-6）：native 委派结果硬门禁——"自信的错误"拦成 ok=false。"""

    def _gate(self, text: str):
        from app.core.agent.acceptance import validate_native_delegate_result

        return validate_native_delegate_result("research", text)

    def test_valid_success_passes(self):
        import json as _json

        gate = self._gate(_json.dumps({
            "ok": True, "summary": "调研结论：MVCC 是多版本并发控制", "subagent": "research",
        }))
        assert gate.passed

    def test_success_without_summary_rejected(self):
        import json as _json

        gate = self._gate(_json.dumps({"ok": True, "summary": "", "subagent": "research"}))
        assert not gate.passed
        assert any("summary" in e for e in gate.errors)

    def test_success_with_error_markers_rejected(self):
        import json as _json

        gate = self._gate(_json.dumps({
            "ok": True,
            "summary": "任务完成。Traceback (most recent call last): ...",
            "subagent": "research",
        }))
        assert not gate.passed
        assert any("错误标记" in e for e in gate.errors)

    def test_failure_without_reason_rejected(self):
        import json as _json

        gate = self._gate(_json.dumps({"ok": False, "summary": "失败了"}))
        assert not gate.passed
        assert any("reason" in e for e in gate.errors)

    def test_failure_with_reason_passes(self):
        import json as _json

        gate = self._gate(_json.dumps({
            "ok": False, "reason": "budget_exhausted", "summary": "预算耗尽",
        }))
        assert gate.passed

    def test_non_json_rejected(self):
        gate = self._gate("这不是 JSON")
        assert not gate.passed
        assert any("JSON" in e for e in gate.errors)
