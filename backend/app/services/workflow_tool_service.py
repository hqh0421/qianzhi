"""Publication and runtime adapter for Workflow-as-Tool."""

from __future__ import annotations

import asyncio
import copy
import json
import re
import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only, selectinload

from app.config import settings
from app.core.agent.dynamic_tools.schema_builder import build_input_model
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
from app.core.nodes.utils import start_variable_key
from app.db.session_factory import session_factory
from app.models.workflow import Workflow
from app.models.workflow_run import WorkflowRun
from app.models.workflow_run_queue import QUEUE_STATUS_CANCELLED, QUEUE_STATUS_COMPLETED, QUEUE_STATUS_EXPIRED
from app.models.workflow_tool import WorkflowTool, WorkflowToolRevision
from app.repositories.workflow_run_queue_repository import WorkflowRunQueueRepository
from app.services import workflow_service
from app.services.model_service import ModelConfigService

MAX_WORKFLOW_TOOL_DEPTH = 4
_workflow_call_chain: ContextVar[tuple[str, ...]] = ContextVar("workflow_tool_call_chain", default=())

_INPUT_TYPE_MAP = {
    "number": "number",
    "integer": "integer",
    "boolean": "boolean",
    "checkbox": "boolean",
    "object": "object",
    "json": "object",
    "array": "array",
    "file-list": "array",
    "files": "array",
}
_SIDE_EFFECT_NODE_TYPES = {"api", "agent", "tool", "file", "email", "table"}


def registry_name(tool_key: str) -> str:
    return f"workflow_tool_{tool_key}"


def workflow_definition_hash(snapshot: dict[str, Any]) -> str:
    return workflow_service.workflow_definition_hash(snapshot)


def compile_workflow_tool_contract(snapshot: dict[str, Any]) -> dict[str, Any]:
    starts = [node for node in snapshot.get("nodes", []) if node.get("type") == "start"]
    ends = [node for node in snapshot.get("nodes", []) if node.get("type") == "end"]
    if len(starts) != 1:
        raise ValueError("发布为工具要求工作流恰好包含一个开始节点")
    if not ends:
        raise ValueError("发布为工具要求工作流至少包含一个结束节点")

    properties: dict[str, Any] = {}
    required: list[str] = []
    input_mapping: dict[str, str] = {}
    for item in (starts[0].get("config") or {}).get("variables", []) or []:
        if not isinstance(item, dict):
            continue
        # Native nodes use ``id``, Dify-compatible start variables use
        # ``variable``, and LLM-generated workflows may use ``name``.
        # All forms are accepted by the workflow editor/runtime.
        field_id = start_variable_key(item)
        if not field_id or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", field_id):
            raise ValueError(f"开始节点变量标识不合法：{field_id or '<empty>'}")
        if field_id in properties:
            raise ValueError(f"开始节点存在重复变量：{field_id}")
        field_type = _INPUT_TYPE_MAP.get(str(item.get("type") or "").lower(), "string")
        schema: dict[str, Any] = {
            "type": field_type,
            "title": str(item.get("label") or field_id),
            "description": str(item.get("description") or item.get("label") or field_id),
        }
        default_value = item.get("default", item.get("defaultValue"))
        if default_value not in (None, ""):
            schema["default"] = default_value
        if item.get("options"):
            schema["enum"] = [
                option.get("value") if isinstance(option, dict) else option
                for option in item["options"]
            ]
        properties[field_id] = schema
        input_mapping[field_id] = field_id
        if item.get("required"):
            required.append(field_id)

    output_properties: dict[str, Any] = {}
    output_mapping: dict[str, str] = {}
    for end in ends:
        for item in (end.get("config") or {}).get("outputs", []) or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("variable") or item.get("name") or "").strip()
            if not name:
                continue
            if name in output_properties:
                raise ValueError(f"结束节点存在重复输出：{name}")
            output_properties[name] = {"type": "string", "title": name}
            output_mapping[name] = str(item.get("value") or item.get("valueTemplate") or "")
    if not output_properties:
        output_properties["output"] = {"type": "string", "title": "输出"}
        output_mapping["output"] = "output"

    risky_nodes = [
        {"id": str(node.get("id") or ""), "title": str(node.get("title") or ""), "type": node.get("type")}
        for node in snapshot.get("nodes", [])
        if node.get("type") in _SIDE_EFFECT_NODE_TYPES
    ]
    return {
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
        "outputSchema": {"type": "object", "properties": output_properties, "additionalProperties": False},
        "fieldMapping": {"inputs": input_mapping, "outputs": output_mapping},
        "riskSummary": {"requiresConfirmation": True, "sideEffectNodes": risky_nodes},
        "warnings": (["工作流包含可能产生外部副作用的节点，调用时必须确认。"] if risky_nodes else []),
    }


