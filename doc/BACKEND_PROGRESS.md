# 千智后端开发进度台账

更新时间：2026-06-15  
参考项目：Dify（GitHub）、n8n（GitHub）、Sim（GitHub）  
开发基线：Python 3.12 + FastAPI + SQLAlchemy 2 + PostgreSQL + Redis/Celery

## 状态说明

| 状态 | 含义 |
| :--- | :--- |
| 已完成 | 已实现并可进入日常测试 |
| 部分完成 | 已有可用骨架或原型，还缺生产化能力 |
| 未完成 | 尚未开始 |
| 进行中 | 当前正在开发 |

---

## 一、模块总览

| 模块 | 优先级 | 状态 | Dify/n8n/Sim 对标完成度 |
| :--- | :--- | :--- | :--- |
| 1. FastAPI 基础架构 | P0 | 已完成 | 70% |
| 2. 数据库与 Repository 分层 | P0 | 部分完成 | 55% |
| 3. 模型配置与 Provider | P0 | 已完成 | 60% |
| 4. 工作流定义持久化 | P0 | 已完成 | 70% |
| 5. 工作流执行引擎 | P0 | 部分完成 | 45% |
| 6. 运行记录与调试数据 | P0 | 部分完成 | 50% |
| 7. 节点运行时与 NodeRegistry | P0 | 部分完成 | 45% |
| 8. Copilot 工作流生成 | P0 | 部分完成 | 35% |
| 9. Agent 能力 | P1 | 部分完成 | 20% |
| 10. 插件与工具集成 | P1 | 未完成 | 10% |
| 11. 认证、租户与权限 | P1 | 未完成 | 0% |
| 12. 异步任务与高可用执行 | P0/P1 | 未完成 | 10% |
| 13. 运维、迁移与可观测 | P1 | 部分完成 | 35% |
| 14. API 契约与错误结构 | P0 | 部分完成 | 40% |
| 15. 多轮任务会话 | P0 | 未完成 | 0% |

---

## 二、P0 需求详表（必须完成才能生产化）

### BP-1：FastAPI 基础架构 ✅ 已完成

| 子功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| FastAPI 应用入口 | ✅ 已完成 | Dify API service | `backend/app/main.py` |
| API v1 路由分层 | ✅ 已完成 | Controller 层 | `backend/app/api/v1/*` |
| Service 层 | ✅ 已完成 | Dify service 层 | `backend/app/services/*` |
| Repository 层 | ✅ 已完成 | Repository 模式 | `backend/app/repositories/*` |
| Session Factory | ✅ 已完成 | 请求级 session | `backend/app/db/session_factory.py` |
| 日志系统 | ✅ 已完成 | service/model/db/error 分文件 | `backend/app/libs/logging.py` |
| Next rewrites 接入 | ✅ 已完成 | 前后端分离 | 前端 `/api/v1/*` 转发到 FastAPI |

**剩余工作**：统一异常处理中间件和响应错误结构。

---

### BP-2：数据库与 Repository 分层 🔄 部分完成

| 子功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| ModelConfig ORM | ✅ 已完成 | 配置表 | `models/model_config.py` |
| Workflow ORM | ✅ 已完成 | workflow definition | `models/workflow.py` |
| WorkflowNode / WorkflowEdge ORM | ✅ 已完成 | DAG 节点边 | `models/workflow.py` |
| WorkflowRun / WorkflowStepRun ORM | ✅ 已完成 | execution / node execution | `models/workflow_run.py` |
| Model Repository | ✅ 已完成 | Repository | `repositories/model_repository.py` |
| Workflow Repository | ✅ 已完成 | Repository | `repositories/workflow_repository.py` |
| WorkflowRun Repository | ✅ 已完成 | Repository | `repositories/workflow_run_repository.py` |
| Agent ORM / Repository | ❌ 未完成 | Agent definition | 待开发 |
| Credentials ORM / Repository | ❌ 未完成 | 凭据管理 | 待开发 |
| Alembic migration | 🔄 部分完成 | 版本化迁移 | 已有运行记录迁移，历史表迁移仍不完整 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 补全 Alembic baseline | 未完成 | P0 | workflows/model_configs 等已有表需要正式 migration |
| Agent ORM + Repository | 未完成 | P1 | 替换静态 Agent 定义 |
| Credentials 表 | 未完成 | P1 | 插件和模型密钥不能明文存 workflow config |
| Repository 测试 | 未完成 | P1 | DB 层需要最小集成测试 |

