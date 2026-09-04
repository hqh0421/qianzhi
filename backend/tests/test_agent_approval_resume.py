import asyncio
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from app.core.agent.runtime import AgentRuntime
from app.core.agent.subagent import SubAgentDefinition, run_subagent
from app.core.agent.tool_safety import approval_key
from app.core.agent.tools.registry import (
    AgentToolDefinition,
    AgentToolExecutionResult,
    AgentToolRegistry,
)
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunRequest


@pytest.fixture(autouse=True)
def default_role_models(monkeypatch):
    # These tests use an object() session and fake persistence. Model policy is
    # independently covered; do not ask this fake session to query Workspace.
    from app.core.agent.model_policy import ResolvedRoleModel

    async def policy(*_args):
        return {}

    async def role(_session, _workspace, name, config):
        return ResolvedRoleModel(config, True, name)

    monkeypatch.setattr("app.core.agent.runtime.load_agent_model_policy", policy)
    monkeypatch.setattr("app.core.agent.runtime.resolve_role_model", role)


class _DeleteInput(BaseModel):
    file_id: str


def _delete_registry(executions: list[dict]) -> AgentToolRegistry:
    registry = AgentToolRegistry()

    async def execute(payload, _session):
        executions.append(dict(payload))
        return AgentToolExecutionResult(ok=True, summary="已删除")

    registry.register(
        AgentToolDefinition(
            name="file_delete",
            title="删除文件",
            description="删除指定文件",
            category="file",
            input_model=_DeleteInput,
            executor=execute,
            defer_loading=False,
        )
    )
    return registry


def test_subagent_approval_resumes_exact_pending_tool_without_replanning(monkeypatch):
    executions: list[dict] = []
    registry = _delete_registry(executions)
    model_events: list[str] = []

    async def first_model(*_args, **_kwargs):
        model_events.append("initial_model")
        return "", {"prompt": 1, "completion": 1, "total": 2}, [
            {"id": "call-delete", "name": "file_delete", "arguments": {"file_id": "file-1"}}
        ], "tool_calls"

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", first_model)
    definition = SubAgentDefinition(
        name="file",
        description="文件操作",
        system_prompt="执行文件任务",
        tools=["file_delete"],
        max_steps=3,
    )
    pending = asyncio.run(
        run_subagent(
            definition,
            "删除 file-1",
            tool_registry=registry,
            model_name="mock",
            model_config=None,
            approval_mode="risk_only",
        )
    )

    assert pending.approval_required is True
    assert executions == []
    assert pending.resume_snapshot
    approved_key = pending.approval_requests[0]["approvalKey"]

    async def final_model(*_args, **_kwargs):
        model_events.append("final_model")
        assert executions == [{"file_id": "file-1"}]
        return "删除完成", {"prompt": 1, "completion": 1, "total": 2}, [], "stop"

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", final_model)
    completed = asyncio.run(
        run_subagent(
            definition,
            "这段文本不应触发重新规划",
            tool_registry=registry,
            model_name="mock",
            model_config=None,
            approval_mode="risk_only",
            approved_tool_call_keys={approved_key},
            resume_snapshot=pending.resume_snapshot,
        )
    )

    assert completed.approval_required is False
    assert completed.ok is True
    assert completed.content == "删除完成"
    assert executions == [{"file_id": "file-1"}]
    assert model_events == ["initial_model", "final_model"]