async def _await_published_run(*, run_id: str, workspace_id: str, workflow_id: str) -> dict:
    """Wait for a committed result, not the queue receipt. Never replay on uncertainty."""
    pending = {"id": run_id, "status": "queued", "pending": True}
    try:
        async with asyncio.timeout(settings.workflow_published_wait_seconds):
            while True:
                # A fresh, short read sees other workers' commits. No poll connection during sleep.
                async with session_factory.create_session() as reader:
                    result = await reader.execute(
                        select(WorkflowRun)
                        .where(
                            WorkflowRun.id == run_id,
                            WorkflowRun.tenant_id == workspace_id,
                            WorkflowRun.workflow_id == workflow_id,
                        )
                        .options(load_only(
                            WorkflowRun.status, WorkflowRun.approval_status, WorkflowRun.output, WorkflowRun.steps
                        ))
                    )
                    row = result.scalar_one_or_none()
                    if row is None:
                        return {**pending, "status": "unknown"}
                    if row.status == "outcome_unknown":
                        # Quarantine writes both rows atomically; never expose old steps as a receipt.
                        return {**pending, "status": row.status}
                    if row.status in {"waiting_approval", "paused"}:
                        return {**pending, "status": row.status}
                    if row.status in {"succeeded", "failed", "expired", "cancelled"}:
                        # The engine commits the run before the worker fences and closes its lease.
                        queue = await WorkflowRunQueueRepository(reader).get(run_id, workspace_id=workspace_id)
                        expected = {"cancelled": QUEUE_STATUS_CANCELLED, "expired": QUEUE_STATUS_EXPIRED}
                        # A rejected approval records a failed run and cancels the parked queue row.
                        if row.status == "failed" and row.approval_status == "rejected":
                            expected["failed"] = QUEUE_STATUS_CANCELLED
                        if queue is not None and queue.status == expected.get(row.status, QUEUE_STATUS_COMPLETED):
                            return {"id": run_id, "status": row.status, "output": row.output, "steps": row.steps}
                        pending["status"] = "finalizing"
                    else:
                        pending["status"] = row.status
                await asyncio.sleep(0.25)
    except TimeoutError:
        return {**pending, "waitTimedOut": True}
    except SQLAlchemyError:
        return {**pending, "status": "unknown"}


