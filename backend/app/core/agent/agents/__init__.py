"""Sub-agent registry: 收集所有子智能体定义，统一注册。

新增子智能体时：
1. 在 agents/ 目录下新建 xxx_agent.py，导出 DEFINITION
2. 在本文件 import 并加入 register_default_subagents()
"""

from app.core.agent.agents.data_agent import DEFINITION as DATA_DEFINITION
from app.core.agent.agents.file_agent import DEFINITION as FILE_DEFINITION
from app.core.agent.agents.knowledge_agent import DEFINITION as KNOWLEDGE_DEFINITION
from app.core.agent.agents.research_agent import DEFINITION as RESEARCH_DEFINITION
from app.core.agent.agents.skill_agent import DEFINITION as SKILL_DEFINITION
from app.core.agent.agents.workflow_agent import DEFINITION as WORKFLOW_DEFINITION
from app.core.agent.subagent import SubAgentRegistry


def register_default_subagents(registry: SubAgentRegistry) -> None:
    """注册所有内置子智能体。"""
    registry.register(WORKFLOW_DEFINITION)
    registry.register(KNOWLEDGE_DEFINITION)
    registry.register(RESEARCH_DEFINITION)
    registry.register(FILE_DEFINITION)
    registry.register(DATA_DEFINITION)
    registry.register(SKILL_DEFINITION)


def create_default_subagent_registry() -> SubAgentRegistry:
    """创建并填充默认子智能体注册中心。"""
    registry = SubAgentRegistry()
    register_default_subagents(registry)
    return registry
