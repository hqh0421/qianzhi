from __future__ import annotations

import json
import re
from copy import deepcopy
from uuid import uuid4

from app.core.agent.subagent_strategy import normalize_subagent_execution_strategy
from app.models.workspace_agent import WorkspaceAgent, WorkspaceAgentBinding, WorkspaceAgentRevision
from app.repositories.workspace_agent_repository import WorkspaceAgentRepository

ALLOWED_STATUSES = {"draft", "published", "disabled"}


def normalize_agent_draft_spec(payload: dict) -> dict:
    name = str(payload.get("name") or "").strip()
    description = str(payload.get("description") or "").strip()
    if not name:
        raise ValueError("智能体名称不能为空")
    if not description:
        raise ValueError("智能体描述不能为空")
    instructions = str(payload.get("instructions") or "").strip()
    if not instructions:
        raise ValueError("智能体指令不能为空")
    return {
        "schemaVersion": "1",
        "name": name,
        "description": description,
        "category": str(payload.get("category") or "通用").strip() or "通用",
        "instructions": instructions,
        "toolNames": sorted({str(item).strip() for item in payload.get("toolNames", []) if str(item).strip()}),
        "workflowRefs": sorted({str(item).strip() for item in payload.get("workflowRefs", []) if str(item).strip()}),
        "maxSteps": max(1, min(int(payload.get("maxSteps") or 8), 20)),
        "runtimeMode": "react",
        "executionStrategy": normalize_subagent_execution_strategy(payload.get("executionStrategy")),
    }


