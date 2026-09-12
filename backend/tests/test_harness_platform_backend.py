"""Platform environment backend (H06 batch 1): reuse-only tools, per-run quotas,
fail-closed construction and sandbox-disabled rejection."""

from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict

from app.config import settings
from app.core.agent.harness.backends import EnvironmentQuota, PlatformEnvironmentBackend
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry


class ContentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_id: str | None = None
    path: str | None = None
    content: str | None = None
    name: str | None = None


def _file_tool(name: str, record: list, *, result_size: int | None = None):
    async def executor(payload: dict[str, Any], session: Any) -> AgentToolExecutionResult:
        record.append((name, dict(payload)))
        data: dict[str, Any] = {"ok": True}
        if result_size is not None:
            data["size"] = result_size
        return AgentToolExecutionResult(ok=True, summary=f"{name} ok", data=data)

    return AgentToolDefinition(
        name=name,
        title=name,
        description=f"{name} tool",
        category="file",
        input_model=ContentInput,
        executor=executor,
    )


def _network_tool(name: str, record: list):
    async def executor(payload: dict[str, Any], session: Any) -> AgentToolExecutionResult:
        record.append((name, dict(payload)))
        return AgentToolExecutionResult(ok=True, summary=f"{name} ok", data={"results": []})

    return AgentToolDefinition(
        name=name,
        title=name,
        description=f"{name} tool",
        category="research",
        input_model=ContentInput,
        executor=executor,
    )


class FakeSandbox:
    def __init__(self, record: list, *, ok=True, error=None):
        self.record = record
        self.ok = ok
        self.error = error

    async def run(self, *, language, code, input_data, timeout_seconds=None, enable_network=None):
        self.record.append(
            {
                "language": language,
                "code": code,
                "input": input_data,
                "timeout": timeout_seconds,
                "enable_network": enable_network,
            }
        )
        if self.error:
            from app.services.code_sandbox import CodeSandboxResult

            return CodeSandboxResult(ok=False, error=self.error)
        from app.services.code_sandbox import CodeSandboxResult

        return CodeSandboxResult(ok=self.ok, stdout="hello", result={"sum": 42})


def build_registry(record: list, *, with_network=True) -> AgentToolRegistry:
    registry = AgentToolRegistry()
    read_tools = ("file_read", "file_get_content")
    for name in ("file_read", "file_list", "file_get_content", "file_write", "file_append", "file_create_folder"):
        registry.register(_file_tool(name, record, result_size=100 if name in read_tools else None))
    if with_network:
        registry.register(_network_tool("web_fetch", record))
    return registry


def test_construction_fails_closed_on_missing_tools():
    registry = AgentToolRegistry()
    with pytest.raises(ValueError, match="missing"):
        PlatformEnvironmentBackend(registry)


def test_construction_fails_closed_when_sandbox_disabled(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "code_sandbox_enabled", False)
    with pytest.raises(ValueError, match="code_sandbox_enabled"):
        PlatformEnvironmentBackend(build_registry([]))


def test_list_tools_reuses_registered_definitions_and_adds_code():
    registry = build_registry([])
    backend = PlatformEnvironmentBackend(registry, code_sandbox=FakeSandbox([]))
    tools = backend.list_tools()
    names = [tool.name for tool in tools]
    assert "run_code" in names
    assert "file_write" in names
    original = registry.get("file_write")
    wrapped = next(tool for tool in tools if tool.name == "file_write")
    # same identity/scope metadata, only the executor is wrapped
    assert wrapped.input_model is original.input_model
    assert wrapped.requires_approval == original.requires_approval
    assert wrapped.executor is not original.executor


def test_wrapped_executor_forwards_and_accounts_operations():
    record: list = []
    registry = build_registry(record)
    backend = PlatformEnvironmentBackend(
        registry,
        quota=EnvironmentQuota(max_file_operations=2, max_file_bytes=10_000),
        include_code_execution=False,
        network_tool_names=(),
    )
    tools = {tool.name: tool for tool in backend.list_tools()}

    import asyncio

    async def main():
        first = await tools["file_write"].executor({"content": "abc"}, None)
        second = await tools["file_read"].executor({"file_id": "f1"}, None)
        third = await tools["file_write"].executor({"content": "xyz"}, None)
        return first, second, third

    first, second, third = asyncio.run(main())
    assert first.ok and second.ok
    assert third.ok is False and "额度" in third.summary
    assert backend.budget_snapshot() == {
        "fileOperations": 2,
        "fileBytes": 103,
        "networkRequests": 0,
        "codeExecutions": 0,
    }
    # the third call never reached the underlying tool
    assert [name for name, _ in record] == ["file_write", "file_read"]

    backend.reset()
    assert backend.budget_snapshot()["fileOperations"] == 0