class WorkflowToolService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _workflow(self, workspace_id: str, workflow_id: str) -> Workflow:
        result = await self.session.execute(
            select(Workflow).where(Workflow.id == workflow_id, Workflow.tenant_id == workspace_id)
        )
        row = result.scalars().first()
        if not row:
            raise ValueError("工作流不存在或不属于当前工作区")
        return row

    async def preview(self, workspace_id: str, workflow_id: str) -> dict[str, Any]:
        row = await self._workflow(workspace_id, workflow_id)
        snapshot = workflow_service.workflow_to_dict(row)
        contract = compile_workflow_tool_contract(snapshot)
        tool = await self.session.scalar(
            select(WorkflowTool).where(
                WorkflowTool.workspace_id == workspace_id,
                WorkflowTool.source_workflow_id == workflow_id,
            )
        )
        current_version = 0
        if tool is not None:
            current_version = int(
                await self.session.scalar(
                    select(func.coalesce(func.max(WorkflowToolRevision.version), 0)).where(
                        WorkflowToolRevision.workflow_tool_id == tool.id
                    )
                )
                or 0
            )
        return {
            "sourceWorkflowId": workflow_id,
            "sourceWorkflowHash": workflow_definition_hash(snapshot),
            "nextVersion": current_version + 1,
            "currentToolKey": tool.tool_key if tool else None,
            "currentDisplayName": tool.display_name if tool else None,
            "currentDescription": tool.description if tool else None,
            **contract,
        }

    async def publish(
        self,
        workspace_id: str,
        workflow_id: str,
        *,
        tool_key: str,
        display_name: str,
        description: str,
        actor_user_id: str | None,
        version: int | None = None,
        expected_source_hash: str,
        tool_enabled: bool = True,
        assistant_enabled: bool = False,
        api_enabled: bool = False,
        assistant_welcome_message: str = "",
    ) -> WorkflowTool:
        row = await self._workflow(workspace_id, workflow_id)
        snapshot = workflow_service.workflow_to_dict(row)
        contract = compile_workflow_tool_contract(snapshot)
        source_hash = workflow_definition_hash(snapshot)
        if source_hash != expected_source_hash:
            raise ValueError("工作流在发布预览后已发生变化，请重新预览再发布")
        tool = await self.session.scalar(
            select(WorkflowTool).where(
                WorkflowTool.workspace_id == workspace_id,
                WorkflowTool.source_workflow_id == workflow_id,
            )
        )
        key_owner = await self.session.scalar(
            select(WorkflowTool).where(
                WorkflowTool.workspace_id == workspace_id,
                WorkflowTool.tool_key == tool_key,
            )
        )
        if key_owner and (tool is None or key_owner.id != tool.id):
            raise ValueError(f"工具标识已被当前工作区占用：{tool_key}")
        if tool is None:
            tool = WorkflowTool(
                id=f"wft_{uuid.uuid4().hex}",
                workspace_id=workspace_id,
                source_workflow_id=workflow_id,
                tool_key=tool_key,
                display_name=display_name,
                description=description,
                tool_enabled=tool_enabled,
                assistant_enabled=assistant_enabled,
                api_enabled=api_enabled,
                assistant_welcome_message=assistant_welcome_message,
                created_by=actor_user_id,
                updated_by=actor_user_id,
            )
            self.session.add(tool)
            await self.session.flush()
        else:
            tool.tool_key = tool_key
            tool.display_name = display_name
            tool.description = description
            tool.tool_enabled = tool_enabled
            tool.assistant_enabled = assistant_enabled
            tool.api_enabled = api_enabled
            tool.assistant_welcome_message = assistant_welcome_message
            tool.updated_by = actor_user_id

        current_version = int(
            await self.session.scalar(
                select(func.coalesce(func.max(WorkflowToolRevision.version), 0)).where(
                    WorkflowToolRevision.workflow_tool_id == tool.id
                )
            )
            or 0
        )
        next_version = version if version is not None else current_version + 1
        if next_version <= current_version:
            raise ValueError(f"发布版本号必须大于当前版本 v{current_version}")
        revision = WorkflowToolRevision(
            id=f"wftr_{uuid.uuid4().hex}",
            workflow_tool_id=tool.id,
            version=next_version,
            source_workflow_hash=source_hash,
            workflow_snapshot=snapshot,
            input_schema=contract["inputSchema"],
            output_schema=contract["outputSchema"],
            field_mapping=contract["fieldMapping"],
            risk_summary=contract["riskSummary"],
            successful_run_id=None,
            published_by=actor_user_id,
        )
        self.session.add(revision)
        await self.session.flush()
        tool.active_revision_id = revision.id
        tool.enabled = True
        await self.session.flush()
        return await self.get_by_workflow(workspace_id, workflow_id)  # type: ignore[return-value]

    async def get_by_workflow(self, workspace_id: str, workflow_id: str) -> WorkflowTool | None:
        return await self.session.scalar(
            select(WorkflowTool)
            .options(selectinload(WorkflowTool.revisions))
            .where(
                WorkflowTool.workspace_id == workspace_id,
                WorkflowTool.source_workflow_id == workflow_id,
            )
        )

    async def get_by_id(self, workspace_id: str, workflow_tool_id: str) -> WorkflowTool | None:
        return await self.session.scalar(
            select(WorkflowTool)
            .options(selectinload(WorkflowTool.revisions))
            .where(
                WorkflowTool.workspace_id == workspace_id,
                WorkflowTool.id == workflow_tool_id,
            )
        )

    async def list_tools(self, workspace_id: str, *, enabled_only: bool = False) -> list[WorkflowTool]:
        stmt = (
            select(WorkflowTool)
            .options(selectinload(WorkflowTool.revisions))
            .where(WorkflowTool.workspace_id == workspace_id)
        )
        if enabled_only:
            stmt = stmt.where(
                WorkflowTool.enabled.is_(True),
                WorkflowTool.tool_enabled.is_(True),
                WorkflowTool.active_revision_id.is_not(None),
            )
        result = await self.session.execute(stmt.order_by(WorkflowTool.updated_at.desc()))
        return list(result.scalars().unique().all())

    async def update(
        self,
        tool: WorkflowTool,
        *,
        display_name: str | None,
        description: str | None,
        enabled: bool | None,
        actor_user_id: str | None,
    ) -> WorkflowTool:
        if display_name is not None:
            tool.display_name = display_name
        if description is not None:
            tool.description = description
        if enabled is not None:
            tool.enabled = enabled
        tool.updated_by = actor_user_id
        await self.session.flush()
        return tool

    async def update_surfaces(
        self,
        tool: WorkflowTool,
        *,
        tool_enabled: bool | None,
        assistant_enabled: bool | None,
        api_enabled: bool | None,
        assistant_welcome_message: str | None,
        actor_user_id: str | None,
    ) -> WorkflowTool:
        if tool.enabled:
            raise ValueError("请先停用流程应用，再调整调用入口")
        if tool_enabled is not None:
            tool.tool_enabled = tool_enabled
        if assistant_enabled is not None:
            tool.assistant_enabled = assistant_enabled
        if api_enabled is not None:
            tool.api_enabled = api_enabled
        if assistant_welcome_message is not None:
            tool.assistant_welcome_message = assistant_welcome_message
        tool.updated_by = actor_user_id
        await self.session.flush()
        return tool

    async def activate_revision(self, tool: WorkflowTool, revision_id: str, actor_user_id: str | None) -> WorkflowTool:
        if not any(item.id == revision_id for item in tool.revisions):
            raise ValueError("发布版本不存在")
        tool.active_revision_id = revision_id
        tool.updated_by = actor_user_id
        await self.session.flush()
        return tool

    async def unpublish(self, tool: WorkflowTool) -> None:
        # Break the active-revision cycle before revision rows cascade-delete.
        tool.active_revision_id = None
        await self.session.flush()
        await self.session.delete(tool)
        await self.session.flush()

    def build_tool_definition(
        self,
        tool: WorkflowTool,
        *,
        revision_id: str | None = None,
        registry_name_override: str | None = None,
        queue_surface: Literal["workflow_tool", "webhook"] | None = "workflow_tool",
        commit_admission: Callable[[str], Awaitable[None]] | None = None,
    ) -> AgentToolDefinition:
        selected_revision_id = revision_id or tool.active_revision_id
        revision = next((item for item in tool.revisions if item.id == selected_revision_id), None)
        if revision is None:
            raise ValueError("Workflow Tool 没有可用的激活版本")
        name = registry_name_override or registry_name(tool.tool_key)

        async def execute(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
            if session is None:
                return AgentToolExecutionResult(ok=False, summary="Workflow Tool 需要数据库会话")
            chain = _workflow_call_chain.get()
            workflow_id = tool.source_workflow_id
            if workflow_id in chain:
                return AgentToolExecutionResult(
                    ok=False, summary="检测到 Workflow Tool 循环调用", errors=[*chain, workflow_id]
                )
            if len(chain) >= MAX_WORKFLOW_TOOL_DEPTH:
                return AgentToolExecutionResult(
                    ok=False, summary=f"Workflow Tool 调用深度不能超过 {MAX_WORKFLOW_TOOL_DEPTH}"
                )
            business_args = {key: value for key, value in payload.items() if not key.startswith("__")}
            input_text = json.dumps(business_args, ensure_ascii=False, default=str)
            identity = {"workflowAppId": tool.id, "workflowToolId": tool.id, "revisionId": revision.id}
            display_name = tool.display_name
            workspace_id = tool.workspace_id
            # Nested calls already run inside a worker. Never wait for another slot in the same pool.
            if settings.workflow_execution_mode == "queued" and queue_surface and not chain:
                snapshot = copy.deepcopy(revision.workflow_snapshot)
                if not snapshot or workflow_definition_hash(snapshot) != revision.source_workflow_hash:
                    raise ValueError("Published workflow snapshot does not match its revision")
                receipt = await workflow_service.enqueue_workflow_run(
                    workflow_id,
                    input_text,
                    workspace_id=workspace_id,
                    input_variables=business_args,
                    workflow_snapshot=snapshot,
                    invocation_source=queue_surface,
                    actor_user_id=None if queue_surface == "webhook" else payload.get("actor_user_id"),
                    published_revision_id=revision.id,
                    transaction=session if commit_admission else None,
                )
                if commit_admission:
                    # Only the HTTP owner can commit its own auth/admission/audit transaction.
                    await commit_admission(receipt["id"])
                run = await _await_published_run(
                    run_id=receipt["id"], workspace_id=workspace_id, workflow_id=workflow_id
                )
                if run.get("pending"):
                    return AgentToolExecutionResult(
                        ok=False,
                        summary=(
                            f"工作流外部请求结果未知，请按运行 ID 核对回执，不要重复提交：{run['id']}"
                            if run["status"] == "outcome_unknown"
                            else f"工作流已受理，尚未确认完成（{run['status']}），请勿重复提交：{run['id']}"
                        ),
                        data={**identity, "runId": run["id"], "status": run["status"], "pending": True,
                              "waitTimedOut": run.get("waitTimedOut", False)},
                    )
            else:
                model_config = await ModelConfigService(session).get_default_config("llm", workspace_id)
                token = _workflow_call_chain.set((*chain, workflow_id))
                try:
                    run = await workflow_service.run_workflow(
                        workflow_id,
                        input_text,
                        workspace_id=workspace_id,
                        model_config=model_config,
                        session=session,
                        workflow_snapshot=revision.workflow_snapshot,
                        input_variables=business_args,
                        invocation_source=str(payload.get("__invocation_source") or "workflow_tool"),
                        actor_user_id=payload.get("actor_user_id"),
                    )
                finally:
                    _workflow_call_chain.reset(token)
            outputs: dict[str, Any] = {"output": run.get("output", "")}
            for step in reversed(run.get("steps") or []):
                if step.get("type") == "end" and isinstance(step.get("outputs"), dict):
                    outputs = step["outputs"]
                    break
            succeeded = run.get("status") == "succeeded"
            return AgentToolExecutionResult(
                ok=succeeded,
                summary=f"工作流工具 {display_name} 执行{'成功' if succeeded else '失败'}",
                data={
                    **identity,
                    "runId": run.get("id"),
                    "status": run.get("status"),
                    "outputs": outputs,
                },
            )

        return AgentToolDefinition(
            name=name,
            title=tool.display_name,
            description=tool.description or f"执行已发布工作流：{tool.display_name}",
            category="workflow_tool",
            input_model=build_input_model(name, revision.input_schema),
            executor=execute,
            defer_loading=True,
            input_schema_override=revision.input_schema,
            params={"workflowTool": True, "workflowToolId": tool.id, "revisionId": revision.id},
        )


def serialize_workflow_tool(tool: WorkflowTool, current_source_hash: str = "") -> dict[str, Any]:
    revisions = sorted(tool.revisions, key=lambda item: item.version, reverse=True)
    active = next((item for item in revisions if item.id == tool.active_revision_id), None)
    return {
        "id": tool.id,
        "workspaceId": tool.workspace_id,
        "sourceWorkflowId": tool.source_workflow_id,
        "toolKey": tool.tool_key,
        "registryName": registry_name(tool.tool_key),
        "displayName": tool.display_name,
        "description": tool.description,
        "enabled": tool.enabled,
        "toolEnabled": tool.tool_enabled,
        "assistantEnabled": tool.assistant_enabled,
        "apiEnabled": tool.api_enabled,
        "assistantWelcomeMessage": tool.assistant_welcome_message,
        "activeRevisionId": tool.active_revision_id,
        "currentSourceHash": current_source_hash,
        "publishedSourceHash": active.source_workflow_hash if active else "",
        "draftChanged": bool(active and current_source_hash and active.source_workflow_hash != current_source_hash),
        "revisions": [
            {
                "id": item.id,
                "version": item.version,
                "sourceWorkflowHash": item.source_workflow_hash,
                "inputSchema": item.input_schema,
                "outputSchema": item.output_schema,
                "fieldMapping": item.field_mapping,
                "riskSummary": item.risk_summary,
                "successfulRunId": item.successful_run_id,
                "publishedBy": item.published_by,
                "publishedAt": item.published_at.isoformat() if item.published_at else "",
                "active": item.id == tool.active_revision_id,
            }
            for item in revisions
        ],
        "createdAt": tool.created_at.isoformat() if tool.created_at else "",
        "updatedAt": tool.updated_at.isoformat() if tool.updated_at else "",
    }
