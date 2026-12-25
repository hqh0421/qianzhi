# 千智 V3 代码事实基线

> 文档元数据：文档版本 3.0｜适用产品版本 V3｜状态 当前维护｜更新时间 2026-12-25｜上级入口 [文档总入口](README.md)

本页核查 V3 提交 `53684c8f77e052bc5c8016a830b4e3a94a930b6f` 的代码目录与公开 README；本次文档整理没有执行平台完整回归或部署。以下是代码位置与可验证入口，不是生产验收声明。

| 领域 | 仓库实际入口 | 证据边界 |
| --- | --- | --- |
| Agent 内核 | `backend/app/core/agent/engine/{loop,checkpoint,hooks,model,streaming,suspend}.py`、`backend/app/core/agent/harness/` | 代码存在；独立恢复、负载和真实模型行为需对应实测 |
| 计划、触发、运行与审批 | `backend/app/api/v1/{agent_plans,agent_trigger,agent_session}.py`、`backend/app/models/{agent_plan,agent_runtime_state,agent_run_event}.py` | API 路径 v1 保持原义 |
| Workflow | `backend/app/api/v1/workflow*.py`、`backend/app/models/workflow_run_queue.py` | 与 Agent 轨道共存，具体重放及并发需验收 |
| 工具及资产 | `backend/app/services/{agent_mcp_server,workspace_mcp_service,builtin_mcp_catalog_service}.py` | 可见接入实现不代表真实供应链/租户已全覆盖 |
| 企业上下文 | `backend/app/services/knowledge_service.py`、`backend/app/api/v1/knowledge.py` | 既有知识能力与知序长期记忆分工，专项以 [记忆设计](prd/v3/01-memory-service-and-context.md) 为准 |
| 计量、治理与结果 | `backend/app/api/v1/{billing,model_gateway,harness_rsi}.py`、`backend/app/models/business_delivery_receipt.py` | 代码存在，不代表真实收费/上线/安全评测已通过 |
| 交付 | `frontend/`、`docker/`、`scripts/` | 仓库实际目录；部署参数以当前配置和私密运行环境为准，不写入公开文档 |

独立嵌入式 Harness 已从平台仓库拆分：提交 `dfeddf41` 移除平台内嵌包并链接独立 SDK，SDK 源码和发布版本以其独立仓库为准；不可将旧平台内嵌测试等同当前平台验收。平台原远端 HTTP SDK 与嵌入式埋点/执行 SDK 也不能混为一谈。

需求和设计见 [产品总纲](prd/PRODUCT_DIRECTION.md)，验收见 [进度](progress/PROJECT_STATUS.md)。旧验收完整记录可通过 [历史导航](HISTORY.md) 追溯，禁止直接继承旧测试数字。
