# 千智产品方向总纲

> 文档版本 2.0｜适用版本：跨版本｜状态：规范性产品总纲｜更新时间：2026-09-07｜上级入口：[产品文档入口](README.md)

## 1. 产品定位

千智是一套面向个人效率与企业 AI 应用交付的智能体平台。统一超级智能体负责理解需求和组织能力；Agent、Workflow、Knowledge、File、Skill、Tool、Connector 和 Model 是可复用资源；面向企业交付时，AI Application 是最终可发布、可治理、可运维的业务单位。

## 2. 两类使用面

### 产品智能层

个人用户和交付人员从统一超级智能体进入。平台根据任务选择直接回答、工具调用、专业 Agent 或确定性 Workflow，用户不需要理解内部路由。

### 企业应用层

企业普通用户使用已发布、受约束的独立 AI 应用。超级智能体可以辅助构建应用，但不是所有生产应用的强制运行入口。

## 3. 当前版本原则

V2 聚焦“固定底层 Core + 灵活 Profile”：

- Core 统一执行生命周期、模型和工具协议、状态、恢复、审批、事件、Trace 与评测。
- Profile 定义场景身份、指令、能力组合、上下文、记忆、执行策略、权限和验收规则。
- 不同场景复用同一 Core，不为每个行业复制一套 Agent Runtime。
- 稳定、重复、可审计的任务优先固化为 Workflow；模型决策只保留在确有必要的步骤。

具体 V2 范围见[V2 产品规划](v2/README.md)，实现边界见[Agent 总体架构](../tech/agent/AGENT_ARCHITECTURE.md)。

## 4. 企业产品原则

1. 企业交付单位是可版本化的 AI Application，而不是零散 Agent 或 Workflow。
2. 建设控制面与生产运行面逻辑解耦。
3. Agent、Workflow 和 Tool 必须具有受控、可组合的调用协议。
4. 凭据、权限、审批和数据边界必须由平台强制，不能隐藏在 Prompt 中。
5. SaaS、混合部署和私有化尽量共享应用定义与运行协议。
6. 教育是首个重点行业，但底层领域模型保持通用。
7. 生产能力的变更通过候选版本、评测、审核和发布完成，不允许静默自我修改。

## 5. 远期演进：AI OS

AI OS 是 V2 之后的规划设想，不属于 V2 交付或验收。远期可能在统一 Agent、Workflow 和 Tool Runtime 之上扩展 Automation Runtime、Computer Runtime、Managed VM 和 Desktop Edge Runtime，使平台同时连接云、企业系统和个人设备。

该方向只有在 V2 Core/Profile 架构稳定、统一能力协议成熟且出现真实客户需求后才进入正式版本规划。远期描述不得写入 V2 已实现清单，也不得反向扩大 V2 技术范围。

## 6. 产品文档导航

- 当前版本：[V2 产品规划](v2/README.md)
- 历史基线：[V1 产品规划](v1/README.md)
- 模块一一对应：[全量对应矩阵](../TECH_PROGRESS_MAP.md)
- 技术实现：[技术架构入口](../tech/README.md)
- 当前状态：[项目进度总览](../progress/PROJECT_STATUS.md)
