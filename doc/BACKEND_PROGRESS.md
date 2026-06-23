# 千智后端开发进度台账

更新时间：2026-06-21
参考项目：Dify（GitHub）、n8n（GitHub）、Sim（GitHub）  
开发基线：Python 3.12 + FastAPI + SQLAlchemy 2 + PostgreSQL + Redis/Celery

---

## 2026-06-21：Copilot 动态化收口 + Sim 架构对齐第一轮完成

| 项目 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 原路径收口 | ✅ 已完成 | P0 | Copilot active 路径统一保留在 `backend/app/services/copilot_service.py`，移除临时分叉实现 |
| 静态 Prompt 清理 | ✅ 已完成 | P0 | 删除原先 `COPILOT_SYSTEM_PROMPT` 静态大段文本和基于关键词的静态 fallback 规划逻辑 |
| 动态 Tool Catalog | ✅ 已完成 | P0 | 运行时从 `AgentToolRegistry` 生成工具目录、参数摘要和提示上下文 |
| 动态 Node Catalog | ✅ 已完成 | P0 | 运行时从 `list_node_definitions()` 生成节点类型、输入输出、配置字段描述 |
| 动态 Workflow Snapshot | ✅ 已完成 | P0 | 当前工作流完整快照（nodes/edges/config/sourceHandle）注入 Copilot user message |
| 运行入口查询工具 | ✅ 已完成 | P0 | 新增 `get_workflow_run_options`，让 Copilot 先读开始节点 / Webhook 的真实输入结构 |
| 上游引用查询工具 | ✅ 已完成 | P0 | 新增 `get_node_upstream_references`，让 Copilot 先读上游可引用输出，避免乱写变量 |
| 主路径连通性校验 | ✅ 已完成 | P0 | `GraphPlanner` 增加 reachable / dead-end / orphan-end 校验，结束节点未接入会直接失败 |
| 运维日志补齐 | ✅ 已完成 | P0 | 记录 promptMeta、contextMeta、workflow snapshot 预览、runtime 响应摘要、workflowDiff |
| 内置 Tool Catalog 对齐 Sim | ✅ 已完成 | P0 | 新增 `tool_descriptions.py`、`tool_catalog.py`，内置工具统一经 exposed catalog 输出给 API / runtime / copilot |
| 内置 Node Catalog 对齐 Sim | ✅ 已完成 | P0 | 新增 `node_catalog.py`，内置节点统一经 exposed catalog 输出给 API / copilot |

### 本轮结论

- Copilot active 路径已经不再依赖静态 prompt 常量，新增节点和工具不需要再同步改一份大段文案。
- 当前仍未完全对齐 sim：tool catalog 和 node catalog 已独立，但 trace、用户/环境上下文和确认流还没完全补齐。
- 第二轮重点应转向"架构对齐"，继续把 catalog/context/logging 从 service 内拆开，而不是继续堆提示词。

---

## 2026-06-21：edit_workflow 单工具架构对齐 Sim + LLM 防御层

### 背景

原先 Copilot 有 11 个独立编辑工具（add_node/insert_node_before_end/update_node_config/rename_node/delete_node/connect_nodes/disconnect_nodes/move_node/duplicate_node/batch_update_config/validate_workflow），LLM 需要在多步对话中选择正确工具并拼装参数，mimo-v2.5 模型经常选错工具或参数格式不对。

对齐 Sim 的 `edit_workflow` 单工具 batch operations 架构：一个工具接收 `operations` 数组，按 delete → add → edit 排序执行，支持 deferred connections 和 pending connections。

### 已完成

| 项目 | 状态 | 说明 |
| :--- | :--- | :--- |
| 统一 edit_workflow 工具 | ✅ 已完成 | 替代原 11 个独立工具，单工具 batch operations 模式 |
| operations 排序 | ✅ 已完成 | delete → add → edit，对齐 Sim engine.ts |
| Deferred connections | ✅ 已完成 | 前向引用延迟到所有节点创建后处理 |
| Pending connections | ✅ 已完成 | 跨 batch 引用写入 block.data.pendingConnections |
| ID 归一化 | ✅ 已完成 | normalizeBlockIdsInOperations 对齐 Sim |
| Handle 归一化 | ✅ 已完成 | success → source 对齐 Sim |
| Edge 校验 | ✅ 已完成 | createValidatedEdge 对齐 Sim |
| DAG 校验 | ✅ 已完成 | GraphPlanner.build_plan 对齐 Sim |
| Lint 报告 | ✅ 已完成 | orphan/dead-end/dangling 校验对齐 Sim |
| Skipped items | ✅ 已完成 | logSkippedItem + DEFERRED_SKIPPED_ITEM_TYPES 对齐 Sim |
| 扁平 schema | ✅ 已完成 | EDIT_WORKFLOW_FLAT_SCHEMA（无 $defs/$ref），LLM 友好 |
| tool_choice: required | ✅ 已完成 | 强制模型必须调用工具，不输出解释文本 |
| System prompt 精简 | ✅ 已完成 | 4672 → 1987 字符，node catalog 只列类型名 |
| LLM 参数 coerce | ✅ 已完成 | _coerce_operations 解析 JSON 字符串/camelCase/非标格式 |
| model_validator 防御 | ✅ 已完成 | pydantic 校验前自动修复 LLM 输出格式 |
| ON CONFLICT DO NOTHING | ✅ 已完成 | 修复 asyncpg DELETE+INSERT 同事务可见性问题 |
| 超时调整 | ✅ 已完成 | httpx 120s → 300s，适配工具调用+复杂 schema |
| agent_handler 循环导入修复 | ✅ 已完成 | AgentRuntime 改为 TYPE_CHECKING + 延迟导入 |

### 与 Sim 的对齐差距（已对齐 16 维度）

| 维度 | Sim | 千智 | 状态 |
| :--- | :--- | :--- | :--- |
| 工具架构 | 单一 edit_workflow | 单一 edit_workflow | ✅ |
| Schema | 扁平 operation_type/block_id/params | 一致 | ✅ |
| 操作排序 | delete → extract → add → insert → edit | delete → add → edit | ✅ |
| Deferred connections | 延迟到所有节点创建后处理 | 一致 | ✅ |
| Pending connections | block.data.pendingConnections | 一致 | ✅ |
| ID 归一化 | normalizeBlockIdsInOperations | 一致 | ✅ |
| Handle 归一化 | normalizeHandle (success→source) | 一致 | ✅ |
| Edge 校验 | createValidatedEdge | 一致 | ✅ |
| Block 创建 | createBlockFromParams | _create_block_from_params | ✅ |
| DAG 校验 | validateWorkflowState | GraphPlanner.build_plan | ✅ |
| Lint | lintEditedWorkflowState | _lint_workflow | ✅ |
| Skipped items | logSkippedItem + DEFERRED_SKIPPED_ITEM_TYPES | 一致 | ✅ |
| Return value | lintMessage/inputValidationErrors/skippedItems/deferredMessage | 一致 | ✅ |
| tool_choice | Gemini SDK 内置 | "required" | ✅ |
| Schema 传给 LLM | 完整 JSON Schema | EDIT_WORKFLOW_FLAT_SCHEMA（扁平） | ✅ |
| LLM 防御 | 无（Sim LLM 较强） | _coerce_operations + model_validator | ✅ 额外 |

### 未对齐（Sim 特有，暂不需要）

| 维度 | 说明 |
| :--- | :--- |
| 权限校验 | 千智无权限系统 |
| Credential 验证 | 千智无托管模型 |
| Resource references | 千智无 OAuth/API keys 资源引用 |
| Custom tools | 千智无自定义工具 |
| Loop/Parallel 生成 | 千智无循环/并行 block 生成 |
| Field issues lint | 千智无字段级校验 |
| Targeted autolayout | 千智用全量 autolayout 简化版 |
| Socket 通知 | 千智无 socket-server |
| LastSynced 时间戳 | 可后续补 |