---

### BP-3：模型配置与 Provider ✅ 已完成

| 子功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 模型配置读取 | ✅ 已完成 | Provider settings | DB 优先、文件兜底 |
| 模型配置保存 | ✅ 已完成 | Provider settings | `PUT /api/v1/models/config` |
| 测试连接 | ✅ 已完成 | Provider health check | 走真实后端 provider |
| Mock Provider | ✅ 已完成 | 本地测试 | 无密钥可运行 |
| OpenAI-compatible Provider | ✅ 已完成 | 多模型兼容 | DeepSeek、OpenAI-compatible |
| 模型调用超时 | ✅ 已完成 | 稳定性 | httpx 90s，workflow wait_for 120s |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| Provider 列表 API | 未完成 | P1 | 前端多 Provider 选择器依赖 |
| 默认模型策略 | 未完成 | P1 | 工作流/Agent 默认模型 |
| token/cost 记录 | 未完成 | P1 | 运行记录和计费依赖 |
| 密钥加密 | 未完成 | P1 | API Key 需要加密存储 |

---

### BP-4：工作流定义持久化 ✅ 已完成

| 子功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 工作流列表 | ✅ 已完成 | workflow list | `GET /api/v1/workflows` |
| 工作流详情 | ✅ 已完成 | workflow detail | `GET /api/v1/workflows/{id}` |
| 工作流状态保存 | ✅ 已完成 | save graph | `PUT /api/v1/workflows/{id}/state` |
| 工作流删除 | ✅ 已完成 | delete workflow | `DELETE /api/v1/workflows/{id}` |
| 节点边拆表保存 | ✅ 已完成 | DAG 持久化 | workflows + workflow_nodes + workflow_edges |
| FK 写入顺序修复 | ✅ 已完成 | 数据一致性 | 先 flush nodes 再写 edges |
| 内存 fallback | ✅ 已完成 | 开发兜底 | DB 失败时部分接口兜底 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 工作流版本管理 | 未完成 | P1 | 草稿/发布/历史版本 |
| 文件夹/工作区归属 | 未完成 | P1 | 多工作区后需要 |
| 保存冲突处理 | 未完成 | P1 | 多人或多标签页编辑 |

---

### BP-5：工作流执行引擎 🔄 部分完成

| 子功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 整流执行入口 | ✅ 已完成 | n8n WorkflowExecute | `POST /api/v1/workflows/run` |
| 单节点执行 | ✅ 已完成 | n8n runNode | `nodeId` 目标节点执行 |
| GraphPlanner | ✅ 已完成 | execution planner | 拓扑排序、目标节点依赖收集 |
| 基础 DAG 校验 | ✅ 已完成 | graph validation | 缺节点、重复 ID、孤儿边、环路、自连接、无 handler |
| 端口/入口基础校验 | ✅ 已完成 | edge validation | starter/webhook/end/condition/loop 基础规则 |
| 激活边执行 | ✅ 已完成 | branch execution | 条件分支只运行命中路径 |
| skipped 状态 | ✅ 已完成 | node status | 未命中路径标为 skipped |
| 失败状态聚合 | ✅ 已完成 | run status | 有 failed step 时 run 标 failed |
| 异步执行 | ❌ 未完成 | Dify Celery / n8n queue | 仍是同步请求内执行 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 执行取消 | 未完成 | P0 | 长任务取消 |
| 超时策略 | 未完成 | P0 | 节点级 timeout |
| 重试策略 | 未完成 | P0 | 节点级 retry |
| 幂等键 | 未完成 | P0 | 防止重复点击重复执行 |
| 并发限制 | 未完成 | P0 | 防止单用户/单工作流打爆后端 |
| 动态端口校验 | 未完成 | P1 | classifier、插件自定义输出 |

---

### BP-6：运行记录与调试数据 🔄 部分完成

