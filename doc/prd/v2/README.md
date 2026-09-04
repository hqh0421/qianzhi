# 千智 V2 产品规划

> 文档元数据：文档版本 1.0｜适用产品版本 V2｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [文档总入口](../../README.md)

版本：V2.0

更新时间：2026-08-28

状态：V1 工程基线已封板；本文件统一承接后续生产化需求

> V2 的目标不是继续堆功能，而是把已封板的 [V1](../v1/README.md) 主链建设成可长期运行、可交付、可治理的生产平台。客户交流反馈直接调整 V2 优先级，不再回开 V1 范围。

## 1. 版本定义

千智 V2 面向已经通过演示、试用和客户交流验证的核心场景，补齐稳定性、安全性、并发、审计、规模化运行和企业交付能力。

V2 回答的问题是：

- 真实客户能否放心接入业务数据和外部系统。
- 多用户、多标签页、多实例和长任务下是否仍然正确。
- 失败能否定位、恢复、补偿和审计。
- 版本能否发布、回滚、灰度并持续运维。
- SaaS、混合部署和私有化交付是否具备一致的能力边界。

### 1.1 首批开发优先级

切入 V2 后，优先完成两个 P0 用户主链：

1. 联网搜索的 URL 获取、详情抓取、确定性降级与来源展示。
2. Skill 的触发与执行稳定性、运行过程可观测和结果/产物展示。

范围、拆解和验收门槛见[联网获取与 Skill 执行可靠性专项](10-web-and-skill-reliability.md)。在这两个专项建立固定回归集、结构化错误和发布门禁前，不优先扩展新的搜索工具或 Skill 类型。

## 2. 进入 V2 的前提

- V1 数据库迁移、权限边界和浏览器核心模块主链通过可重复的平台整体验收。
- 至少完成一轮真实客户交流，明确高价值场景、采购关注点和部署边界。
- 核心节点和功能范围完成取舍，不再用增加节点数量代替产品验证。
- V1 已知问题已分为“影响演示必须修复”和“V2 生产化处理”。
- 已确定首批目标客户允许的数据范围、外部连接器和运行规模。

## 3. V2 模块范围

| 模块 | V2 目标 |
| :--- | :--- |
| Agent 三层基础架构 | 全平台 Harness → Framework → Runtime：统一契约、执行生命周期与恢复、能力组装；详见[技术方案](../../tech/agent/AGENT_THREE_LAYER_ARCHITECTURE.md) |
| 用户与工作区 | 企业组织、细粒度权限、服务账号、SSO/SCIM/MFA 和完整资源隔离 |
| Agent 与会话 | 统一 lifecycle、长任务恢复、并发治理、上下文与消息治理、运行链路持久化与会话/日志双向溯源、职责模型与漏斗式验收，以及固定路由/委派评测集和质量阈值；详见[生产运行与治理](08-production-governance.md)和[职责模型与漏斗式验收](14-agent-model-policy-and-acceptance.md) |
| Agent 高码开发与工具链 | 直接复用 Harness；V1 草稿/场景包迁移、Agent Package、CLI、Git 同步、版本兼容与受控代码扩展；详见[工具链规划](09-agent-code-development.md) |
| 工作流 | 版本、乐观锁、事务、幂等、资源授权、发布与回滚；详见[工作流生产化](03-workflow-production.md) |
| 知识库与文件 | 大规模异步处理、版本治理、权限继承、引用追踪、数据保留与清理 |
| 模型与 Credentials | 企业凭据中心、密钥轮换、配额、成本、模型路由与降级 |
| 插件与集成 | 七家真实租户全覆盖、其余四家运行接入、Webhook、资源级 Grant、通用 Credentials、CI/HSM/KMS、SBOM/恶意代码扫描和企业连接器治理 |
| 运行与治理 | 队列、限流、恢复、审计、告警、SLO 和运维；详见[生产运行与治理](08-production-governance.md) |
| 部署交付 | 灰度、迁移、备份恢复、混合部署和标准化私有化交付 |

## 4. V2 生产准入门槛

以下能力属于 V2 P0，缺失时不能承诺企业级稳定交付：

1. 不可信代码和模板执行隔离：用户可编辑的 Jinja/Template 必须进入独立 Sandbox，具备语言沙箱、资源配额、超时、输出限制及网络/文件系统隔离；完成模板注入与沙箱逃逸回归前不得开放多租户生产使用。
2. 统一身份、权限矩阵和服务端资源归属校验。
3. 版本控制、并发冲突检测、事务提交和幂等处理。
4. Credentials/Secret 集中管理、脱敏、轮换和最小权限授权。
5. 长任务队列、取消、超时、有限重试、补偿和断点恢复。
6. 全链路 trace、结构化错误、审计、告警和敏感信息治理。
7. 自动化回归、并发/压力测试、故障注入和恢复演练。
8. 发布、灰度、回滚、数据库迁移、备份和灾难恢复流程。
9. SaaS 与私有化环境的一致配置边界和运维手册。
10. Agent 路由、委派、工具调用和失败恢复具备固定评测集、版本化报告与生产准入阈值。

