from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from app.core.agent.agents import create_default_subagent_registry
from app.core.agent.prompt_policies import append_subagent_clarification_protocol
from app.core.agent.subagent import SubAgentDefinition
from app.core.agent.subagent_strategy import normalize_subagent_execution_strategy
from app.repositories.workspace_agent_repository import WorkspaceAgentRepository

NODE_ALLOWED_SYSTEM_AGENTS = {"knowledge", "research", "file", "data"}


@dataclass(frozen=True)
class ResolvedAgentDefinition:
    definition: SubAgentDefinition
    source: str
    agent_id: str | None = None
    revision: int | None = None
    workflow_tools: tuple[dict[str, str], ...] = ()


def draft_spec_v1_to_subagent_definition(spec: dict[str, Any], *, runtime_name: str) -> SubAgentDefinition:
    if str(spec.get("schemaVersion") or "") != "1":
        raise ValueError("仅支持 Agent Draft Spec V1")
    instructions = str(spec.get("instructions") or "").strip()
    if not instructions:
        raise ValueError("智能体发布快照缺少执行指令")
    if str(spec.get("runtimeMode") or "react") != "react":
        raise ValueError("V1 用户智能体只支持 react 运行模式")
    workflow_tool_names = [
        str(item.get("registryName"))
        for item in spec.get("resolvedWorkflowTools", [])
        if isinstance(item, dict) and item.get("registryName")
    ]
    return SubAgentDefinition(
        name=runtime_name,
        description=str(spec.get("description") or spec.get("name") or runtime_name),
        system_prompt=append_subagent_clarification_protocol(instructions),
        tools=list(dict.fromkeys([
            *[str(item) for item in spec.get("toolNames", []) if str(item).strip()],
            *workflow_tool_names,
        ])),
        max_steps=max(1, min(int(spec.get("maxSteps") or 8), 20)),
        max_parallel_tools=3,
        execution_strategy=normalize_subagent_execution_strategy(
            spec.get("executionStrategy"),
        ),
    )


class AgentDefinitionResolver:
    def __init__(self, session=None, repository: WorkspaceAgentRepository | None = None):
        self._repo = repository or (WorkspaceAgentRepository(session) if session is not None else None)

    async def resolve(self, *, workspace_id: str, config: dict[str, Any]) -> ResolvedAgentDefinition:
        agent_ref = str(config.get("agentRef") or "").strip()
        if agent_ref and agent_ref != "inline":
            parts = agent_ref.split(":")
            if len(parts) == 2 and parts[0] == "system":
                config = {**config, "agentMode": "system_agent", "agentId": parts[1]}
            elif len(parts) == 3 and parts[0] == "workspace":
                config = {**config, "agentMode": "published_agent", "agentId": parts[1], "agentRevision": parts[2]}
            else:
                raise ValueError("Agent 节点引用格式无效")
        mode = str(config.get("agentMode") or config.get("mode") or "inline_agent")
        if mode == "system_agent":
            return self._resolve_system(config)
        if mode == "published_agent":
            return await self._resolve_published(workspace_id, config)
        if mode == "inline_agent":
            return self._resolve_inline(config)
        raise ValueError(f"未知 Agent 节点模式：{mode}")

    async def resolve_current_published(self, *, workspace_id: str, agent_id: str) -> ResolvedAgentDefinition:
        """Resolve the current immutable revision for a direct user-agent run."""
        if self._repo is None:
            raise ValueError("用户智能体解析需要数据库会话")
        agent = await self._repo.get(workspace_id, agent_id)
        if agent is None:
            raise ValueError("用户智能体不存在或不属于当前工作区")
        if agent.status != "published" or agent.revision < 1:
            raise ValueError("只有已发布的用户智能体可以运行")
        return await self._resolve_published(
            workspace_id,
            {"agentId": agent_id, "agentRevision": agent.revision},
        )

    def _resolve_system(self, config: dict[str, Any]) -> ResolvedAgentDefinition:
        agent_id = str(config.get("agentId") or "").strip()
        if agent_id not in NODE_ALLOWED_SYSTEM_AGENTS:
            raise ValueError("该系统智能体暂不允许在工作流 Agent 节点中运行")
        definition = create_default_subagent_registry().get(agent_id)
        if definition is None:
            raise ValueError("系统智能体不存在")
        return ResolvedAgentDefinition(deepcopy(definition), "system", agent_id=agent_id)

    async def _resolve_published(self, workspace_id: str, config: dict[str, Any]) -> ResolvedAgentDefinition:
        if self._repo is None:
            raise ValueError("用户智能体解析需要数据库会话")
        agent_id = str(config.get("agentId") or "").strip()
        try:
            revision = int(config.get("agentRevision"))
        except (TypeError, ValueError) as exc:
            raise ValueError("用户智能体节点必须绑定明确的发布版本") from exc
        agent = await self._repo.get(workspace_id, agent_id)
        if agent is None:
            raise ValueError("用户智能体不存在或不属于当前工作区")
        if agent.status == "disabled":
            raise ValueError("用户智能体已停用，不能发起新任务")
        published = await self._repo.get_revision(workspace_id, agent_id, revision)
        if published is None:
            raise ValueError("绑定的用户智能体发布版本不存在")
        definition = draft_spec_v1_to_subagent_definition(
            published.snapshot,
            runtime_name=f"workspace_agent_{agent_id}_r{revision}",
        )
        workflow_tools = tuple(
            {
                "workflowToolId": str(item["workflowToolId"]),
                "revisionId": str(item["revisionId"]),
                "registryName": str(item["registryName"]),
            }
            for item in published.snapshot.get("resolvedWorkflowTools", [])
            if isinstance(item, dict) and all(item.get(key) for key in ("workflowToolId", "revisionId", "registryName"))
        )
        return ResolvedAgentDefinition(
            definition, "workspace", agent_id=agent_id, revision=revision,
            workflow_tools=workflow_tools,
        )

    def _resolve_inline(self, config: dict[str, Any]) -> ResolvedAgentDefinition:
        raw_tools = config.get("tools") or []
        tool_names = []
        for item in raw_tools if isinstance(raw_tools, list) else []:
            name = item if isinstance(item, str) else item.get("name") or item.get("tool") or item.get("id") if isinstance(item, dict) else ""
            if name:
                tool_names.append(str(name))
        instructions = str(config.get("instruction") or config.get("prompt") or "").strip()
        if not instructions:
            instructions = "根据用户输入完成当前工作流节点任务，并返回清晰结果。"
        definition = SubAgentDefinition(
            name="inline_workflow_agent",
            description="工作流节点内临时智能体",
            system_prompt=append_subagent_clarification_protocol(instructions),
            tools=tool_names,
            max_steps=max(1, min(int(config.get("maxSteps") or 5), 20)),
            max_parallel_tools=3,
            execution_strategy=normalize_subagent_execution_strategy(
                config.get("executionStrategy"),
            ),
        )
        return ResolvedAgentDefinition(definition, "inline")