| 子功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| WorkflowRun ORM | ✅ 已完成 | workflow execution | `models/workflow_run.py` |
| WorkflowStepRun ORM | ✅ 已完成 | node execution | `models/workflow_run.py` |
| Run Repository | ✅ 已完成 | persistence layer | `repositories/workflow_run_repository.py` |
| 执行后写入 run | ✅ 已完成 | execution persistence | `run_workflow()` 完成后写入 |
| 执行后写入 step | ✅ 已完成 | node execution persistence | 每个 step 明细写入 |
| 运行历史查询 API | ✅ 已完成 | run history | `GET /workflows/{id}/runs` |
| step 明细查询 API | ✅ 已完成 | step detail | `GET /workflows/runs/{run_id}/steps` |
| 前端日志绑定 | ❌ 未完成 | terminal panel | 前端待接 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 运行中状态写入 | 未完成 | P0 | 当前主要是完成后写入 |
| 节点耗时 | 未完成 | P0 | step duration 目前未精细记录 |
| 节点输入快照 | 部分完成 | P0 | 现在写入整体 input，待补节点级 inputs |
| error 结构化 | 未完成 | P0 | 需要 errorCode/message/debug |
| token/cost 明细 | 未完成 | P1 | LLM 节点成本统计 |

---

### BP-7：节点运行时与 NodeRegistry 🔄 部分完成

| 子功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| NodeExecutionContext | ✅ 已完成 | Dify runtime state | 节点执行上下文 |
| NodeExecutionResult | ✅ 已完成 | NodeRunResult | 统一 status/output/error/handles |
| NodeHandler 契约 | ✅ 已完成 | n8n node execute | 每类节点独立 execute |
| NodeRegistry | ✅ 已完成 | block/node registry | 后端 handler 注册表 |
| 内置 handler | ✅ 已完成 | built-in nodes | starter/end/condition/llm/template/api 等 |
| 缺 handler 报错 | ✅ 已完成 | validation | 运行前明确失败 |
| 前后端 schema 同步 | ❌ 未完成 | Sim block schema | 后端 registry 还未输出给前端 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| Node schema API | 未完成 | P0 | 前端节点库/配置表单可从后端同步 |
| handler 单元测试 | 未完成 | P0 | 每类节点成功/失败/缺参 |
| 节点输入输出类型 | 未完成 | P0 | inputs/outputs 明确协议 |
| 节点配置校验 | 未完成 | P0 | 后端按 schema 校验 config |

---

### BP-8：Copilot 工作流生成 🔄 部分完成

| 子功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 自然语言生成工作流 | ✅ 已完成 | Sim Copilot 原型 | `POST /api/v1/workflows/generate` |
| LLM 生成 + fallback | ✅ 已完成 | robust fallback | 模型失败时规则兜底 |
| 生成结果入库 | ✅ 已完成 | workflow persistence | 生成后保存 workflow |
| 生成错误处理 | ✅ 已完成 | long request | 120s timeout，前端直连后端 |
| 节点目录 prompt | ✅ 已完成 | node catalog | 当前仍是 prompt 字符串 |
| edit_workflow 工具 | ❌ 未完成 | Sim edit_workflow | 增量编辑待做 |
| Copilot 会话 | ❌ 未完成 | chats/checkpoints | 待入库 |
| “新对话”会话 API | ❌ 未完成 | Dify/Sim chat API | 支持工作台顶部新对话入口，创建任务会话并保存多轮消息 |
| 会话上下文绑定 | ❌ 未完成 | conversation context | 会话需绑定当前工作流、用户指令、工具调用和变更确认结果 |
| SSE stream | ❌ 未完成 | stream events | 待做 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| NodeRegistry 生成 LLM schema | 未完成 | P0 | 替换硬编码 NODE_CATALOG |
| edit_workflow 协议 | 未完成 | P0 | add/edit/delete/insert 节点和边 |
| 变更预览/确认 | 未完成 | P0 | 危险操作确认 |
| Copilot 消息持久化 | 未完成 | P1 | chats/checkpoints |
| “新对话”会话/消息模型 | 未完成 | P0 | conversations/messages 表或等价模型，支持多轮任务会话 |
| 会话上下文与工作流变更记录 | 未完成 | P0 | 记录当前 workflowId、工具调用、建议变更、用户确认/拒绝结果 |

---

## 三、P1 需求概表（体验增强/生产化）

| 编号 | 功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- | :--- |
| BP-9 | Agent ORM 与运行历史 | 部分完成 | Dify app/service | 当前 Agent 仍偏静态 |
| BP-10 | 插件与工具集成 | 未完成 | n8n nodes / Sim tools | HTTP、企业微信、邮件、MCP |
| BP-11 | Credentials 管理 | 未完成 | n8n credentials | 密钥加密和授权 |
| BP-12 | 用户认证与租户 | 未完成 | Dify tenant/workspace | 登录、workspace、权限 |
| BP-13 | Celery 异步执行 | 未完成 | Dify task queue | 长任务 worker 化 |
| BP-14 | SSE/轮询状态推送 | 未完成 | streaming events | 前端运行态依赖 |
| BP-15 | API 契约统一 | 部分完成 | typed API | camelCase、错误结构 |
| BP-16 | Alembic 完整迁移 | 部分完成 | migration | 需要 baseline |
| BP-17 | 多轮任务会话 | 未完成 | Dify/Sim conversation | “新对话”入口依赖会话、消息、上下文和工作流变更确认 API |

