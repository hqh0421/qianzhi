# 千智代码事实基线

> 文档元数据：文档版本 1.0｜适用产品版本 跨版本｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [文档总入口](README.md)

校准日期：2026-08-23
事实源：当前工作区 `backend/app/`、`backend/runtimes/`、`backend/migrations/`、`frontend/` 与自动化测试
用途：统一产品、技术、架构和进度文档中的当前实现口径；本文是“代码事实”的跨模块摘要，不是技术细节说明书。

## 1. 阅读规则

文档发生冲突时按以下顺序判断：

1. 当前代码、数据库迁移和测试是实现事实源。
2. 本文记录跨模块事实摘要。
3. `docs/tech/` 描述当前技术实现和明确边界。
4. `docs/progress/` 顶部总览描述当前状态；带日期的旧章节是历史记录。
5. `docs/prd/` 描述产品目标，不能被当成已实现能力清单。
6. `docs/reference/` 是外部方案调研，不代表千智已经实现。

## 2. 当前系统拓扑

```text
浏览器（Next.js 15 / React 19）
  ├─ 普通 API：/api/v1/* → Next rewrite → FastAPI
  └─ SSE：浏览器直连 FastAPI，携带 Cookie、CSRF 与 X-Workspace-ID

FastAPI
  ├─ Identity / Workspace / RBAC / Audit
  ├─ AgentRuntime / Agent Sessions / Conversations / Workspace Agents
  ├─ Workflows / Workflow Apps / Workflow Tools / Schedules / Checkpoints / Runs
  ├─ Knowledge / RAG / Graph RAG / Celery indexing
  ├─ Workspace Files / MinIO
  ├─ Model Catalog / encrypted BYOK
  ├─ Dynamic Tools / MCP / Skills
  └─ Integrations（7 家已连接厂商：Gmail、Google Calendar、Outlook、GitHub、Notion、飞书、钉钉；11 个目录插件；26 个显式绑定动作）

基础设施
  ├─ PostgreSQL + PgVector
  ├─ Redis / Celery
  ├─ MinIO
  ├─ qianzhi-skill-runner（受限 Python Skill 执行）
  └─ SearXNG
```

完整路由注册见 `backend/app/main.py`。新增或下线路由必须以代码注册为准。

## 3. API 与数据模型事实

### 3.1 已注册 API 域

| 域 | 前缀 | 当前事实 |
| :--- | :--- | :--- |
| 身份与工作区 | `/api/v1/auth` | 注册、登录、refresh、退出、密码、工作区、成员、邀请、能力、审计、审计导出 |
| 模型 | `/api/v1/model` | 工作区模型目录、默认模型、Provider 测试、BYOK、停用影响分析与确认门禁 |
| Agent | `/api/v1/agents` | 普通与 SSE 对话、运行时调度、动态工具、租户绑定运行事件游标重放及有界保留 |
| Agent Registry | `/api/v1/agents/registry` | MCP Server/Tool、Skill 管理、内置子智能体、Workspace Agent 定义/发布/绑定/运行 |
| Agent Sessions | `/api/v1/agents/sessions` | 多 surface 会话解析 |
| 集成目录 | `/api/v1/integrations` | 插件目录/安装、厂商配置、OAuth 回调、Connection、动作绑定/执行、验收、升级/回滚、统一动作 Trace |
| 会话 | `/api/v1/conversations` | 工作区隔离的会话和消息 |
| 工作流 | `/api/v1/workflows` | CRUD、运行、生成、流式、审批恢复、显式取消/重试、Checkpoint、Schedule |
| Workflow Apps | `/api/v1/workflow-apps` | 工作流应用的发布与访问面管理 |
| Workflow External | `/api/v1/external` | 工作流外部 API 调用 |
| 知识库 | `/api/v1/knowledge-bases` | 文档、索引、检索、统计、查询日志、Graph RAG |
| 文件 | `/api/v1/files` | 临时文件、会话附件、工作区文件库 |
| 数据表 | `/api/v1/tables` | 工作区数据表、列/行管理、过滤排序、批量操作与 CSV 导入导出 |

