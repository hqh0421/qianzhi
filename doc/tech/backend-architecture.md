# 千智后端架构文档

> 最后更新：2026-06-29
> 说明：本文件按当前仓库真实代码校对，不沿用旧设计稿中的占位接口或预期能力。
> ⚠️ **注意**：本文档部分内容已过时（缺少文件系统、动态工具、Checkpoint、Agent 会话等新模块）。建议以各功能模块技术文档为准，详见 `doc/README.md`。

## 1. 技术栈

| 层 | 技术 |
|---|---|
| Web 框架 | FastAPI（异步） |
| 数据库 | PostgreSQL + asyncpg |
| ORM | SQLAlchemy 2.0（async） |
| 迁移 | Alembic（已接入，但当前仍有启动期自动建表/补列逻辑） |
| LLM 接入 | OpenAI 兼容协议 |
| 对象存储 | MinIO（S3 兼容） |
| 日志 | 自研 `app/libs/logging.py`，控制台彩色输出 + RotatingFileHandler 分文件落盘 |
| 校验 | Pydantic v2 |

## 2. 顶层目录结构

```text
Qianzhi/
├── apps/                   # 前端应用（当前主要是 web 工作台）
├── backend/                # FastAPI 后端
├── doc/                    # 项目文档、进度台账、技术方案
├── docker/                 # 本地开发与部署编排
├── dist/                   # 构建产物
├── reference-projects/     # 对标与参考实现（含 sim）
├── node_modules/           # 前端依赖
├── package.json            # 前端 workspace 入口
├── pnpm-lock.yaml
├── pnpm-workspace.yaml
├── scripts/                # 开发、构建与运维脚本
│   ├── build.ps1           # 打包脚本
│   ├── dev.ps1             # 本地启动脚本
│   ├── dev-celery-worker.ps1 # Celery Worker 启动入口
│   └── dev-stop.ps1        # 本地停止脚本
└── README.md
```

说明：
- 本文聚焦后端，所以后续模块说明默认以 `backend/` 为分析范围。
- `apps/`、`doc/`、`docker/`、`reference-projects/` 会在涉及前后端联动、文档对齐或 Sim 对标时引用。

## 3. `backend/` 与 `backend/app/` 核心目录结构

### 3.1 `backend/` 子目录结构

```text
backend/
├── .venv/                  # 本地 Python 虚拟环境
├── app/                    # 后端主代码
├── data/                   # 本地开发数据目录
├── logs/                   # 运行日志目录
├── migrations/             # Alembic 迁移
├── sql/                    # 初始化 SQL
├── .env / .env.example     # 环境变量
├── Dockerfile              # 后端镜像构建
├── pyproject.toml          # Python 依赖与项目配置
└── uv.lock                 # uv 锁文件
```

说明：
- `backend/` 不是纯代码目录，还包含运行时目录、迁移、SQL、环境变量和 Python 依赖元数据。
- 当前文档分析重点仍落在 `backend/app/`，但后端部署和初始化行为会依赖 `migrations/`、`sql/`、`logs/`。

### 3.2 `backend/app/` 核心目录结构

```text
app/
├── main.py
├── config.py
├── api/
│   └── v1/
│       ├── workflow.py                  # 工作流 CRUD / 非流式生成 / 非流式编辑 / 运行历史
│       ├── workflow_generate_stream.py  # Copilot 流式生成 / 流式编辑
│       ├── workflow_stream.py           # 工作流 SSE 执行
│       ├── conversation.py              # 工作流级会话与消息
│       ├── knowledge.py                 # 知识库 API
│       ├── model.py                     # 模型配置与模型目录 API
│       └── file.py                      # 文件上传
├── core/
│   ├── agent/                           # AgentRuntime / SubAgent / Tool Registry
│   ├── model/                           # LLM Provider 接入
│   ├── nodes/                           # 节点定义、Schema、Handler
│   └── workflow/                        # GraphPlanner、执行器、autolayout
├── db/
├── libs/
├── models/
├── repositories/
├── schemas/                # 请求/响应 Schema 与运行时类型
└── services/               # 业务编排服务
```