---

## 四、后端文件映射

### API 层

| 文件 | 状态 | 职责 |
| :--- | :--- | :--- |
| `backend/app/api/v1/workflow.py` | ✅ 已完成 | 工作流列表、详情、生成、保存、运行、运行历史 |
| `backend/app/api/v1/model.py` | ✅ 已完成 | 模型配置读取、保存、测试连接 |
| `backend/app/api/v1/agent.py` | 🔄 部分完成 | Agent 列表和运行原型 |
| `backend/app/api/v1/run.py` | 🔄 部分完成 | 运行相关旧接口/预留 |

### Service 层

| 文件 | 状态 | 职责 |
| :--- | :--- | :--- |
| `backend/app/services/workflow_service.py` | 🔄 部分完成 | 工作流生成、执行、保存、运行历史 |
| `backend/app/services/model_service.py` | ✅ 已完成 | 模型配置与测试连接 |
| `backend/app/services/agent_service.py` | 🔄 部分完成 | Agent 原型服务 |

### Core 层

| 文件/目录 | 状态 | 职责 |
| :--- | :--- | :--- |
| `backend/app/core/model/*` | ✅ 已完成 | Mock/OpenAI-compatible Provider |
| `backend/app/core/nodes/base.py` | ✅ 已完成 | NodeExecutionContext/Result/Handler |
| `backend/app/core/nodes/registry.py` | ✅ 已完成 | NodeRegistry |
| `backend/app/core/nodes/handlers.py` | 🔄 部分完成 | 内置节点 handler |
| `backend/app/core/workflow/planner.py` | 🔄 部分完成 | DAG 校验和执行计划 |

### Model / Repository 层

| 文件 | 状态 | 职责 |
| :--- | :--- | :--- |
| `backend/app/models/model_config.py` | ✅ 已完成 | 模型配置 ORM |
| `backend/app/models/workflow.py` | ✅ 已完成 | workflow/node/edge ORM |
| `backend/app/models/workflow_run.py` | ✅ 已完成 | run/step_run ORM |
| `backend/app/repositories/model_repository.py` | ✅ 已完成 | 模型配置仓储 |
| `backend/app/repositories/workflow_repository.py` | ✅ 已完成 | 工作流定义仓储 |
| `backend/app/repositories/workflow_run_repository.py` | ✅ 已完成 | 工作流运行记录仓储 |

### DB / 运维

| 文件 | 状态 | 职责 |
| :--- | :--- | :--- |
| `backend/sql/init.sql` | 🔄 部分完成 | 本地初始化 SQL |
| `backend/migrations/env.py` | 🔄 部分完成 | Alembic 环境 |
| `backend/migrations/versions/20260612_0001_workflow_run_records.py` | ✅ 已完成 | 运行记录迁移 |
| `docker/docker-compose.yaml` | 🔄 部分完成 | 本地/部署服务编排 |
| `dev.ps1`, `dev-stop.ps1` | ✅ 已完成 | 本地一键启停 |

---

## 五、开发优先级排序

### 当前下一个小目标：BP-6 运行记录联调数据补齐（0.5-1 天）

目标：让前端日志面板可以直接读取真实运行记录，不再依赖静态数据。

范围控制：

- 不做 Celery。
- 不做 SSE。
- 不做复杂实时状态。
- 不改前端 UI。
- 只把后端 run/step 数据结构补到前端好接。

交付项：

| 子任务 | 优先级 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| step 输入输出结构化 | P0 | 待做 | `workflow_step_runs.data` 中明确保存 `inputs/outputs/error/selectedHandles` |
| step duration 记录 | P0 | 待做 | 每个节点执行前后计算耗时，写入 step 明细 |
| run history 响应整理 | P0 | 待做 | `/workflows/{id}/runs` 返回前端列表需要的轻量字段 |
| run detail 响应整理 | P0 | 待做 | `/workflows/runs/{run_id}/steps` 返回完整 step 详情 |
| 轮询状态字段预留 | P0 | 待做 | 响应中保留 `status/currentStep/progress`，先不做实时推送 |
| 自测 | P0 | 待做 | 内存执行自测 + FastAPI 导入检查 + 前端 type-check |