### 3.2 主要持久化模型

当前 ORM 包含：

- 身份：`users`、`workspaces`、`workspace_members`、`auth_sessions`、`password_reset_tokens`、`workspace_invitations`、`audit_logs`。
- Agent 与会话：`conversations`、`conversation_messages`、`agent_runtime_states`、`agent_run_events`；
  以及 `workspace_agents`、`workspace_agent_revisions`、`workspace_agent_bindings`（工作区自定义智能体定义与绑定）。
- 工作流：`workflows`、`workflow_nodes`、`workflow_edges`、`workflow_runs`、`workflow_step_runs`、`workflow_checkpoints`、
  `workflow_schedules`、`workflow_tools`、`workflow_tool_revisions`、`workflow_tool_api_keys`。
- 知识库：`knowledge_bases`、`knowledge_documents`、`document_segments`、`knowledge_process_rules`、
  `knowledge_queries`、`embedding_caches`、`graph_entities`、`graph_relations`、`graph_facts`、
  `graph_build_runs`、`graph_document_versions`、`graph_extraction_candidates`。
- 数据表：`data_tables`、`data_table_rows`。
- 文件与配置：`workspace_files`、`model_configs`、`model_provider_configs`、`dynamic_tools`、
  `workspace_mcp_servers`、`workspace_mcp_tools`、`workspace_skills`、`integration_installations`、
  `integration_provider_configs`、`integration_oauth_states`、`integration_connections`、`integration_credentials`、
  `integration_action_bindings`、`integration_action_executions`、`integration_action_traces`、`integration_release_operations`。

当前仍未实现：通用 Credentials 表、平台内置 Skill 目录表、Skill Run 表、工作流预览专表。

## 4. 用户与工作区事实

### 4.1 注册和工作区数量

- 注册请求必须包含 `workspace_name`。
- 注册事务创建一个用户、一个初始工作区和一条 `owner` 成员关系（`backend/app/services/identity_service.py:375-384`）。
- 新用户不是固定创建“`default` 工作区 + 新工作区”两个空间。
- 用户主动调用创建工作区接口或接受邀请后，才会拥有更多工作区。

### 4.2 `default` 工作区兼容逻辑

- `default` 是旧单工作区数据的兼容工作区 ID，不是新用户的通用回退值。
- `default` 兼容逻辑通过代码中的 `identity.py` ContextVar 与列表排序（`identity_service.py:303`）维持；基线不再指向具体迁移编号，因为历史兼容逻辑可能分散在多个迁移与启动兼容检查中。
- 迁移前已有用户可能同时拥有 `default` 和注册创建的工作区；迁移后新注册用户仍只创建自己的初始工作区。
- 工作区列表将 `default` 排在最前，仅影响排序，不会在请求时自动改变资源归属。

### 4.3 当前工作区解析

- 服务端资源请求优先使用 `X-Workspace-ID`，否则使用 HttpOnly `qianzhi_workspace_id` Cookie。
- 前端通用 API 从 localStorage 的 `qianzhi_workspace_id` 设置 `X-Workspace-ID`。
- 登录接口把服务端工作区 Cookie 设置为工作区列表第一项；前端会保留仍有效的 localStorage 选择。
- 因此排障时必须同时核对成员关系、请求头、Cookie、localStorage 和资源 `workspace_id`，不能把“列表为空”直接判断为数据删除。

### 4.4 权限与安全现状

- 固定角色：`owner`、`admin`、`editor`、`member`、`viewer`。
- `require_member` 和 capability API 已落地；工作流、知识库、模型、会话、文件以及 MCP/Skill 主链已接入工作区隔离。
- Cookie 会话使用 access/refresh 轮换；非安全方法执行 CSRF 校验。
- 登录限流已实现（`backend/app/services/identity_service.py:218`，`test_login_rate_limit.py`）。
- 审计导出已实现（`backend/app/api/v1/identity.py:522-559`）。
- 设备/IP 风控、完整 IDOR 自动化矩阵、审计告警仍未完成。