## 4. 模块说明

### 4.1 `app/main.py`

职责：
- 初始化 FastAPI、CORS、中间件、v1 路由。
- 在 `lifespan()` 中配置日志、初始化 SessionFactory、确保数据库扩展/表/部分字段存在。
- 启动时检查并创建 MinIO bucket。

当前真实行为：
- 路由前缀：
  - `/api/v1/model`
  - `/api/v1/agents`
  - `/api/v1/conversations`
  - `/api/v1/workflows`
  - `/api/v1/knowledge-bases`
  - `/api/v1/files`
- 健康检查：`GET /health`，返回 `{"status":"ok","service":"qianzhi-api"}`。
- 请求日志中间件会记录方法、路径、状态码和耗时。

### 4.2 `app/config.py`

职责：
- 集中读取环境变量并暴露 `settings`。
- 管理数据库、Redis、模型、MinIO、应用基础配置。

当前特点：
- 数据库支持 `DATABASE_URL` 与拆分字段组合。
- 模型默认仍以单个默认 LLM 配置为主。
- 部分系统配置仍直接走 env，不是完整的 Sim 式分层配置体系。

### 4.3 `app/api/v1/` 路由层

#### `workflow.py`

当前真实端点：

| 端点 | 方法 | 说明 |
|---|---|---|
| `/workflows` | GET | 列出工作流 |
| `/workflows/node-schemas` | GET | 返回后端暴露的节点目录 |
| `/workflows/node-schemas/{node_type}` | GET | 返回单个节点 schema |
| `/workflows/{workflow_id}` | GET | 获取工作流详情 |
| `/workflows/{workflow_id}/runs` | GET | 获取运行历史 |
| `/workflows/runs/{run_id}/steps` | GET | 获取某次运行的 step 明细 |
| `/workflows/{workflow_id}/state` | PUT | 保存当前工作流画布状态 |
| `/workflows/{workflow_id}` | DELETE | 删除工作流 |
| `/workflows/{workflow_id}/autolayout` | POST | 自动布局并保存 |
| `/workflows/generate` | POST | 非流式自然语言生成工作流 |
| `/workflows/{workflow_id}/copilot/edit` | POST | 非流式 Copilot 编辑 |
| `/workflows/run` | POST | 非流式执行工作流 |

说明：
- 当前并不存在 `/workflows/{id}/save`。
- 当前并不存在 `POST /workflows` 创建空白工作流 API；空白工作流由服务层在生成链路内部创建。

#### `workflow_generate_stream.py`

当前真实端点：

| 端点 | 方法 | 说明 |
|---|---|---|
| `/workflows/generate/stream` | POST | 流式生成工作流 |
| `/workflows/{workflow_id}/copilot/edit/stream` | POST | 流式编辑当前工作流 |

说明：
- 生成和编辑是两个独立端点，不是通过 `conversationId` 在同一路由里切换模式。
- SSE 事件包含步骤、活动、heartbeat、主智能体事件、子智能体事件、工具事件、工作流结果和完成信号。
- 该文件负责“把后端进度事件包装成前端可消费的 SSE”，真正的 Copilot 执行仍在 `services/copilot_service.py` 和 `core/agent/*`。

#### `workflow_stream.py`

职责：
- `POST /workflows/{workflow_id}/run/stream`
- 以 SSE 形式推送工作流执行过程，包括节点开始、节点完成、错误、最终结果等。

#### `conversation.py`

当前真实端点：

| 端点 | 方法 | 说明 |
|---|---|---|
| `/conversations/workflows/{workflow_id}/conversations` | GET | 列出工作流下会话 |
| `/conversations/workflows/{workflow_id}/conversations/default` | POST | 获取或创建默认会话 |
| `/conversations/workflows/{workflow_id}/conversations` | POST | 新建会话 |
| `/conversations/conversations/{conversation_id}/messages` | GET | 获取消息列表 |
| `/conversations/conversations/{conversation_id}/messages` | POST | 新增消息 |

说明：
- 当前 Copilot 已是“工作流级独立会话”模型。
- 会话和消息已经真实落库，不再只是内存态上下文。