验收标准：

- 前端只调用 `GET /api/v1/workflows/{workflowId}/runs` 就能渲染运行列表。
- 前端只调用 `GET /api/v1/workflows/runs/{runId}/steps` 就能渲染节点输入、输出、错误、耗时。
- 运行成功、失败、跳过节点都有明确状态。
- 当前同步执行模式不变，不引入 worker。

### 第一批：运行记录前端联调支持（1 天）

1. **BP-6 前端日志绑定支持** — 后端 API 已有，前端接入即可
2. **BP-6 节点级输入输出补精细字段** — step inputs/outputs/error 结构更完整
3. **BP-14 运行状态轮询协议** — 先轮询，后 SSE

### 第二批：P0 节点真实执行（2-3 天）

4. **BP-7 handler 测试** — 为真实执行铺底
5. **BP-5 HTTP/API 真实执行** — method/url/headers/body/timeout/error
6. **BP-5 LLM 节点协议补齐** — token、cost、model override
7. **BP-5 Webhook/Start 输入协议** — 外部输入标准化

### 第三批：高可用执行（3-5 天）

8. **BP-13 Celery worker** — 长任务异步化
9. **BP-5 cancel/timeout/retry/idempotency** — 生产化执行控制
10. **BP-14 SSE/轮询事件** — 前端运行态实时更新

### 第四批：Copilot 增量编辑（3-4 天）

11. **BP-8 NodeRegistry -> LLM schema** — 自动生成可用节点 schema
12. **BP-8 edit_workflow 工具** — add/edit/delete/insert
13. **BP-8 Copilot 会话与 checkpoint** — 支持回滚和历史
14. **BP-17 多轮任务会话 API** — 支持工作台顶部“新对话”的会话创建、消息追加、上下文绑定和变更确认

---

## 六、Dify/n8n/Sim 对标差距分析

| 维度 | 参考项目做法 | 千智当前 | 差距 |
| :--- | :--- | :--- | :--- |
| 执行器 | Dify GraphRuntimeState / n8n WorkflowExecute | 已有 GraphPlanner + handler | 缺异步、恢复、取消、重试 |
| 节点契约 | n8n INodeType.execute / Dify Node._run | 已有 NodeHandler | 缺输入输出 schema 和系统测试 |
| 运行记录 | Dify workflow/node execution persistence | 已写 run/step | 缺运行中事件和前端绑定 |
| 节点定义源 | Sim block registry | 前后端各自定义 | 需要统一 NodeRegistry/schema |
| 工具集成 | n8n 大量 nodes / Sim tools | 只有模拟 handler | 真实工具和 credentials 待补 |
| Copilot | Sim edit_workflow + stream | 一次性生成 JSON | 缺增量编辑、SSE、checkpoint |
| 高可用 | Dify Celery / n8n queue mode | 同步执行 | 需要 worker 和队列 |
| 认证租户 | Dify workspace/tenant | 无 | 登录和隔离未开始 |

---

## 七、技术债

| 项目 | 严重度 | 说明 |
| :--- | :--- | :--- |
| `workflow_service.py` 仍偏大 | 高 | 生成、保存、执行、查询仍在一个 service，需要继续拆 service |
| Alembic baseline 不完整 | 高 | 只有运行记录迁移，已有核心表还缺迁移历史 |
| 错误结构未统一 | 高 | 目前很多接口直接抛异常或返回 `{error}` |
| 节点 handler 测试缺失 | 高 | 新增节点无法自动保证执行正确 |
| 真实工具执行不足 | 高 | HTTP/API/通知/插件多为模拟 |
| 密钥未加密 | 高 | 凭据体系未建立 |
| 同步执行不可高可用 | 高 | 长任务会占用请求，缺取消/重试/恢复 |
| 前后端节点 schema 未统一 | 中 | 节点库和后端 handler 存在漂移风险 |
| Repository 集成测试缺失 | 中 | DB 写入可靠性依赖手测 |
| API 文档缺少业务示例 | 低 | OpenAPI 有基础 schema，缺真实业务样例 |

---

## FP-20：插件/Skills/MCP 管理（节点库后端）

### 数据模型