## 5. Agent 与会话事实

- 统一入口使用 `AgentRuntime` 多步工具调用循环。
- surface 包含 `workspace_agent`、`workflow_copilot`、`file_agent`、`knowledge_agent`，以及工作区自定义智能体的 `user_agent`、`user_agent_trial`。
- `workspace_agent` 前置确定性保守路由：首轮、高置信、单领域、只读的 research /
  knowledge / file / data 请求可直达对应子智能体；多轮、写操作、工作流、Skill、跨领域、附件/资源上下文、
  审批恢复和低置信请求进入超级智能体。
- workflow、knowledge、research、rpa、file、data、skill 七个内置子智能体已实现；主智能体默认
  只持有七个子智能体入口和 `search_tools` / `load_tool_detail`，不直接持有领域内部工具。
  开放网络工具只属于 research，
  主智能体不能直接调用 `web_search`、`web_fetch`、站内搜索、公开 API 复现或浏览器提取。
- 工作区自定义智能体（`workspace_agents`）发布后可绑定到超级智能体，作为额外子智能体运行；
  其 `toolNames` 由发布时的工具目录决定，不受上述 9 个内置入口限制（详见 `docs/tech/agent/AGENT_ARCHITECTURE.md` 变更控制）。
- research / knowledge 预执行结果固定升级超级智能体审核；file / data 只有在执行成功、
  内容非空且无需续传/审批时直接返回。升级时预执行调用、引用和 token 消耗合并到最终响应。
- 路由决策通过 `structured.routeDecision`、消息 metadata 和
  `route:decided` / `route:escalated` SSE 事件保留。
- Agent 与工具失败可降级为 Observation；模型或传输致命错误才终止整轮。
- 主 Agent 与工作流 Copilot 共用强制意图确认协议；模糊指代、多种合理解释或缺少用户偏好时，
  确认前不调用执行型工具、不委派执行任务、不写入，只读查询不能替用户做选择。
- 七个内置子智能体、发布智能体和内联 Agent 共用子智能体确认协议；任务契约不完整时返回
  `[需要澄清]`。快速路径识别该标记后升级超级智能体，由统一入口向用户二次确认。
- 七个内置子智能体默认 `executionStrategy=auto`；确定性复杂度评分让简单任务直接进入 ReAct，
  复杂任务先进行独立无工具规划，再进入执行循环。主 Agent可显式覆盖，工作区自定义/内联 Agent
  可配置 `auto / react / plan_and_execute`，缺失时默认 `auto`。
- Plan-and-Execute 计划最多 8 步；工具失败或显式计划失效信号最多触发一次重规划。策略决策、
  score/signals、计划来源、步骤数和重规划原因进入 progress 与 execution report；审批恢复保存当前
  策略和计划并直接重放已批准工具，不重新规划。
- Agent 人工审核卡片同时支持“批准并继续”和“不批准并给出建议”。拒绝建议必填；服务端不执行原
  待审批工具，而是写入拒绝 Observation、持久化 `approvalAudit` 并让 Agent 按建议重新规划。前端
  新增实现收口在 `features/conversations`，首页只保留统一发送装配，未新增 CSS。