#### `model.py`

当前真实端点：

| 端点 | 方法 | 说明 |
|---|---|---|
| `/model/config` | GET | 获取默认模型配置 |
| `/model/config` | POST | 保存默认模型配置 |
| `/model/catalog` | GET | 获取模型目录 |
| `/model/catalog` | PUT | 保存模型目录 |
| `/model/catalog/default` | PUT | 设置某类型默认模型 |
| `/model/providers/test` | POST | 测试模型连通性 |

说明：
- 当前没有 `model-configs` 这套路由。

#### `knowledge.py`

路由前缀：`/api/v1/knowledge-bases`

当前主要能力：
- 知识库 CRUD
- 统计面板
- 分段预览
- 查询日志与统计
- 文档上传、手动录入、列表、删除
- 文档分段列表与编辑
- 检索
- 重建索引

说明：
- 文档中的旧 `/knowledge/bases` 路径描述已经过时。

### 4.4 `app/core/agent/` Agent 系统

当前后端采用“主智能体 + 子智能体 + 工具注册中心”的运行时架构。

#### 目录职责

```text
core/agent/
├── runtime.py                 # 主智能体多步 tool-calling 循环
├── subagent.py                # 子智能体定义、注册与执行
├── copilot_payload.py         # system prompt / user message / tool schema 构建
├── node_catalog.py            # 暴露给模型的节点目录
├── agents/
│   ├── workflow_agent.py      # workflow 子智能体定义
│   └── knowledge_agent.py     # knowledge 子智能体定义
└── tools/
    ├── registry.py            # 工具定义与执行结果协议
    ├── edit_workflow/         # 工作流统一编辑工具模块
    ├── workflow.py            # 工作流只读工具
    ├── knowledge.py           # 知识库工具
    └── browser.py             # 浏览器直连工具
```

#### `runtime.py`

职责：
- 构建主智能体可见工具集合。
- 调用模型，解析 tool calls，执行工具，再把结果回灌给模型，循环至完成或达到 `maxSteps`。
- 向上层发出进度事件。

当前真实特点：
- 主智能体工具视角 = 常驻直接工具 + 子智能体委派工具 + 工具发现工具。
- 子智能体内部专属工具不会直接暴露给主智能体。
- 当前第一阶段已引入 `search_tools` / `load_tool_detail`。
- workspace MCP、workspace skill、dynamic tools 默认不再 upfront 注入完整 schema，而是先通过 discovery 工具返回摘要，再按需加载具体 schema。
- 事件类型包括：
  - `model_step_started`
  - `model_step_completed`
  - `tool_started`
  - `tool_completed`
  - `runtime_completed`
- 当前没有 checkpoint/resume，也没有并行工具执行。

#### `subagent.py`

职责：
- 定义 `SubAgentDefinition`、`SubAgentRegistry`。
- 运行子智能体自己的模型循环和工具调用。

当前真实事件：
- `subagent_started`
- `subagent_model_step`
- `subagent_tool_started`
- `subagent_tool_completed`
- `subagent_completed`

说明：
- 当前 workflow 与 knowledge 都是子智能体。
- browser 仍是主智能体直接工具，不是独立 browser 子智能体。

#### `copilot_service.py`

职责：
- 承接“工作流级 Copilot 编辑”业务，而不是直接做 SSE 包装。
- 负责会话落库、历史消息注入、调用 AgentRuntime、监督结果、保存 assistant 消息。

当前真实流程：
1. 读取工作流。
2. 根据 `conversation_id` 获取指定会话，或按 workflow 获取/创建默认会话。
3. 先把用户消息写入 `conversation_messages`。
4. 读取最近历史消息并转成 `AgentRuntimeMessage`。
5. 构建动态 system prompt 和 workflow snapshot user message。
6. 调用 `AgentRuntime.run(...)`。
7. 收集 tool calls 中的 `workflowDiff`。
8. 用 `_supervise_copilot_edit()` 做确定性验收。
9. 如存在“没调工具 / 没产生 diff / 没进 workflow 编辑链路”等可重试错误，会自动补一轮带监督说明的 retry。
10. 保存 assistant 消息、toolCalls、workflowDiff 和 supervision metadata。