### LLM 防御机制（Sim 没有，千智额外加）

因 mimo-v2.5 模型工具调用能力弱于 Sim 的 Gemini，千智额外加了 6 层防御：

1. **model_validator**: pydantic 校验前自动解析 JSON 字符串、camelCase、LLM 非标格式
2. **_coerce_operations**: 统一转为 snake_case（operation_type/block_id/params）
3. **完整参数日志**: runtime 打印 LLM 原始参数（不截断）
4. **tool_choice: "required"**: 强制模型必须调用工具
5. **扁平 schema**: 避免 $defs/$ref 对 LLM 造成困惑
6. **system prompt 精简**: 1987 字符（node catalog 只列类型名，不列 config 字段）

### 已知问题和教训

1. **Python 方法名遮蔽**: model_validator 方法名不能与模块级函数同名，否则递归调用自身
2. **双重 coerce**: model_validator 已做 coerce 后，executor 不能再调 _coerce_operations
3. **asyncpg DELETE 可见性**: DELETE + INSERT 在同一事务中可能有可见性问题，用 ON CONFLICT DO NOTHING 兜底
4. **max_tokens**: 工具调用 + 复杂 schema 需要更多 token，120s 超时不够，改为 300s
5. **node catalog 太长**: 32 个节点的 config 定义占 4433 字符，精简为按分类列出类型名（~200 字符）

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
| 8. Copilot 工作流生成 | P0 | 部分完成 | 45% |
| 9. Agent 能力 | P0 | 部分完成 | 30% |
| 10. 插件与工具集成 | P1 | 未完成 | 10% |
| 11. 认证、租户与权限 | P1 | 未完成 | 0% |
| 12. 异步任务与高可用执行 | P0/P1 | 未完成 | 10% |
| 13. 运维、迁移与可观测 | P1 | 部分完成 | 35% |
| 14. API 契约与错误结构 | P0 | 部分完成 | 40% |
| 15. 多轮任务会话 | P0 | 部分完成 | 25% |
| 16. 配置体系与密钥管理 | P0 | 部分完成 | 25% |

### Agent 工具明细索引

- Agent 当前内置 6 个工具（edit_workflow + 5 个只读查询工具），替代原 11 个独立编辑工具。
- 完整工具清单、Sim 对齐差距、LLM 防御层说明统一记录在 `doc/tech/AGENT_TECH_IMPLEMENTATION.md` 的"当前 Agent Tool 清单（2026-06-21）"章节。
- 后续新增或补齐内置工具时，先更新该技术文档，再回写本进度台账，避免进度和实际工具面不一致。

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
| Sim BYOK 对齐 | 未完成 | P0 | 平台托管 Key 走 env，用户自带模型 Key 入库加密并脱敏回显 |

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
| 节点输入快照 | ✅ 已完成 | P0 | 执行前统一生成节点级 inputs，包含固定配置、上游输出、端口输入与运行变量 |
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

**节点真实执行情况**：

| 节点 | 状态 | 说明 |
| :--- | :--- | :--- |
| starter / webhook | ✅ 真实 | 设置输入变量 |
| end | ✅ 真实 | 渲染模板返回结果 |
| condition | ✅ 真实 | 条件判断分流 |
| loop / iteration | ✅ 真实 | 解析列表计数 |
| llm / agent | ✅ 真实 | 调用模型 API（有 mock 兜底） |
| template | ✅ 真实 | 模板渲染 |
| variable | ✅ 真实 | 变量赋值 |
| datetime | ✅ 真实 | 获取当前时间 |
| code | ✅ 真实 | 对接 Dify `dify-sandbox` HTTP 服务，已修复 Windows 代理/Docker DNS/SSL 证书三个阻塞问题，端到端执行通过 |
| api / http | ❌ 模拟 | 返回"请求完成（模拟）"，不发 HTTP |
| classifier | ❌ 模拟 | 返回第一个分类名，不做真实分类 |
| parallel | ❌ 模拟 | 返回"并行分支已汇合"，不并行执行 |
| error | ❌ 模拟 | 返回"已执行降级逻辑"，不捕获错误 |
| var-agg | ❌ 模拟 | 返回聚合数量，不合并数据 |
| param-extract | ❌ 模拟 | 返回"参数提取完成"，不提取参数 |
| calculator | ❌ 模拟 | 返回表达式文本，不计算 |
| tool | ❌ 模拟 | 返回"工具调用完成"，不调用工具 |
| slack/gmail/wecom | ❌ 模拟 | 返回"消息已准备发送（模拟）" |
| knowledge | ❌ 模拟 | 返回"知识库检索完成（模拟）" |
| subflow | ❌ 模拟 | 返回"子流程调用完成" |
| file-search | ❌ 模拟 | 返回"文件检索完成（模拟）" |
| weather | ❌ 模拟 | 返回"天气查询完成（模拟）" |
| json / list | ❌ 模拟 | 返回固定消息，不处理数据 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| Node schema API | 未完成 | P0 | 前端节点库/配置表单可从后端同步 |
| handler 单元测试 | 未完成 | P0 | 每类节点成功/失败/缺参 |
| 节点输入输出类型 | 部分完成 | P0 | inputs/outputs 已统一到执行结果，后续可继续细化各节点 schema |
| 节点配置校验 | 未完成 | P0 | 后端按 schema 校验 config |
| code 节点真实执行 | 未完成 | P0 | JS/Python 代码沙箱执行 |
| api/http 节点真实执行 | 未完成 | P0 | 发送 HTTP 请求 |
| classifier 节点真实执行 | 未完成 | P1 | LLM 分类路由 |
| calculator 节点真实执行 | 未完成 | P1 | 数学表达式计算 |
| tool 节点真实执行 | 未完成 | P1 | 工具调用框架 |
| 通知节点真实执行 | 未完成 | P1 | Slack/邮件/企微 API |
| json/list 节点真实执行 | 未完成 | P1 | 数据处理逻辑 |

---

### BP-8：Copilot 工作流生成 🔄 部分完成

| 子功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 自然语言生成工作流 | ✅ 已完成 | Sim Copilot 原型 | `POST /api/v1/workflows/generate` |
| LLM 生成 + fallback | ✅ 已完成 | robust fallback | 模型失败时规则兜底 |
| 生成结果入库 | ✅ 已完成 | workflow persistence | 生成后保存 workflow |
| 生成错误处理 | ✅ 已完成 | long request | 120s timeout，前端直连后端 |
| 节点目录 prompt | ✅ 已完成 | node catalog | 当前仍是 prompt 字符串 |
| edit_workflow 工具 | ✅ 已完成 | Sim edit_workflow | 单工具 batch operations 架构，对齐 Sim 16 维度，含 LLM 防御层 |
| Copilot 会话 | 🔄 部分完成 | chats/checkpoints | user/assistant 消息已落库，历史加载、summary、checkpoint 待做 |
| “新对话”会话 API | ❌ 未完成 | Dify/Sim chat API | 支持工作台顶部新对话入口，创建任务会话并保存多轮消息 |
| 会话上下文绑定 | ❌ 未完成 | conversation context | 会话需绑定当前工作流、用户指令、工具调用和变更确认结果 |
| SSE stream | ❌ 未完成 | stream events | 待做 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| NodeRegistry 生成 LLM schema | 未完成 | P0 | 替换硬编码 NODE_CATALOG |
| edit_workflow 协议 | 未完成 | P0 | add/edit/delete/insert 节点和边 |
| 变更预览/确认 | 未完成 | P0 | 危险操作确认 |
| Copilot 消息持久化 | 部分完成 | P0 | messages 已写入，待补读取、压缩摘要、checkpoint |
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
| `backend/app/core/agent/tools/edit_workflow.py` | ✅ 已完成 | 统一编辑工具（对齐 Sim engine.ts/operations.ts） |
| `backend/app/core/agent/tools/workflow.py` | ✅ 已完成 | 只读查询工具（5 个） |
| `backend/app/core/agent/copilot_payload.py` | ✅ 已完成 | system prompt 构建 + OpenAI tool schema |
| `backend/app/core/agent/tool_catalog.py` | ✅ 已完成 | 动态 tool catalog |
| `backend/app/core/agent/runtime.py` | ✅ 已完成 | AgentRuntime 多步 tool calling 循环 |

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