- 会话和消息持久化到 PostgreSQL，支持会话并发锁、自动标题、基础幂等和上下文压缩。
- 默认 Runtime、子智能体、knowledge/file 直连聊天、自动标题和上下文摘要在外部模型等待前结束活动数据库事务；写入采用 step-scoped transaction，不能再假设整轮失败会回滚之前已提交的步骤。
- 新空对话采用懒创建，没有用户消息时不持久化空会话。
- 完整 trace tree、统一工具预算策略和可学习路由尚未生产化；当前使用确定性置信规则作为固定基线。
- `backend/app/core/agent/harness/` 已有内部 Phase 1 骨架：`create_agent()` 可把额外工具和
  一级子智能体注入现有 `AgentRuntime`，`MockBackend` 与场景包 loader/runner 支持外汇示例。
  2026-09-03 V2 增量已接入 Framework 契约、Runtime lifecycle、配置指纹、恢复范围校验、
  Harness 高码入口和 ContextMiddleware（宿主授权记忆/Skill 内容、长工具结果归档）。
  LangChain/LangGraph/PostgreSQL saver 已进入正式生产依赖；`20260906_0060` 固定 Native checkpoint/工具账本 schema，API lifespan 统一持有并校验 saver。
  权限 deny/require_approval 与 Mock 写操作审批已执行；无效路径配置明确拒绝。
  完整 eval、跨会话记忆、Workspace/Sandbox backend、Agent Package/CLI/Git 和跨实例生产恢复仍待验收。
  当前边界见[三层方案](tech/agent/AGENT_THREE_LAYER_ARCHITECTURE.md)。

## 6. 文件与附件事实

- 工作区文件使用 `workspace_files` 持久化；新 MinIO 对象统一使用
  `workspace/{workspace_id}/{domain}/...` 隔离，当前覆盖 `files`、`knowledge`、`skills`
  和 `temp`。
- 对象键由统一构造器生成，工作区名称不进入权限边界；旧 `knowledge_uploads/` 等对象仅保留数据库已授权资源的读取兼容。
- 文件库支持上传、列表、创建文本、创建文件夹、读取、更新、重命名、移动、删除和下载。
- 永久删除前按工作区计算知识库、工作流、用户智能体和会话元数据引用，返回确定性 `impactHash`；有引用时服务端要求匹配哈希，确认删除后直接关联的知识库文档进入明确 `error` 状态。
- Agent 文件工具共 14 个：读取、内容提取、写入、追加、抓取、压缩、解压、分享、重命名、删除、移动、列表、建文件夹和补丁编辑。
- 主页面会话上传直接创建 `workspace_files` 正式资产，返回真实 `file_*` ID，并标记 `context/source=chat_attachment`。
- Agent 解析新附件时按当前 `workspace_id + file_id` 读取；无法证明工作区归属的旧全局 `chat_attachments/` URL 在生产请求中拒绝读取并要求重新上传。
- 当前附件发送时同步解析，单附件正文最多注入约 12,000 字符；解析缓存、按问题检索、页码引用和会话后续轮次自动复用仍待开发。
- 上传仍将文件整体读入内存；正式流式上传、病毒扫描和完整生命周期治理尚未完成。

## 7. 工作流事实

- 工作流定义、节点、连线、运行和步骤运行已持久化。
- 执行前使用 Registry 和 guardrails 校验节点类型、拓扑、handle 与变量引用。
- 可失败节点统一暴露 `error` 控制流端口：失败时只路由到显式 `error` 出边，被接住的失败不计入运行失败。分类器按 `categories`、路由器按 `routes` 生成动态分支端口，GraphPlanner 校验 sourceHandle 命中已声明分支；lint 诊断缺 error 出边与未连线分支（均非阻断）。
- `edit_workflow` 是工作流 Copilot 的稳定写入协议；模型不直接绕过预览确认写库。
- Checkpoint、数据库预览事务、持久化审批恢复和前端确认链路已实现。
- 流式运行断开会持久化最终取消态；普通 Run 支持按 `runId + workspaceId` 显式取消，失败/取消/过期运行可从日志入口从头重试。跨实例任务协调进入 V2。
- 当前节点目录中所有类型均具备 Catalog 声明与 Registry Handler；缺失 handler 的节点类型在执行前被硬拒绝，不存在显式 stub handler。
- `human_in_the_loop`、`tts`、`file-search` 在后端与前端 registry 中均无对应节点类型，无法出现在画布上。
- 独立预览表、多实例确认共享、完整恢复补偿和企业级调度仍未完成。
- `backend/app/services/workflow_service.py:2439-2716` 仍保留早期集中式 `_execute_node()` 死代码，运行时不使用，但需清理。

