# 千智 V3 技术架构索引

> 文档元数据：文档版本 3.0｜适用产品版本 V3｜状态 当前维护｜更新时间 2026-12-25｜上级入口 [文档总入口](../README.md)

## 当前原则

- 可插拔的薄 Agent/Harness 和确定性 Workflow 共享权限、审批、预算、事件与恢复边界；以业务成果验收而非模型路径固定作为目标。
- 平台代码、数据模型、外部协议和部署独立于文档目录命名。接口 v1 仍为有效版本，旧 V1/V2 产品线不等于接口协议版本。
- 独立 SDK 提供轻量嵌入，平台负责受控执行、任务状态和业务接入；知序、智枢、明鉴各持有相应专业权威记录。

## 按需技术入口

| 范围 | 技术入口 |
| --- | --- |
| Agent/Harness | [Agent 总架构](agent/AGENT_ARCHITECTURE.md)、[Harness 模块](agent/README.md) |
| 固定计划与能力块 | [计划模型](workflow/PLAN_DATA_MODEL.md)、[能力块契约](workflow/CAPABILITY_BLOCK_CONTRACT.md)、[工作流索引](workflow/README.md) |
| 记忆与上下文 | [记忆设计](../prd/v3/01-memory-service-and-context.md)、[知识技术模块](knowledge/README.md) |
| 资产/插件/Skill | [集成索引](integrations/README.md)、[Skills 索引](skills/README.md) |
| 权限、配置、数据、平台 | [平台模块索引](platform/README.md) |
| 前端交互 | [Frontend 索引](frontend/README.md) |

旧技术细节需对照 [代码事实](../CODE_SYNC_BASELINE.md)、[当前验收进度](../progress/PROJECT_STATUS.md) 逐项复核，不自动载入默认上下文。
