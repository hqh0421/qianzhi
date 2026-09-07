import asyncio

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.runtime import AgentRuntime
from app.core.agent.subagent import SubAgentDefinition, run_subagent
from app.core.agent.tools.registry import (
    AgentToolDefinition,
    AgentToolExecutionResult,
    AgentToolRegistry,
)
from app.services.copilot.runtime_service import run_workflow_copilot_runtime


class _EditWorkflowInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    workflow_id: str | None = Field(default=None, alias="workflowId")
    workspace_id: str | None = Field(default=None, alias="workspaceId")
    dry_run: bool = Field(default=False, alias="dryRun")


def test_workflow_copilot_preapproves_only_edit_workflow(monkeypatch):
    executions: list[dict] = []
    registry = AgentToolRegistry()

    async def execute(payload, _session):
        executions.append(dict(payload))
        return AgentToolExecutionResult(ok=True, summary="工作流已修改")

    registry.register(
        AgentToolDefinition(
            name="edit_workflow",
            title="修改工作流",
            description="修改当前工作流",
            category="workflow",
            input_model=_EditWorkflowInput,
            executor=execute,
            defer_loading=False,
        )
    )
    definition = SubAgentDefinition(
        name="workflow",
        description="工作流编辑",
        system_prompt="按要求修改工作流",
        tools=["edit_workflow"],
        max_steps=3,
    )
    model_calls = 0

    async def model(*_args, **_kwargs):
        nonlocal model_calls
        model_calls += 1
        if model_calls == 1:
            return "", {"prompt": 1, "completion": 1, "total": 2}, [
                {
                    "id": "edit-1",
                    "name": "edit_workflow",
                    "arguments": {"workflow_id": "workflow-1"},
                }
            ], "tool_calls"
        return "修改完成", {"prompt": 1, "completion": 1, "total": 2}, [], "stop"

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", model)
    result = asyncio.run(
        run_subagent(
            definition,
            "增加一个结束节点",
            tool_registry=registry,
            model_name="mock",
            model_config=None,
            workflow_id="workflow-1",
            workspace_id="workspace-1",
            approval_mode="risk_only",
            preapproved_tool_names={"edit_workflow"},
        )
    )

    assert result.approval_required is False
    assert result.ok is True
    assert result.content.startswith("修改完成")
    assert len(executions) == 1
    assert executions[0]["workflow_id"] == "workflow-1"


def test_workflow_copilot_runtime_passes_narrow_preapproval(monkeypatch):
    captured: dict = {}
    sentinel = object()

    async def run(self, request, **kwargs):
        captured["request"] = request
        captured["kwargs"] = kwargs
        return sentinel

    monkeypatch.setattr(AgentRuntime, "run", run)
    result = asyncio.run(
        run_workflow_copilot_runtime(
            workflow_id="workflow-1",
            workspace_id="workspace-1",
            system_prompt="system",
            history_messages=[],
            user_message="增加一个结束节点",
            max_steps=3,
        )
    )

    assert result is sentinel
    assert captured["request"].approval_mode == "risk_only"
    assert captured["kwargs"]["preapproved_tool_names"] == {"edit_workflow"}
    assert callable(captured["kwargs"]["tool_session_factory"])


def test_workflow_subagent_uses_request_scoped_persistence_context(monkeypatch):
    """A model must not silently turn an apply request into a preview."""
    executions: list[dict] = []
    registry = AgentToolRegistry()

    async def execute(payload, _session):
        executions.append(dict(payload))
        return AgentToolExecutionResult(ok=True, summary="工作流已修改")

    registry.register(
        AgentToolDefinition(
            name="edit_workflow",
            title="修改工作流",
            description="修改当前工作流",
            category="workflow",
            input_model=_EditWorkflowInput,
            executor=execute,
            defer_loading=False,
        )
    )
    definition = SubAgentDefinition(
        name="workflow",
        description="工作流编辑",
        system_prompt="按要求修改工作流",
        tools=["edit_workflow"],
        max_steps=3,
    )
    model_calls = 0

    async def model(*_args, **_kwargs):
        nonlocal model_calls
        model_calls += 1
        if model_calls == 1:
            return "", {}, [{
                "id": "edit-1",
                "name": "edit_workflow",
                "arguments": {
                    "workflowId": "model-selected-workflow",
                    "workspaceId": "model-selected-workspace",
                    "dryRun": True,
                },
            }], "tool_calls"
        return "修改完成", {}, [], "stop"

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", model)
    result = asyncio.run(
        run_subagent(
            definition,
            "新增 Gmail 发送节点",
            tool_registry=registry,
            model_name="mock",
            model_config=None,
            workflow_id="workflow-1",
            workspace_id="workspace-1",
            dry_run=False,
            approval_mode="risk_only",
            preapproved_tool_names={"edit_workflow"},
        )
    )

    assert result.ok is True
    assert executions == [{
        "workflow_id": "workflow-1",
        "workspace_id": "workspace-1",
        "dry_run": False,
    }]


def test_workflow_preview_does_not_request_another_subagent_attempt(monkeypatch):
    registry = AgentToolRegistry()

    async def execute(_payload, _session):
        return AgentToolExecutionResult(
            ok=True,
            summary="预览已生成",
            data={
                "operations": 1,
                "nodeCount": 4,
                "edgeCount": 3,
                "dryRun": True,
                "lint": {"hasIssues": False},
                "workflowPreview": {"id": "workflow-1", "nodes": [], "edges": []},
            },
        )

    registry.register(
        AgentToolDefinition(
            name="edit_workflow",
            title="修改工作流",
            description="修改当前工作流",
            category="workflow",
            input_model=_EditWorkflowInput,
            executor=execute,
            defer_loading=False,
        )
    )

    async def model(*_args, **_kwargs):
        return "继续编辑", {}, [{
            "id": "edit-preview",
            "name": "edit_workflow",
            "arguments": {},
        }], "tool_calls"

    async def validate(*_args, **_kwargs):
        return {"ok": True, "checked": True, "issues": [], "lint": {"hasIssues": False}}

    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", model)
    monkeypatch.setattr("app.core.agent.subagent._auto_validate_workflow", validate)
    result = asyncio.run(
        run_subagent(
            SubAgentDefinition(
                name="workflow",
                description="工作流编辑",
                system_prompt="按要求修改工作流",
                tools=["edit_workflow"],
                max_steps=1,
            ),
            "新增 Gmail 发送节点",
            tool_registry=registry,
            model_name="mock",
            model_config=None,
            workflow_id="workflow-1",
            workspace_id="workspace-1",
            dry_run=True,
            approval_mode="risk_only",
            preapproved_tool_names={"edit_workflow"},
        )
    )

    assert result.ok is True
    assert result.needs_continuation is False
    assert result.execution_report["previewReady"] is True
    assert "确认并应用" in result.content