## 8. 知识库与 RAG 事实

- 文档上传、解析、分段、Embedding、PgVector、关键词检索、混合检索、重排、元数据过滤和查询日志主链已实现。
- 支持异步索引、父子分段、多知识库检索、Embedding 缓存、结果格式化、解析器路由和 RAPTOR 基础能力。
- 前端具有知识库列表、创建向导、文档详情、分段、命中测试和统计页面。
- Graph RAG PostgreSQL 模型包含实体、关系、事实、构建运行、文档版本和 LLM 抽取候选；`GraphService` 保留显式 `主体 -- 关系 --> 客体` 构建用于确定性验证，并支持隔离查询、PgVector 证据融合、版本/回滚和孤儿事实软隔离。候选与灰度配置由 `20260811_0046` 管理，`20260811_0047` 补齐时间字段注释；候选表 23/23 列有注释。
- `GraphExtractionService` 默认拒绝 LLM 抽取，按知识库/文档灰度限制模型、token、候选和分段。JSON 修复默认 0、上限 2；失败重放只接受历史运行 ID 并重新校验来源，保守本地修复优先于额外 LLM。候选不自动生成事实；别名仅在规范等价或审核人显式确认时合并。候选级消歧建议支持作用域内排序、人工反馈审计与回显，反馈固定不执行自动合并或事实变更。
- Graph RAG P1 把权限过滤后的 PgVector 命中作为最多两跳扩展锚点；外部 segment ID 再按当前作用域和启用来源求交。向量 `top_k` 与图事实 `graphMaxResults` 独立，后者再受 `graphMaxNodes`、超时和上下文 token 门禁约束，所有预算写入 `knowledge_queries.retrieval_config`。低 Top-K 真实难例验证混合 Recall@K 从 0.5 提升到 1.0。
- Graph RAG 评测器支持路由、纯向量/混合 Recall@K、召回提升、引用、关系事实/三元组、人工答案、超时/截断、检索/生成/端到端 P50/P95、token 和每问成本；缺失观测门禁失败。
- 四个 `reference-projects/` 仓库是固定 commit 的浅克隆研究快照，未被应用代码导入；许可证、版本、锁依赖和漏洞扫描记录见 `docs/reference/GRAPH_RAG_REFERENCE_PROJECTS_COMPLIANCE.md`，当前均未获生产依赖准入。
- Agent 知识工具 knowledge_search 已透传 Graph RAG 路由、图谱事实、合并上下文、引用、超时和预算观测；普通向量/关键词链路保持不变。
- `docs/progress/RAG_PROGRESS.md` 后半部分保留了分阶段研发记录；当前状态以该文档顶部总览和本文为准。

<!-- graph-scale-benchmark-20260811 -->
### Graph RAG 规模验证（2026-08-17）

- `GraphService.search_hybrid()` 已从高扇出集合直接连接改为两阶段事实读取：按 `source_segment_id`/`relation_id` 和完整工作区、知识库、有效时间、启用文档/分段范围预取有限 fact ID，再水合实体、来源与二跳事实；最终查询保留二次来源校验。
- `backend/evals/benchmark_graph_postgres.py` 提供真实 PostgreSQL、事务回滚式图遍历基准和数据库阶段 P95 画像，硬限制最多 50000 条事实、500 次迭代，超时/取消阶段同样记录完成状态。
- 正式报告已更新：1000 条事实 30 次 P95 117.265 ms；5000 条高扇出事实 20 次 P95 263.102 ms。两档超时率 0、最小结果数 20、质量门禁通过且事务已回滚。
- Graph RAG 专项回归为 72 passed，Ruff 与 Python 编译通过。该结果关闭当前合成规模超时项，但不替代真实生产容量验证，也不触发专用图存储迁移。

## 9. 模型与配置事实

