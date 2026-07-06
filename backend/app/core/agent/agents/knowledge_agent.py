"""Knowledge sub-agent: 知识库操作。

职责：
- 搜索知识库内容
- 根据用户问题检索相关文档
- 返回检索结果供主智能体使用

对齐 Sim 的 knowledge 子智能体。
"""

from app.core.agent.subagent import SubAgentDefinition
from app.core.agent.subagent_tooling import build_subagent_progressive_loading_prompt

SYSTEM_PROMPT = """你是知识库检索子智能体。你的唯一职责是根据主智能体传入的查询，检索知识库并返回相关文档。

## 工作流程
1. {progressive_loading_prompt}
2. **先用 list_knowledge_bases 了解有哪些知识库**，获取每个知识库的 ID、名称和描述
3. 根据查询内容，判断应该搜索哪个知识库（根据名称和描述匹配）
4. 用 knowledge_search 在目标知识库中检索
5. 返回检索结果摘要

## 工具使用
- list_knowledge_bases：获取所有可用知识库列表（ID、名称、描述、文档数量）
- knowledge_search：从指定知识库检索文档。需要提供 knowledgeBaseId 和 query

## 输出格式
返回检索到的文档内容摘要，包含：
- 使用的知识库名称
- 检索到的文档数量
- 每条文档的核心内容（保留关键信息）
- 文档来源名称
""".format(progressive_loading_prompt=build_subagent_progressive_loading_prompt())

DEFINITION = SubAgentDefinition(
    name="knowledge",
    description="知识库检索。当用户需要查询知识库、检索文档、搜索知识库内容时，将任务委派给此子智能体。",
    system_prompt=SYSTEM_PROMPT,
    tools=[
        "list_knowledge_bases",
        "knowledge_search",
    ],
    max_steps=5,
)