### 当前下一个小目标：Sim Copilot P0-1 文档/编码修复 + P0-2 会话上下文闭环（0.5-1 天）

目标：先把 Sim Copilot 对齐主线落到可维护文档和后端上下文链路上，避免后续继续靠关键词规则堆功能。

范围控制：

- 不做 SSE。
- 不做 checkpoint/resume。
- 不做完整 MCP。
- 不改数据库大结构，优先复用现有 conversations/messages。
- 先把“每个 workflow 的历史消息进入 AgentRuntime”闭环跑通。

交付项：

| 子任务 | 优先级 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| 文档乱码修复 | P0 | 已完成 | `PROJECT_STATUS.md`、`AGENT_TECH_IMPLEMENTATION.md` 已恢复可读中文 |
| Sim Copilot 对齐文档 | P0 | 已完成 | 新增 `doc/tech/SIM_COPILOT_ALIGNMENT.md` |
| Copilot 中文字符串修复 | P0 | 已完成 | 已修复 `copilot_service.py` 内 prompt、错误文案、关键词乱码 |
| 会话历史读取 | P0 | 待做 | `ConversationRepository` 增加按 workflowId 获取最近消息 |
| AgentRuntime 注入历史 | P0 | 待做 | Copilot edit 构造 messages 时注入历史 user/assistant |
| 自测 | P0 | 待做 | uv/3.12 下 FastAPI 导入、Copilot edit DB 闭环、中文多轮编辑测试 |

验收标准：

- 后端 Copilot 中文提示、错误、关键词都可读。
- 同一个 workflow 的第二轮 Copilot 请求能读取第一轮 assistant/tool 结果。
- 切换 workflow 后不会串会话。
- 现有规则 fallback 仍可用。

### 第一批：Sim Copilot 生产化对齐（P0）

1. **P0-1 文档和编码修复** — 修复乱码文档和 Copilot 中文字符串。
2. **P0-2 Copilot 会话上下文闭环** — 按 workflowId 加载历史消息并注入 AgentRuntime。
3. **P0-3 LLM Tool Planner** — 模型基于工具 schema 输出 toolCalls，规则 planner 仅兜底。
4. **P0-4 Sim 风格 `edit_workflow` 工具** — add/edit/delete/connect/disconnect/update/validate operations。
5. **P0-5 Workflow Lint 与可用性兜底** — 保存前校验并返回用户可读错误。
6. **P0-6 变更预览与确认** — `apply=false` dryRun，确认后 apply。

### 第二批：执行与日志继续补强（P0）

7. **BP-6 节点级运行日志细化** — step inputs/outputs/error/duration 展示继续优化。
8. **BP-7 节点真实执行补强** — HTTP/API、LLM token/cost、Webhook 输入协议。
9. **BP-5 执行控制** — timeout/retry/idempotency/cancel。

### 第三批：高可用和实时体验（P1）

10. **BP-13 Celery worker** — 长任务异步化。
11. **BP-14 SSE/轮询事件** — Copilot 和执行状态统一事件流。
12. **BP-8 checkpoint/resume** — 对齐 Sim 长流程恢复能力。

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

---

## 2026-06-15 Agent 优先级调整

### 调整结论
- Agent 能力从 P1 上调为 P0。
- Agent 不再只被视为“智能体页面”或静态模板能力，而是 AI 生产工作流的核心运行时。
- 参考 Sim Agent block，Agent 需要承担：模型调用、工具调用、工作流编辑工具、memory、skills、response format、tool trace 和日志可视化。

### 新的优先级排序
1. **BP-17 工作流级会话/消息持久化**：conversations/messages，按 workflowId 隔离。
2. **BP-7 NodeRegistry schema API**：统一前端节点库、后端 handler、Copilot/Agent schema。
3. **BP-9 ToolRegistry MVP**：工具 schema、执行器、参数校验、工具结果协议。
4. **BP-8 workflow edit tools**：add/edit/delete/connect/validate/preview/apply。
5. **BP-9 AgentRuntime MVP**：messages/model/tool loop/response format/tool trace。
6. **BP-9 Agent 节点接入工作流**：AgentNodeHandler 调用 AgentRuntime。
7. **BP-6 Agent 运行日志**：展示模型调用、toolCalls、tokens、错误详情。
8. **BP-8 Copilot 改用 Agent 增量编辑**：从一次性生成 JSON 升级为工具化编辑工作流。

### 新增技术文档
- `doc/tech/AGENT_TECH_IMPLEMENTATION.md`

---

## 2026-06-15 BP-17 工作流级会话/消息持久化 MVP

### 已完成
- 新增 `conversations` / `conversation_messages` ORM 模型，支持按 `workflowId + key` 隔离默认会话。
- 新增 `ConversationRepository`，支持获取/创建默认会话、会话列表、追加消息、读取消息。
- 新增 `/api/v1/conversations` 路由：
  - `GET /workflows/{workflowId}/conversations`
  - `POST /workflows/{workflowId}/conversations/default`
  - `GET /conversations/{conversationId}/messages`
  - `POST /conversations/{conversationId}/messages`
- 消息支持 `role/content/toolCalls/workflowDiff/metadata`，为后续 Agent tool trace 和工作流变更确认预留字段。
- `backend/sql/init.sql` 已补 conversations/messages 初始化表。

### 已验证
- FastAPI 导入检查通过：`CONVERSATION_IMPORT_OK`。
- Python 编译检查通过。
- Repository 真实自测通过：`CONVERSATION_REPOSITORY_SELFTEST_OK`，确认默认会话幂等创建、消息写入、消息读取和 workflowId 绑定。

### 后续未完成
- 前端 CopilotPanel 还未按 workflowId 加载/保存会话。
- 会话摘要压缩和 memory 字段自动更新未做。
- conversation API 还未接用户/工作区权限校验。
- AgentRuntime 尚未消费 conversation messages。

---

## 2026-06-15 BP-7 NodeRegistry schema API MVP

### 已完成
- 新增 `backend/app/core/nodes/catalog.py`，提供后端统一节点定义源，包含 `type/name/category/priority/inputs/outputs/subBlocks`。
- `NodeRegistry` 新增 `definition()` 和 `definitions()`，返回可直接给前端和 Agent/Copilot 使用的 schema，同时打上 `handlerAvailable` 标记。
- `workflow` API 新增节点 schema 接口：
  - `GET /api/v1/workflows/node-schemas`
  - `GET /api/v1/workflows/node-schemas/{nodeType}`
- 新增 Pydantic 响应 schema，将 `subBlocks`、`handlerAvailable` 等字段以前端兼容 alias 输出。

### 已验证
- 使用 uv/3.12 环境自测通过：`NODE_REGISTRY_OK 32 Agent`。
- 节点 schema 路由注册检查通过：
  - `/node-schemas`
  - `/node-schemas/{node_type}`
- `WorkflowNodeDefinitionSchema` alias 序列化自测通过，可正确输出 `subBlocks` / `handlerAvailable`。

### 后续未完成
- 前端节点库、节点配置表单还没有全面改用这个后端 schema。
- `NODE_CATALOG` 目前仍是后端手写定义，还没有做到从 NodeHandler/ToolRegistry 自动生成。
- 还没有将凭据、变量引用、动态端口规则收进 schema 层。

---

## 2026-06-15 BP-9 ToolRegistry MVP（阶段性记录）

### 2026-06-15 下午 BP-9 ToolRegistry 完善

