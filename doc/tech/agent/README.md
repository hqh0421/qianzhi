# Agent 模块技术架构索引

> 文档元数据：文档版本 1.0｜适用产品版本 V2｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

- [Agent 总体架构](AGENT_ARCHITECTURE.md)：规范性总架构、角色边界、工具所有权和验收不变量。
- [Agent Runtime 实现](AGENT_TECH_IMPLEMENTATION.md)：运行循环、工具调用、状态和实现细节。
- [系统提示词工程](SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md)：提示词分层、组合和治理。
- [会话系统](CONVERSATION_SYSTEM.md)：会话、消息、上下文和恢复。
- [Agent 三层架构](AGENT_THREE_LAYER_ARCHITECTURE.md)：Framework / Runtime / Harness 职责、实施顺序和验收边界。
- [Agent Harness](AGENT_HARNESS_ARCHITECTURE.md)：能力组装、内部 SDK 与高码复用实现。
- [LangGraph 原生适配](LANGGRAPH_NATIVE_ADAPTER.md)：可选高码入口、宿主工具/审批边界、原生检查点及迁移限制。
- [原生 PostgreSQL 持久执行](LANGGRAPH_POSTGRES_PERSISTENCE.md)：真实检查点、跨进程互斥、工具结果账本与故障核对流程。
- [AI Agent 生成](AI_AGENT_GENERATION_ARCHITECTURE.md)：智能体定义生成、发布和运行边界。
- [超级智能体 RPA](SUPER_AGENT_RPA_ARCHITECTURE.md)：浏览器任务、登录接管与恢复。
- [Agent 框架比较](AGENT_FRAMEWORK_COMPARISON.md)：参考架构与技术取舍，属于参考性文档。