说明：
- 当前并不存在 `copilot_edit_workflow_stream()` 这种服务层 SSE 生成函数。
- SSE 包装在 `workflow_generate_stream.py`，业务编排在 `copilot_service.py`。

#### 当前工具注入策略

当前代码真实行为分两层：

1. 主智能体
- 常驻注入少量工具：browser、子智能体委派工具、`search_tools`、`load_tool_detail`
- deferred 工具（workspace MCP / skill / dynamic）默认不直接注入完整 schema
- 当模型调用 `load_tool_detail` 后，runtime 会把返回的工具 schema 追加到后续步骤的 `tools` 集合中

2. 子智能体
- workflow / knowledge 子智能体也已开始切到 discovery/load
- 默认只先注入 `search_tools` / `load_tool_detail`
- 当子智能体调用 `load_tool_detail` 后，subagent runtime 会把返回的内部工具 schema 追加到后续步骤的 `tools` 集合中

这意味着当前系统已经不再是“所有主/子智能体可见工具一股脑全部传给模型”的旧方案，但也还没有完全达到 Sim 那种更细粒度的 integration 发现/加载体系。

#### `tools/registry.py`

核心对象：
- `AgentToolDefinition`
- `AgentToolExecutionResult`
- `AgentToolRegistry`

当前执行结果协议：
- `ok`
- `summary`
- `data`
- `workflowDiff`
- `errors`

旧文档里 `success/error/message/output` 的说法不再准确。

#### `tools/edit_workflow/`

职责：
- 提供单工具批量编辑工作流能力，是当前 Copilot 真正落图的核心工具。

当前已实现能力：
- 模型 operation 仅允许 `add / edit / delete / insert / extract`
- 业务拓扑仅通过 `add/edit.params.connections` 声明
- delete → extract → add → edit → insert 排序
- deferred connections
- pending connections
- DAG/schema 固定校验
- lint 与 skipped items
- 非标 LLM 参数格式兼容
- 工作流保存前自动 targeted autolayout
- `connections` 按 Sim 出边语义：当前节点出口指向下游节点
- config、source handle、target handle 先按节点 schema 校验
- 建边、挂起边恢复、校验、lint、布局和单次持久化全部由代码执行

当前边界：
- 不得重新向模型暴露 `connect / disconnect / validate`；dryRun 与正式编辑共用同一条确定性编辑链路，仅持久化行为不同。

### 4.5 `app/core/model/`

#### `openai_provider.py`

职责：
- 统一封装 OpenAI 兼容模型调用。
- 支撑主智能体、子智能体、LLM 节点等多个调用面。

当前能力：
- tool calling
- token 使用统计
- 超时控制
- 兼容 mock/default 配置兜底

### 4.6 `app/core/nodes/`

职责：
- 管理节点定义、配置 schema、handler 和前端暴露目录。

当前结构要点：
- `registry.py`：NodeRegistry
- `catalog.py`：节点目录输出
- `utils.py`：模板变量渲染、上游输入拼装、条件表达式求值
- `handlers/*`：各节点执行器

当前状态：
- 基础节点、LLM、template、datetime、condition、api/http、code 等已有真实执行基线。
- 仍有一批节点只是占位或模拟执行。

变量引用规则（按当前真实代码）：
- 模板渲染入口在 `app/core/nodes/utils.py::render_template(...)`。
- 节点输出的正式引用协议是 `{{nodeId.output}}` 或 `{{nodeId.字段名}}`。
- `start` 节点输入变量可直接通过 `{{start.query}}`、`{{start.transcript}}` 这类 `start.<变量ID>` 访问。
- 运行时仍兼容 `{{query}}`、`{{input}}`、`{{prev.output}}` 这类便捷别名，但它们不是前端与 Copilot 应继续主推的协议。
- 当前运行时不会按“节点名称/标题”解析模板变量；节点标题仅用于展示和 Copilot 辅助理解，不是稳定引用键。

### 4.7 `app/core/workflow/`

职责：
- GraphPlanner、执行计划、运行时执行、自动布局和基础校验。