def test_write_byte_budget_rejects_before_side_effect():
    record: list = []
    registry = build_registry(record)
    backend = PlatformEnvironmentBackend(
        registry,
        quota=EnvironmentQuota(max_file_operations=10, max_file_bytes=100),
        include_code_execution=False,
        network_tool_names=(),
    )
    tools = {tool.name: tool for tool in backend.list_tools()}

    import asyncio

    async def main():
        return [
            await tools["file_write"].executor({"content": "x" * 60}, None),
            await tools["file_write"].executor({"content": "x" * 60}, None),
        ]

    first, second = asyncio.run(main())
    assert first.ok
    assert second.ok is False and "写入额度不足" in second.summary
    # the rejected oversized write never reached the tool: only one execution
    assert len([item for item in record if item[0] == "file_write"]) == 1


def test_network_quota_and_runtime_context_passthrough():
    record: list = []
    registry = build_registry(record)
    backend = PlatformEnvironmentBackend(
        registry,
        quota=EnvironmentQuota(max_file_operations=10, max_network_requests=1),
        include_code_execution=False,
    )
    tools = {tool.name: tool for tool in backend.list_tools()}

    import asyncio

    async def main():
        first = await tools["web_fetch"].executor({"path": "https://example.test"}, None)
        second = await tools["web_fetch"].executor({"path": "https://example.test"}, None)
        return first, second

    first, second = asyncio.run(main())
    assert first.ok and second.ok is False

    # direct protocol entry injects the trusted runtime context
    import asyncio

    async def direct():
        return await backend.execute_tool(
            "web_fetch",
            {"path": "https://example.test"},
            context={"workspace_id": "ws-1", "conversation_id": "c-1", "trusted_actor_id": "u-1"},
        )

    # quota exhausted for this run, so reset then verify passthrough
    backend.reset()
    payload = asyncio.run(direct())
    assert payload["ok"] is True
    forwarded = [item for item in record if item[0] == "web_fetch"][-1][1]
    assert forwarded["workspace_id"] == "ws-1"
    assert forwarded["trusted_actor_id"] == "u-1"


def test_code_tool_uses_sandbox_and_truncates_output():
    record: list = []
    sandbox = FakeSandbox(record)
    registry = build_registry([])
    backend = PlatformEnvironmentBackend(
        registry,
        quota=EnvironmentQuota(max_code_executions=1, code_output_char_limit=4),
        code_sandbox=sandbox,
        network_tool_names=(),
    )
    tools = {tool.name: tool for tool in backend.list_tools()}

    import asyncio

    async def main():
        first = await tools["run_code"].executor({"language": "python", "code": "print(1)"}, None)
        second = await tools["run_code"].executor({"language": "python", "code": "print(2)"}, None)
        return first, second

    first, second = asyncio.run(main())
    assert first.ok and first.data["stdout"] == "hell"
    # char limit 4 also bounds the rendered result: the object is dropped and
    # only a bounded preview survives so the model context cannot be flooded
    assert first.data["result"] is None
    assert first.data["resultTruncated"] is True
    assert len(first.data["resultPreview"]) == 4
    assert second.ok is False and "额度" in second.summary
    assert len(record) == 1 and record[0]["language"] == "python"
    assert record[0]["enable_network"] == settings.code_execution_enable_network


def test_code_failure_maps_to_deterministic_observation():
    registry = build_registry([])
    backend = PlatformEnvironmentBackend(
        registry,
        code_sandbox=FakeSandbox([], error="boom"),
        network_tool_names=(),
    )
    tools = {tool.name: tool for tool in backend.list_tools()}

    import asyncio

    async def main():
        return await tools["run_code"].executor({"language": "python", "code": "x"}, None)

    result = asyncio.run(main())
    assert result.ok is False
    assert "boom" in result.summary