def test_plan_subagent_approval_resume_reuses_original_plan(monkeypatch):
    executions: list[dict] = []
    registry = _delete_registry(executions)
    calls: list[str] = []

    async def initial_model(messages, *_args, **_kwargs):
        if "你现在只负责生成执行计划" in messages[0]["content"]:
            calls.append("plan")
            return (
                '{"objective":"删除文件","steps":[{"id":"P1","description":"删除 file-1",'
                '"successCriteria":"删除成功"}]}',
                {},
                [],
                "stop",
            )
        calls.append("execute")
        return "", {}, [
            {"id": "call-delete", "name": "file_delete", "arguments": {"file_id": "file-1"}}
        ], "tool_calls"

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", initial_model)
    definition = SubAgentDefinition(
        name="file",
        description="文件操作",
        system_prompt="执行文件任务",
        tools=["file_delete"],
        max_steps=3,
        execution_strategy="plan_and_execute",
    )
    pending = asyncio.run(
        run_subagent(
            definition,
            "删除 file-1",
            tool_registry=registry,
            model_name="mock",
            model_config=None,
            approval_mode="risk_only",
        )
    )

    approved_key = pending.approval_requests[0]["approvalKey"]
    assert pending.resume_snapshot["activePlan"]["objective"] == "删除文件"

    async def final_model(*_args, **_kwargs):
        calls.append("finish")
        return "删除完成", {}, [], "stop"

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", final_model)
    completed = asyncio.run(
        run_subagent(
            definition,
            "继续",
            tool_registry=registry,
            model_name="mock",
            model_config=None,
            approval_mode="risk_only",
            approved_tool_call_keys={approved_key},
            resume_snapshot=pending.resume_snapshot,
        )
    )

    assert calls == ["plan", "execute", "finish"]
    assert executions == [{"file_id": "file-1"}]
    assert completed.execution_report["executionStrategy"]["selected"] == "plan_and_execute"
    assert completed.execution_report["plan"]["objective"] == "删除文件"


def test_main_runtime_persists_waiting_state_and_resumes_exact_call(monkeypatch):
    executions: list[dict] = []
    registry = _delete_registry(executions)
    saved: dict = {}
    runtime_events: list[str] = []

    async def load_registry(**_kwargs):
        return registry

    async def save_state(_session, **kwargs):
        saved.update(kwargs)
        saved["runtime_status"] = kwargs["status"]
        return {"id": kwargs["state_id"]}

    async def update_state(_session, state_id, **kwargs):
        runtime_events.append(f"state:{kwargs.get('status')}")
        if kwargs.get("status"):
            saved["runtime_status"] = kwargs["status"]
        return True

    async def get_state(_session, state_id, **_kwargs):
        assert state_id == saved["state_id"]
        return SimpleNamespace(
            id=state_id,
            conversation_id="conversation-1",
            workflow_id=None,
            status=saved["runtime_status"],
            current_step=saved["current_step"],
            messages=saved["messages"],
            extra=saved["extra"],
        )

    async def cleanup_states(*_args, **_kwargs):
        return 0

    monkeypatch.setattr("app.core.agent.runtime.load_agent_tool_registry", load_registry)
    monkeypatch.setattr("app.services.agent_runtime_state_service.save_runtime_state", save_state)
    monkeypatch.setattr("app.services.agent_runtime_state_service.update_runtime_state", update_state)
    monkeypatch.setattr("app.services.agent_runtime_state_service.get_runtime_state", get_state)
    monkeypatch.setattr("app.services.agent_runtime_state_service.cleanup_old_states", cleanup_states)

    runtime = AgentRuntime()

    async def initial_model(*_args, **_kwargs):
        runtime_events.append("initial_model")
        return "", {"prompt": 1, "completion": 1, "total": 2}, [
            {"id": "call-delete-1", "name": "file_delete", "arguments": {"file_id": "file-1"}},
            {"id": "call-delete-2", "name": "file_delete", "arguments": {"file_id": "file-2"}},
        ], "tool_calls"

    monkeypatch.setattr(runtime, "_call_model_streaming", initial_model)
    request = AgentRuntimeRunRequest(
        conversationId="conversation-1",
        workspaceId="workspace-1",
        messages=[AgentRuntimeMessage(role="user", content="删除 file-1")],
        maxSteps=3,
        approvalMode="risk_only",
    )
    pending = asyncio.run(runtime.run(request, session=object()))

    assert pending.status == "waiting_approval"
    assert executions == []
    assert saved["status"] == "waiting_approval"
    approval_id = pending.structured["approvalId"]
    approved_keys = {
        approval_key("file_delete", {"file_id": file_id, "workspaceId": "workspace-1"})
        for file_id in ("file-1", "file-2")
    }
    assert set(pending.structured["approvalRequests"][0]["approvalKeys"]) == approved_keys

    async def final_model(*_args, **_kwargs):
        runtime_events.append("final_model")
        assert executions == [{"file_id": "file-1"}, {"file_id": "file-2"}]
        return "删除完成", {"prompt": 1, "completion": 1, "total": 2}, [], "stop"

    monkeypatch.setattr(runtime, "_call_model_streaming", final_model)
    resumed_request = request.model_copy(
        update={"approved_tool_call_keys": approved_keys}
    )
    completed = asyncio.run(
        runtime.run(
            resumed_request,
            session=object(),
            approval_state_id=approval_id,
        )
    )

    assert completed.status == "succeeded"
    assert completed.content == "删除完成"
    assert executions == [{"file_id": "file-1"}, {"file_id": "file-2"}]
    assert runtime_events.index("state:running") < runtime_events.index("final_model")

    try:
        asyncio.run(
            runtime.run(
                resumed_request,
                session=object(),
                approval_state_id=approval_id,
            )
        )
    except ValueError as exc:
        assert "不能重复批准" in str(exc)
    else:
        raise AssertionError("重复批准必须被拒绝")