关键组件：
- `planner.py`：构图、拓扑、依赖收集、校验
- `runtime.py`：工作流执行
- `autolayout.py`：节点自动布局

当前状态：
- 已支持 run/step 记录、SSE 运行流、条件分支路径处理。
- 仍缺 timeout/retry/cancel/幂等等生产化能力。

### 4.8 `app/repositories/`

#### `workflow_repository.py`

职责：
- 工作流、节点、边的持久化与查询。

说明：
- 这里不负责 Copilot 会话读写。

#### `conversation_repository.py`

职责：
- `conversations` 与 `conversation_messages` 两张表的 schema ensure、查询和写入。

当前已实现：
- 默认会话获取/创建
- 新建会话
- 按 workflow 列表查询会话
- 写入用户/助手消息
- 查询消息历史

说明：
- 会话上下文现在是独立 Repository，不再挂在 `workflow_repository.py` 里做 upsert。

#### 其他当前目录文件

- `workflow_run_repository.py`：运行记录和 step 明细查询、写入。
- `model_repository.py`：模型配置和默认模型查询。
- `knowledge_repository.py`：知识库、文档、片段、查询日志访问。

### 4.9 `app/schemas/`

职责：
- 统一定义 API 请求/响应结构。
- 在路由层、服务层、AgentRuntime 之间提供稳定的数据契约。
- 通过 alias 兼容前端 camelCase 与后端 snake_case。

当前目录文件：

| 文件 | 主要职责 |
|---|---|
| `workflow.py` | 工作流保存、生成、执行、节点目录响应结构 |
| `copilot.py` | Copilot 编辑请求/响应结构 |
| `conversation.py` | 会话、消息创建与响应结构 |
| `model.py` | 模型配置、模型目录、测试连接结构 |
| `knowledge.py` | 知识库 CRUD、检索、文档与片段结构 |
| `agent_runtime.py` | AgentRuntime 消息、tool call、run request/response |
| `agent.py` / `agent_tool.py` | Agent 定义与工具协议相关结构 |
| `common.py` | 通用响应/分页等基础结构 |

几个当前主链路里最关键的 Schema：
- `WorkflowGenerateRequest`
  - 支持 `prompt`、`workflowId`、`conversationId`、`maxSteps`
  - 当前同时服务于生成 SSE 和旧兼容编辑入口
- `WorkflowCopilotEditRequest`
  - 支持 `prompt`、`conversationId`、`apply`、`maxSteps`
- `WorkflowCopilotEditResponse`
  - 返回 `workflowId`、`conversationId`、`toolCalls`、`workflowDiff`、`workflow`、`errors`
- `ConversationCreateRequest` / `ConversationMessageCreateRequest`
  - 支撑默认会话、新会话和消息追加

说明：
- `schemas/` 不只是纯 HTTP DTO，也包含 AgentRuntime 内部运行协议。
- 当前大量 Schema 通过 alias 适配前端字段，比如 `workflowId` / `conversationId` / `toolCalls` / `workflowDiff`。

### 4.10 `app/services/`

主要职责划分：
- `workflow_service.py`：工作流创建、保存、查询、运行入口
- `copilot_service.py`：Copilot 编辑编排
- `model_service.py`：模型配置和模型目录
- `knowledge_service.py`：知识库 CRUD、上传、解析、索引、检索
- `object_storage_service.py`：MinIO 对象上传、下载、删除、bucket ensure
- `code_sandbox.py`：代码节点沙箱调用封装
- `agent_service.py`：Agent 相关原型服务

当前服务层分工特点：
- `workflow_service.py`
  - 一方面管工作流定义 CRUD 和运行记录查询
  - 另一方面也承接空白工作流创建、运行入口等“流程编排型”逻辑
  - 仍保留少量开发期 memory fallback，已在代码中标注为后续可删兼容层
- `copilot_service.py`
  - 是当前 Copilot 主编排中心
  - 负责会话写入、历史注入、AgentRuntime 调用、监督重试、assistant 消息持久化
- `model_service.py`
  - 同时管理默认模型配置和模型目录
  - 仍保留旧 `get_config()` 单默认 llm 兼容接口