def test_code_network_override_can_only_tighten():
    record: list = []

    class PolicySandbox(FakeSandbox):
        pass

    registry = build_registry([])
    tightened = PlatformEnvironmentBackend(
        registry,
        code_sandbox=PolicySandbox(record),
        network_tool_names=(),
        code_enable_network=False,
    )
    tools = {tool.name: tool for tool in tightened.list_tools()}

    import asyncio

    async def main():
        return await tools["run_code"].executor({"language": "python", "code": "x"}, None)

    asyncio.run(main())
    assert record[0]["enable_network"] is False

    # None follows the platform setting; an explicit True can never widen it.
    record.clear()
    permissive = PlatformEnvironmentBackend(
        build_registry([]),
        code_sandbox=PolicySandbox(record),
        network_tool_names=(),
        code_enable_network=True,
    )
    tools = {tool.name: tool for tool in permissive.list_tools()}

    async def main2():
        return await tools["run_code"].executor({"language": "python", "code": "x"}, None)

    asyncio.run(main2())
    assert record[0]["enable_network"] == settings.code_execution_enable_network


def test_oversized_result_is_dropped_with_preview_only():
    class HugeResultSandbox(FakeSandbox):
        async def run(self, **kwargs):
            from app.services.code_sandbox import CodeSandboxResult

            return CodeSandboxResult(ok=True, stdout="done", result={"blob": "x" * 5000})

    registry = build_registry([])
    backend = PlatformEnvironmentBackend(
        registry,
        quota=EnvironmentQuota(code_output_char_limit=100),
        code_sandbox=HugeResultSandbox([]),
        network_tool_names=(),
    )
    tools = {tool.name: tool for tool in backend.list_tools()}

    import asyncio

    async def main():
        return await tools["run_code"].executor({"language": "python", "code": "x"}, None)

    result = asyncio.run(main())
    assert result.ok
    assert result.data["result"] is None
    assert result.data["resultTruncated"] is True
    assert len(result.data["resultPreview"]) == 100


def test_invalid_code_input_is_rejected_without_sandbox_call():
    record: list = []
    registry = build_registry([])
    backend = PlatformEnvironmentBackend(registry, code_sandbox=FakeSandbox(record), network_tool_names=())
    tools = {tool.name: tool for tool in backend.list_tools()}

    import asyncio

    async def main():
        return await tools["run_code"].executor({"language": "ruby", "code": "x"}, None)

    result = asyncio.run(main())
    assert result.ok is False and "参数无效" in result.summary
    assert record == []


def test_middleware_resets_budget_between_runs_but_keeps_it_on_resume():
    from app.core.agent.harness.backends.platform import PlatformEnvironmentMiddleware

    record: list = []
    backend = PlatformEnvironmentBackend(
        build_registry(record),
        include_code_execution=False,
        network_tool_names=(),
    )
    middleware = PlatformEnvironmentMiddleware(backend)

    import asyncio

    async def main():
        await middleware.before_agent({"resuming": False}, {})
        assert backend.budget_snapshot()["fileOperations"] == 0
        backend._budget.file_operations = 5
        await middleware.before_agent({"resuming": True}, {})
        assert backend.budget_snapshot()["fileOperations"] == 5
        await middleware.before_agent({}, {})
        assert backend.budget_snapshot()["fileOperations"] == 0

    asyncio.run(main())


def test_tool_exception_maps_to_observation_not_crash():
    async def exploding(payload, session):
        raise RuntimeError("storage down")

    registry = build_registry([])
    registry.register(
        AgentToolDefinition(
            name="file_read",
            title="read",
            description="read",
            category="file",
            input_model=ContentInput,
            executor=exploding,
        )
    )
    backend = PlatformEnvironmentBackend(
        registry,
        include_code_execution=False,
        network_tool_names=(),
    )
    tools = {tool.name: tool for tool in backend.list_tools()}

    import asyncio

    async def main():
        return await tools["file_read"].executor({}, None)

    result = asyncio.run(main())
    assert result.ok is False and "storage down" in result.summary