### 当前进度
- `backend/app/core/agent/tools/registry.py` 完成 Agent 工具注册器。
- `backend/app/core/agent/tools/workflow.py` 完成 13 个 workflow tools：
  - `get_workflow` — 获取工作流详情（含节点类型统计）
  - `list_nodes` — 查看节点和连接
  - `search_nodes` — 按关键词搜索节点（支持类型过滤）
  - `add_node` — 新增节点
  - `update_node_config` — 更新节点配置（支持 merge）
  - `rename_node` — 重命名节点
  - `delete_node` — 删除节点及相关连线
  - `move_node` — 移动节点位置
  - `duplicate_node` — 复制节点（含配置和偏移）
  - `connect_nodes` — 连接两个节点
  - `disconnect_nodes` — 删除连接
  - `batch_update_config` — 批量更新多个节点配置
  - `validate_workflow` — DAG 校验
- `backend/app/schemas/agent_tool.py` 统一工具列表与执行结果协议。
- `backend/app/api/v1/agent.py` 补充：
  - `GET /api/v1/agents/tools` — 工具列表
  - `GET /api/v1/agents/tools/categories` — 按分类查看工具
  - `POST /api/v1/agents/tools/{toolName}/invoke` — 单工具调用
  - `POST /api/v1/agents/tools/batch` — 批量工具调用（支持 stopOnFailure）
- mutation 类工具已支持 `dryRun`，可以先返回 `workflowDiff` 预览，再决定是否真正落库。
- 修复 `registry.py` 中 `model_dump(by_alias=True)` → `model_dump()`，确保 executor 接收 snake_case 键名。

### 已验证
- uv/3.12 环境下，ToolRegistry 注册成功，当前可列出 13 个 workflow tools。
- 所有 13 个工具的参数校验和执行逻辑自测通过。
- Agent tools 路由注册成功（共 7 条路由）。
- FastAPI 应用导入正常（31 条路由）。

### 未完成 / 下一步
- 还未把 ToolRegistry 接入 AgentRuntime，当前只是独立可调用工具层。
- 还未扩展 builtin tools / plugin tools / MCP tools，当前只落了 workflow tools。
- 还未补前端联调与页面入口。
- 真实数据库链路（落库 -> 调 tool -> 校验结果）闭环需在有 DB 的环境下验证。

### 下一步建议
1. 接 AgentRuntime MVP（messages + model + tool loop）。
2. Copilot 从一次性生成 JSON 改成 Agent + workflow tools 增量编辑。
3. 扩展 plugin tools（HTTP 请求、企业微信、邮件等）。

---

## 2026-06-16 BP-9 AgentRuntime / ToolRegistry 测试闭环

### 本轮测试结果
- FastAPI 导入通过：`FASTAPI_IMPORT_OK 28`。
- AgentRuntime 路由注册通过：`AGENT_RUNTIME_ROUTE_OK True`。
- ToolRegistry 注册通过：`TOOL_REGISTRY_OK 13`，当前可用 13 个 workflow tools。
- AgentRuntime schema 校验通过：`AGENT_RUNTIME_SCHEMA_OK wf_test`。
- ToolRegistry 内存闭环通过：`AGENT_TOOL_REGISTRY_MEMORY_SELFTEST_OK 13`。
- AgentRuntime 内存闭环通过：`AGENT_RUNTIME_MEMORY_SELFTEST_OK 2 succeeded`。
- ToolRegistry 真实 DB 闭环通过：`AGENT_TOOL_REGISTRY_DB_SELFTEST_OK`。
- AgentRuntime 真实 DB 闭环通过：`AGENT_RUNTIME_DB_SELFTEST_OK`。
- `git diff --check` 通过，仅有 CRLF 换行提示。

### 本轮修复
- 真实 DB 闭环首次暴露旧库字段长度问题：`workflow_nodes.id` 仍是 `varchar(36)`，保存 ToolRegistry 新增节点时会触发 `StringDataRightTruncationError`。
- 已在 `WorkflowRepository` 增加幂等 schema 保护，保存 workflow 前自动把 `workflows/workflow_nodes/workflow_edges` 相关 id 字段扩到 `VARCHAR(64)`。

### 当前状态
- ToolRegistry MVP 已完成最小闭环：内存和真实 DB 均已验证。
- AgentRuntime MVP 已完成最小闭环：可通过 tools 调用修改工作流，并返回 `toolCalls`。

### 下一步
1. 前端 CopilotPanel 改接 `/workflows/{workflow_id}/copilot/edit`。
2. 补 Agent tool trace 的前端日志展示。
3. 后续再补 OpenAI function/tool calling 完整协议、plugin tools / MCP tools。

---

## 2026-06-16 BP-9 Agent 节点接入 AgentRuntime

### 本轮完成
- 新增 `backend/app/core/nodes/agent_handler.py`，Agent 节点适配逻辑独立成模块，避免继续堆到 `handlers.py`。
- `AgentNodeHandler` 已从继承 LLM 节点改为调用 `AgentRuntime`。
- `NodeExecutionContext` 增加可选 `session`，工作流执行时把当前 DB session 透传给节点。
- Agent 节点输出已包含 `toolCalls`、`tokens`、`structured`、`errors`，后续前端日志面板可直接展示。

### 本轮测试结果
- Agent handler 注册检查通过：`AGENT_HANDLER app.core.nodes.agent_handler AgentNodeHandler`。
- FastAPI 导入通过：`FASTAPI_IMPORT_OK 32`。
- Agent 节点内存执行闭环通过：`AGENT_NODE_MEMORY_SELFTEST_OK succeeded 3 mock-agent`。
- Agent 节点真实 DB 执行闭环通过：`AGENT_NODE_DB_SELFTEST_OK succeeded 3 succeeded`。
- Agent 节点调用 workflow tool 真实 DB 闭环通过：`AGENT_NODE_TOOL_DB_SELFTEST_OK succeeded list_nodes True`。

### 本轮补充修复
- 真实 DB 回归测试发现旧库 `workflow_runs.workflow_id`、`workflow_step_runs.workflow_id/node_id/id` 字段长度仍可能不足。
- 已在 `WorkflowRunRepository` 的幂等 schema 保护、ORM model 和 `init.sql` 中同步扩容，避免长 workflowId / nodeId 写入运行记录时报 `StringDataRightTruncationError`。

### 当前状态
- Agent 节点已经接入 AgentRuntime，可在工作流执行链路中调用 workflow tools。
- 本轮只做了后端接入和自测，前端日志样式仍沿用现状。

### 下一步
1. 前端 CopilotPanel 改接 `/workflows/{workflow_id}/copilot/edit`。
2. 补 Agent tool trace 的前端日志展示。
3. 后续再扩展 plugin tools / MCP tools。

---

## 2026-06-18 BP-8 Copilot 增量编辑 MVP

### 本轮完成
- 新增 `backend/app/services/copilot_service.py`，把工作流级 Copilot 编辑逻辑独立成服务层。
- 新增 `backend/app/schemas/copilot.py`，定义 `WorkflowCopilotEditRequest/Response`。
- 新增接口：`POST /api/v1/workflows/{workflow_id}/copilot/edit`。
- 第一版支持规则兜底规划，将自然语言映射为 AgentRuntime workflow tools：
  - 企业微信 / 企微 / wecom -> `insert_node_before_end(wecom)`。
  - 邮件 / email -> `insert_node_before_end(email)`。
  - HTTP/API/接口/请求 -> `insert_node_before_end(api)`。
  - 大模型/LLM/总结/生成 -> `insert_node_before_end(llm)`。
  - 代码/Python/JavaScript/脚本 -> `insert_node_before_end(code)`。
  - 变量/赋值 -> `insert_node_before_end(variable)`。
  - 校验/检查/验证 -> `validate_workflow`。
- 新增 workflow tool：`insert_node_before_end`，会新增节点并自动插入到结束节点之前，避免 Copilot 新增节点后游离在主流程之外。
- Copilot 编辑会写入工作流级 conversation：
  - 用户消息保存为 `user`。
  - 助手结果保存为 `assistant`。
  - `toolCalls/workflowDiff/status/tokens` 写入消息元数据。