| 表 | 字段 | 说明 |
| :--- | :--- | :--- |
| `plugins` | id, name, type, config, user_id, created_at | 用户自定义插件 |
| `skills` | id, name, description, handler, params_schema | 预置技能（只读） |
| `mcp_tools` | id, name, server, description, input_schema | MCP 工具注册（动态发现） |

### API 接口

| 接口 | 方法 | 说明 |
| :--- | :--- | :--- |
| `/api/v1/plugins` | GET | 获取插件列表（默认 + 用户自定义） |
| `/api/v1/plugins` | POST | 注册新插件 |
| `/api/v1/plugins/{id}` | DELETE | 删除用户自定义插件 |
| `/api/v1/plugins/import` | POST | 导入插件配置文件 |
| `/api/v1/skills` | GET | 获取预置技能列表 |
| `/api/v1/mcp/tools` | GET | 发现可用 MCP 工具 |
| `/api/v1/mcp/tools/{id}/call` | POST | 调用 MCP 工具 |

### 实现文件

| 文件 | 说明 |
| :--- | :--- |
| `models/plugin.py` | Plugin ORM 模型 |
| `models/skill.py` | Skill ORM 模型（预置数据） |
| `repositories/plugin_repo.py` | 插件 CRUD Repository |
| `routers/plugins.py` | 插件 API 路由 |
| `routers/skills.py` | 技能 API 路由 |
| `routers/mcp.py` | MCP 工具 API 路由 |
| `services/mcp_client.py` | MCP 协议客户端 |

---

## 本轮进度记录

### 已完成

- 运行记录接口继续补齐到结构化数据，`run` / `step` 返回里已经带上 `inputs`、`outputs`、`error`、`durationMs`、`currentStep`、`progress`。
- `WorkflowRun` 和 `WorkflowStepRun` 模型已按当前本地库做兼容调整，避免旧表结构导致写入失败。
- `workflow_step_runs` 在仓储层增加了本地开发环境兼容建表逻辑，减少“代码改了但库没迁移”带来的阻塞。
- 运行历史查询 API 和步骤详情 API 已经保留，后端链路是通的。

### 已验证

- `pnpm --filter @qianzhi/web type-check` 通过。
- FastAPI 相关导入检查通过。
- 后端 `run_workflow()` 的结构化返回字段检查通过。

### 仍需验证

- 浏览器里真正点一次“运行流程”，确认运行记录已经能稳定落库。
- `GET /api/v1/workflows/{workflow_id}/runs` 是否能稳定回填前端日志面板。
- `GET /api/v1/workflows/runs/{run_id}/steps` 是否能把单次运行的 step 明细完整渲染出来。

### 下一步小目标

先把“运行一次工作流 -> 后端落库 -> 前端读取历史记录”重新闭环跑通，再继续推进 P0 节点真实执行和高可用队列化。

---

## 2026-06-15 验证记录

### 已完成

- 补强 `WorkflowRunRepository` 的本地开发兼容初始化：现在会确保 `workflow_runs`、`workflow_step_runs` 两张表和关键字段存在。
- 清理 `backend/app/core/nodes/base.py` 的乱码注释，保留 `NodeExecutionResult.inputs/outputs/error` 结构化输出。
- 真实调用 `POST /api/v1/workflows/run` 跑通工作流 `wf_1781243075156`，生成 runId `wfr_1781490656567`。
- 真实查询 `GET /api/v1/workflows/wf_1781243075156/runs?limit=5`，确认 run 已落库且能返回 `currentStep/progress/steps`。
- 真实查询 `GET /api/v1/workflows/runs/wfr_1781490656567/steps`，确认 step 明细能返回 `inputs/outputs/error/durationMs/data`。

### 已验证

- `pnpm --filter @qianzhi/web type-check` 通过。
- FastAPI workflow/run 相关导入检查通过。
- 后端内存执行自测通过：`STRUCTURED_WORKFLOW_RUN_SELFTEST_OK`。
- FastAPI 直连 API 验证通过。
- Next rewrite 代理 API 验证通过：`http://localhost:3000/api/v1/workflows/{workflowId}/runs` 能返回同一条运行记录。

### 仍需关注

- 当前 PowerShell 输出中文存在显示层 mojibake，但接口链路和 JSON 字段完整；后续需要单独排查终端编码或历史库中已有中文数据的编码来源。
- 浏览器自动化工具当前不可用，报错为 Node REPL 内部资源路径缺失；本次以前后端 HTTP 验证作为准入验证。