- 模型配置按工作区隔离，覆盖 LLM、Embedding 和 Rerank。Ollama 非流式调用使用原生 `/api/chat`，默认关闭 thinking，并记录 prompt/eval token；本机模型成本按 0 记录。
- Provider/模型目录、默认模型、连接测试和 BYOK 已实现。
- 停用模型前会查询知识库、工作流和用户智能体引用；存在影响时需要提交与当前引用集合匹配的 `impactHash`，避免检查后资源变化造成误停用。
- API Key 使用应用加密密钥加密落库，读取接口脱敏，不回传完整密钥。
- 当前模型密钥和三方应用 Connection 已有专用加密字段，但可供任意插件/MCP 复用的统一 Credentials 表仍未实现。

## 10. 插件、Skill 与 MCP 事实

- `/integrations` 已完成 7 家厂商连接主链：插件市场负责目录/安装，“我的插件”负责安装生命周期，
  应用授权负责厂商配置、Connection 和动作开关，自定义集成独立负责 MCP Server/Tool；以上均已接入真实服务端状态。
- `integration_installations` 记录工作区对 11 个目录插件的安装状态；写入路径需要 `integration.manage`、CSRF，并记录安装、启停和卸载审计。安装本身不产生账号授权。
- `integration_provider_configs` 以现有 `EncryptedString` 加密 Client Secret，且必须配置 `API_ENCRYPTION_KEY` 才允许写入；概览 API 不返回任何 Client ID 或 Secret。写入需要 `integration.manage`、CSRF 和审计。它是厂商应用配置，不是用户账号连接。
- 不存在 `plugin_catalog_items`、`plugin_versions` 和通用 MCP Credential 表。
- Gmail、Google Calendar、Outlook、GitHub、Notion 支持个人 OAuth；飞书/钉钉支持工作区企业应用 Connection。
  GitHub 与 Notion 使用官方远程 MCP，其余五家使用原生 Connector。
- 26 个动作显式绑定并执行 owner/工作区权限、Scope 与审批复核；11 个写入/外发动作即使在 `full_access` 下也固定逐次审批，token 不进入 API、日志或模型。
- 26 个官方动作统一写入 `integration_action_traces`，可按工作区检索成功/失败、延迟、错误码、安装版本与来源，并聚合成功率和平均延迟；请求参数、正文和凭据不进入 Trace。
- 跨进程刷新锁已实现（`backend/app/services/integration_refresh_lock_service.py`），默认可配置开启。
- 厂商租户验收探针框架、集成升级/回滚/发布签名与市场版本治理已实现；真实厂商租户验收、Webhook、细粒度 Connection grant、后台 Workflow 身份仍待完善。
- 动态工具支持 HTTP、MCP 和 Skill 三类。
- 工作区 MCP Server、MCP Tool 和 Skill 具备持久化管理与工作区隔离。
- 支持兼容 SkillHub API 的远程安装、GitHub 安装、包来源和供应链元数据。
- 支持本地 Markdown、ZIP 和 `.skill` 包上传；完整 Skill 包存入工作区 MinIO。
- Skill 子智能体通过 `load_user_skill` 渐进加载指令和文本资源；带声明式 Python 入口的
  Skill 可通过 `run_user_skill` 调用独立 `qianzhi-skill-runner`，主智能体不直接调用这些工具。
- 工作区 Skill 的创建和更新由 Skill 子智能体使用
  `create_workspace_skill` / `inspect_workspace_skill`：
  仅可委托已验证的内置 `skill-creator`；同名创建拒绝覆盖，更新必须提供检查返回的
  `contentHash`，并支持以 `iteration_notes` 形成真实试用后的迭代闭环。
- runner 每个实例串行执行一个任务；执行产物注册为 `WorkspaceFile`，通用超级智能体
  对话提供工作区鉴权下载。