- 会话表字段长度和消息 ID 生成方式做了兼容增强，避免长 workflowId 或同毫秒连续写消息导致落库失败。

### 本轮测试结果
- FastAPI 导入和路由注册通过：`FASTAPI_IMPORT_OK 33`，`/api/v1/workflows/{workflow_id}/copilot/edit` 已注册。
- Copilot 服务导入通过：`COPILOT_IMPORT_OK`。
- workflow tool 注册检查通过：`TOOL_HAS_INSERT True 17`。
- Copilot 增量编辑真实 DB 闭环通过：`COPILOT_EDIT_DB_SELFTEST_OK succeeded 3 2 2 insert_node_before_end`。
- 中文关键词规划通过：`COPILOT_CHINESE_PLAN_OK insert_node_before_end wecom`。

### 当前状态
- 后端已具备“当前工作流 + 用户指令 -> AgentRuntime workflow tool -> workflowDiff -> 会话落库”的最小闭环。
- 目前 planner 仍是规则兜底，不是完整 LLM function calling；这是为了先保证可用性和可测性。

### 下一步
1. 前端 CopilotPanel 改接 `/workflows/{workflow_id}/copilot/edit`，展示 toolCalls 和 workflowDiff。
2. 后端补完整 LLM tool planning：让模型输出 `toolCalls`，规则 planner 作为兜底。
3. 增加变更预览/确认模式：`apply=false` 返回 dryRun diff，用户确认后再 apply。

---

## 2026-06-18 Sim Copilot P0-1 文档/编码修复

### 本轮完成
- 新增 `doc/tech/SIM_COPILOT_ALIGNMENT.md`，明确 Sim Copilot 的会话、工具调用、`edit_workflow`、checkpoint 对齐路线。
- 重写 `doc/PROJECT_STATUS.md`，恢复为可读中文，并把总优先级切换到 Sim Copilot 生产化对齐。
- 重写 `doc/tech/AGENT_TECH_IMPLEMENTATION.md`，恢复为可读中文，并与 Sim Copilot 对齐文档互相引用。
- 修复 `backend/app/services/copilot_service.py` 的中文 prompt、错误提示、规则关键词、默认节点配置乱码。
- 修复 `backend/app/repositories/conversation_repository.py` 的默认会话标题和建表 SQL 中文乱码。
- 上述中文文档和含中文源码已按 Windows 本机读取习惯转为 UTF-8 with BOM。

### 本轮测试结果
- Copilot 服务导入通过：`COPILOT_IMPORT_OK`。
- 中文规则规划通过：`COPILOT_CHINESE_PLAN_OK insert_node_before_end wecom 企业微信通知`。
- ConversationRepository 导入通过：`CONVERSATION_REPO_IMPORT_OK ConversationRepository`。
- FastAPI 导入和 Copilot 路由检查通过：`FASTAPI_IMPORT_OK 33`，`COPILOT_ROUTE_OK True`。
- `git diff --check` 通过，仅有 CRLF 换行提示。

### 当前状态
- P0-1 文档/编码修复已完成。
- 下一步进入 P0-2：Copilot 会话上下文闭环，让同一 workflow 的历史 user/assistant/tool 结果进入 AgentRuntime。

---

## 2026-06-15 节点真实执行实现

### 已完成

1. **HTTP 请求节点（api/http）真实执行**
   - 使用 httpx 发送真实 HTTP 请求（GET/POST/PUT/PATCH/DELETE）
   - 支持自定义 Headers（JSON 格式）
   - 支持请求 Body（JSON 或文本）
   - 支持模板变量渲染（URL、Headers、Body 均支持 `{{variable}}`）
   - 返回完整响应信息：状态码、响应头、响应体
   - 将响应数据写入变量供下游节点使用
   - 超时配置支持（默认 30 秒）
   - 错误处理：超时、网络错误、HTTP 异常

2. **代码执行节点（code）真实执行**
   - 支持 Python 代码执行（通过 `exec`）
   - 安全沙箱环境：限制 `__builtins__`，仅暴露常用内置函数
   - 输入数据通过 `input` 字典传入：`userInput`、`upstreamOutput`、`variables`、`nodeId`
   - 支持 `result` 返回值和 `print` 输出捕获
   - 支持 `error` 变量返回错误状态
   - 自动将局部变量写入工作流变量供下游使用
   - 完整错误堆栈输出

3. **计算器节点（calculator）真实执行**
   - 使用 Python `eval` 执行数学表达式（安全沙箱）
   - 支持数学函数：`sqrt`、`log`、`sin`、`cos`、`ceil`、`floor` 等
   - 支持常量：`pi`、`e`
   - 支持模板变量渲染
   - 错误处理：除零、语法错误、类型错误

### 已验证
- 所有节点处理器自测通过：
  - Calculator：基本运算、数学函数、除零错误
  - Code：返回值、print 输出、错误处理、空代码、不支持语言
  - Template：变量替换
  - Variable：变量赋值
- FastAPI 应用导入正常

### 当前真实执行节点状态

| 节点类型 | 状态 | 说明 |
| :--- | :--- | :--- |
| starter | ✅ 真实执行 | 工作流入口，定义变量 |
| end | ✅ 真实执行 | 工作流出口，模板渲染 |
| llm | ✅ 真实执行 | 调用真实模型 Provider |
| agent | ✅ 真实执行 | 继承 LLM |
| condition | ✅ 真实执行 | 条件判断 |
| loop | ✅ 真实执行 | 列表检测 |
| iteration | ✅ 真实执行 | 继承 loop |
| template | ✅ 真实执行 | 模板渲染 |
| variable | ✅ 真实执行 | 变量赋值 |
| datetime | ✅ 真实执行 | 获取当前时间 |
| **api/http** | ✅ **真实执行** | HTTP 请求（新增） |
| **code** | ✅ **真实执行** | Python 代码执行（新增） |
| **calculator** | ✅ **真实执行** | 数学计算（新增） |
| classifier | ⚠️ 模拟 | 返回第一个分类 |
| parallel | ⚠️ 模拟 | 返回固定消息 |
| error | ⚠️ 模拟 | 返回固定消息 |
| tool | ⚠️ 模拟 | 返回固定消息 |
| knowledge | ⚠️ 模拟 | 返回固定消息 |
| weather | ⚠️ 模拟 | 返回固定消息 |
| slack/gmail/wecom | ⚠️ 模拟 | 返回固定消息 |

---

## 2026-06-15 Browser Use Tool 实现

### 已完成

1. **Browser Use Tool 实现**（Agent Tool 集成）
   - 使用开源 `browser-use` 库（MIT 许可证，GitHub 73k+ stars）
   - 无需 API Key，直接在本地运行
   - 支持多种 LLM（OpenAI、Anthropic、Google）

2. **新增工具**：
   - `browser_use_run_task` — 执行浏览器自动化任务
   - `browser_use_extract` — 提取网页内容
   - `browser_use_screenshot` — 网页截图

3. **依赖添加**：`browser-use>=0.12.0,<1.0.0`

### 工具详情

| 工具 | 说明 | 示例 |
|------|------|------|
| `browser_use_run_task` | 执行自然语言描述的浏览器任务 | "访问百度搜索千智" |
| `browser_use_extract` | 提取指定网页内容 | "提取页面中的文章标题" |
| `browser_use_screenshot` | 截取网页截图 | "截取当前页面" |

### 使用方式

Agent 节点调用工具：
```json
{
  "tool": "browser_use_run_task",
  "payload": {
    "task": "访问 https://example.com 并提取页面标题",
    "model": "gpt-4o",
    "maxSteps": 5,
    "headless": true
  }
}
```

### 安装依赖

```bash
pip install browser-use
playwright install chromium
```

---