### 下一步小目标

运行记录闭环已经跑通。下一步可以进入 P0 节点真实执行补强：优先补 HTTP/API 节点真实请求、节点级错误结构、timeout/retry 配置。
## 2026-06-15 闹钟工作流执行错误修复

### 已完成
- 定位闹钟提醒工作流 `wf_1781494565442` 执行失败原因：条件分支节点的下游连线缺少 `sourceHandle`，后端 GraphPlanner 校验失败。
- 生成工作流保存前增加规范化：节点/连线 id 加工作流前缀，降低不同工作流之间节点 id 冲突风险。
- 生成工作流保存前自动补齐条件/循环/迭代节点缺失的默认出口：`condition=true/false`，`loop=item/done`，`iteration=item/done`。
- 执行已有旧工作流前增加轻量修复：如果历史数据里的分支连线缺少 `sourceHandle`，运行前自动补齐，避免旧画布直接失败。
- `/api/v1/workflows/run` 对工作流校验错误返回 400 和用户可读 `detail`，不再直接抛 FastAPI 默认 500。

### 已验证
- 后端虚拟环境导入检查通过：`BACKEND_IMPORT_OK`。
- 真实重跑闹钟工作流 `wf_1781494565442` 成功，生成 runId `wfr_1781495425063`，状态 `succeeded`。
- `GET /api/v1/workflows/wf_1781494565442/runs?limit=5` 返回 200。

### 后续待优化
- 继续统一 API 错误结构，建议固定为 `{errorCode, message, suggestion, details}`。
- 继续补前端节点级错误定位：错误提示里能直接跳到问题节点/问题连线。
- 分支端口自动修复当前是兜底策略，后续仍要从生成提示词和前端连线交互上保证 `sourceHandle` 正确生成。
## 2026-06-15 新增需求：工作流级 Copilot 会话与生成兜底

### 当前判断
- 后端已有 `/api/v1/workflows/generate`，并有 LLM 生成 + 规则 fallback 原型。
- 后端已有“多轮任务会话 / Copilot 会话持久化”条目，但尚未落到 workflowId 级隔离、上下文压缩、长期记忆和 checkpoint。
- 生成可用性兜底已经部分开始：已有规则 fallback、分支端口修复、运行前轻量修复；还缺完整的生成后验证、自动修复报告和不可修复时模板兜底。

### 新增排期
| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| conversations 表/模型 | 未完成 | P0 | 绑定 workflowId、workspaceId、userId、title、summary、memory |
| conversation_messages 表/模型 | 未完成 | P0 | 保存 role、content、tool_calls、workflow_diff、created_at |
| 工作流级会话 API | 未完成 | P0 | list/create/get/add_message，必须按 workflowId 隔离 |
| 上下文压缩 | 未完成 | P1 | 长对话压缩为 summary，生成/编辑时带 summary + 最近消息 |
| 工作流记忆 | 未完成 | P1 | 保存业务目标、偏好、限制条件、用户确认过的决策 |
| checkpoint/变更确认记录 | 未完成 | P1 | 保存每次 AI 建议变更、用户确认/拒绝、应用结果 |
| edit_workflow 工具协议 | 未完成 | P0 | 对标 Sim：add/edit/delete/insert 节点和边，不直接整流覆盖 |
| 生成后完整校验 | 部分完成 | P0 | 校验节点类型、必填配置、边端口、入口/出口、DB 字段长度 |
| 自动修复与模板 fallback | 部分完成 | P0 | 可修复则修复，不可修复则返回可运行模板工作流 |

### 后续验收标准
- 同一用户切换工作流时，会话上下文互不污染。
- AI 多轮编辑能基于当前工作流历史、摘要和记忆继续。
- 模型返回坏 JSON、超长 id、缺 sourceHandle、节点类型不支持时，不会直接生成不可运行工作流。
- 生成失败时接口返回明确错误和 fallback 结果，前端可继续操作。

---

## 2026-06-15 BP-5 节点级 timeout 小模块

### 已完成
- 在 `run_workflow()` 的节点执行公共层接入 `asyncio.wait_for`，所有通过 NodeRegistry handler 执行的节点默认继承超时保护。
- 支持从节点 `config.timeoutSeconds`、`config.timeout`、`config.timeoutSec` 或节点根字段 `timeoutSeconds` 读取超时配置。
- 默认超时 30 秒，最小 1 秒，最大 180 秒，避免误填 0 或超大值导致执行器不可控。
- 节点超时时返回结构化失败结果：`status=failed`、`error`、`inputs.timeoutSeconds`、`outputs.timeout=true`、`durationMs`，前端日志可以展示用户可理解的失败原因。

