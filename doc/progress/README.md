# 进度台账索引

`doc/progress/` 记录模块的当前状态、已验证结果、风险、待办和验收入口。它回答“做到哪里、下一步是什么”；设计动机和目标结构应回链到 `doc/tech/`，不在台账中重复维护完整方案。

> 当前统一校准日：2026-08-03。顶部“当前基线”是现状入口，日期小节是历史记录；历史记录不因现状变化而删除。

## 当前项目快照

| 领域 | 当前判断 | 当前主线 | 主台账 |
| :--- | :--- | :--- | :--- |
| V1 工作台与工作流 | 演示闭环可用，生产化能力持续补齐 | 运行可靠性、审批、恢复和复杂节点 | [项目总览](PROJECT_STATUS.md)、[工作流护栏](WORKFLOW_GUARDRAILS_PROGRESS.md) |
| Agent 与 Copilot | 主从 Agent、工具发现、流式事件和增量编辑已形成基线 | 可信工具调用、人工审核、trace 和附件质量 | [后端](BACKEND_PROGRESS.md)、[前端](FRONTEND_PROGRESS.md)、[Copilot 场景](COPILOT_SCENARIO_RELIABILITY_TEST.md) |
| 知识库与 RAG | 核心检索链路已完成 | 解析质量、引用定位、多模态和生产观测 | [RAG](RAG_PROGRESS.md) |
| 用户与工作区 | ToC 基线可测试 | ToB 权限边缘、对象存储端到端和安全运营 | [用户管理](USER_MANAGEMENT_PROGRESS.md) |
| Gmail/飞书/钉钉 | 三家 P0 代码主链完成 | 真实租户验收、Webhook、刷新锁、资源授权和版本治理 | [集成与插件市场](INTEGRATIONS_MARKETPLACE_PROGRESS.md) |
| 动态网页抓取 | 主要能力已落地 | Docker 冒烟、指标和产物治理 | [动态页面抓取](DYNAMIC_PAGE_CRAWLING_PROGRESS.md) |

## 推荐阅读顺序

1. 先看[项目总览](PROJECT_STATUS.md)，了解跨模块优先级和当前风险。
2. 再看对应专项台账的“当前基线”和最新日期小节。
3. 需要理解为什么这样设计时，回链到 `doc/tech/` 对应方案。
4. 需要确认代码是否真的完成时，以[代码事实基线](../CODE_SYNC_BASELINE.md)、迁移和自动化测试为准。

## 状态口径

| 状态 | 含义 |
| :--- | :--- |
| 已完成 / 已完成基线 | 代码、接口或页面已落地，并有对应验证证据；不代表所有生产治理完成 |
| 部分完成 | 已有可用主链，但仍有明确的功能、权限、稳定性或验收缺口 |
| 进行中 | 当前迭代正在实施，必须写明范围和验收条件 |
| 待验收 | 代码已具备，但缺真实租户、浏览器、部署或业务验收证据 |
| 未开始 | 只有方案、需求或占位代码，不能写成已支持 |

## 维护边界

- 专项台账记录交付范围、代码/迁移/API 证据、测试结果、风险和下一步，不复制完整技术方案。
- 项目总览只保留跨模块状态和优先级，不复制专项历史。
- 前后端台账记录各自实现事实；跨层功能在两边各写简短摘要，并以专项台账为主。
- 方案文档记录目标架构、参考项目和约束；方案中的“当前实现”必须回链代码事实基线。
- 外部调研和 `reference-projects/` 只作为参考，不作为已完成证据。
- 新增专项台账使用[统一模板](LEDGER_TEMPLATE.md)，已有台账按自身历史结构维护，逐步向同一字段靠拢。

## 台账清单

| 台账 | 对应方案 | 关注点 |
| :--- | :--- | :--- |
| [项目总览](PROJECT_STATUS.md) | 全部模块 | V1/V2 总状态、跨模块优先级和已知问题 |
| [后端开发](BACKEND_PROGRESS.md) | 后端架构、Agent、文件、Skill、配置 | API、服务、模型、迁移、测试和技术债务 |
| [前端开发](FRONTEND_PROGRESS.md) | 前端交互与各专题方案 | 页面、组件、状态管理、体验与 E2E |
| [RAG](RAG_PROGRESS.md) | [RAG 技术实现](../tech/RAG_TECH_IMPLEMENTATION.md) | 索引、检索、数据集和对标差距 |
| [Graph RAG 与知识图谱](GRAPH_RAG_PROGRESS.md) | [知识图谱与 Graph RAG](../tech/GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md) | 开源参考、图谱建模、混合检索、质量评测和实施阶段 |
| [知识图谱与图向量专项台账](KNOWLEDGE_GRAPH_VECTOR_PROGRESS.md) | [知识图谱与 Graph RAG](../tech/GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md) | 图谱/图向量数据模型、融合策略、存储演进和专项验收 |
| [用户管理](USER_MANAGEMENT_PROGRESS.md) | [用户管理参考](../tech/USER_MANAGEMENT_REFERENCE.md) | 认证、工作区、成员、角色与能力 |
| [工作流护栏](WORKFLOW_GUARDRAILS_PROGRESS.md) | [执行引擎](../tech/WORKFLOW_EXECUTION_ENGINE.md) | 保存、预览、并发、事务、权限与恢复 |
| [工作流生产化](WORKFLOW_PRODUCTION_PROGRESS.md) | [执行引擎](../tech/WORKFLOW_EXECUTION_ENGINE.md)、[节点体系](../tech/NODE_ELEMENTS.md) | 节点 schema、单节点执行、数据映射、运行治理与生产验证 |
| [Copilot 场景可靠性](COPILOT_SCENARIO_RELIABILITY_TEST.md) | Agent/工作流方案 | 场景回归、验证模板和失败复盘 |
| [Agent 附件 QA](AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) | Agent、文件、RAG 方案 | 附件问答质量、日志基线和优化验收 |
| [动态页面抓取](DYNAMIC_PAGE_CRAWLING_PROGRESS.md) | [动态页面抓取方案](../tech/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md) | 当前能力、DPC 工作项、真实站点验证和剩余治理项 |
| [唯一插件市场台账](INTEGRATIONS_MARKETPLACE_PROGRESS.md) | [SaaS 连接器](../tech/SAAS_CONNECTOR_ARCHITECTURE.md)、[插件市场](../tech/THIRD_PARTY_APP_MARKETPLACE.md) | Catalog、安装/详情、“我的”、配置弹窗、授权、Connector、真实租户验收与生态治理；同主题不再拆分专项台账 |

## 更新约定

1. 每次完成可交付变更，更新对应台账顶部的“当前基线”和一条日期记录，并附代码、测试或迁移证据。
2. “计划中”“提案中”必须明确标记，不能与已完成能力混写。
3. 跨模块改动先更新专项台账，再在 [项目总览](PROJECT_STATUS.md) 更新摘要；不复制长篇实现细节。
4. 台账与当前代码冲突时，以代码、迁移、测试和 [代码事实基线](../CODE_SYNC_BASELINE.md) 为准。

完整对应关系见 [方案与进度映射](../TECH_PROGRESS_MAP.md)。
# Graph RAG 与知识图谱专项台账仅保留两份：[`GRAPH_RAG_PROGRESS.md`](GRAPH_RAG_PROGRESS.md) 与 [`KNOWLEDGE_GRAPH_VECTOR_PROGRESS.md`](KNOWLEDGE_GRAPH_VECTOR_PROGRESS.md)