### 未完成 / 下一步
- 实现 **分类器节点（classifier）** 真实执行：使用 LLM 进行文本分类
- 实现 **天气查询节点（weather）** 真实执行：调用天气 API
- 实现 **通知节点（slack/gmail/wecom）** 真实执行：发送真实消息
- 实现 **JSON 处理节点（json）** 真实执行：解析、转换、提取
- 实现 **列表处理节点（list）** 真实执行：拆分、聚合、过滤

---

## 2026-06-15 新增需求：执行沙箱

### 需求背景

当前代码节点使用 Python `exec` 在主进程内执行用户代码，存在安全风险。需要引入沙箱隔离机制，确保：
1. 用户代码与主进程隔离
2. 资源限制（CPU、内存、执行时间）
3. 网络访问控制
4. 文件系统隔离

### 参考项目沙箱实现

| 平台 | 沙箱技术 | 特点 |
|------|----------|------|
| **Dify** | Docker 容器 + 代码沙箱服务 | 独立 `sandbox` 容器，支持 Python/JS |
| **Sim** | E2B (Firecracker microVM) | 完整 Linux 环境，支持 Git、文件系统、网络 |
| **n8n** | Docker 容器 | 节点在隔离容器中执行 |

### 行业主流沙箱方案

| 方案 | 隔离级别 | 启动时间 | 适用场景 |
|------|----------|----------|----------|
| **Docker 容器** | 进程级 | 1-3s | 通用代码执行 |
| **Firecracker microVM** | 硬件级 | ~150ms | 高安全要求 |
| **gVisor** | 用户空间内核 | <1s | 平衡性能与安全 |
| **浏览器沙箱** | 浏览器隔离 | ~0ms | 前端代码、Web 自动化 |

### 千智沙箱需求

#### 1. 代码执行沙箱（Python/JavaScript）

**当前实现**：Python `exec` 在主进程执行（不安全）

**目标实现**：
- Python 代码在 Docker 容器中执行
- JavaScript 代码在 Node.js 沙箱中执行
- 支持依赖安装（pip、npm）
- 资源限制：CPU、内存、执行时间

**参考 Dify 实现**：
```yaml
# docker-compose.yaml
services:
  sandbox:
    image: langgenius/sandbox:latest
    environment:
      - API_KEY=${SANDBOX_API_KEY}
    volumes:
      - sandbox_data:/var/sandbox
```

#### 2. 浏览器沙箱（Web 自动化）

**适用节点**：网页抓取、UI 自动化、截图

**参考 Sim 实现**：Browserbase + Browser Use

**目标实现**：
- 使用 Browserbase 云浏览器基础设施
- 使用 Browser Use 框架进行浏览器自动化
- 支持 headless 浏览器
- 页面截图、内容提取、表单填写
- 网络请求拦截
- 会话管理和持久化

**Browserbase 特点**：
- 云托管浏览器实例，毫秒级启动
- 内置反检测、验证码解决、代理支持
- 支持 Playwright/Puppeteer 框架
- 会话录制和回放
- 文件下载和上传 API

**Browser Use 特点**：
- AI 驱动的浏览器自动化框架
- 自然语言指令控制浏览器
- 支持多种 LLM（GPT、Claude、Gemini）
- 视觉理解和 DOM 解析
- GitHub 78,000+ stars

**参考实现**：
```python
# Browserbase + Browser Use 集成
from browserbase import Browserbase
from browser_use import Browser

async def browser_sandbox(url: str, task: str) -> dict:
    browser = Browser()
    page = await browser.new_page()
    await page.goto(url)
    
    # AI 驱动的浏览器操作
    result = await page.ai_act(task)
    
    # 提取内容
    content = await page.content()
    screenshot = await page.screenshot()
    
    await browser.close()
    return {"html": content, "screenshot": screenshot, "result": result}
```

#### 3. Java/Go 代码沙箱（未来扩展）

**适用场景**：企业级应用、高性能计算

**目标实现**：
- Java 代码在 JVM 沙箱中执行
- Go 代码编译后在隔离环境运行
- 支持 Maven/Go modules 依赖

#### 4. 数据处理沙箱

**适用节点**：数据分析、机器学习

**目标实现**：
- Python 数据处理（pandas、numpy）
- 支持大型数据集
- GPU 加速（可选）

### 技术方案选型

#### 方案 A：Docker 容器沙箱（推荐 MVP）

**优点**：
- 实现简单，Docker 生态成熟
- 资源隔离较好
- 易于部署和扩展

**缺点**：
- 启动时间 1-3s
- 隔离级别为进程级

**实现步骤**：
1. 创建沙箱 Docker 镜像（Python、Node.js）
2. 实现沙箱管理器（创建、执行、销毁）
3. 集成到 CodeNodeHandler
4. 添加资源限制配置

#### 方案 B：E2B Firecracker（推荐生产）

**优点**：
- 硬件级隔离，最安全
- 启动快（~150ms）
- 支持持久化

**缺点**：
- 需要 E2B 账号或自建
- 成本较高

#### 方案 C：gVisor（平衡方案）

**优点**：
- 用户空间内核，性能好
- 安全性介于 Docker 和 Firecracker 之间
- Google Cloud Run 使用

### 实现优先级

| 优先级 | 沙箱类型 | 适用节点 | 预计工作量 |
|--------|----------|----------|------------|
| **P0** | Python 代码沙箱 | code、calculator | 2-3 天 |
| **P0** | JavaScript 代码沙箱 | code | 1-2 天 |
| **P1** | 浏览器沙箱 | 新增 browser 节点 | 3-5 天 |
| **P2** | Java 代码沙箱 | code（扩展） | 5-7 天 |
| **P2** | 数据处理沙箱 | 新增 data-processing 节点 | 3-5 天 |

### 配置示例

```yaml
# 沙箱配置
sandbox:
  enabled: true
  provider: docker  # docker | e2b | gvisor
  
  # Python 沙箱
  python:
    image: qianzhi/sandbox-python:latest
    timeout: 30  # 秒
    memory_limit: "512m"
    cpu_limit: "1.0"
    network: false  # 禁止网络访问
    
  # JavaScript 沙箱
  javascript:
    image: qianzhi/sandbox-node:latest
    timeout: 30
    memory_limit: "256m"
    cpu_limit: "0.5"
    network: false
    
  # 浏览器沙箱（Browserbase）
  browser:
    provider: browserbase  # browserbase | local
    api_key: ${BROWSERBASE_API_KEY}
    project_id: ${BROWSERBASE_PROJECT_ID}
    timeout: 60
    stealth: true  # 反检测模式
    proxies: true  # 代理支持
```

### 与 Sim/Dify 对齐

| 功能 | Sim | Dify | 千智（目标） |
|------|-----|------|-------------|
| Python 执行 | ✅ E2B | ✅ Docker | ✅ Docker/E2B |
| JavaScript 执行 | ✅ E2B | ✅ Docker | ✅ Docker |
| 浏览器自动化 | ✅ Browserbase + Browser Use | ❌ | ✅ Browserbase + Browser Use |
| Java 执行 | ❌ | ❌ | ✅（P2） |
| 文件系统 | ✅ 持久化 | ✅ 临时 | ✅ 临时 |
| 网络控制 | ✅ 可配置 | ✅ 禁止 | ✅ 可配置 |
| 资源限制 | ✅ | ✅ | ✅ |

---

## 2026-06-15 工作总结

### 今日完成

1. **BP-9 ToolRegistry 完善**
   - 新增 5 个工具：`get_workflow`、`search_nodes`、`move_node`、`duplicate_node`、`batch_update_config`
   - 修复 `model_dump(by_alias=True)` → `model_dump()` 键名问题
   - 新增 API：`GET /agents/tools/categories`、`POST /agents/tools/batch`
   - 当前共 16 个工具（13 workflow + 3 browser）