def test_main_runtime_rejection_skips_pending_tools_and_replans_with_feedback(monkeypatch):
    executions: list[dict] = []
    registry = _delete_registry(executions)
    saved: dict = {}
    progress_events: list[dict] = []

    async def load_registry(**_kwargs):
        return registry

    async def save_state(_session, **kwargs):
        saved.update(kwargs)
        saved["runtime_status"] = kwargs["status"]
        return {"id": kwargs["state_id"]}

    async def update_state(_session, state_id, **kwargs):
        assert state_id
        if kwargs.get("status"):
            saved["runtime_status"] = kwargs["status"]
        if kwargs.get("extra") is not None:
            saved["updated_extra"] = kwargs["extra"]
        return True

    async def get_state(_session, state_id, **_kwargs):
        return SimpleNamespace(
            id=state_id,
            conversation_id="conversation-reject",
            workflow_id=None,
            status=saved["runtime_status"],
            current_step=saved["current_step"],
            messages=saved["messages"],
            extra=saved["extra"],
        )

    async def cleanup_states(*_args, **_kwargs):
        return 0

    async def progress(event):
        progress_events.append(event)

    monkeypatch.setattr("app.core.agent.runtime.load_agent_tool_registry", load_registry)
    monkeypatch.setattr("app.services.agent_runtime_state_service.save_runtime_state", save_state)
    monkeypatch.setattr("app.services.agent_runtime_state_service.update_runtime_state", update_state)
    monkeypatch.setattr("app.services.agent_runtime_state_service.get_runtime_state", get_state)
    monkeypatch.setattr("app.services.agent_runtime_state_service.cleanup_old_states", cleanup_states)

    runtime = AgentRuntime()

    async def initial_model(*_args, **_kwargs):
        return "", {"prompt": 1, "completion": 1, "total": 2}, [
            {"id": "call-delete", "name": "file_delete", "arguments": {"file_id": "file-1"}},
        ], "tool_calls"

    monkeypatch.setattr(runtime, "_call_model_streaming", initial_model)
    request = AgentRuntimeRunRequest(
        conversationId="conversation-reject",
        workspaceId="workspace-1",
        messages=[AgentRuntimeMessage(role="user", content="删除 file-1")],
        maxSteps=3,
        approvalMode="risk_only",
    )
    pending = asyncio.run(runtime.run(request, session=object()))

    async def replanned_model(messages, *_args, **_kwargs):
        rejected_tool_results = [
            item for item in messages
            if item.get("role") == "tool" and '"rejected": true' in item.get("content", "")
        ]
        assert len(rejected_tool_results) == 1
        assert "只归档，不要删除" in messages[-1]["content"]
        assert executions == []
        return "已改为归档方案", {"prompt": 1, "completion": 1, "total": 2}, [], "stop"

    monkeypatch.setattr(runtime, "_call_model_streaming", replanned_model)
    rejected_request = request.model_copy(
        update={
            "approval_decision": "reject",
            "approval_feedback": "只归档，不要删除",
        }
    )
    completed = asyncio.run(
        runtime.run(
            rejected_request,
            session=object(),
            approval_state_id=pending.structured["approvalId"],
            progress_callback=progress,
        )
    )

    assert completed.status == "succeeded"
    assert completed.content == "已改为归档方案"
    assert executions == []
    assert any(event["type"] == "approval_rejected" for event in progress_events)
    assert saved["updated_extra"]["approvalAudit"]["decision"] == "rejected"
    assert saved["updated_extra"]["approvalAudit"]["feedback"] == "只归档，不要删除"