### 已验证
- FastAPI/workflow service 导入检查通过。
- 后端内存执行自测通过：构造慢节点，配置 `timeoutSeconds=1`，确认运行结果为 `failed`，step 带 `outputs.timeout=true`、`inputs.timeoutSeconds=1`、`durationMs≈1s`。
- 未改动当前已有前端未提交文件。

### 后续未完成
- 节点级 retry 策略仍未做。
- 执行取消、幂等键、并发限制仍未做。
- 异步 worker/队列化仍未做，长任务高可用还需要 BP-13/BP-14 继续推进。

---

## 2026-06-15 BP-5 节点级 retry 小模块

### 已完成
- 在 `run_workflow()` 的节点执行公共层接入 retry，所有通过 NodeRegistry handler 执行的节点可按配置重试。
- 支持从节点 `config.retryCount`、`config.maxRetries`、`config.retries` 或节点根字段 `retryCount` 读取重试次数。
- 支持 `config.retryDelayMs`、`config.retryDelay` 或节点根字段 `retryDelayMs` 配置重试间隔。
- 默认不重试；最大重试 3 次，最大间隔 5000ms，避免错误配置导致请求被长时间占用。
- retry 覆盖三类失败：节点返回 `status=failed`、节点执行超时、handler 抛异常。
- 执行结果写入 `inputs/outputs.attempts`、`maxAttempts`、`retried`，方便前端日志展示“第几次成功/失败”。

### 已验证
- 后端内存执行自测通过：构造前两次失败、第三次成功的节点，配置 `retryCount=2`，确认 workflow 最终 `succeeded`，step 带 `attempts=3`、`retried=true`。

### 后续未完成
- retry 目前仍是同步请求内等待，不具备 worker 级恢复能力。
- 还没有按错误类型配置 retry 策略，例如仅超时重试、仅 5xx 重试。
- 执行取消、幂等键、并发限制仍未做。

---

## 2026-06-15 BP-5 运行请求幂等键小模块

### 已完成
- `POST /api/v1/workflows/run` 请求体新增 `idempotencyKey`，前端可在用户点击“运行流程”时传入一次性 key。
- 后端按 `workflowId + input + targetNodeId + idempotencyKey` 生成缓存键，避免不同输入或单节点执行互相污染。
- `run_workflow()` 外层新增短 TTL 内存幂等缓存，TTL 300 秒。
- 首次请求正常执行并返回 `idempotentReplay=false`；重复请求直接返回第一次结果并标记 `idempotentReplay=true`。
- 支持 in-flight 等待：如果同一个幂等请求正在执行，后续请求等待第一次执行结果，不重复跑节点。

### 已验证
- 后端导入检查通过。
- 后端内存执行自测通过：使用同一个 `idempotencyKey` 连续执行两次，确认 handler 只调用一次，第二次结果为 `idempotentReplay=true`。

### 后续未完成
- 当前幂等缓存仍是单进程内存，生产环境需要迁移到 Redis 或数据库。
- 还没有给前端运行按钮自动生成并传递 `idempotencyKey`。
- 执行取消、并发限制仍未做。

---

## 2026-06-15 BP-5 工作流并发限制小模块

### 已完成
- 在后端执行入口增加单进程工作流级并发限制，默认同一个 `workflowId` 同时最多 2 个真实执行。
- 幂等缓存命中的重复请求不占用新的执行名额，只有实际执行会进入计数器。
- 执行完成、失败或抛异常都会释放运行名额，避免计数卡死。
- 新增 `WorkflowConcurrencyLimitError`，API 层捕获后返回 HTTP 429，前端可以给出“当前运行过多，请稍后再试”的提示。

### 已验证
- 后端导入检查通过。
- 后端内存并发自测通过：同一个测试工作流同时发起 3 次运行，前 2 次进入执行，第 3 次触发 `WorkflowConcurrencyLimitError`。

### 后续未完成
- 当前并发限制仍是单进程内存，生产环境需要迁移到 Redis、数据库锁或队列系统。
- 还没有按用户、租户、节点类型设置更细粒度并发限制。
- 执行取消仍未做。