class WorkspaceAgentCatalogService:
    def __init__(self, session):
        self._session = session
        self._repo = WorkspaceAgentRepository(session)

    async def list_agents(self, workspace_id: str) -> list[WorkspaceAgent]:
        return await self._repo.list(workspace_id)

    async def list_bindings(self, workspace_id: str, enabled_only: bool = False) -> list[WorkspaceAgentBinding]:
        return await self._repo.list_bindings(workspace_id, enabled_only=enabled_only)

    async def get_agent(self, workspace_id: str, agent_id: str) -> WorkspaceAgent:
        row = await self._repo.get(workspace_id, agent_id)
        if row is None:
            raise ValueError("智能体不存在")
        return row

    async def save_draft(self, workspace_id: str, payload: dict, actor_id: str | None) -> WorkspaceAgent:
        spec = normalize_agent_draft_spec(payload)
        agent_id = str(payload.get("id") or "").strip()
        row = await self._repo.get(workspace_id, agent_id) if agent_id else None
        duplicate = await self._repo.get_by_name(workspace_id, spec["name"])
        if duplicate is not None and (row is None or duplicate.id != row.id):
            raise ValueError("当前工作区已存在同名智能体")
        if row is None:
            return await self._repo.add(WorkspaceAgent(
                id=uuid4().hex[:20], workspace_id=workspace_id, name=spec["name"],
                description=spec["description"], category=spec["category"], status="draft",
                schema_version="1", revision=1, draft_spec=spec, created_by=actor_id,
            ))
        if row.status == "disabled":
            raise ValueError("已停用智能体不能直接修改，请先恢复为草稿")
        row.name = spec["name"]
        row.description = spec["description"]
        row.category = spec["category"]
        row.draft_spec = spec
        row.status = "draft"
        row.revision += 1
        return row

    async def publish(self, workspace_id: str, agent_id: str, actor_id: str | None) -> WorkspaceAgent:
        row = await self.get_agent(workspace_id, agent_id)
        if row.status == "published":
            return row
        if row.status == "disabled":
            raise ValueError("已停用智能体不能直接发布，请先恢复为草稿")
        spec = normalize_agent_draft_spec(row.draft_spec or {})
        spec["resolvedWorkflowTools"] = await self._resolve_workflow_refs(workspace_id, spec["workflowRefs"])
        row.published_snapshot = deepcopy(spec) | {"revision": row.revision}
        row.status = "published"
        row.published_by = actor_id
        row.disabled_reason = ""
        await self._repo.add_revision(WorkspaceAgentRevision(
            id=uuid4().hex[:24], agent_id=row.id, workspace_id=workspace_id,
            revision=row.revision, schema_version="1", snapshot=deepcopy(row.published_snapshot),
            published_by=actor_id,
        ))
        return row

    async def _resolve_workflow_refs(self, workspace_id: str, refs: list[str]) -> list[dict]:
        if not refs:
            return []
        from app.services.workflow_tool_service import WorkflowToolService, registry_name

        tools = await WorkflowToolService(self._session).list_tools(workspace_id, enabled_only=True)
        by_ref = {}
        for tool in tools:
            for key in {tool.id, tool.tool_key, tool.source_workflow_id, registry_name(tool.tool_key)}:
                by_ref[str(key)] = tool
        resolved_by_revision = {}
        for ref in refs:
            tool = by_ref.get(ref)
            if tool is None or not tool.active_revision_id:
                raise ValueError(f"Workflow Tool 引用不存在、未启用或未发布：{ref}")
            pinned_name = f"{registry_name(tool.tool_key)}__rev_{tool.active_revision_id}"
            binding = {
                "workflowToolId": tool.id,
                "revisionId": tool.active_revision_id,
                "registryName": pinned_name,
            }
            resolved_by_revision[(tool.id, tool.active_revision_id)] = binding
        return sorted(resolved_by_revision.values(), key=lambda item: (item["registryName"], item["revisionId"]))

    async def disable(self, workspace_id: str, agent_id: str, reason: str = "") -> WorkspaceAgent:
        row = await self.get_agent(workspace_id, agent_id)
        row.status = "disabled"
        row.disabled_reason = reason.strip()
        binding = await self._repo.get_binding(workspace_id, agent_id)
        if binding is not None:
            binding.enabled = False
        return row

    async def restore_draft(self, workspace_id: str, agent_id: str) -> WorkspaceAgent:
        row = await self.get_agent(workspace_id, agent_id)
        row.status = "draft"
        row.disabled_reason = ""
        return row

    async def set_binding(self, workspace_id: str, agent_id: str, *, enabled: bool, actor_id: str | None) -> WorkspaceAgentBinding:
        agent = await self.get_agent(workspace_id, agent_id)
        if enabled and agent.status != "published":
            raise ValueError("只有已发布智能体可以加入超级智能体")
        binding = await self._repo.get_binding(workspace_id, agent_id)
        if binding is None:
            binding = await self._repo.add_binding(WorkspaceAgentBinding(
                id=uuid4().hex[:24], workspace_id=workspace_id, agent_id=agent_id,
                revision=agent.revision, enabled=enabled, created_by=actor_id,
            ))
        else:
            binding.enabled = enabled
            if enabled:
                binding.revision = agent.revision
        return binding

    async def generate_draft(
        self, workspace_id: str, requirement: str, *,
        current_draft: dict | None = None, requirement_history: list[str] | None = None,
    ) -> dict:
        from app.core.agent.dynamic_tools.registry_provider import load_agent_tool_registry
        from app.core.model.openai_provider import create_provider
        from app.core.model.provider import resolve_thinking_level
        from app.services.model_service import ModelConfigService

        requirement = requirement.strip()
        if not requirement:
            raise ValueError("请描述希望创建的智能体")
        model_config = await ModelConfigService(self._session).get_default_config("llm", workspace_id)
        if model_config is None or model_config.provider_id == "mock" or not model_config.api_key.strip():
            raise ValueError("请先配置可用的默认语言模型")
        registry = await load_agent_tool_registry(session=self._session, workspace_id=workspace_id)
        tool_catalog = [
            {"name": item.name, "title": item.title, "description": item.description}
            for item in registry.list() if item.exposed
        ][:120]
        provider = create_provider(
            model_config.provider_id, model_config.base_url, model_config.api_key,
            is_full_url=getattr(model_config, "is_full_url", False),
        )
        response = await provider.chat_completion(
            model=model_config.model,
            messages=[
                {"role": "system", "content": (
                    "你是千智的智能体定义编译器。根据用户需求生成 Agent Draft Spec V1。"
                    "只返回 JSON 对象，不输出代码或 Markdown。runtimeMode 必须为 react；"
                    "toolNames 只能选自提供的工具目录；maxSteps 必须在 1 到 20。"
                    "executionStrategy 必须为 auto、react 或 plan_and_execute，默认 auto。"
                    "instructions 应按角色与目标、能力边界、执行流程、工具规则、证据与验收、输出格式组织，"
                    "使用明确可测试的动作描述，处理失败和边界情况，避免重复平台统一的意图确认与安全协议。"
                )},
                {"role": "user", "content": json.dumps({
                    "requirement": requirement,
                    "requirementHistory": [str(item)[:1000] for item in (requirement_history or [])[-10:]],
                    "currentDraft": current_draft or None,
                    "instruction": "如果提供 currentDraft，请在保留未被新要求否定内容的基础上迭代，返回完整的新草稿。",
                    "availableTools": tool_catalog,
                    "outputFields": [
                        "name", "description", "category", "instructions", "toolNames",
                        "workflowRefs", "maxSteps", "executionStrategy",
                    ],
                }, ensure_ascii=False)},
            ],
            temperature=0.2,
            max_tokens=min(model_config.max_tokens, 3000),
            response_format={"type": "json_object"},
            thinking_level=resolve_thinking_level(model_config=model_config),
        )
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", response.text.strip(), flags=re.IGNORECASE)
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("模型未返回有效的智能体草稿 JSON，请重试") from exc
        spec = normalize_agent_draft_spec(payload)
        allowed = {item["name"] for item in tool_catalog}
        unknown = sorted(set(spec["toolNames"]) - allowed)
        if unknown:
            raise ValueError(f"生成结果引用了不可用工具：{', '.join(unknown)}")
        return spec