2. **节点真实执行实现**
   - HTTP 请求节点（api/http）：使用 httpx 发送真实请求
   - 代码执行节点（code）：Python exec 安全沙箱
   - 计算器节点（calculator）：Python eval 安全沙箱
   - 日期时间节点（datetime）：增强格式选择和时区支持

3. **Browser Use Tool 实现**
   - 使用开源 `browser-use` 库（MIT 许可证）
   - 新增 3 个工具：`browser_use_run_task`、`browser_use_extract`、`browser_use_screenshot`
   - 从数据库读取模型配置

4. **Copilot 生成逻辑改进**
   - 更新 prompt，让大模型能生成正确的代码节点 config
   - 支持日期时间、数学计算等场景自动选择代码节点

5. **文档同步**
   - 更新 BACKEND_PROGRESS.md
   - 更新 NODE_ELEMENTS.md
   - 新增执行沙箱需求

### 已知问题

#### 1. Browser Use Windows 兼容性问题（P1）

**问题描述**：browser-use 在 Windows 上启动 Chromium 时遇到 asyncio 子进程不支持的问题。

**错误日志**：
```
NotImplementedError: [WinError 87] 参数不正确。
```

**根本原因**：Windows 上的 asyncio 不支持 `subprocess_exec`，导致浏览器无法启动。

**解决方案**：
- 短期：在 Docker 容器中运行后端服务
- 长期：部署到 Linux 服务器

**影响范围**：`browser_use_run_task`、`browser_use_extract`、`browser_use_screenshot` 三个工具

#### 2. datetime 节点前端配置问题（已修复）

**问题描述**：前端 `SubBlockConfig` 类型没有定义 `condition` 字段，导致自定义格式输入框不显示。

**解决方案**：
- 更新 `types.ts` 添加 `condition` 字段
- 更新 `node-panel.tsx` 实现条件渲染

### 明日计划

1. **P0 节点真实执行补强**
   - HTTP 节点：支持认证（Bearer Token、Basic Auth）
   - 代码节点：沙箱隔离（Docker）

2. **P1 浏览器工具修复**
   - Docker 部署解决 Windows 兼容性问题
   - 或使用 Browserbase 云服务

3. **P1 Agent Runtime MVP**
   - messages + model + tool loop
   - 集成 ToolRegistry

### 修改的文件清单

| 文件 | 修改内容 |
|------|----------|
| `backend/app/core/agent/tools/browser.py` | 新增 Browser Use 工具 |
| `backend/app/core/agent/tools/registry.py` | 注册浏览器工具，修复 model_dump |
| `backend/app/core/agent/tools/workflow.py` | 新增 5 个工具 |
| `backend/app/core/nodes/handlers.py` | 实现 HTTP/Code/Calculator/Datetime 真实执行 |
| `backend/app/api/v1/agent.py` | 新增 batch API 和 categories API |
| `backend/app/services/workflow_service.py` | 改进节点 inputs 填充逻辑 |
| `backend/pyproject.toml` | 添加 browser-use 依赖 |
| `apps/web/blocks/registry.ts` | 日期节点配置界面 |
| `apps/web/blocks/types.ts` | 添加 condition 字段 |
| `apps/web/components/workflow/node-panel.tsx` | 实现条件渲染 |
| `apps/web/lib/workflow-generator.ts` | 改进 Copilot prompt |
| `doc/BACKEND_PROGRESS.md` | 更新进度文档 |
| `doc/tech/NODE_ELEMENTS.md` | 更新节点文档 |

---

## 2026-06-18：Copilot 增量编辑后端修复

| 项目 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 时间类修改 Planner | 已完成 | P0 | 识别“闹钟时间改到八点半”等需求，优先定位时间/条件节点，并规划 rename_node、update_node_config、validate_workflow。 |
| 工具异常友好化 | 已完成 | P0 | AgentToolRegistry 捕获参数校验和工具执行异常，返回中文 summary/errors，避免前端只看到 unexpected。 |
| 工具摘要 UTF-8 修复 | 已完成 | P0 | 修复 workflow tools 中读取节点、更新配置、重命名、校验等用户可见摘要。 |
| 继续优化项 | 未完成 | P0 | 需要引入真正的多步意图识别、工具计划解释、变更确认、失败回滚和流式进度事件。 |

---

## 2026-06-18：配置体系与密钥管理排期

参考 Sim 的配置方式，后续按“部署级 env + 用户级 DB 加密”分层推进。

| 项目 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 本地启动配置修复 | 已完成 | P0 | `config.py` 修复为稳定配置入口，本地 PostgreSQL/Redis 改为 `15432/16379`。 |
| 配置策略文档 | 已完成 | P0 | 新增 `doc/tech/CONFIGURATION_STRATEGY.md`。 |
| 配置清单梳理 | 未完成 | P0 | 梳理所有 env、DB、public 配置，清理代码内硬编码。 |
| API Key 加密工具 | 未完成 | P0 | 参考 Sim `API_ENCRYPTION_KEY`，实现 encrypt/decrypt/mask。 |
| 模型配置 BYOK 改造 | 未完成 | P0 | 用户自带模型 Key 入库加密，前端只显示脱敏值。 |
| Credentials 表 | 未完成 | P1 | 插件、MCP、OAuth token 统一凭据表管理。 |
| Docker/env 分层模板 | 未完成 | P1 | 区分本机开发、Docker 内部、生产部署三套配置模板。 |

---

## 2026-06-20：代码节点 Dify Sandbox（已端到端打通）

| 项目 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| CodeNodeHandler 沙箱化 | ✅ 已完成 | P0 | code 节点不再在 FastAPI 主进程 `exec`，改为调用 `app.services.code_sandbox`。 |
| Qianzhi sandbox HTTP client | ✅ 已完成 | P0 | 参考 Dify `CodeExecutor`，通过 `/v1/sandbox/run` + `X-Api-Key` 调用；底层镜像 `langgenius/dify-sandbox:0.2.12`。 |
| Python 执行 | ✅ 已完成 | P0 | 按 Dify 方式包装 `main(...)` 入口，解析 `<<RESULT>>...<<RESULT>>` 输出。 |
| JavaScript 执行 | 🔄 部分完成 | P0 | 按 Dify 方式包装 `function main(input)`，通过 sandbox `nodejs` 运行。 |
| Docker Compose sandbox 服务 | ✅ 已完成 | P0 | `docker-compose.yaml` 增加 `qianzhi-sandbox` 服务，api/worker 通过 `CODE_EXECUTION_ENDPOINT` 调用。 |
| 本机验证 | ✅ 已完成 | P0 | `qianzhi-sandbox` 已启动并映射 `localhost:8194`；Python `result=42` 和 JavaScript `hi42` 均通过 adapter 执行成功。 |
| **Windows 代理绕过** | ✅ 已完成 | P0 | httpx 默认读取 Windows 系统代理（`127.0.0.1:12334`），导致沙箱请求 502；修复：`httpx.AsyncClient(trust_env=False)` + 默认端点改为 `127.0.0.1:8194`。 |
| **Docker DNS 修复** | ✅ 已完成 | P0 | 沙箱容器无法解析外部域名（502/超时）；修复：docker-compose 添加 `dns: [8.8.8.8, 8.8.4.4, 114.114.114.114]`。 |
| **SSL 证书 chroot 兼容** | ✅ 已完成 | P0 | Dify sandbox 用 chroot 隔离 Python，chroot 内缺少 `/usr/lib/ssl/cert.pem` 符号链接导致 HTTPS 失败；修复：`config.yaml` 增加 `python_lib_path` 包含 SSL 共享库 + 后端 runner 注入 `SSL_CERT_FILE` 环境变量。 |
| 输出 schema 校验 | ❌ 未完成 | P0 | 还未完整迁移 Dify CodeNode 的输出类型、长度、数字范围、深度校验。 |
| 预装常用 Python 库 | ❌ 未完成 | P1 | 沙箱仅内置 requests/httpx/Jinja2 等基础库，缺少 pandas/numpy/beautifulsoup4 等；需在 `/dependencies` 挂载 `requirements.txt`。 |
| 依赖安装/网络策略 | ❌ 未完成 | P1 | 需要按 Dify sandbox 的 `/dependencies`、`ENABLE_NETWORK`、代理/SSRF 策略继续收敛。 |

