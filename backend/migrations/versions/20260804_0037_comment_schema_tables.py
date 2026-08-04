"""add descriptive comments to existing application tables

Revision ID: 20260804_0037
Revises: 20260804_0036
Create Date: 2026-08-04
"""

import sqlalchemy as sa
from alembic import op

revision = "20260804_0037"
down_revision = "20260804_0036"
branch_labels = None
depends_on = None


TABLE_COMMENTS = {
    "users": "用户账号、密码哈希与账号状态",
    "workspaces": "租户工作区及其唯一标识",
    "workspace_members": "用户与工作区的成员关系及角色",
    "workspace_invitations": "工作区成员邀请及令牌状态",
    "auth_sessions": "用户访问令牌、刷新令牌及撤销状态",
    "password_reset_tokens": "密码重置令牌的有效期和使用状态",
    "audit_logs": "工作区资源操作审计日志",
    "model_configs": "模型供应商与模型调用配置",
    "model_provider_configs": "工作区模型供应商连接配置",
    "workflows": "工作流主记录、画布配置和运行设置",
    "workflow_nodes": "工作流节点定义与画布配置",
    "workflow_edges": "工作流节点之间的有向连接",
    "workflow_runs": "工作流一次运行的输入、输出和追踪摘要",
    "workflow_step_runs": "工作流运行中各节点步骤的执行记录",
    "workflow_checkpoints": "Copilot 编辑前的工作流快照与回滚记录",
    "workflow_tools": "发布为 Agent 工具的工作流定义",
    "workflow_tool_revisions": "工作流工具的不可变发布版本",
    "dynamic_tools": "工作区动态注册的工具定义",
    "workspace_skills": "工作区可供智能体按需加载的 Skill 配置",
    "workspace_files": "工作区上传、生成或引用的文件元数据",
    "workspace_mcp_servers": "工作区 MCP 服务端连接配置",
    "workspace_mcp_tools": "从 MCP 服务发现并缓存的工具元数据",
    "conversations": "按 surface 和 scope 隔离的智能体或 Copilot 会话",
    "conversation_messages": "会话消息、工具调用和工作流变更记录",
    "agent_runtime_states": "可恢复的智能体运行时状态与上下文快照",
    "knowledge_bases": "知识库主记录及其索引、嵌入和处理配置",
    "knowledge_documents": "知识库中的原始文档与处理状态",
    "document_segments": "知识库文档切分后的文本片段及索引关联",
    "knowledge_process_rules": "知识库文档解析、切分和索引处理规则",
    "knowledge_queries": "知识库检索请求、命中结果和性能审计记录",
    "rag_vectors": "知识库文本片段的向量及向量检索元数据",
    "rag_keywords": "知识库全文检索或关键词召回索引",
    "embedding_caches": "文本嵌入结果缓存",
    "graph_entities": "按工作区和知识库隔离的知识图谱实体",
    "graph_relations": "知识图谱实体之间的规范化关系",
    "graph_facts": "带来源片段和有效时间的知识图谱事实",
    "graph_build_runs": "知识图谱构建任务及构建统计",
    "data_tables": "工作区用户自定义数据表定义、字段结构与生命周期",
    "data_table_rows": "工作区用户自定义数据表中的数据行",
    "integration_installations": "工作区集成插件安装记录",
    "integration_provider_configs": "工作区集成供应商配置",
    "integration_oauth_states": "集成 OAuth 授权状态和 PKCE 信息",
    "integration_connections": "工作区集成连接及授权状态",
    "integration_credentials": "集成连接的加密凭据",
    "integration_action_bindings": "工作区集成动作绑定与审批策略",
}


def upgrade() -> None:
    existing_tables = set(sa.inspect(op.get_bind()).get_table_names())
    for table, comment in TABLE_COMMENTS.items():
        if table not in existing_tables:
            continue
        escaped = comment.replace("'", "''")
        op.execute(f"COMMENT ON TABLE {table} IS '{escaped}'")


def downgrade() -> None:
    existing_tables = set(sa.inspect(op.get_bind()).get_table_names())
    for table in TABLE_COMMENTS:
        if table in existing_tables:
            op.execute(f"COMMENT ON TABLE {table} IS NULL")
