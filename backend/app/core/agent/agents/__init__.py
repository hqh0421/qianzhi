"""Sub-agent registry: 收集所有子智能体定义，统一注册。

新增子智能体时：
1. 在 agents/ 目录下新建 xxx_agent.py，导出 DEFINITION
2. 在本文件 import 并加入 register_default_subagents()
"""

from dataclasses import replace

from app.core.agent.agents.data_agent import DEFINITION as DATA_DEFINITION
from app.core.agent.agents.file_agent import DEFINITION as FILE_DEFINITION
from app.core.agent.agents.knowledge_agent import DEFINITION as KNOWLEDGE_DEFINITION
from app.core.agent.agents.research_agent import DEFINITION as RESEARCH_DEFINITION
from app.core.agent.agents.rpa_agent import DEFINITION as RPA_DEFINITION
from app.core.agent.agents.skill_agent import DEFINITION as SKILL_DEFINITION
from app.core.agent.agents.workflow_agent import DEFINITION as WORKFLOW_DEFINITION
from app.core.agent.prompts import validate_prompt_quality
from app.core.agent.subagent import SubAgentRegistry
from app.services.agent_profiles.subagent_profile import build_subagent_runtime_prompt


def register_default_subagents(registry: SubAgentRegistry) -> None:
    """注册所有内置子智能体。"""
    # Definitions are request-scoped copies. Dynamic workspace tools must never
    # mutate the module-level defaults or leak into another workspace/request.
    for definition in (
        WORKFLOW_DEFINITION,
        KNOWLEDGE_DEFINITION,
        RESEARCH_DEFINITION,
        RPA_DEFINITION,
        FILE_DEFINITION,
        DATA_DEFINITION,
        SKILL_DEFINITION,
    ):
        runtime_prompt, prompt_manifest = build_subagent_runtime_prompt(definition.name, definition.system_prompt)
        validate_prompt_quality(runtime_prompt, prompt_manifest, role="subagent")
        registry.register(
            replace(
                definition,
                system_prompt=runtime_prompt,
                execution_strategy="auto",
                tools=list(definition.tools),
                upfront_tools=list(definition.upfront_tools),
                prompt_manifest=prompt_manifest,
            )
        )


def create_default_subagent_registry() -> SubAgentRegistry:
    """创建并填充默认子智能体注册中心。"""
    registry = SubAgentRegistry()
    register_default_subagents(registry)
    return registry