### 修复的关键问题链

```
用户工作流执行 code 节点 → httpx 连接 sandbox
  → Windows 系统代理 (127.0.0.1:12334) 拦截 → 502（根因）
  + Docker 容器 DNS 不通 → 外部请求超时
  + chroot 内 SSL 证书缺失 → HTTPS 握手失败
  → 三个问题叠加导致"HTTP 502 with empty body"
```

## 2026-06-20：LLM Tool Calling + AutoLayout + 工具链闭环

### 本轮完成（12 个提交）

| 模块 | 状态 | 说明 |
| :--- | :--- | :--- |
| P0-3 LLM Tool Calling | **已完成** | AgentRuntime 支持 OpenAI function calling，LLM 自主决定工具调用 |
| P0-4 edit_workflow 引擎 | **已完成** | 12 个增量编辑工具（add/edit/delete/connect/disconnect/search/move/validate/insert_before_end） |
| AutoLayout | **已完成** | `autolayout.py` — DAG 拓扑排序分层 + 同层垂直排列 + 重叠检测 |
| 自动连线 | **已完成** | `_add_node` 自动插入到 end 前（断开旧连线→新连线），condition 节点保留 sourceHandle |
| 节点配置 Schema | **已完成** | System prompt 注入完整节点 config 字段说明（2005 字符） |
| /generate 统一路径 | **已完成** | 初始生成走 tool calling（创建空白 + tool calling 填充），删除旧 `_parse_llm_json` |
| /generate/stream SSE | **已完成** | 适配新逻辑（创建空白工作流 + tool calling 填充） |
| starter 节点输出 | **已修复** | 输出结构化 JSON `{"query":"用户输入"}`，支持 `defaultValue` 回退 |
| edge ID | **已修复** | hash 截断（14字符），DB 字段 VARCHAR(128) |
| asyncpg 缓存 | **已修复** | 禁用 prepared statement 缓存，避免 schema 变更后报错 |
| Pydantic 属性名 | **已修复** | `tool_calls`（属性）vs `toolCalls`（alias） |
| 技术文档 | **已更新** | AGENT_TECH_IMPLEMENTATION.md + SIM_COPILOT_ALIGNMENT.md |

### 关键文件

| 文件 | 职责 |
| :--- | :--- |
| `app/core/agent/runtime.py` | AgentRuntime — 多步 tool calling 循环 |
| `app/core/agent/tools/workflow.py` | Workflow tools — 12 个增量编辑工具 + 自动连线 |
| `app/core/workflow/autolayout.py` | AutoLayout — DAG 布局算法 |
| `app/core/model/openai_provider.py` | OpenAI 兼容 Provider + tool_calls 解析 |
| `app/core/nodes/handlers.py` | StarterNodeHandler — 结构化输出 + defaultValue |
| `app/services/copilot_service.py` | CopilotService — LLM tool planner 编排 |
| `app/db/session_factory.py` | 禁用 asyncpg prepared statement 缓存 |

### 删除的旧代码（约 800 行）

| 模块 | 说明 |
| :--- | :--- |
| `SYSTEM_PROMPT` | LLM 原始 JSON 生成的 system prompt |
| `_parse_llm_json` | 3 层 JSON 修复函数 |
| `generate_workflow` | 旧的 LLM raw JSON 生成函数 |
| `_validate_workflow` | JSON 结构校验 |
| `_normalize_generated_workflow` | ID 归一化 |

### 下一步优先级

| 优先级 | 任务 |
| :--- | :--- |
| P1 | Tool Schema 自动生成（从 node catalog） |
| P1 | Tool 执行上下文（userId + envVars） |
| P2 | Tool Trace 体系 |
| P2 | SSE 流式 tool call 输出 |
| P3 | Workflow Lint + 异步 Run + Checkpoint |

## 2026-06-23��֪ʶ������·�տ�

### �������

- ֪ʶ��������·�ѱջ�������֪ʶ�⡢�ϴ��ļ����ֶ�¼�롢�첽�������з���⡢PgVector ������ɾ���ĵ���ɾ��֪ʶ����Ѵ�ͨ��
- �ϴ���·�Ѵӱ��� `backend/uploads/` �л��� MinIO������ key ����Ϊ `knowledge_uploads/{kb_id}/{file_id}_{filename}`��
- Worker ����ʱ����ֱ�Ӷ�ȡ���س־û��ļ������Ǵ� MinIO ���ص���ʱ�ļ��������������ɾ����ʱ�ļ���
- ������·��ͳһ�� `model_configs` ���� embedding ����ʱ���ã�֪ʶ��������� provider/model �󶨡�
- �ĵ�ɾ����·�Ѳ�������������ɾ���ĵ�ʱ��ͬ��ɾ�� `document_segments`��`rag_vectors_{kb_id}` ��Ӧ������¼�Լ� MinIO ���󣬱������������ɾ�����ݡ�

### ��ǰ֪ʶ����ʵ�����

- `knowledge_bases`
  - �½�֪ʶ��ʱ��������¼������֪ʶ�����ơ��������󶨵� embedding provider/model��indexing technique��retrieval_config��
- `knowledge_documents`
  - �ϴ��ļ����ֶ�¼��ʱ�����ĵ�����¼��
  - ���������и��� `status`��`pending -> processing -> completed/error`��
  - ������ɺ��д�������� `content`��`word_count`��`token_count`��
- `document_segments`
  - ÿ�� chunk һ����¼������ `document_id`��`knowledge_base_id`��`content`��`token_count`��`vector_id`��`position`��
- `rag_vectors_{kb_id}`
  - ÿ��֪ʶ��һ������������ chunk ���������ı��� metadata��
  - �����������״�д��ʱ��֪ʶ�� id ��������
- `model_configs`
  - ��ǰ�����ͼ�����������������ʵ embedding ���á�
- `knowledge_queries` / `knowledge_process_rules`
  - ģ���Ѷ��壬����ǰ��������δʵ��д����ȡ��

### ��ǰ�������

- API��`backend/app/api/v1/knowledge.py`
- Service��`backend/app/services/knowledge_service.py`
- Repository��`backend/app/repositories/knowledge_repository.py`
- Celery ����`backend/app/tasks/knowledge_tasks.py`
- �����洢��`backend/app/core/rag/vector_store/pgvector_store.py`
- ����洢��`backend/app/services/object_storage_service.py`
- ������ʼ����`backend/app/main.py`

### ����֤

- ��˵�����ͨ����`app.main`��`app.api.v1.knowledge`��`app.tasks.knowledge_tasks` ������ import��
- MinIO ��С��д�Բ�ͨ�����ɽ�Ͱ���ϴ��������ض���ɾ������
- ɾ���ĵ���·������ͨ����`KnowledgeService.delete_document()` �� `KnowledgeRepository` ���������������������ء�

### ��ǰ��֪�߽�

- `knowledge_queries` ��δ�����ѯ��־��⡣
- `knowledge_process_rules` ��δ���������зֹ��򣬵�ǰ��ʹ�ô����е� `DEFAULT_PROCESSING_RULE`��
- ���������̵�ǰ������/�ؼ����ٻ�Ϊ������δ��������ģ�͡�

## 2026-06-23 知识库后端基线

- 知识库后端当前版本已作为基线冻结。
- 基线内容：
  - MinIO 上传链路稳定，`knowledge_documents.path` 已保存对象路径
  - Worker 按对象路径下载源文件并执行解析
  - embedding 运行时配置统一从 `model_configs` 解析
  - 删除文档与删除知识库都已具备显式数据清理逻辑，不再只依赖业务主表删除
- 后续后端改动应以这套数据流为准继续演进，避免再次引入并行实现。
