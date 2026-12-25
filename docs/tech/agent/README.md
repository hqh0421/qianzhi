# Agent 模块文档索引

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档版本 2.0｜适用版本：历史 V2（V3 待专项复核）｜状态：模块导航｜更新时间：2026-11-11｜上级入口：[技术架构总入口](../README.md)

| 类型 | 文件 | 唯一职责 |
| :--- | :--- | :--- |
| 主架构 | [Agent 总体架构](AGENT_ARCHITECTURE.md) | 固定 Core、灵活 Profile、执行模式和治理不变量 |
| 实现说明 | [Agent 技术实现](AGENT_TECH_IMPLEMENTATION.md) | 当前代码、路由、工具所有权、迁移和缺口 |
| 专项规范 | [三层架构](AGENT_THREE_LAYER_ARCHITECTURE.md) | Harness / Framework / Runtime 职责 |
| 专项规范 | [Agent Harness](AGENT_HARNESS_ARCHITECTURE.md) | 能力组装、内部 SDK、高码入口和上下文策略 |
| 专项规范 | [Harness 装配与钩子协议](HARNESS_STACK.md) | 唯一装配点、层顺序、规范钩子补丁语义 |
| 专项规范 | [会话系统](CONVERSATION_SYSTEM.md) | 会话、消息、并发、幂等和恢复 |
| 专项规范 | [系统提示词工程](SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md) | Prompt 组装、版本、Manifest 和评测 |
| 专项规范 | [AI Agent 生成](AI_AGENT_GENERATION_ARCHITECTURE.md) | 草稿、校验、试运行和发布 |
| 专项规范 | [Browser RPA](SUPER_AGENT_RPA_ARCHITECTURE.md) | Browser Task、Runner、回放、自愈和审批 |
| 可选适配 | [LangGraph 原生适配](NATIVE_GRAPH_RUNTIME.md) | 可选上游执行路径的适配边界 |
| 可选适配 | [LangGraph PostgreSQL](POSTGRES_PERSISTENCE.md) | 可选路径的持久执行 |
| 迁移计划 | [去 LangGraph 依赖](LANGGRAPH_DECOUPLING.md) | 内核边界层、六阶段替换顺序与验收口径 |
| 参考 | [框架比较](AGENT_FRAMEWORK_COMPARISON.md) | 外部框架事实和技术取舍，不代表已实现 |

产品范围见[V2 产品规划](../../prd/modules/README.md)，状态见[项目总览](../../progress/PROJECT_STATUS.md)。
- [多 Agent Actor 架构](MULTI_AGENT_ACTOR_ARCHITECTURE.md) — 多 Agent 执行范式（Actor 监督树）、与 Codex/Claude Code 对照、混合架构最优性评估
- [Runtime 代码架构地图](RUNTIME_CODEBASE_MAP.md) — 模块→职责→文件→测试映射，架构 vs 代码一致性对账载体