- `knowledge_service.py`
  - 负责知识库领域的大部分业务逻辑，不只是简单 CRUD
- `object_storage_service.py`
  - 负责 MinIO bucket 确保、对象上传删除和对象路径规则

### 4.11 `app/libs/logging.py`

当前真实行为：
- 控制台彩色日志
- `backend/logs/` 下分文件滚动日志：
  - `app.log`
  - `api.log`
  - `service.log`
  - `model.log`
  - `db.log`
  - `error.log`
- 不是 structlog，也不是 JSON 日志。

## 5. 关键数据流

### 5.1 新建工作流 Copilot 流式生成

```text
前端
  -> POST /api/v1/workflows/generate/stream
workflow_generate_stream.py
  -> 创建或复用空白工作流
  -> 调用 copilot_service.edit_workflow_with_copilot(...)
copilot_service.py
  -> 写入默认/指定会话的 user message
  -> 载入历史消息
  -> AgentRuntime.run(...)
runtime.py
  -> 主智能体决策是否委派 workflow / knowledge / browser
subagent.py
  -> workflow 子智能体调用 edit_workflow / 只读工具
edit_workflow/
  -> 实际修改 workflow 并返回 workflowDiff
workflow_generate_stream.py
  -> 将主智能体/子智能体/工具事件包装为 SSE 返回前端
```

### 5.2 已有工作流 Copilot 流式修改

```text
前端
  -> POST /api/v1/workflows/{workflow_id}/copilot/edit/stream
workflow_generate_stream.py
  -> 调用 copilot_service.edit_workflow_with_copilot(...)
copilot_service.py
  -> 根据 conversationId 读取指定会话
  -> 注入最近历史消息
  -> AgentRuntime.run(...)
  -> supervision 验证是否真的调用工具并产生 diff
  -> 必要时自动 retry 一轮
  -> 保存 assistant message / toolCalls / workflowDiff
workflow_generate_stream.py
  -> 将活动、步骤、subagent、tool 事件流式发回前端
```

注意：
- 修改链路不是固定写死流程，主智能体仍会自主决定是否调用 workflow、knowledge、browser。
- 但当前服务端又加了一层确定性监督，用来防止“只说改了、实际没改”的情况。

### 5.3 工作流运行 SSE

```text
前端
  -> POST /api/v1/workflows/{workflow_id}/run/stream
workflow_stream.py
  -> workflow_service / workflow runtime
  -> GraphPlanner 构建计划
  -> 按节点执行 handler
  -> 持久化 WorkflowRun / WorkflowStepRun
  -> 按节点推送 SSE 事件
```

## 6. 与 Sim 的对齐情况

当前已对齐的部分：
- 主智能体 + 子智能体的多智能体组织方式
- 单工具 `edit_workflow` 批量编辑模式
- workflow 级会话与消息持久化
- SSE 实时回传主智能体、子智能体、工具执行进度
- 后端对编辑结果做确定性验收，而不是只信自然语言总结

当前仍需继续完善的部分：
- 人工审核策略、预览持久化和确认审计
- 长会话 summary / memory 压缩的端到端验证
- 工具并行执行
- browser 子智能体化
- 更完整的凭据、VFS、沙箱和长任务治理

## 7. 当前文档与代码对齐结论

本次校对确认，旧版文档里以下描述已失真并已按代码修正：
- `GET /healthz` -> 实际是 `GET /health`
- `model-configs` 路由 -> 实际是 `/api/v1/model/*`
- `/workflows/{id}/save` -> 实际是 `PUT /workflows/{id}/state`
- `workflow_generate_stream.py` 用 `conversationId` 区分生成/编辑 -> 实际是两个独立 SSE 端点
- `copilot_service.py` 负责 SSE 流输出 -> 实际是服务层做业务编排，SSE 在 API 层包装
- 会话挂在 `workflow_repository.py` -> 实际已有独立 `conversation_repository.py`
- 日志为 structlog / JSON -> 实际是彩色控制台 + 文件滚动日志

这份文档后续应以当前代码为准维护，不再混入未落地设计。