- 仓库级平台内置 Skill 目录和首个 `skill-creator` 已实现，首次使用会按工作区物化到
  MinIO，已有内置包可显式同步；`run_user_skill` 只允许执行 `trust_status=verified`
  的 Skill，未验证包不会进入可执行工具目录。独立多版本目录/安装 API、发布签名、
  Skill Run 审计和不可信代码强隔离仍未实现。
- 动态 HTTP 与 HTTP MCP 工具在执行期和每次重定向前都执行统一出站 URL/解析地址校验，默认拒绝非 HTTPS、私网、回环和保留地址；客户端禁用环境代理和自动重定向。动态 MCP 即使使用模板化服务地址，也会在运行时重新校验，不能由请求参数绕过保存阶段门禁。
- MCP 当前是工具调用子集，不是完整 MCP Host；Resources、Prompts、OAuth 自动发现、Sampling、Elicitation、Tasks、完整恢复和工具级审批尚未实现。

## 11. 前端事实

- 工作台、对话、工作流画布、知识库、文件库、数据表、运行日志、模型设置、工作区设置、集成管理和账号安全页面已存在；集成页已贯通 Gmail、Google Calendar、Outlook、GitHub、Notion、飞书、钉钉的安装、配置、连接与动作管理。
- 普通 API 统一通过 `lib/api.ts` 注入工作区和 CSRF；SSE hooks 直连 FastAPI。
- 会话 store 使用包含工作区和 surface 的 context key，避免主页面与工作流助手串台。
- 文件库视觉已在 2026-07-16 对齐知识库管理页，并展示会话上传来源。
- 数据表首版已实现列表与详情工作台、列/行编辑、筛选排序、批量操作、CSV 导入导出、
  Agent `table` 工具和工作流 Table 节点；公式列、视图权限、实时协作和大表数据库下推仍待增强。
- 统一组件库、全局搜索和完整长任务运营看板尚未实现。

## 12. 当前验证基线

仓库已有针对以下边界的测试：

- 文件、模型、会话的工作区隔离。
- 数据表必填约束和元数据更新。
- Skill `verified` 执行门禁、工具注册与内置包生命周期。
- 身份安全控制（含登录限流、密码重置限流、成员权限、能力、审计日志）。
- 工作流 Pinning、取消、Schedule、预览事务、作为工具发布。
- Graph RAG P0/P1、抽取治理、Postgres 规模基准。
- 工作区自定义智能体目录与运行时（新增，覆盖 `workspace_agents` 主链）。
- 数据库迁移保持单一链，当前 head 为 `20260823_0053`：`0052` 增加统一动作 Trace，`0053` 幂等修复 stamp 发行数据库遗漏的数据表索引/注释；真实 PostgreSQL 的 `upgrade/check/current` 已通过。
- 完整后端、前端类型/生产构建、真实平台注册/核心模块和成员生命周期/权限边界均已执行；当前 V1 PRD 边界内没有未闭环功能块。

**以下功能已实现，但暂缺专项测试，不能视为已验收：**

- Web 搜索无响应引擎处理（功能在 `backend/app/core/agent/tools/web_search.py`，无对应测试）。
- 工作流列表性能（无性能/查询数断言）。
- 附件解析（功能在 `backend/app/services/agent_attachment_service.py`，无对应测试；工作区文件读取已有测试）。

文档同步不等于生产就绪。模块是否完成仍需结合自动化测试、真实服务回归、迁移执行状态和部署配置判断。

## 13. 文档审阅覆盖

本轮已逐类审阅 `docs/` 下全部 Markdown 文档：

| 文档域 | 审阅结果 |
| :--- | :--- |
| `docs/prd/` | 描述产品目标，不能当作已实现能力清单。 |
| `docs/tech/` | 描述当前技术实现和明确边界；事实变更时需同步更新。 |
| `docs/progress/` | 顶部总览描述当前状态；带日期的旧章节是历史记录。 |
| `docs/reference/` | 外部方案调研，不代表千智已经实现。 |

图片 `docs/logo-preview.png` 不承载架构或进度事实，无需修改。