## 5. V2 不以完全复刻参考项目为目标

- 不要求使用 Sim 的 blocks/subBlocks、UUID、响应字段或 socket 实现。
- 不要求复制 Dify、n8n 的源码组织或全部节点目录。
- 不以节点数量、集成数量或配置项数量衡量生产完成度。
- 参考项目用于验证通用工程能力，最终实现服从千智的数据模型、交互和客户需求。

## 6. V2 规划原则

- 由真实客户反馈决定优先级，不提前为未知规模过度建设。
- 先治理 V1 已验证的主链，再扩展新场景和新节点。
- 每项生产能力必须有明确故障模型、验收标准和自动化证据。
- 企业交付采用“确定性业务骨架 + 有边界的智能节点”，生产流程不得依赖模型临场自由修改。
- V2 需求可以在 V1 阶段预留接口，但不得反向拖慢 V1 演示闭环。

## 7. 交付波次

V2 按依赖关系推进，不按页面或模块平均铺开：

| 波次 | 目标 | 核心交付 | 退出门槛 |
| :--- | :--- | :--- | :--- |
| V2-A 生产基础 | 让 V1 主链可安全、可恢复、可观测运行 | 强隔离 Sandbox、统一 Credentials、任务队列与取消恢复、完整 trace、备份恢复基线 | 安全测试、故障注入、恢复演练和 SLO 基线通过 |
| V2-B 领域生产化 | 补齐真实客户高价值链路 | 工作流版本/事务/触发器，RAG 大文件/多模态/引用，Agent lifecycle/eval，连接器真实租户与 Webhook | 目标客户场景具备固定数据集、质量阈值和容量报告 |
| V2-C 企业交付 | 形成可治理、可升级的交付产品 | SSO/SCIM/MFA/RBAC、Agent Package/CLI/Git、资源级 Grant、灰度/回滚、私有化运维 | 多环境发布、权限矩阵、供应链和升级回滚验收通过 |

优先级由客户允许的数据范围、真实连接器和运行规模校准。未经过 V2-A 门禁的能力只能作为
内部预览或受控试点，不能承诺多租户生产交付。

## 8. 统一专项入口

| 专项 | 产品/进度入口 |
| :--- | :--- |
| 联网获取与 Skill 执行可靠性 | [V2 首批 P0 专项](10-web-and-skill-reliability.md) |
| 超级智能体 RPA | [RPA 产品规划](11-super-agent-rpa.md)、[技术架构](../../tech/agent/SUPER_AGENT_RPA_ARCHITECTURE.md) |
| 平台整体安全 | [V2 安全产品规划](12-platform-security.md)、[整体安全技术架构](../../tech/platform/PLATFORM_SECURITY_ARCHITECTURE.md) |
| Agent 三层基础架构 | [技术方案](../../tech/agent/AGENT_THREE_LAYER_ARCHITECTURE.md)、[验收记录](../../acceptance/AGENT_THREE_LAYER_ACCEPTANCE_2026-09-03.md) |
| Agent 对齐 LangChain 系列 | [长期目标与实施程度](../../progress/AGENT_LANGCHAIN_ALIGNMENT_PROGRESS.md)：架构、行为与稳定性逐批对齐，整体未完成 |
| Agent 高码开发与工具链 | [复用 Harness 的工具链规划](09-agent-code-development.md) |
| 工作流生产化 | [工作流规划](03-workflow-production.md)、[进度台账](../../progress/WORKFLOW_PRODUCTION_PROGRESS.md) |
| 生产运行与治理 | [生产治理](08-production-governance.md) |
| 企业身份与权限 | [用户管理演进](../USER_MANAGEMENT.md)、[进度台账](../../progress/USER_MANAGEMENT_PROGRESS.md) |
| RAG / Graph RAG | [RAG 台账](../../progress/RAG_PROGRESS.md)、[Graph RAG 台账](../../progress/GRAPH_RAG_PROGRESS.md) |
| 动态网页 | [动态页面抓取台账](../../progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md) |
| 会话附件交互 | [拖拽上传与资源浮层优化](13-conversation-attachment-experience.md) |
| Agent 职责模型与验收 | [职责模型与漏斗式验收](14-agent-model-policy-and-acceptance.md)、[技术实现](../../tech/agent/AGENT_TECH_IMPLEMENTATION.md) |

专项文档只维护本领域未完成范围和验收证据；跨模块优先级与最终状态统一进入
[项目总览](../../progress/PROJECT_STATUS.md)。
