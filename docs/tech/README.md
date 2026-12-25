# 千智技术架构总入口

> 文档版本 3.0｜适用版本：V2｜状态：规范性技术入口｜更新时间：2026-09-07｜上级入口：[文档总入口](../README.md)

本页定义 V2 技术架构的共同边界并导航到各模块唯一主架构。产品范围见[产品文档入口](../prd/README.md)，实现状态见[项目进度总览](../progress/PROJECT_STATUS.md)。

## 1. V2 总体技术原则

1. Agent 采用固定 Core 与灵活 Profile；场景扩展不能复制 Runtime。
2. Harness → Framework → Runtime 是 Agent Core 内部职责分层，不是三套生产执行引擎。
3. Profile 负责声明能力组合，Runtime 负责强制执行权限、审批、状态和生命周期。
4. Direct、ReAct、Plan-and-Execute 和 Workflow 共享工具协议、状态、事件、Trace 和错误语义。
5. Workflow 承担确定性执行；Agent 承担理解、动态决策和异常恢复。
6. Tool、Skill、MCP、Connector 和 Workflow-as-Tool 通过统一注册与授权边界暴露。
7. AI OS、Managed VM、Desktop Edge Runtime 和通用 Computer Runtime 不属于 V2 技术范围。

## 2. 总体结构

```text
Product Surface / API / Workflow Node
                 │
          Agent Definition
                 │
              Profile
                 │ 组装
              Harness
                 │
             Framework
                 │
        Stable Agent Runtime
        ├── direct / react / plan-and-execute
        ├── model / tool / subagent
        ├── state / checkpoint / resume
        ├── permission / approval
        └── event / trace / evaluation
                 │
        Capability Registries
        ├── Tool / MCP / Connector
        ├── Skill
        ├── Workflow-as-Tool
        ├── Knowledge / File
        └── Browser RPA
```

## 3. 大模块与唯一主架构

| 大模块 | 唯一主架构 | 主文件负责 | 细节文件入口 |
| :--- | :--- | :--- | :--- |
| Agent Core 与 Profile | [Agent 总体架构](agent/AGENT_ARCHITECTURE.md) | 固定 Core、Profile、执行模式、治理不变量 | [Agent 模块索引](agent/README.md) |
| Workflow | [工作流执行引擎](workflow/WORKFLOW_EXECUTION_ENGINE.md) | DAG、状态机、节点执行和恢复 | [Workflow 模块索引](workflow/README.md) |
| Knowledge | [RAG 技术实现](knowledge/RAG_TECH_IMPLEMENTATION.md) | 摄取、索引、检索、引用和数据边界 | [Knowledge 模块索引](knowledge/README.md) |
| Integrations | [插件与集成架构](integrations/PLUGIN_INTEGRATION_ARCHITECTURE.md) | Tool、MCP、Connector 的统一注册与治理 | [Integrations 模块索引](integrations/README.md) |
| Skills | [Skill Runner](skills/SKILL_RUNNER_ARCHITECTURE.md) | Skill 发现、隔离执行和产物 | [Skills 模块索引](skills/README.md) |
| Platform | [后端架构](platform/backend-architecture.md) | API、服务、数据和基础设施边界 | [Platform 模块索引](platform/README.md) |
| Frontend | [前端架构](frontend/FRONTEND_ARCHITECTURE.md) | 前端分层、状态、API 和交互边界 | [Frontend 模块索引](frontend/README.md) |

## 4. 细节文档分类

- **主架构**：定义模块总边界和长期稳定契约，每个大模块只有一篇。
- **专项规范**：描述主架构中的一个接口、子系统或安全边界，不重复模块总览。
- **实现说明**：映射当前代码、兼容层和迁移，不重新定义架构。
- **参考比较**：记录外部方案和取舍，不可作为已实现事实。
- **验收记录**：保存某次测试证据，不承担持续设计职责。

## 5. 变更控制

改变 Core/Profile 边界、执行语义、工具授权、状态恢复、审批顺序或模块所有权属于架构变更，必须同步更新：对应产品主文件、技术主架构、[全量对应矩阵](../TECH_PROGRESS_MAP.md)、代码事实基线、状态台账和回归测试。

完整产品—技术—状态关系见[全量对应矩阵](../TECH_PROGRESS_MAP.md)。
