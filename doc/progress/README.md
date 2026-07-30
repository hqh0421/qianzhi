# 进度台账索引

`doc/progress/` 记录模块的当前状态、已验证结果、风险、待办和验收入口。它回答“做到哪里、下一步是什么”；设计动机和目标结构应回链到 `doc/tech/`，不在台账中重复维护完整方案。

## 台账清单

| 台账 | 对应方案 | 关注点 |
| :--- | :--- | :--- |
| [项目总览](PROJECT_STATUS.md) | 全部模块 | V1/V2 总状态、跨模块优先级和已知问题 |
| [后端开发](BACKEND_PROGRESS.md) | 后端架构、Agent、文件、Skill、配置 | API、服务、模型、迁移、测试和技术债务 |
| [前端开发](FRONTEND_PROGRESS.md) | 前端交互与各专题方案 | 页面、组件、状态管理、体验与 E2E |
| [RAG](RAG_PROGRESS.md) | [RAG 技术实现](../tech/RAG_TECH_IMPLEMENTATION.md) | 索引、检索、数据集和对标差距 |
| [用户管理](USER_MANAGEMENT_PROGRESS.md) | [用户管理参考](../tech/USER_MANAGEMENT_REFERENCE.md) | 认证、工作区、成员、角色与能力 |
| [工作流护栏](WORKFLOW_GUARDRAILS_PROGRESS.md) | [执行引擎](../tech/WORKFLOW_EXECUTION_ENGINE.md) | 保存、预览、并发、事务、权限与恢复 |
| [Copilot 场景可靠性](COPILOT_SCENARIO_RELIABILITY_TEST.md) | Agent/工作流方案 | 场景回归、验证模板和失败复盘 |
| [Agent 附件 QA](AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) | Agent、文件、RAG 方案 | 附件问答质量、日志基线和优化验收 |
| [动态页面抓取](DYNAMIC_PAGE_CRAWLING_PROGRESS.md) | [动态页面抓取方案](../tech/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md) | 当前能力、DPC 工作项、真实站点验证和剩余治理项 |
| [集成与插件市场](INTEGRATIONS_MARKETPLACE_PROGRESS.md) | [SaaS 连接器](../tech/SAAS_CONNECTOR_ARCHITECTURE.md)、[插件市场](../tech/THIRD_PARTY_APP_MARKETPLACE.md) | 市场、安装、授权、Connector、动作绑定与生态治理 |

## 更新约定

1. 每次完成可交付变更，更新对应台账顶部的“当前基线”和一条日期记录，并附代码、测试或迁移证据。
2. “计划中”“提案中”必须明确标记，不能与已完成能力混写。
3. 跨模块改动先更新专项台账，再在 [项目总览](PROJECT_STATUS.md) 更新摘要；不复制长篇实现细节。
4. 台账与当前代码冲突时，以代码、迁移、测试和 [代码事实基线](../CODE_SYNC_BASELINE.md) 为准。

完整对应关系见 [方案与进度映射](../TECH_PROGRESS_MAP.md)。
