# 千智后端开发进度台账

更新时间：2026-08-23

## 2026-08-23 Registry 搜索与安装预览

- 新增开放 Registry 搜索适配与 `/agents/registry/skills/registry/search` 查询入口，兼容常见 `items/data` 响应并统一 namespace、slug、版本和描述字段。
- 新增 `/agents/registry/skills/preview`：复用安装下载、SSRF 防护、重定向限制、压缩包安全校验和内容哈希计算，但不写数据库或对象存储。
- 集成中心增加“搜索 → 选择 → 预览校验 → 安装”交互；预览明确显示包哈希、大小、Runner 入口和 `unverified` 状态。

## 2026-08-23 V1 引用门禁、插件 Trace 与运行治理

- 文件永久删除和模型停用新增统一影响分析：覆盖知识库、工作流、用户智能体和会话附件元数据，返回确定性 `impactHash`；存在引用时服务端强制要求匹配哈希，避免检查后引用变化。
- 文件确认删除后，直接关联知识库文档进入 `error` 状态并给出恢复提示；模型停用不会静默改写引用资源。
- 新增 `integration_action_traces` 与迁移 `20260823_0052`，26 个官方 Connector 动作统一记录成功/失败、延迟、错误码、版本和来源；检索接口返回总体成功率与平均延迟，不保存参数、正文和凭据。
- 普通 Workflow Run 新增显式取消和失败/取消/过期运行重试；取消按 `runId + workspaceId` 限定，最终状态继续落入运行记录。跨实例协调仍按 V1/V2 边界留给 V2。
- 前端停止动作接入显式取消接口，运行日志为失败/已停止记录提供“从头重试”入口。
- 新增迁移 `20260823_0053`，幂等修复发行包 stamp 数据库缺失的 `data_tables` / `data_table_rows` 索引与字段注释；真实 PostgreSQL 上 Alembic 单 head、升级、模型差异和当前 head 均通过。
- 当前完整后端回归：`564 passed, 1 skipped`；V1 关键回归：`43 passed, 1 skipped`；前端 TypeScript 与生产构建通过，真实浏览器平台验收 `2 passed`、成员生命周期验收 `3 passed`。

## 历史基线（2026-08-03）

- 完整后端测试：`255 passed, 1 skipped`；前端 TypeScript 检查通过。
- 节点注册表对 `parallel`、`human_in_the_loop`、`tts` 提供明确的失败 Handler，避免未注册节点被误认为可执行；
  真实并行、人工审核节点和语音合成执行器仍保持未实现状态。
- 集成目录版本已成为安装记录的单一来源，新增插件不再在安装服务中硬编码版本。

### 2026-07-31 V1 超级智能体工具收口与架构冻结

- 主智能体默认工具面已固定为 workflow、knowledge、research、file、data、skill 六个
  领域子智能体入口和 `search_tools` / `load_tool_detail` 两个受控发现入口。
- 文件、数据表、Skill、工作流和开放网络内部工具由对应子智能体独占；discovery 不能把
  领域内部工具重新加载给主智能体。
- 首轮、高置信、单领域、只读的 knowledge、research、file、data 可由代码优先路由直接
  预执行；knowledge/research 固定回主智能体审核，file/data 完整且无需审批时可直返。
- 产品、技术和事实口径已固化到
  [`AGENT_V1_ARCHITECTURE_BASELINE.md`](../tech/AGENT_V1_ARCHITECTURE_BASELINE.md)。
  下方旧日期章节是演进记录；与当前架构冲突时以顶部状态和冻结基线为准。

### 2026-07-30 Gmail、飞书、钉钉 P0 集成完成

- 新增 `20260730_0029`，以空 `owner_user_id` 表达工作区共享 Connection/动作绑定；本地数据库已从 `0028` 升级到 `0029`，`alembic check` 无待生成变更。
- Gmail OAuth scope 补齐 `gmail.compose` 与 `gmail.send`，Connector 新增 RFC 5322 草稿和发送；启用写动作前复核实际 scope，既有只读连接需重新授权。
- 飞书、钉钉企业应用连接支持建立、按需/手动刷新和断开；凭据与 token 由服务端加密保存，工作区连接管理要求 `integration.manage`，刷新使用凭据行锁避免同一事务重复换 token。
- 动作目录共 11 项：Gmail 搜索/正文/草稿/发送，飞书消息/多维表格读写/文档，钉钉群消息/待办。写动作固定为 `approval_mode=always`，在 `full_access` 下仍需审批，运行时继续要求可信 actor。
- 安全边界补齐：个人 Gmail owner 隔离、工作区共享动作管理员配置、刷新/断开可见性过滤、Gmail header injection 防护、飞书/钉钉 P0 禁止 @所有人，token 不进入工具结果。
- 验证：三家定向回归 `44 passed`，完整后端 `214 passed, 1 skipped`；Ruff、`compileall`、Alembic 单 head/升级/模型差异和 `git diff --check` 均通过。
- 上线门禁：真实 Gmail 测试账号和飞书/钉钉测试企业尚未联调；Webhook、分布式刷新锁、细粒度 grant 与市场治理属于 P1/M4。

### 2026-08-03 API_ENCRYPTION_KEY 本地配置修复

- 本地 `backend/.env` 已生成随机 Fernet 密钥，服务端配置加载和加密/解密往返验证通过。
- 由于密钥在进程启动时加载，本地 FastAPI 已重启，`GET /health` 返回 `ok`；钉钉、飞书 Secret 配置保存路径现在可以进入加密落库流程。
- `backend/.env.example` 增加密钥生成命令；生产环境必须保留原密钥，不能用新的本地密钥覆盖已有加密数据。

### 2026-08-03 IntegrationConnection MissingGreenlet 修复

- 连接创建/刷新接口在提交后显式 `session.refresh(connection)`；连接列表、创建和刷新响应先读取已加载字段构造
  普通字典，再构造 `IntegrationConnectionSchema`，修复 `updated_at` 因数据库 `onupdate` 未加载而触发的
  异步 SQLAlchemy `MissingGreenlet`。
- 新增连接响应序列化回归测试；集成定向测试 `11 passed, 1 skipped`，本次改动文件 Ruff、`compileall`、
  `git diff --check` 通过。
- 全量测试当前为 `240 passed, 1 skipped, 1 failed`，失败项是既有会话授权测试引用不存在的函数名，
  不属于本次三方集成变更。

### 2026-08-03 IntegrationActionBinding MissingGreenlet 修复

- 动作绑定列表、Gmail 专用动作和通用动作启停接口统一使用活动 Session 内的字段字典序列化，提交后刷新绑定对象，
  修复 `IntegrationActionBindingSchema.updated_at` 的 `MissingGreenlet`。
- 定向测试 `19 passed`，本次改动文件 Ruff、`compileall` 和 `git diff --check` 通过。

### 2026-08-03 节点注册与集成版本基线收口

- 修复全量测试对已合并会话接口的旧函数名引用，补齐节点注册表中三个明确不支持节点的失败 Handler，
  避免测试收集 ImportError 和运行时未知节点。
- 集成 Catalog 增加严格 SemVer 版本字段，Gmail、飞书、钉钉安装记录从 Catalog 读取版本，安装版本来源统一。
- 验证：完整后端 `255 passed, 1 skipped`；集成目录、安装记录和节点注册定向测试 `14 passed`；本次改动文件 Ruff 和
  `git diff --check` 通过。

### 2026-08-03 IntegrationInstallation 响应稳定性修复

- 插件安装记录列表、安装和启用/停用接口统一改为字段字典序列化，提交后的安装记录显式刷新，避免
  `IntegrationInstallationSchema.updated_at` 的异步懒加载触发 `MissingGreenlet`。
- 集成市场、安装记录、连接和动作绑定回归测试 `23 passed`；API Ruff、前端 TypeScript 和 `git diff --check` 通过。

### 2026-07-30 工作流置顶与会话异步更新修复

- 新增工作流 `pinned_at` 字段、`20260730_0028` 迁移、初始化 SQL 和 `PATCH /workflows/{workflow_id}`；迁移已从 `0027` 应用至 `0028`，接口要求 `workflow.edit`、CSRF 和当前工作区归属校验，并记录置顶/取消置顶审计事件。
- 工作流保存请求模型兼容接收可选 `pinned/pinnedAt` 列表元数据，解决完整工作流对象触发的 422；`PATCH /workflows/{id}` 同时支持独立更新名称或置顶状态，重命名不再触发图结构校验。
- 工作流列表按置顶时间、更新时间排序；普通画布保存响应继续携带置顶状态，避免保存后前端丢失 Pin 标识。
- 会话 PATCH 在提交事务后显式 `session.refresh(row)`，再读取服务端生成的 `updated_at` 等字段，修复异步 SQLAlchemy 报错 `greenlet_spawn has not been called`。
- 首次对话由前端在 Agent SSE 前调用既有会话创建接口，后端提交真实会话后再承载流式请求，确保生成期间历史项可查询。
- 定向测试覆盖会话 refresh 顺序、工作流名称/置顶元数据更新、保存兼容契约、迁移/接口权限、发送前创建历史及上下文迁移：`18 passed`。

### 2026-07-30 会话重命名与置顶

- 新增 `PATCH /conversations/{conversation_id}`，支持在当前工作区内更新会话名称和置顶状态；写请求继续要求 `workflow.run`、CSRF 与工作区归属校验。
- `conversations.pinned_at` 通过迁移 `20260730_0026` 持久化；会话列表按置顶时间、最近更新时间排序，取消置顶后恢复普通排序。
- 更新操作写入 `conversation.updated` 审计事件，只记录变更字段名，不记录会话名称；定向授权与 Repository 测试共 `6 passed`。

### 2026-07-30 会话尾部回退

- 新增 `DELETE /conversations/{conversation_id}/messages/{message_id}/tail`，按当前工作区校验会话和消息归属，只允许回退到用户消息。
- Repository 按 `created_at + id` 稳定排序删除目标消息及其后的会话尾部，并清空 `summary`、`memory`；回退首轮时标题恢复为 `新对话`。
- 回退操作要求 `workflow.run` capability 与 CSRF 校验，并写入 `conversation.rewound` 审计事件，审计内容不包含用户输入正文。
- 已补充授权边界和 Repository 行为测试：目标测试共 5 项通过；完整后端测试为 `168 passed, 1 skipped`。

### 2026-07-30 三方应用插件市场 M0

- 新增工作区成员可读取的 `GET /api/v1/integrations/catalog`，提供 Gmail、飞书、钉钉、
  Notion、Slack、Shopify 的官方目录信息；支持关键词、分类与来源筛选。
- 目录服务仅提供代码内置的只读展示元数据，未写入数据库，也不包含安装、OAuth、凭据或令牌；
  后续将按 M1/M2 设计补齐安装记录和加密 Connection。
- 新增目录服务单测，覆盖关键词、分类、来源筛选：`3 passed`。

### 2026-07-30 Gmail、飞书、钉钉安装记录 M1（第一阶段）

- 官方目录收敛为 Gmail、飞书、钉钉；三项均可安装，但不包含 OAuth、令牌或厂商 API 调用。
- 新增 `IntegrationInstallation`、Repository、Service、`integration_installations` 迁移和初始化 SQL；
  安装记录按工作区与插件唯一，支持待配置、停用和重新启用。
- `/api/v1/integrations/installations` 提供列表、安装、启停和卸载；写路径复用 `integration.manage`、
  CSRF 与 `AuditLog`，且不保存密钥、请求头或外部账号数据。
- 验证：安装服务及目录测试 `7 passed`，`alembic upgrade head`、`alembic check` 均通过。

### 2026-07-30 三方应用凭据配置 M2（底座）

- 新增 `IntegrationProviderConfig` 和 `integration_provider_configs`，按工作区记录 Gmail、飞书、钉钉
  的厂商应用 Client ID、加密 Client Secret、授权模式与启用状态；不复用 MCP headers 或插件配置字段。
- 提供成员可读的配置概览与管理员可写的 `PUT /integrations/provider-configs/{provider}`；概览不包含
  Client ID/Secret，首次写入必须提供 Secret，后续空值更新保持原密文，并记录审计日志。
- 已应用迁移 `20260730_0023`，相关服务测试扩展至 `10 passed`；OAuth state、Connection、token 刷新
  和厂商 Adapter 仍未实现。

### 2026-07-30 Gmail OAuth 个人连接 M2

- 新增一次性 `integration_oauth_states`、用户归属的 `integration_connections` 与加密
  `integration_credentials`，通过 `20260730_0024`、`20260730_0025` 迁移；原始 state 不持久化，
  PKCE verifier 与 token bundle 均由 `API_ENCRYPTION_KEY` 加密。
- Gmail 授权入口会验证成员身份、当前工作区安装和启用状态、厂商应用配置；回调路由不信任浏览器传入的
  workspace/user，而是一次性消费 state 后交换 code、写 Connection/Credential 和审计日志。
- 当前只请求 `gmail.readonly`；连接查询按 `workspace_id + owner_user_id` 过滤，响应没有 access/refresh
  token、Client ID 或 Secret。刷新、撤销、动作 Adapter 与飞书/钉钉企业连接仍待实施。

### 2026-07-30 Gmail 令牌生命周期 M2

- Gmail Connection 支持显式刷新和断开：刷新令牌有效时原子更新加密 token bundle 与过期时间；
  `invalid_grant`/`invalid_token` 将连接置为 `reauth_required`，不会静默删除记录。
- 断开操作调用 Google revoke endpoint，确认成功或令牌已失效后才删除本地 Connection/Credential；传输和
  非预期厂商失败保留本地记录以供重试。两条路径按个人 owner 隔离并写入审计日志。

### 2026-07-30 Gmail 只读 Connector M3（第一步）

- 新增 `GmailConnectorService` 和 owner-scoped 邮件列表 API；服务端使用加密 Credential，必要时先刷新
  即将过期的 access token，再调用 Gmail message list 与 metadata 接口。
- 响应限于邮件元数据和摘要，最大 20 封；不会返回 token、正文、raw MIME 或附件。审计不保存邮件检索词。
- 当前尚未注册为 Agent/工作流 Tool，必须先把可信用户身份从入口传递到工具执行器，避免个人邮箱被同工作区成员调用。

### 2026-07-30 Gmail 个人动作绑定 M3

- 新增 `integration_action_bindings` 与迁移 `20260730_0027`；按 `connection_id + action_id` 保存启用/暴露状态，首期只读 `gmail.search_messages` 默认关闭。
- 动作绑定、Registry 加载和执行均按 `workspace_id + owner_user_id` 过滤。工具直调 API 与 Agent Runtime 从服务端认证上下文注入 actor ID，执行时再次校验 owner。
- 当前只在 Agent Runtime 与工具直调 API 暴露该工具；Workspace Agent 聊天和工作流 Tool 节点尚未传递可信成员 actor，因此不会加载个人 Gmail 工具。

### 2026-07-30 Workspace Agent 个人 Gmail 动作 M3

- 统一聊天的同步/流式 API 从认证工作区上下文取得成员 ID，并沿 `agent_chat_service`、Workspace Agent
  handler 与 `AgentRuntime` 传递为内部 `trusted_actor_id`；不接受客户端或模型提供的 actor。
- Runtime 仅为该成员加载其启用的 Gmail 动作绑定，执行器仍按 Connection owner 二次校验。工作流 Tool 节点、
  异步任务和 Copilot 没有可信个人 actor，继续不加载个人 Gmail 工具。

### 2026-07-30 Gmail 邮件详情 M3

- Gmail Connector 新增详情读取：只解析 `text/plain`，上限 20,000 字符；HTML/MIME 原文、附件和令牌始终
  留在服务端或被跳过。
- 新增 owner 独立启停的 `gmail.read_message` Agent 动作及详情 API，执行时继续要求 Runtime 注入匹配的
  认证成员 ID；搜索权限不会隐式授予正文权限。

### 2026-07-27 Skill 包、独立 Runner 与产物文件化

- 工作区 Skill 支持手工 Markdown、本地 Markdown/ZIP/`.skill` 上传，以及
  SkillHub、GitHub、URL 安装与来源同步；完整标准化包写入工作区 MinIO。
- `load_user_skill` 负责指令和文本资源的渐进加载；`run_user_skill` 负责带声明式
  Python 入口的 Skill。该阶段曾加入超级智能体工具目录，现已收口到 Skill 子智能体。
- `qianzhi-skill-runner` 位于 `backend/runtimes/skill_runner/`，使用独立镜像和
  Compose 服务；当前每个实例串行执行一个任务。
- runner 产物由后端校验后创建 `WorkspaceFile`，工具结果返回 `fileId` 和鉴权下载路径；
  多文件注册中途失败会清理此前已创建的文件。
- 已实现第一版平台内置 Skill 目录：`skill-creator` 作为完整标准包随代码发布，首次
  列出或加载时复制到当前工作区 MinIO，并以 `builtin + verified` 落库；系统包禁止
  同名覆盖、编辑和删除，可显式同步更新。
- 该阶段超级智能体曾直接获得 `create_workspace_skill` / `inspect_workspace_skill`；现由
  Skill 子智能体独占。前者只委托
  可信内置创建器并自动安装，后者返回当前包的指令、文本资源和 `contentHash`。创建同名
  Skill 会被拒绝；更新必须名称一致并携带检查得到的哈希，避免静默覆盖和检查后的并发覆盖。
- 已完成真实创建、检查、更新回归；迭代以 `iteration_notes` 驱动“检查—更新—下一次真实请求试用”闭环。
- 当前仍没有 Skill Run 表、持久化队列、取消、重试和每次运行独立容器。该阶段记录的
  `trust_status` 门禁缺口已于 2026-07-31 修复：普通上传和 AI 生成的未验证包默认不可执行。
- 内置 Skill 的当前模型是“平台版本化目录 + 首次使用时复制到工作区 MinIO”，详见
  [`BUILTIN_SKILLS_ARCHITECTURE.md`](../tech/BUILTIN_SKILLS_ARCHITECTURE.md)。

### 2026-07-24 模型配置运行前校验修复

- 工作流 LLM / Translate / Router / Evaluator 节点在节点配置保存为模型对象时，优先使用已解析 `ModelConfig` 的真实 `model` 标识，避免设置页测试 `minimax-m3` 与运行时误用旧 `name/model` 字段或 UUID 不一致。
- 模型连接测试继续将“服务响应但无文本内容”判定为失败结果，供前端在启用与设为默认前拦截。
- OpenAI-compatible Provider 增强兼容不同模型响应：支持从 `content` 数组、`reasoning_content`、`output_text`、`output` 等字段抽取文本；当兼容网关对 `max_completion_tokens` 返回空文本或不支持该参数时，自动回退为 `max_tokens` 重试。
- 工作流运行时输入优先级修正：Start 节点 `defaultValue` 仅在本轮输入为空时作为 fallback，不再覆盖 `query=...` 等运行时输入；模板渲染兼容 `{start.query}` 与 `{{start.query}}`。
- `/workflows/run/stream` 流式运行结束后落库 `workflow_runs` / `workflow_step_runs`，写入步骤输入输出、错误、耗时、token、traceSpans 与 traceSummary，使 `/logs` 能查询真实运行记录。

### 2026-07-23 工作流运行记录列表与资源引用兼容

- 新增 `GET /api/v1/workflows/runs` 工作区级运行记录列表接口，支持按工作流、状态、关键词过滤，并支持创建时间、耗时、token、工作流名称和状态排序。
- `WorkflowRunRepository` 补齐跨工作流运行记录查询能力，服务层复用统一序列化逻辑返回进度、步骤、trace 摘要、模型、token、耗时和创建时间字段。
- 知识库 Agent 保持识别 `knowledgebase` 资源类型；前端资源面板负责按后端契约发送知识库引用。

### 2026-07-22 可选默认模型清除

- `PUT /model/catalog/default` 支持为 Text Embedding / Rerank 传入空 `modelId`，清除该类型默认模型并更新时间戳与审计日志；LLM 仍保持必选。

当前主线：V1 平台收口。优先保证真实数据库迁移、权限边界、核心模块访问和工作区资产持久化通过整体验收；revision、完整事务幂等、队列恢复、企业审计和规模化治理进入 V2。

### 2026-07-21 模型供应商实例与目录治理

- 2026-07-22：新增 `model_provider_catalog.py`，把仓库内 RAGFlow 参考项目的供应商清单收敛为 60 个与当前执行引擎相交的可配置入口；能力标签限定为 LLM / Text Embedding / Rerank，默认地址、文档地址和前端 ID 保持一致。
- 迁移 `20260722_0017` 将 `model_configs.model` 扩展到 255 字符，兼容 RAGFlow 中带长版本摘要的 Replicate 等模型标识；`legacy_init.sql` 已同步。
- 新增 `model_provider_configs` 和工作区级 Repository，独立保存供应商展示信息、支持类型、地址模式及加密凭据；`model_configs` 继续保存具体模型和模型级覆盖，空模型密钥继承所属供应商密钥。
- 迁移 `20260721_0016` 回填现有供应商数据，并加入“工作区 + 供应商 + 类型 + 模型”自然键唯一约束，以及“工作区 + 类型”已启用默认模型部分唯一索引。
- `backend/sql/legacy_init.sql` 已同步当前迁移结构：补齐 `model_provider_configs`、供应商/模型密钥字段长度、自然键约束、活动默认模型部分唯一索引和存量供应商回填，保证全新初始化与 Alembic 升级结果一致。
- 全目录保存使用工作区行锁和稳定的 `updatedAt` 目录版本戳，过期请求返回 409；禁用默认模型会清除默认状态，并在同类型已启用模型中补选默认项。
- 连接测试改为精确匹配被测模型及其供应商凭据，不再借用默认模型配置；复用存量密钥时绑定存量 endpoint。LLM 要求非空文本，Embedding 要求非空有限数值向量，Rerank 使用严格模式并要求非空结果，接口总超时 45 秒。
- **剩余项**：连接健康状态/最近验证时间持久化、token/cost 统计、动态 Provider 能力注册、通用 Credentials 引用与密钥轮换、PostgreSQL 迁移和并发场景集成回归。

### 2026-07-16 MinIO 工作区隔离收口

- 新对象键统一为 `workspace/{workspace_id}/{domain}/...`，以稳定 ID 隔离，不使用可修改或重名的工作区名称。
- 文件库/会话附件进入 `files`，知识库原文件进入 `knowledge/{kb_id}`，工作流临时上传进入 `temp`。
- 临时清理接口只枚举当前工作区前缀，不再操作全局 `temp/`。
- 工作流文件解析和附件兼容入口拒绝读取其他工作区的 MinIO key。
- 历史数据库已记录且通过资源权限查询到的旧知识库对象仍可读取；无法证明归属的旧聊天附件要求重新上传。当前不进行破坏性搬迁，后续可另做后台迁移。
参考项目：Dify（GitHub）、RAGFlow（GitHub）、n8n（GitHub）、Sim（GitHub）
开发基线：Python 3.12 + FastAPI + SQLAlchemy 2 + PostgreSQL + Redis/Celery

---

### 2026-07-16 工作区历史可见性与会话附件文件库化

- 迁移 `20260716_0013` 在 `default` 存在历史模型、知识库、工作流或文件资源时，为迁移时已有用户回填默认工作区 Owner 关系；新用户注册仍只创建一个自己的初始工作区。
- 工作区列表把 `default` 优先排序，前端统一 API 从 localStorage 注入 `X-Workspace-ID`，后端按“请求头优先、Cookie 兜底”解析并执行成员校验。
- 主页面会话附件已改为创建正式 `workspace_files` 资产，使用真实 `file_*` ID 和 `workspace/{workspace_id}/files/...` MinIO key。
- `workspace_agent`、`file_agent` 解析附件时通过当前 `workspace_id + file_id` 读取；无工作区归属的旧 `chat_attachments/` 不再允许绕过边界读取。
- 文件库页面显示会话上传来源；附件解析缓存、查询相关检索、页码引用和多轮自动复用仍待开发。

---

### 2026-07-12 Agent 工具失败降级与主控续传

- 主/子 Agent 工具失败统一降级为可恢复 Observation：记录 `ok=false`、摘要和错误详情，再回灌模型上下文，不直接中断 SSE 对话。
- 子智能体模型调用异常也会转换为 `SubAgentResult` 和结构化 `executionReport`，由主控智能体接收失败项、决定替代方案或输出降级结论。
- 主控运行状态仅由模型/传输类致命异常或取消决定；单个或多个工具失败会保留在 `errors` 与执行活动中，但本轮仍进行最终综合并输出 `done`。
- 连续三轮所有工具失败时向主控注入恢复提示，要求替代调用或降级总结；最大步数仍是唯一的循环上限，不会因单个工具失败直接终止本轮。

## 状态说明

| 状态 | 含义 |
| :--- | :--- |
| 已完成 | 已实现并可进入日常测试 |
| 部分完成 | 已有可用骨架或原型，还缺生产化能力 |
| 未完成 | 尚未开始 |
| 进行中 | 当前正在开发 |

---

## 一、模块总览

| 模块 | 优先级 | 状态 | Dify/RAGFlow/n8n/Sim 对标完成度 |
| :--- | :--- | :--- | :--- |
| 1. FastAPI 基础架构 | P0 | 已完成 | 70% |
| 2. 数据库与 Repository 分层 | P0 | 部分完成 | 55% |
| 3. 模型配置与 Provider | P0 | 已完成基线 | 85% |
| 4. 工作流定义持久化 | P0 | 已完成 | 70% |
| 5. 工作流执行引擎 | P0 | 部分完成 | 55% |
| 6. 运行记录与调试数据 | P0 | 部分完成 | 50% |
| 7. 节点运行时与 NodeRegistry | P0 | 部分完成 | 45% |
| 8. Copilot 工作流生成 | P0 | 部分完成 | 60% |
| 9. Agent 能力 | P0 | 已完成 | 80% |
| 10. 插件与工具集成 | P1 | 部分完成 | 45% |
| 11. 认证、租户与权限 | P0 | 部分完成 | 86% |
| 12. 异步任务与高可用执行 | P0/P1 | 部分完成 | 25% |
| 13. 运维、迁移与可观测 | P1 | 部分完成 | 35% |
| 14. API 契约与错误结构 | P0 | 部分完成 | 40% |
| 15. 多轮任务会话 | P0 | 部分完成 | 55% |
| 16. 配置体系与密钥管理 | P0 | 部分完成 | 25% |
| 17. 文件系统 | P1 | 已完成 | 80% |
| 18. 数据表系统 | P1 | 已完成首版 | 80% |

### 2026-07-15 用户、工作区与运行上下文同步

- **认证主链路**：`backend/app/api/v1/identity.py` 已接入注册、登录、退出、refresh token 轮换、忘记/重置/修改密码、会话撤销和 Cookie/Bearer 兼容鉴权；`backend/app/services/identity_service.py` 负责 token hash、会话生命周期和邮件扩展点。
- **工作区与成员生命周期**：后端已提供工作区列表/创建/切换、成员列表、角色修改、移除、Owner 转移，以及邀请创建、接受和撤销；成员移除时会撤销对应用户会话。
- **业务 API 工作区上下文**：Agent、会话、工作流、知识库、模型、文件、Skill/MCP 主链路已逐步接入 `current_workspace_context` / `current_workspace_id`，动态工具注册和运行时会按工作区加载。
- **Celery 上下文进展**：知识库索引任务已显式传递并复核 `workspace_id`，任务内查询知识库、文档、规则、模型配置和分段时按工作区过滤；仍缺完整的后台任务授权矩阵和回归测试。
- **CSRF 与 capability**：Cookie 会话写请求已接入双提交 CSRF token；固定角色 capability API 已提供，前端可据此隐藏无权限入口。
- **审计日志基线**：新增 `audit_logs` 表与迁移，成员、邀请、密码、会话和工作区关键动作已写入结构化审计，可由 owner/admin 查询。
- **文件隔离收口**：工作区文件上传、创建、更新、移动、重命名、删除已要求 editor 级权限和 CSRF；FileService 的更新、重命名、移动、删除、下载和临时下载均支持 workspace_id 过滤；Agent 文件工具 schema 保留并传递 workspaceId。
- **仍未收口的后端 P0**：跨工作区 IDOR 核心矩阵已验收，后续随新资源扩展；统一 permission dependency 向全量 API 推广、MinIO 下载/显式分享端到端授权回归、历史对象迁移工具及审计告警部署验收仍需继续补齐；新对象 key 前缀治理和审计 CSV 导出已完成。

### Agent 工具明细索引

- Agent 采用**监督者 + 领域子智能体架构**：主智能体负责任务分级、委派、结果审核和统一输出，
  不再直接持有领域内部工具。
- 默认内置 `workflow`、`knowledge`、`research`、`file`、`data`、`skill` 六个领域子智能体。
  文件 14 个工具、数据表工具、Skill 生命周期工具和开放网络工具均由对应子智能体独占。
  工作流名称和 description 已改为保存链路自动维护，不再通过 Agent 调用重命名工具实现。
- 新对话标题已内化为固定生命周期：workspace_agent、file_agent、knowledge_agent 和 workflow_copilot 在首轮 assistant 回复落库后自动生成会话 title；仅覆盖默认占位标题，用户自定义标题不被改写。
- 当前共享默认超级智能体 profile 只暴露六个领域子智能体入口和
  `search_tools` / `load_tool_detail`；子智能体内部工具不能通过白名单或发现链路重新暴露。
- **动态工具体系**：`core/agent/dynamic_tools/` 模块已实现，支持 HTTP/MCP/Skill 三类动态工具的注册、Schema 构建和执行。
- **文件工具**：14 个 Agent 文件工具（read/get_content/write/append/fetch/compress/decompress/manage_sharing/rename/delete/move/list/create_folder/patch）已实现，对齐 Sim Copilot 服务端文件操作。
- **联网搜索工具**：`web_search.py` 基于 SearXNG 聚合多搜索引擎。
- **工具发现**：`discovery.py` 提供 search_tools / load_tool_detail 延迟加载。
- **渐进工具注入**：`SubAgentDefinition.upfront_tools` 常驻每个子智能体的高频核心 schema，
  其余内部工具继续按摘要搜索和详情加载渐进注入。
- **并行工具执行**：主智能体和子智能体均支持并行工具执行（`asyncio.gather + Semaphore + return_exceptions=True`），对齐 Sim 的 `Promise.allSettled` 模式；`SubAgentDefinition.max_parallel_tools` 默认 3，1 = 顺序执行。
- 完整架构、工具清单、Sim 对齐差距统一记录在 `doc/tech/AGENT_TECH_IMPLEMENTATION.md`。
- 后续新增子智能体时，先更新该技术文档，再回写本进度台账。

### Agent 流式与时间感知（2026-07-07）

- **实时时间注入**：`runtime.py` 主智能体在构建 messages 时往 system prompt 追加 `当前时间：2026-07-07 14:30:00（Asia/Shanghai）`；`subagent.py` 子智能体同样注入。每轮请求实时取 `datetime.now(ZoneInfo(settings.app_timezone))`。
- **Provider 流式方法**：`openai_provider.py` 的 `OpenAICompatibleProvider` 和 `AnthropicProvider` 均新增 `chat_completion_stream`，使用 `stream=True` 逐 token yield 文本。支持 SDK 模式和 full_url 模式。
- **Runtime 流式调用**：`_call_model_streaming` 在 LLM 生成过程中通过 `progress_callback` 实时推送 `model_text_chunk` 事件，同时收集 tool_calls delta 和 usage 信息。流式失败自动 fallback 到非流式 `_call_model`。
- **SSE 实时转发**：`/agents/chat/stream` 端点新增 `model_text_chunk` 事件处理，实时转发为 SSE `chunk` 事件。`_streamed_any_text` 标记位防止完成后重复发送。
- **子智能体非流式**：子智能体保持 `_call_subagent_model` 走 `provider.chat_completion`（非流式），结果返回主智能体整合后流式输出。

---

## 2026-07-12 文件工具全面对齐 Sim

### 本轮已落地

#### 修复现有 8 个文件工具 executor 接口

- **问题**：原 executor 签名 `(params: Model, context: dict)` 使用 `context["session"]` 和 `context.get("workspace_id")`，但 registry 调用 `executor(payload, session)` 传入的是 AsyncSession 而非 dict，导致工具从未真正可用
- **修复**：全部改为 `(payload: dict, session=None) -> AgentToolExecutionResult`，与 knowledge/web_search 工具一致
- **消费方修复**：`handlers/_file.py` 节点处理器同步更新，直接调用 executor 函数
- **涉及文件**：`file_read.py` / `file_get_content.py` / `file_write.py` / `file_fetch.py` / `file_append.py` / `file_compress.py` / `file_decompress.py` / `file_manage_sharing.py`

#### file_fetch 增加 headers 参数

- 对齐 Sim，支持自定义 HTTP 请求头（如 Authorization Bearer token）
- `headers: dict[str, str] | None = Field(default=None)`

#### file_write 增加 content_type 参数

- 对齐 Sim，支持显式指定 MIME 类型
- `content_type: str | None = Field(default=None)`，未指定时自动推断

#### 新增 6 个文件工具

| 工具 | 对应 Sim 操作 | FileService 方法 |
| :--- | :--- | :--- |
| `file_rename` | workspace_file(rename) | rename_file |
| `file_delete` | workspace_file(delete) | delete_file / permanent_delete_file |
| `file_move` | - | move_file |
| `file_list` | - | list_files |
| `file_create_folder` | file-folders(create) | create_folder |
| `file_patch` | workspace_file(patch) | update_file_content + search_replace/anchored 逻辑 |

`file_patch` 支持两种策略：
- `search_replace`：查找替换，支持 `replace_all` 和歧义检测
- `anchored`：锚点定位，支持 `replace_between` / `insert_after` / `delete_between` 三种模式，`occurrence` 指定第几个匹配

#### workspace_agent 白名单开放文件工具（历史，2026-07-31 已收口）

- 当时 `super_agent_profile.py` 白名单新增 10 个文件工具；当前这些工具已全部归 `file`
  子智能体，主智能体不再直接持有
- file_compress / file_decompress / file_manage_sharing 保持延迟加载（通过 search_tools / load_tool_detail）
- system prompt 已更新，明确文件操作能力

#### 涉及文件清单

| 文件 | 改动 |
| :--- | :--- |
| `backend/app/core/agent/tools/file/file_read.py` | 修复 executor 接口 |
| `backend/app/core/agent/tools/file/file_get_content.py` | 修复 executor 接口 |
| `backend/app/core/agent/tools/file/file_write.py` | 修复 executor 接口 + 新增 content_type + workspace_id |
| `backend/app/core/agent/tools/file/file_fetch.py` | 修复 executor 接口 + 新增 headers + workspace_id |
| `backend/app/core/agent/tools/file/file_append.py` | 修复 executor 接口 |
| `backend/app/core/agent/tools/file/file_compress.py` | 修复 executor 接口 + workspace_id |
| `backend/app/core/agent/tools/file/file_decompress.py` | 修复 executor 接口 + workspace_id |
| `backend/app/core/agent/tools/file/file_manage_sharing.py` | 修复 executor 接口 |
| `backend/app/core/agent/tools/file/file_rename.py` | 新增 |
| `backend/app/core/agent/tools/file/file_delete.py` | 新增 |
| `backend/app/core/agent/tools/file/file_move.py` | 新增 |
| `backend/app/core/agent/tools/file/file_list.py` | 新增 |
| `backend/app/core/agent/tools/file/file_create_folder.py` | 新增 |
| `backend/app/core/agent/tools/file/file_patch.py` | 新增 |
| `backend/app/core/agent/tools/file/__init__.py` | 导出新工具 |
| `backend/app/core/agent/dynamic_tools/registry_provider.py` | 注册新工具 |
| `backend/app/services/agent_profiles/super_agent_profile.py` | 白名单 + system prompt |
| `backend/app/core/nodes/handlers/_file.py` | 消费方适配新 executor 接口 |

### 待用户决策的困难项

| 困难项 | 说明 | 困难原因 | 建议优先级 |
| :--- | :--- | :--- | :--- |
| 文档编译引擎 (doc-compile) | Sim 在 E2B 沙箱中执行 pptxgenjs/docx/reportlab/openpyxl 代码生成 PPTX/DOCX/PDF/XLSX | 需要沙箱基础设施、内容寻址缓存、LibreOffice 重算，是一个完整子系统 | P2 - 按需实现 |
| 两步意图模式 (intent store) | Sim 用 Redis 存储文件编辑意图，防止并发子代理交叉写入 | 架构级改造，需要 Redis 集成、channelId 隔离、TTL 管理 | P2 - 当前单代理直接写入模式足够 |
| 完整分享系统 | Sim 支持 public/password/email/sso 4 种访问模式 + 持久公开链接 | 需要新建 DB 表存储分享配置、认证中间件、前端分享管理页面 | P1 - presigned URL 可满足基本需求 |
| 嵌入图片引用校验 | Sim 检测内容中 `/api/files/view/<id>` 引用并验证归属 | 需要前端渲染一致性保证和引用检测逻辑 | P2 - 优先级较低 |

---

## 2026-07-12 并行工具执行对齐 Sim

### 本轮已落地

#### 子智能体并行工具执行

- **`SubAgentDefinition` 新增字段**：`max_parallel_tools: int = 3`（1 = 顺序执行），支持按子智能体配置并发度
- **`run_subagent` 工具执行循环重构**：提取 `_execute_single_tool` 函数；`max_parallel > 1` 时走 `asyncio.gather` + `Semaphore` 并行路径，`max_parallel == 1` 走原顺序路径
- **异常隔离**：`_execute_single_tool` 内部 try/except 包装，单个工具异常构造 `AgentToolExecutionResult(ok=False)` 不中断其他并行工具，对齐 Sim 的 `Promise.allSettled` 语义
- **Abort 检查前移**：并行执行前统一检测 abort 信号，避免并行启动后无法取消

#### 主智能体并行异常隔离

- **`asyncio.gather` 改为 `return_exceptions=True`**：原先 `return_exceptions=False` 时单个工具异常会传播到 gather 导致整批失败；改为 `return_exceptions=True` 后异常工具在结果处理阶段构造失败结果，不影响其他工具
- **结果处理增加 `isinstance(result, Exception)` 分支**：异常工具生成 `AgentRuntimeToolCall` + error message，正常工具走原路径

#### 对齐效果

| 维度 | Sim | 千智 (改动前) | 千智 (改动后) |
| :--- | :--- | :--- | :--- |
| 主智能体并行 | 所有 provider 原生 `Promise.allSettled` | 已有，但 `return_exceptions=False` 异常会中断整批 | `return_exceptions=True` 异常隔离 |
| 子智能体并行 | 无子智能体 | 不支持 | `asyncio.gather + Semaphore` 支持 |
| 并发控制 | 无限制 | `Semaphore(max_parallel_tools)` | 同上 |
| 异常隔离 | allSettled 逐个捕获 | gather 异常传播 | `return_exceptions=True` + try/except 逐个捕获 |

#### 涉及文件

| 文件 | 改动 |
| :--- | :--- |
| `backend/app/core/agent/subagent.py` | 新增 `import asyncio`；`SubAgentDefinition` 增加 `max_parallel_tools`；工具执行循环重构为并行/顺序双路径 |
| `backend/app/core/agent/runtime.py` | `asyncio.gather` 改为 `return_exceptions=True`；结果处理增加异常分支 |

---

## 2026-07-07 Workspace Agent ReAct 同步

### 本轮已落地

#### Workflow Copilot 生成可靠性补充

- **Sim 出边语义对齐**：`edit_workflow` 的 `connections` 统一表示当前节点的出边；`{"source": ["target"]}` 生成 `current(source) -> target`，不再按旧的入边语义解释。
- **稳定 operation 协议（2026-07-14）**：模型侧 operation 收敛为 `add/edit/delete/insert_into_subflow/extract_from_subflow`，删除额外的 `connect/disconnect/validate`；业务拓扑只能通过 `add/edit.params.connections` 声明。
- **固定引擎闭环（2026-07-14）**：connections 建边、handle/schema 校验、deferred/pending 恢复、DAG 校验、lint、targeted autolayout 和持久化全部由代码执行。dry-run 与正式保存共用同一逻辑，Copilot 外层不再二次全图布局。
- **连线与字段防御**：add/edit 的连线延迟处理，缺失目标记录为 `pendingConnections` 并在后续操作解析；节点 config、条件/路由出口及 target handle 均按节点 schema 校验，错误以 skipped/validation diagnostics 回传。
- **诊断不终止 ReAct**：lint、DAG、冲突和 skipped items 作为 `edit_workflow` Observation 返回，工具调用保持成功语义并持久化可应用变更；`workflow` 子智能体不会把 `edit_workflow` 诊断写入 `all_errors`，模型可据此继续调用工具修复。
- **前端预保存不再阻断生成**：生成前保存仅用于把未保存画布同步给服务端；保存 400 或网络错误会被静默吞掉并继续发起生成，手动保存仍展示后端原始错误。前端也不会在保存失败时污染本地 workflow 状态。
- **P0 基线保护**：`workflow_generate_stream.py` 在有 `workflowId` 时直接读取已有 workflow，禁止先创建并保存空白图覆盖节点/边；新增 `/workflows/{workflow_id}/copilot/edit/stream` 作为正式编辑 SSE 入口。
- **P1 生成策略透传**：纯生成链路不再固定 `apply=True/maxSteps=8`，改为透传 `WorkflowGenerateRequest.apply/dryRun/maxSteps`。dryRun 返回 preview workflow 与凭证，不执行最终保存、命名改写或数据库状态回读。
- **预览恢复兜底**：预览快照同时写入 assistant conversation metadata；内存 TTL preview 丢失时可恢复确认。既有 preview 通过会话签发记录、base hash 与结构门禁验证后可从前端副本恢复一次。
- **表级数据库说明**：`backend/sql/init.sql` 为当前业务表补充 `COMMENT ON TABLE`，并统一承担新库初始化与旧库幂等补列。

#### Workflow Copilot 预览/确认链路

- **dryRun 请求链路**：`WorkflowGenerateRequest` 支持 `apply` 与 `dryRun`，流式工作流编辑会把这两个参数透传到 `workflow_copilot` branch。
- **dryRun 子智能体继承修复（2026-07-14）**：主 Agent 委派 workflow 子智能体时显式传递预览模式；子智能体执行 `edit_workflow` 前强制注入 `dryRun=true`，避免预览生成阶段提前落库并导致确认时基线哈希冲突。
- **预览结果回传**：`edit_workflow` 工具在 `dryRun=true` 时不会持久化 workflow，但会在工具结果里返回 `workflowPreview`；`copilot_service` 会从 tool calls 中提取该预览并返回给前端。
- **服务端预览态**：`workflow_preview_service.py` 新增内存 TTL preview store，dryRun 成功后生成 `workflowPreviewId`，记录 `workflowId/conversationId/baseHash/workflowDiff/toolCalls/expiresAt`。
- **确认/取消接口**：新增 `/workflows/{workflow_id}/copilot/preview/confirm` 与 `/workflows/{workflow_id}/copilot/preview/cancel`；确认时校验 preview 归属、会话归属、基线 workflow hash，避免多端编辑覆盖后仍应用旧预览。
- **流式透传**：`workflow_generate_stream.py` 的 `workflow` 与 `done` SSE 事件会透传 `workflowPreviewId/workflowPreview`，前端确认时不再直接调用 `/state`，而是走后端确认事务。
- **Checkpoint 兜底已存在**：`copilot_service.py` 在非 dryRun 编辑前会调用 `WorkflowCheckpointService.create_checkpoint()` 自动保存编辑前快照；`workflow_checkpoint.py` 已提供创建、列表、恢复、删除 API，恢复后会删除已使用 checkpoint，对齐 Sim 的回滚行为。
- **企业人工审核策略规划**：后续在 workspace/workflow 配置里增加 `manualReviewRequired` 开关。开启时 Copilot 编辑固定走 dryRun + preview confirm；关闭时可走当前 Sim 风格的直接应用路径，但仍在应用前自动创建 checkpoint，作为回滚兜底。
- **当前不足**：预览尚未独立持久化为专表；会话快照可恢复单实例重启后的确认，但多实例共享、TTL 清理、幂等确认和结构化 preview-confirm 审计仍需 workflow preview 表或 Redis。

#### 会话与前端上下文隔离补充

- **后端独立落库边界确认**：`workspace_agent` 会话走 `surface=workspace_agent`、`scope_type=workspace`、`scope_id=current_workspace_id`；工作流右侧助手走 `surface=workflow_copilot`、`scope_type=workflow`、`scope_id=workflow_id`。`default` 仅是旧数据兼容工作区 ID。
- **Agent session scope 校验**：`services/agent_session_service.py` 会校验 conversation 的 `surface/scope_type/scope_id` 是否属于当前请求的 agent branch，不允许跨 surface/scope 复用 conversation 作为模型上下文。
- **前端缓存污染修复**：此前主页面与工作流助手共用一个全局 conversation store，切换页面时可能显示对方历史；已在前端增加 `contextKey` 快照隔离，并限制工作流历史加载只在 workflow 模块激活时触发。
- **结论**：主页面与工作流助手上下文在后端是独立的；近期发现的问题属于前端显示层缓存串台，不是数据库或 AgentRuntime 上下文混用。

#### 稳定性增强补充

- **历史污染清理**：`agent_chat_handlers/common.py` 在构建模型历史时过滤 `Agent executed tools:`、`Agent run completed.`、`Agent run failed:` 这类低价值 runtime fallback，避免旧失败回复污染后续上下文；原始数据库消息不删除，保留审计能力。
- **搜索质量评分**：`web_search.py` 返回 `quality` 元数据，包含 `score`、`level`、`relevantResults`、`trustedResults`、`engineCount`、`reasons`，用于区分“工具调用成功”和“结果是否足够相关/可信”。
- **时间优先检索**：`web_search` 已把时间作为质量评分的一等因子；对“今天/最新/实时/股价/行情/新闻/政策/版本”等时效任务，输出 `timeSensitive`、`recentResults`、`staleResults`，并按时间信号 + 可信来源重排候选结果。
- **动态召回控制**：`web_search` 不再默认固定返回 10 条；留空 `max_results` 时会按查询意图选择 focused/balanced/broad/time-sensitive 召回计划，先从最多 30 条候选里按相关性、时效、可信域名和来源多样性重排，再返回动态规模结果。工作流 `search` 节点新增 `recallMode`，`maxResults` 留空时同样走自动召回。
- **回答引用来源**：Agent runtime 会从 `web_search` / `web_fetch` / `web_site_search` / `knowledge_search` 等工具结果中自动抽取 `citations`，并写入 assistant message metadata；前端聊天气泡可通过“查看来源”按钮展开网页、知识库、文件等引用来源。
- **网页正文读取**：新增 `web_fetch.py`，用于在 `web_search` 找到候选 URL 后读取网页正文，返回清洗后的 `title/text/finalUrl/contentType/truncated` 等数据；默认静态 HTTP 抽取，不依赖 browser-use。
- **动态页面接口发现**：新增确定性的 `browser_network_discover`，使用 Playwright 收集脱敏后的 request/response/console 事件与可见正文；默认忽略 Chrome/Edge 系统代理，仅通过 `BROWSER_PROXY_SERVER` 启用显式代理，连接类故障自动兼容重试一次并返回浏览器诊断；浏览器仍失败时可解析公开 HTML 中的 `window.__INITIAL_STATE__` 生成接口提示。浙江政府采购网已真实验证为 HTTP 200、可见正文 2776 字符、113 个请求和 12 个候选接口。
- **无浏览器站内搜索**：新增 `web_site_search`，使用静态 HTTP 从公开启动状态动态发现搜索页、搜索 API 和详情页规则；支持关键词、标题/全文、分页、栏目、区划和发布日期筛选，结果自动清洗高亮并生成引用。站点适配器使用规范化 origin 隔离的进程内有界 TTL 缓存，命中时跳过页面发现，接口失败或结构漂移时驱逐并只刷新一次。浙江政府采购网已真实验证发现 `/site/search`、`POST /portal/all`，连续关键词搜索可命中缓存且结果隔离，全程不启动浏览器。
- **A/B 双路径联网路由**：新增统一入口 `web_retrieve`，支持 `auto/simple/rpa`。普通搜索、静态正文和公开站内接口走 A；仅在 JS 空壳、站内适配器缺失或明确 UI 交互时单向升级到 B。路由结果返回 `selectedRoute/reasonCode/escalated/attempt/remainingBudgetMs` 和嵌套工具调用，401/403、登录与 CAPTCHA 明确停止，429 和普通网络失败不会触发浏览器绕行。
- **受约束 RPA 工作流**：新增 `browser_workflow_run`，复用 Playwright 执行 `goto/wait_for/click/fill_search/select/scroll/paginate/extract/download_public_file` 白名单。每个任务使用独立 BrowserContext，限制同源导航、只读控件、步骤数、单步/总超时、全局并发、下载来源/类型/大小，并在成功、失败和取消路径中关闭 page/context/browser/playwright。
- **真实站点验证（2026-07-30）**：浙江政府采购网 A 路径以 `web_site_search` 返回 3 条结果、总数 2,580,613，未启动浏览器；强制 B 路径经 `browser_network_discover -> web_api_fetch` 成功复现公开 JSON；确定性 RPA 的 `wait_for + extract` 完成 2 个步骤并提取 2,000 字符。
- **验证结果**：双路径与 RPA 定向测试 34 项通过；后端全量测试 `152 passed, 1 skipped`。剩余工作是产物 TTL/鉴权治理、试点站点批量指标和 P50/P95 成本聚合。
- **公开 JSON 接口复现**：新增 `web_api_fetch`，用于复现动态页面发现的公开 GET/POST JSON 接口，并限制请求头、凭据字段、SSRF、重定向、超时与响应大小。
- **Search 节点三层查询**：工作流 `search` 节点支持 `search_only`、`static`、`enhanced`；默认静态正文读取，增强模式只升级明确不完整的动态页面且禁用 AI fallback。前端、后端和 AI 助手声明已同步；完整契约见 [`WORKFLOW_SEARCH_NODE.md`](../tech/WORKFLOW_SEARCH_NODE.md)。旧 `fetchPages` 仅保留运行时兼容。
- **工具 trace 增强**：`AgentRuntime` 在 `tool_completed` progress 事件里透出 `trace.quality` 与 `trace.budget`；主页面 SSE 会把质量分和剩余工具预算写入 activity detail。
- **搜索/读取预算可观测**：`web_search` 的检索轮数由 Agent 按证据需要自主决定，平台仅保留单轮 15 次安全硬上限；`web_fetch` 单轮预算仍为 3 次成功调用。前端/日志可看到 `maxCalls`、`successfulCalls`、`remainingCalls`、`cacheHit`、`limitReached`。

#### 主页面智能体运行链路

- 主页面新对话入口走 `surface=workspace_agent`，统一进入 `/api/v1/agents/chat/stream`。
- `workspace_agent` 已通过 `services/workspace_agent/runtime_service.py` 接入 `AgentRuntime`，不再是单轮普通文本 completion。
- **前置智能路由层（2026-07-30）**：新增 `services/workspace_agent/routing_service.py`。
  采用保守的 code-first 判断：高置信、单领域、只读的 `research` / `knowledge` / `file` /
  `data` 请求直接执行对应子智能体，避免简单任务额外经过超级智能体；写操作、工作流、跨领域、
  多轮会话、附件/资源上下文、审批恢复和低置信请求统一进入超级智能体。
- **子智能体升级兜底**：knowledge / research 结果固定交给超级智能体审核证据；file / data
  只有在执行成功、无需续传/审批且回答非空时才可直返。其他情况发出 `route_escalated`
  事件并把预执行内容交给超级智能体审核。
  预执行 tool call、citations 和 tokens 会并入最终响应，避免审计与成本数据丢失。
- **路由可观测性**：响应 `structured.routeDecision` 和会话消息 metadata 会记录
  `executionMode`、`targetAgent`、`reason`、`confidence`、是否 fast path 及升级原因；
  流式链路会发出 `route_decided` / `route_escalated` progress 事件。
- `workspace_agent` 的联网任务统一委派 `research`；`web_search`、`web_fetch`、站内搜索、
  公开 API 复现和浏览器提取工具只在子智能体内部执行。
- workflow 编辑画布右侧助手仍走 `workflow_copilot` branch；主页面新对话与工作流 Copilot 尚未完全合并为同一个产品入口，但底层正在收敛到同一套 `AgentRuntime` 与工具/子智能体体系。

#### ReAct 与动态步数预算

- `runtime_service.py` 已显式设置 `executionMode="react"`，主智能体按 ReAct 思路执行：判断状态、调用工具、读取 Observation、足够时输出最终回答。
- 新增 `services/workspace_agent/step_budget.py`，把原固定 5 步升级为动态预算：
  - 简单问候/时间类问题维持 5 步。
  - 搜索、行情、新闻、实时信息类问题提升到 10 步。
  - 复杂分析、生成、工作流、排查、优化类问题提升到 12 步。
  - 调用方显式传入高于默认值的 `maxSteps` 时保留显式值，上限 20。
- `AgentRuntime` 在 system prompt 注入当前时间，减少“今天/当前”类问题的日期错判。

#### 工具循环收敛保护

- 修复了主页面行情查询中出现的 `Agent executed tools: web_search...` fallback 问题：当最后一轮仍是工具调用且没有错误时，runtime 会追加一次无工具最终综合回答。
- `AgentRuntime` 为 `web_search` 保留单轮 15 次安全硬上限，实际搜索轮数由 Agent 根据任务复杂度、来源覆盖和证据充分性决定。
- 同一轮内重复 `web_search` 参数会复用缓存结果，避免模型用同义查询反复消耗工具步数。
- ReAct prompt 不再预设 2-3 次检索即收敛；证据充分时立即停止，证据不足、来源冲突或需要广泛比较时继续检索，并对关键高质量 URL 调用 `web_fetch` 读取正文。

### 日志验证结论

- 2026-07-07 主页面会话 `conv_1783411039613_a633de6d` 中，多轮用户问题被持续写入同一 conversation，上下文有带入。
- `context_compression` 显示该会话 turns=0/1/2/3，未达到 15 轮压缩阈值，因此当前是直接历史消息进入模型。
- 15:57 的科大讯飞股价查询在旧逻辑下 5 次 `web_search` 后耗尽步数，返回了 `Agent executed tools...`。
- 16:16 与 16:20 的 A 股问题已触发动态预算：`requested=5 effective=10`，实际 3 次 `web_search` 后正常总结返回。
- 股票/大盘/板块等联网查询应委派 `research`，由主智能体审核其来源、时效和证据完整性后整合输出。

### 当前不足

- 历史消息治理已有首版 fallback 过滤，但还没有完整 message governance，例如过期工具结果压缩、失败原因结构化、PII/敏感信息治理。
- `web_search` 结果质量已有启发式评分和时间优先重排，但 runtime 尚未根据低质量/低时效评分自动触发 query rewrite、来源升级或降级回答。
- `web_fetch` 仍负责静态页面正文；指定站点关键词检索优先由 `web_site_search` 发现并复现公开搜索接口，其他强 JS 页面再由 `browser_network_discover` 承担渲染与接口发现，并交给 `web_api_fetch` 复现。登录、验证码、访问控制和复杂交互页面不在自动抓取范围内。
- 工具预算目前只对 `web_search` / `web_fetch` 做了最小保护，还没有统一的 per-tool / per-agent / per-run 成本预算体系。
- agent trace 已开始透出质量/预算元数据，但独立 trace tree 尚未生产化，前端还不能完整展示主智能体、子智能体、工具、Observation、最终综合的树状轨迹。
- `workspace_agent` 与 `workflow_copilot` 仍是两个 surface；底层 runtime 收敛中，但产品入口和 branch 责任边界还需要继续统一。
- 当前确定性保守路由是正式架构基线；对无法高置信识别的普通问题进入超级智能体属于
  预期行为。待补的是固定评测、误直达监控、快速路径升级率和历史成功率统计，而不是
  默认引入额外路由模型。

### 下一步建议

- 扩展 message governance：对过长/过期工具结果做摘要，对失败 assistant 消息写入结构化 metadata。
- 让 runtime 消费 `web_search.quality` 与 `web_fetch` 抽取质量，低质量/低时效结果触发 query rewrite、限定可信来源搜索、浏览器 fallback 或明确提示不确定性。
- 把当前 `web_search` 专用预算抽象为通用 tool budget policy，覆盖高成本工具、子智能体委派和动态工具。
- 补 agent trace 持久化与前端 trace tree，做到一次对话能复盘每一步 tool call、subagent handoff、Observation 和 final synthesis。
- 继续推进 `workspace_agent` 作为主入口，`workflow_copilot` 收敛为专业 branch / 子能力。

---

## 2026-07-06 近期代码同步

### 本轮已落地

#### 文件系统完整实现

- **核心服务**：`core/file_system/service.py`（FileService）+ `storage.py`（FileStorageService）+ `schemas.py`（Pydantic 模式），支持 MinIO 存储 + DB 记录
- **ORM 模型**：`models/workspace_file.py`（WorkspaceFile），表 `workspace_files`，支持软删除
- **API 端点**：`api/v1/file.py` 新增工作区文件库 CRUD（upload/list/create/folder/delete/rename/move/download），已补 `session.commit()` 修复数据未持久化问题
- **8 个 Agent 文件工具**：`tools/file/` 目录下 file_read/write/fetch/get_content/append/compress/decompress/manage_sharing
- **文件解析引擎**：`tools/file/parser.py`，复用 RAG extractor
- **前端页面**：`frontend/app/files/page.tsx` + `page.css`，表格展示、上传、新建文件/文件夹、删除、搜索，样式已对齐知识库页面
- **前端上传刷新修复**：上传后检查 `res.ok` 并调用 `loadFiles()` 刷新列表；`handleNewFile` 补上缺失的 `content` 字段

#### 动态工具体系

- **完整模块**：`core/agent/dynamic_tools/`（service/registry_provider/schema_builder + executors/）
- **执行器**：HTTP（http_executor.py）、MCP（mcp_executor.py）、Skill（skill_executor.py）三种类型
- **注册中心**：`registry_provider.py` 统一创建工具注册表，集成 dynamic tools + MCP + skill + file + web_search + discovery
- **ORM 模型**：`models/dynamic_tool.py`（dynamic_tools 表）
- **仓储层**：`repositories/dynamic_tool_repository.py`

#### Workspace MCP / Skill 体系

- **MCP**：`models/workspace_mcp.py`（workspace_mcp_servers + workspace_mcp_tools）+ `services/workspace_mcp_service.py` + `repositories/workspace_mcp_repository.py`
- **Skill**：`models/workspace_skill.py`（workspace_skills）+ `services/workspace_skill_service.py` + `repositories/workspace_skill_repository.py`
- **Agent 注册 API**：`api/v1/agent_registry.py` + `schemas/agent_registry.py`，提供 MCP/Skill 的增删查改

#### Checkpoint / 幂等 / 上下文压缩 / 并发锁

- **工作流 Checkpoint**：`api/v1/workflow_checkpoint.py` + `services/workflow_checkpoint_service.py` + `repositories/workflow_checkpoint_repository.py` + `models/workflow_checkpoint.py`，支持保存/恢复/删除工作流状态快照
- **幂等性服务**：`services/idempotency_service.py`，内存缓存 + TTL + 异步锁
- **上下文压缩**：`services/context_compression_service.py`，超 15 轮时 LLM 摘要压缩早期消息
- **对话并发锁**：`services/conversation_lock_service.py`，per-conversation asyncio.Lock 防并发冲突
- **Abort 生命周期**：`core/agent/abort.py`（AbortManager + AbortSignal），支持外部取消运行中任务

#### Agent 运行时状态

- **ORM 模型**：`models/agent_runtime_state.py`（agent_runtime_states 表），保存 messages/step/tool_results，支持中断恢复
- **服务层**：`services/agent_runtime_state_service.py`，保存/恢复 agent 执行状态
- **Alembic 迁移**：`migrations/versions/20260703_0003_add_agent_runtime_states.py`

#### Workspace Agent 超级智能体

- **AgentRuntime 接入**：`services/workspace_agent/runtime_service.py`，workspace_agent 已接入 AgentRuntime（文档之前标注为"未接入"，现已更新）
- **System Prompt**：`services/workspace_agent/payload.py`，超级智能体角色定义和核心规则
- **工具白名单**：`services/workspace_agent/tool_policy.py`，主智能体保留专业子智能体入口、
  文件/数据表/Skill 和发现类编排能力；`web_search` / `web_fetch` / 动态网页工具只属于
  `research` 子智能体。
- **共享超级智能体 Profile**：`services/agent_profiles/super_agent_profile.py`，`workspace_agent` 与工作流 `agent` 节点开始共享默认工具白名单和系统提示词骨架
- **子智能体渐进注入收敛**：`core/agent/subagent_tooling.py`，统一子智能体的 `search_tools` / `load_tool_detail` schema、摘要搜索与详情加载逻辑

#### 其他后端改动

- **联网搜索工具**：`core/agent/tools/web_search.py`，基于 SearXNG 聚合百度/搜狗/Bing
- **工具发现**：`core/agent/tools/discovery.py`，search_tools / load_tool_detail 延迟加载
- **节点 catalog 扩展**：`core/nodes/catalog.py` 大幅扩展节点定义
- **新增节点 handler**：`_json.py`、`_list.py`、`_tool.py` 等
- **init.sql 扩展**：新增 154 行，覆盖 workspace_files、dynamic_tools、workspace_mcp 等新表
- **config.py**：新增 `redis_url`、`celery_broker_url`、`celery_result_backend` 配置项

### 当前判断

- 文件系统模块已从"PRD 规划"推进到"基本可用"，含后端 API + 8 个 Agent 工具 + 前端页面
- 动态工具体系已建立，为后续插件/MCP/Skill 接入提供了统一框架
- Checkpoint/幂等/上下文压缩/并发锁等基础设施已落地，为多用户和高可用打下基础
- workspace_agent 已从"普通文本对话"升级为"接入 AgentRuntime 的超级智能体"
- 超级智能体默认工具注入已收敛为“少量 upfront 白名单 + search/load 延迟加载”，主智能体和子智能体都采用同一策略
- 当前最大缺口：文件系统的单元测试、动态工具的端到端测试、并发锁的压力测试

---

## 2026-07-03 关键同步

### 本轮已落地

#### edit_workflow 工具拆分 + 稳定协议收口

- **edit_workflow 拆分为 9 个子模块**：原 1796 行单文件拆分为 `schemas.py`、`helpers.py`、`builders.py`、`operations.py`、`engine.py`、`validation.py`、`lint.py`、`executor.py`、`__init__.py`，平均每个 ~182 行
- **历史实现已废弃**：曾增加独立 `connect/disconnect/validate` 操作；2026-07-14 起全部从模型协议和引擎 handler 删除，连线统一使用 `params.connections`，校验固定自动执行。
- 当前操作排序：`delete → extract → add → edit → insert`

#### 条件分支 ELSE 连线修复

- **修复 `_evaluate_if_else_cases` ELSE 回退**：所有 case 不匹配时使用 `_targetBranches` 最后一个分支 ID，不再硬编码 `"false"`
- **修复 `_repair_missing_branch_handles`**：从节点实际 `ifElseConfig._targetBranches` 读取合法 handle，不再硬编码 `["true","false"]`
- **新增 `_normalize_condition_config`**：在 add/edit 操作时自动将 `case_id` 按位置对齐到 `_targetBranches` ID，从源头防止 ID 不一致

#### Agent 子智能体增强

- **结构化执行报告**：子智能体返回 `executionReport`，包含 successes/failures/skipped/workflowState，供主智能体精确续传
- **自动 DAG 校验**：workflow 子智能体结束后只读运行 `GraphPlanner + lint`，不会再次调用 `edit_workflow`。
- **精确续传提示**：主智能体收到结构化报告后输出详细的续传指令（已完成操作、失败操作、当前状态、下一步建议）
- **查询类工具错误不致命**：`get_block_type_metadata`、`search_nodes` 等查询工具的 `ok=False` 不记入 `all_errors`，避免 LLM 自愈成功但仍返回 `ok=False`

#### 开始节点变量修复

- **修复 `defaultValue` 不生效**：开始节点 config 中保存的 `defaultValue` 现在会覆盖 `build_initial_variables` 的 raw text 解析结果
- **修复两个执行路径**：`workflow_stream.py`（前端"运行"按钮）和 `workflow_service.py`（API 调用）都已修复
- **优先级**：`defaultValue` > raw text 解析结果

### 当前判断

- edit_workflow 已形成适合乾知的稳定编辑协议，并包含多模型兼容防御层（`_coerce_operations`、`_lenient_json_loads`、`_normalize_condition_config`）；这不代表数据结构、资源校验、持久化、并发控制或完整节点语义已与 Sim 一致
- 条件分支 ELSE 连线问题已彻底修复，弱模型（mimo）生成的自定义分支 ID 不再导致 DAG 校验失败
- 子智能体 → 主智能体的错误传递链路已增强，主智能体可根据结构化报告做精确续传规划
- 开始节点变量的 UI 保存值现在能正确传递到执行引擎

## 2026-07-06 节点对齐同步

### 本轮已落地

- Agent 节点后端 schema 已切到与前端一致的 `messages` / `tool-selector` / `skill-selector` / `executionMode` 结构。
- Agent runtime 已接入 `conversationId`、`memoryType`、`slidingWindowSize`、`slidingWindowTokens`、`temperature`、`executionMode`。
- Copilot 工作流快照已开始保留 Agent 节点的关键编辑字段，避免主智能体只看到旧版 `instruction` 语义。
- `edit_workflow` 预校验已扩展到 `dropdown`、`switch`、`code`、`json`、`messages-input`、`tool-selector`、`skill-selector` 等 `sim` 风格字段。

### 当前判断

- 现在真正影响“智能体能不能改/workflow 能不能过校验”的关键缺口，不再是节点数量，而是节点 schema 是否前后端同型。
- 后端优先稳定乾知已承诺节点的前后端编辑契约，再补齐对应执行器、资源授权和动态工具生态；不以复刻 Sim 的完整节点目录为目标。

### 后续 P0

- 继续压缩前后端重复定义，减少 `frontend/blocks/registry.ts` 和 `backend/app/core/nodes/catalog.py` 的人工双维护漂移。
- 将 Copilot 快照、查询工具、lint/validate 统一迁移到新的节点字段语义，尤其是 Agent/Condition/Tool 相关节点。
- 在动态工具接入前，先把核心节点的 source handle、config schema、引用规则稳定下来。

---

## 2026-07-02 关键同步

### 本轮已落地

- 新增统一 Agent Chat 主入口：`POST /api/v1/agents/chat`
- 新增 Agent Chat SSE 入口：`POST /api/v1/agents/chat/stream`
- 新增通用 Session 解析入口：`backend/app/api/v1/agent_session.py`
- Agent Chat 主链已拆成 `dispatcher + handler registry`
- 已接入 `workflow_copilot / workspace_agent / file_agent / knowledge_agent` 四个 surface
- 会话 scope 已泛化为 `surface / scope_type / scope_id`
- 通用 conversation API 已支持 `workspace_agent` 等非 workflow surface 新建、列表、消息读取
- conversation message 读取已按 `created_at + id` 稳定排序，修复同秒写入时用户/助手消息顺序漂移
- `file_agent` 已能真实消费附件，`knowledge_agent` 已能真实消费知识库检索
- workflow run trace 已可落库，并通过 `workflow_trace_service.py` 统一输出 `traceSpans / traceSummary`
- agent turn 日志已补 `surface / scope / attachments / resourceRefs / model / tokens / durationMs`
- 数据库连接、API 时间输出和 Docker 初始化脚本已统一到 `Asia/Shanghai`
- 模型配置保存从“全删全建”调整为 upsert + 删除缺失项，保留已有配置的 `created_at`

### 当前判断

- 工作流 Copilot 主链可用，可进入真实业务试用
- 通用 Agent 后端已具备首版闭环，workspace 新对话/历史会话/消息持久化链路已经跑通
- `/agents/chat/stream` 已提供前端流式展示能力，当前可实时输出 `steps:init`、`step:*`、`activity`、`heartbeat`、`subagent:*`、`chunk`、`done`；provider token 级真实流式仍未打通
- 最大缺口不在“能不能跑”，而在“长会话治理、可恢复性、统一审计链路”

### 上线试用前仍缺的 P0

- provider token 级流式输出还未完全打通
- abort / resume / checkpoint 生命周期未统一
- agent 独立 trace tree 还未像 workflow run 一样完整持久化
- message governance 还缺快照、脱敏、导出检索
- 会话相关 Alembic 基线不完整，当前仍偏 `init.sql + 兼容建表`
- 缺统一错误码和稳定错误响应结构
- 附件解析和文件/模型/会话工作区隔离已有针对性测试；完整 `/agents/chat` SSE、trace 和多轮附件端到端矩阵仍待补

### 营销自动化场景新增 P0 需求（来自推广方案）

- 需要明确支持“选题采集 -> 脚本生成 -> 成片任务 -> 发布回采 -> 评论私信 -> 留资同步 -> 试用开通 -> 日报周报告警”的全链路编排
- 外部系统对接必须沉淀成稳定的 `API + Webhook + Callback + Retry + Idempotency` 主链，而不是一次性 demo 集成
- 不能只依赖 `workflow_runs` 做留痕，必须补业务实体层：选题、脚本、成片任务、发布任务、互动消息、线索、试用开通、报表快照
- 评论 / 私信 / 企微培育 / 试用开通场景必须可审计、可追踪、可重放，不能是黑盒自动回复
- 长任务与人工介入必须进入 P0：成片、发布回采、人工校准、人工审核、高意向转人工都属于真实业务刚需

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
| ModelProviderConfig ORM | ✅ 已完成 | Provider instance | `model_provider_configs`，按工作区保存供应商元数据和加密凭据 |
| Workflow ORM | ✅ 已完成 | workflow definition | `models/workflow.py` |
| WorkflowNode / WorkflowEdge ORM | ✅ 已完成 | DAG 节点边 | `models/workflow.py` |
| WorkflowRun / WorkflowStepRun ORM | ✅ 已完成 | execution / node execution | `models/workflow_run.py` |
| Model Repository | ✅ 已完成 | Repository | `repositories/model_repository.py` |
| Model Provider Repository | ✅ 已完成 | Repository | `repositories/model_provider_repository.py` |
| Workflow Repository | ✅ 已完成 | Repository | `repositories/workflow_repository.py` |
| WorkflowRun Repository | ✅ 已完成 | Repository | `repositories/workflow_run_repository.py` |
| Agent ORM / Repository | ❌ 未完成 | Agent definition | 待开发 |
| Credentials ORM / Repository | ❌ 未完成 | 通用凭据管理 | 模型供应商凭据已独立落库；插件/MCP 通用 Credentials 待开发 |
| Alembic migration | 🔄 部分完成 | 版本化迁移 | 模型供应商表和模型目录约束已有增量迁移；其他历史表 baseline 仍不完整 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 补全 Alembic baseline | 未完成 | P0 | 模型目录已有 `20260721_0016`；仍需核对 workflows 等历史表基线 |
| Agent ORM + Repository | 未完成 | P1 | 替换静态 Agent 定义 |
| Credentials 表 | 未完成 | P1 | 模型密钥已加密；插件/MCP 仍需通用凭据引用、授权和轮换 |
| Repository 测试 | 未完成 | P1 | DB 层需要最小集成测试 |

---

### BP-3：模型配置与 Provider ✅ 已完成基线

| 子功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 模型配置读取 | ✅ 已完成 | Provider settings | 按工作区合并内置供应商清单、供应商实例和模型目录 |
| 模型配置保存 | ✅ 已完成 | Provider settings | 供应商与模型 upsert + 删除缺失项，保留掩码密钥，使用 `updatedAt` 防止旧目录覆盖新配置 |
| 供应商实例持久化 | ✅ 已完成 | RAGFlow/Dify provider settings | `model_provider_configs` 保存元数据、支持类型、地址和加密凭据；允许先建供应商后增模型 |
| 模型凭据继承 | ✅ 已完成 | BYOK | 模型级地址/密钥可覆盖供应商配置，空模型密钥继承所属供应商密钥 |
| 目录一致性约束 | ✅ 已完成 | Provider governance | 模型自然键唯一、每工作区每类型活动默认模型唯一 |
| 启用与默认策略 | ✅ 已完成 | Default model | 可切换模型启用状态；禁用默认项后自动补选同类型已启用模型 |
| 测试连接 | ✅ 已完成 | Provider health check | 精确读取被测模型/供应商凭据，不回退默认；分类型严格校验，API 总超时 45 秒 |
| Mock Provider | ✅ 已完成 | 本地测试 | 无密钥可运行 |
| OpenAI-compatible Provider | ✅ 已完成 | 多模型兼容 | DeepSeek、OpenAI-compatible |
| 模型调用超时 | ✅ 已完成 | 稳定性 | 连接测试总超时 45s；运行时继续使用各调用链既有超时策略 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| token/cost 记录 | 未完成 | P1 | 运行记录和计费依赖 |
| Provider 健康状态 | 未完成 | P1 | 持久化最近测试时间、状态和可诊断错误，不保存敏感响应 |
| 动态 Provider 能力注册 | 未完成 | P1 | 当前仍以内置清单 + 工作区 OpenAI-compatible 实例为主 |
| 通用 Credentials | 未完成 | P1 | 插件/MCP 共用凭据引用、授权、OAuth 与密钥轮换 |
| 目录数据库回归 | 未完成 | P1 | 补 PostgreSQL 迁移、默认唯一冲突和多客户端并发保存集成测试 |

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
| 基础版本与乐观锁 | 部分完成 | V2-P0 | V1 保留 preview base hash 最低保护；V2 统一 revision 和多方并发冲突 |
| 原子保存与事务回滚 | 未完成 | V2-P0 | V1 先保证演示不出现半张图；V2 完成统一事务与故障回滚 |
| 幂等确认 | 未完成 | V2-P0 | confirm 使用幂等键，重复请求只生效一次 |
| 工作区归属与写权限 | 部分完成 | V1 最低线 / V2-P0 | V1 阻断明显越权；V2 完整覆盖权限矩阵和锁定状态 |
| 高级版本管理 | 未完成 | P1 | 草稿/发布/历史版本、灰度和回滚 |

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

### BP-6A：营销自动化业务实体层 ❌ 未完成

| 子功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 选题实体（topic） | ❌ 未完成 | 营销内容池 | 需要沉淀来源、栏目、痛点、评分、审核状态 |
| 脚本实体（script） | ❌ 未完成 | 内容生产中台 | 需要沉淀结构化脚本 JSON、校验结果、版本 |
| 成片任务实体（render task） | ❌ 未完成 | 长任务系统 | 需要沉淀外部渲染任务 ID、状态、回调、重试 |
| 发布任务实体（publish task） | ❌ 未完成 | 分发中台 | 需要沉淀平台、账号、排期、回采窗口、发布结果 |
| 互动消息实体（interaction message） | ❌ 未完成 | 消息治理 | 需要沉淀评论/私信原文、意图、回复、trace、人工接管状态 |
| 线索实体（lead） | ❌ 未完成 | CRM 前置层 | 需要沉淀来源、标签、意向等级、同步状态 |
| 试用开通实体（trial） | ❌ 未完成 | 用户生命周期 | 需要沉淀开通状态、有效期、行为回流、销售跟进状态 |
| 报表快照实体（report snapshot） | ❌ 未完成 | 运营复盘 | 需要沉淀日报/周报/告警快照，支持回放和导出 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 统一营销业务数据模型 | 未完成 | P0 | 至少补 topic/script/render_task/publish_task/interaction/lead/trial/report_snapshot |
| 业务实体 Repository | 未完成 | P0 | 不能全部堆在 workflow run metadata |
| 业务实体与 workflow run 关联 | 未完成 | P0 | 需要 run_id、trace_id、external_task_id 级关联 |
| init.sql / migration 补齐 | 未完成 | P0 | 新表必须同步 `backend/sql/init.sql` 与 Alembic |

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
| 变量引用协议收敛 | 🔄 部分完成 | Dify/Sim 的节点 ID 取值思路 | 运行时正式协议已按 `{{nodeId.output}} / {{nodeId.字段}}` 生效，前后端占位文案与 Copilot 提示已改为节点 ID 导向，旧别名仍保留兼容 |

**节点真实执行情况**：

| 节点 | 状态 | 说明 |
| :--- | :--- | :--- |
| starter / webhook | ✅ 真实 | 设置输入变量 |
| end | ✅ 真实 | 渲染模板返回结果 |
| condition | ✅ 真实 | 条件判断分流 |
| loop / iteration | ✅ 真实 | 解析列表计数 |
| llm / agent | ✅ 真实 | 调用模型 API（有 mock 兜底）；LLM 节点支持按节点选择已配置的 LLM 模型 |
| template | ✅ 真实 | 模板渲染 |
| variable | ✅ 真实 | 变量赋值 |
| datetime | ✅ 真实 | 获取当前时间 |
| code | ✅ 真实 | 对接 Dify `dify-sandbox` HTTP 服务；schema 收敛为 `code/language/timeoutSeconds/useUpstreamInput`；默认语言改为 `javascript`；输出契约对齐 Sim 的 `result/stdout`；沙箱支持节点级超时；JS runner 支持 async/await |
| api / http | ✅ 真实 | 对齐 Sim：httpx 发真实请求，支持认证/basic/bearer/api_key、cookies、useInput、saveTo、output 模式 |
| classifier | ✅ 真实基础版 | 按关键词、示例和正则确定性分类；尚不是 LLM 语义分类 |
| parallel | ❌ 明确失败 | 尚无真实并行分支调度、等待与汇合 |
| error | ⚠️ 简化 | 返回降级结果，尚不具备完整异常捕获/恢复语义 |
| var-agg | ✅ 真实基础版 | 聚合已选分支变量 |
| param-extract | ✅ 真实基础版 | 按配置的参数、正则和标签提取 |
| calculator | ✅ 真实 | 安全解析并计算受支持的数学表达式 |
| tool | ✅ 真实基础版 | 通过统一 Agent Tool Registry 调用当前工作区可见工具；个人 Connection 动作不进入无可信 actor 的后台工作流 |
| slack/gmail/wecom/discord/email | ✅ Webhook 基础版 | 只支持 webhook URL；不等同各厂商 OAuth/SMTP Connector |
| knowledge | ✅ 真实 | 按当前工作区调用知识库检索 |
| subflow | ❌ 明确失败 | 尚未接入嵌套工作流执行 |
| file-search | ❌ 明确失败 | 尚未接入文件库检索链路 |
| weather | ❌ 明确失败 | 尚未配置真实天气服务 |
| json / list | ✅ 真实基础版 | 支持 JSON parse/get/set/stringify 与列表规范化、切片、连接等基础操作 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| Node schema API | 未完成 | P0 | 前端节点库/配置表单可从后端同步 |
| handler 单元测试 | 未完成 | P0 | 每类节点成功/失败/缺参 |
| 节点输入输出类型 | 部分完成 | P0 | inputs/outputs 已统一到执行结果，后续可继续细化各节点 schema |
| 节点配置校验 | 未完成 | P0 | 后端按 schema 校验 config |
| api/http 节点真实执行 | ✅ 已完成 | P0 | httpx 真实请求，支持认证/cookies/useInput/saveTo/output 模式 |
| classifier 语义分类增强 | 部分完成 | P1 | 当前已有关键词/正则基础版；LLM 语义分类待补 |
| calculator 节点真实执行 | 已完成 | P1 | 安全表达式计算已落地 |
| tool 节点真实执行 | 已完成基础版 | P1 | 已接统一 Tool Registry；后台可信 actor 与个人 Connection 仍有意隔离 |
| 通知节点真实执行 | 部分完成 | P1 | Webhook 已可用；Slack/邮件/企微正式 OAuth/SMTP Connector 待补 |
| json/list 节点真实执行 | 已完成基础版 | P1 | 基础解析、读取、写入、切片和连接已落地 |

---

### BP-8：Copilot 工作流生成 🔄 部分完成

| 子功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 自然语言生成工作流 | ✅ 已完成 | Sim Copilot 原型 | `POST /api/v1/workflows/generate` |
| LLM 生成 + fallback | ✅ 已完成 | robust fallback | 模型失败时规则兜底 |
| 生成结果入库 | ✅ 已完成 | workflow persistence | 生成后保存 workflow |
| 当前画布复用 | ✅ 已完成 | workflow context | `/generate/stream` 支持 `workflowId`，空白画布生成时复用当前画布 id |
| 生成错误处理 | ✅ 已完成 | long request | 120s timeout，SSE 失败会返回 error 事件 |
| 节点目录 prompt | ✅ 已完成 | node catalog | 当前仍是 prompt 字符串 |
| edit_workflow 工具 | ✅ 已完成基线 | 确定性编辑协议 | 单工具 batch operations 架构，含 LLM 防御层；生产级并发、事务、权限与幂等仍按专项基线补齐 |
| Copilot 会话 | 🔄 部分完成 | chats/checkpoints | conversations / conversation_messages 已落库，支持默认会话、历史读取和新建会话；summary、checkpoint、memory 压缩待做 |
| “新对话”会话 API | ✅ 已完成 | Dify/Sim chat API | `POST /api/v1/conversations/workflows/{workflow_id}/conversations` |
| 会话上下文绑定 | ✅ 已完成 | conversation context | 每个 workflow 独立 conversation，上下文消息注入 AgentRuntime，assistant 消息写入 toolCalls / workflowDiff / metadata |
| 通用 workspace 会话 API | ✅ 已完成 | Sim workspace chat | `POST /api/v1/conversations/conversations` 支持 `surface/scope_type/scope_id`，workspace 新对话可独立落库 |
| Agent Chat SSE | 🔄 部分完成 | Sim chat stream | `POST /api/v1/agents/chat/stream` 已输出 `steps:init`、`step:*`、`activity`、`heartbeat`、`subagent:*`、`chunk/done/error` 并支持前端 abort；provider token 级流式待补 |
| 会话消息顺序治理 | ✅ 已完成 | conversation replay | 消息读取按 `created_at desc, id desc` 查询后反转，避免同时间戳导致 user/assistant 顺序错乱 |
| SSE stream | ✅ 已完成 | stream events | `steps:init`、`step:*`、`activity`、`heartbeat`、`workflow`、`chunk`、`done`、`error` |
| Agent token / 上下文预算日志 | ✅ 已完成 | observability | 每轮 step 记录估算输入 token、真实 usage、finishReason、上下文窗口和输出预算风险 |
| 编辑流前端专用 stream 端点 | ✅ 已完成 | Sim stream | `POST /workflows/{workflow_id}/copilot/edit/stream`，浏览器直连 FastAPI，不经过 Next.js |
| Copilot 监督与自动重试 | ✅ 已完成 | post-tool verification | 无 tool/no diff/未进入 workflow 链路时自动 retry 1 次，避免自然语言假成功 |
| 运行日志 Trace 出参 | ✅ 已完成 | Sim Logs Trace（首版） | `workflow runs` / `run detail` 已返回 `traceSpans` + `traceSummary`，前端日志侧边栏可展示树形 trace；现已落库到 `workflow_runs.trace_spans / trace_summary` |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| NodeRegistry 生成 LLM schema | 已完成 | P0 | `build_exposed_node_catalog()` + `get_block_type_metadata` 动态输出节点目录与 schema |
| edit_workflow 协议 | ✅ 已完成基线 | P0 | 模型仅使用 add/edit/delete/insert/extract 和 params.connections；代码自动完成建边、校验、pending 恢复、lint 与 targeted autolayout，dryRun 不落库 |
| 变更预览/确认 | 部分完成 | P0 | 已有 dryRun preview、confirm/cancel 与 checkpoint；待补乐观锁、事务化幂等确认、持久化预览和审计 |
| Copilot 消息持久化 | 部分完成 | P0 | messages 已支持读取/写入与前端回放，待补 summary、checkpoint、memory 压缩 |
| “新对话”会话/消息模型 | ✅ 已完成 | P0 | `conversations` / `conversation_messages` 已通过 repository 自建表并提供 API |
| 会话上下文与工作流变更记录 | 部分完成 | P0 | 已记录 workflowId、toolCalls、workflowDiff、status/supervision；确认/拒绝结果待补 |
| 生产审计与 Trace | 部分完成 | P0 | 当前已有可视化 `traceSpans` 和前端日志面板；仍待关联 request/conversation/workflow/base revision/diff、持久化 iteration trace、PII 脱敏和导出检索 |

工作流生成、编辑与确认链路的生产准入项和实施顺序统一见 [`WORKFLOW_PRODUCTION_PROGRESS.md`](WORKFLOW_PRODUCTION_PROGRESS.md)，本表不再以 Sim 实现一致性作为完成标准。

**Trace 首版说明（更新于 2026-07-01）**

- `GET /api/v1/workflows/{workflow_id}/runs` 与 `GET /api/v1/workflows/runs/{run_id}/steps` 已返回 `traceSpans`、`traceSummary`。
- 当前 `traceSpans` 已持久化到数据库，字段为：
  - `workflow_runs.trace_spans`
  - `workflow_runs.trace_summary`
- 首版 `traceSpans` 仍为**推导后持久化**：
  - 根 span 为 `Workflow Execution`
  - 子 span 来自 `workflow steps`
  - `agent` 节点会继续展开 model/tool 子 span，并尽量递归展开子 agent 内部 `toolCalls`
- 该方案优点是能立即打通企业侧日志检索和前端 trace 面板；限制是生成时机仍依赖运行结果汇总，还不是原生事件流逐条落库。

**Trace 后续继续对接项**

- AgentRuntime 每轮 `model_step_started/completed`、`finishReason`、`tokenBudget`、消息治理结果单独落库，而不是仅从最终 `steps` 推导。
- workflow stream / copilot stream 的 progress event 统一沉淀成同一份 trace schema，避免“前端实时看到、历史日志看不到”。
- trace 增加消息治理快照：
  - 原始 messages 数
  - 归一化后 messages
  - 被丢弃/合并的 system 消息摘要
- trace 增加 PII 脱敏与导出策略，避免企业日志直接暴露敏感输入/输出。
- agent 独立运行（非 workflow node）补齐结构化 trace，目前前端只展示 run 概览，还没有 trace tree。

---

## 三、P1 需求概表（体验增强/生产化）

| 编号 | 功能 | 状态 | 对标 | 说明 |
| :--- | :--- | :--- | :--- | :--- |
| BP-9 | Agent 多智能体架构 | ✅ 已完成 | Sim multi-agent | 主从进程内调度 + workflow 子智能体 + 追踪日志 |
| BP-10 | 插件与工具集成 | 未完成 | n8n nodes / Sim tools | HTTP、企业微信、邮件、MCP |
| BP-11 | Credentials 管理 | 未完成 | n8n credentials | 密钥加密和授权 |
| BP-12 | 用户认证与租户 | 未完成 | Dify tenant/workspace | 登录、workspace、权限 |
| BP-13 | Celery 异步执行 | 未完成 | Dify task queue | 长任务 worker 化 |
| BP-14 | SSE/轮询状态推送 | 部分完成 | streaming events | 工作流执行 SSE + Copilot generate/edit SSE 已有，统一事件总线和持久化 trace 待补 |
| BP-18 | 运行日志 Trace 持久化与审计 | 部分完成 | Sim execution logging | 已接首版 trace API / 前端展示，`workflow_runs` 已持久化 `trace_spans / trace_summary`；细粒度 iteration trace、消息治理快照、独立 trace store、PII 脱敏与导出仍待补 |
| BP-15 | API 契约统一 | 部分完成 | typed API | camelCase、错误结构 |
| BP-16 | Alembic 完整迁移 | 部分完成 | migration | 需要 baseline |
| BP-17 | 多轮任务会话 | 部分完成 | Dify/Sim conversation | 会话/消息 API、默认会话、新对话、历史加载、上下文注入已完成；summary/checkpoint/确认流待补 |
| BP-19 | 通用 Agent Session / Lifecycle 入口 | 部分完成 | Sim mothership/copilot lifecycle | 已补 `/agents/sessions`、`/agents/chat`、`agent_branch_resolver`、`agent_session_service`、`agent_chat_service`，且 workflow generate/edit/edit-stream 已转为兼容 facade；仍待 workspace/file/knowledge branch、统一 abort/resume、完整 lifecycle trace |
| BP-20 | 营销自动化长任务与外部回调编排 | 未完成 | 渲染/发布/试用任务系统 | 需要统一 callback 接入、状态机、幂等、补偿、人工挂起恢复 |
| BP-21 | 营销自动化场景模板与字段协议 | 部分完成 | 内容运营模板库 | 需要把 F1-F7 场景沉淀成可复用模板和稳定 schema |
| BP-22 | 文件系统 | 已完成 | Sim file tools | core/file_system/（service/storage/schemas）+ 14 个 Agent 文件工具 + workspace_file ORM + workspace_files 表 + 文件 API（upload/list/create/folder/delete/rename/move/download）+ 前端文件库页面。已知：前端上传后刷新和 commit 缺失已修复 |
| BP-23 | 数据表系统 | 已完成首版 | Sim table block | 工作区数据表、表/列/行 API、过滤排序、批量操作、CSV 导入导出、Agent 工具、工作流 Table 节点和前端工作台已落地；触发器、工作流组、公式列、协作与大表下推待增强 |
| BP-24 | 业务查询 Redis 缓存 | 未完成 | Dify cache layer | 通用 RedisCache 封装 + 列表查询缓存 + 写操作缓存失效；优先级：知识库列表 > 文件列表 > 文档列表 > 对话历史。单用户阶段不紧急，多用户后接入 |

---

## 四、后端文件映射

### API 层

| 文件 | 状态 | 职责 |
| :--- | :--- | :--- |
| `backend/app/api/v1/workflow.py` | ✅ 已完成 | 工作流列表、详情、生成、保存、运行、运行历史 |
| `backend/app/api/v1/workflow_stream.py` | ✅ 已完成 | 工作流 SSE 流式执行（含 token/step metadata） |
| `backend/app/api/v1/model.py` | ✅ 已完成 | 模型目录读取/保存、默认/启用切换、精确连接测试 |
| `backend/app/api/v1/agent.py` | 🔄 部分完成 | Agent runtime、工具接口、通用 `POST /agents/chat`；已移除模拟 Agent 列表与运行接口 |
| `backend/app/api/v1/agent_session.py` | ✅ 已完成 | 通用 agent session resolve API（Phase 1） |
| `backend/app/api/v1/conversation.py` | ✅ 已完成 | 工作流级会话列表 / 默认会话 / 新会话 / 消息历史 |
| `backend/app/api/v1/workflow_generate_stream.py` | ✅ 已完成 | 工作流生成 SSE + 工作流编辑 SSE |
| `backend/app/api/v1/file.py` | ✅ 已完成 | 文件上传/列表/创建/文件夹/删除/重命名/移动/下载 |
| `backend/app/api/v1/workflow_checkpoint.py` | ✅ 已完成 | 工作流检查点 CRUD + 恢复 |
| `backend/app/api/v1/agent_registry.py` | ✅ 已完成 | 系统内置子智能体只读目录、MCP/Skill 的增删查改 |

### Service 层

| 文件 | 状态 | 职责 |
| :--- | :--- | :--- |
| `backend/app/services/workflow_service.py` | 🔄 部分完成 | 工作流生成、执行、保存、运行历史 |
| `backend/app/services/model_service.py` | ✅ 已完成 | 供应商/模型目录合并、密钥继承、并发保存、默认策略与严格测试 |
| `backend/app/services/copilot_service.py` | ✅ 已完成 | Copilot 编辑编排、历史消息注入、监督与自动重试 |
| `backend/app/services/copilot/session_service.py` | ✅ 已完成 | Workflow Copilot 会话解析与历史消息投影 |
| `backend/app/services/copilot/runtime_service.py` | ✅ 已完成 | Workflow Copilot 对 AgentRuntime 的薄封装 |
| `backend/app/services/copilot/supervision_service.py` | ✅ 已完成 | Workflow diff 收集、验收与自动重试判断 |
| `backend/app/services/copilot/response_service.py` | ✅ 已完成 | Workflow Copilot assistant 内容整形 |
| `backend/app/services/agent_branch_resolver.py` | ✅ 已完成 | 通用 agent branch resolver 骨架（Phase 1：workflow_copilot） |
| `backend/app/services/agent_session_service.py` | ✅ 已完成 | 通用 agent session resolver 骨架（Phase 1：复用 conversations） |
| `backend/app/services/agent_chat_service.py` | ✅ 已完成 | 通用 agent chat 主链（Phase 1：workflow_copilot 已接入） |
| `backend/app/services/object_storage_service.py` | ✅ 已完成 | MinIO 对象存储（上传/下载/删除/预签名 + 重试 3 次） |
| `backend/app/services/knowledge_service.py` | ✅ 已完成 | 知识库 CRUD + 文档上传 + 语义搜索 |
| `backend/app/services/checkpoint_service.py` | ✅ 已完成 | 工作流状态快照保存/恢复 |
| `backend/app/services/workflow_checkpoint_service.py` | ✅ 已完成 | 工作流检查点 CRUD |
| `backend/app/services/idempotency_service.py` | ✅ 已完成 | 请求幂等键管理（内存缓存） |
| `backend/app/services/context_compression_service.py` | ✅ 已完成 | 对话上下文 LLM 摘要压缩 |
| `backend/app/services/conversation_lock_service.py` | ✅ 已完成 | 对话级并发锁 |
| `backend/app/services/agent_runtime_state_service.py` | ✅ 已完成 | Agent 运行时状态快照保存/恢复 |
| `backend/app/services/workspace_mcp_service.py` | ✅ 已完成 | MCP 服务器和工具 CRUD |
| `backend/app/services/workspace_skill_service.py` | ✅ 已完成 | Skill CRUD |
| `backend/app/services/workspace_agent/*` | ✅ 已完成 | workspace_agent 超级智能体（runtime/payload/tool_policy） |

### Core 层

| 文件/目录 | 状态 | 职责 |
| :--- | :--- | :--- |
| `backend/app/core/model/*` | ✅ 已完成 | Mock/OpenAI-compatible Provider |
| `backend/app/core/nodes/base.py` | ✅ 已完成 | NodeExecutionContext/Result/Handler |
| `backend/app/core/nodes/registry.py` | ✅ 已完成 | NodeRegistry |
| `backend/app/core/nodes/handlers.py` | 🔄 部分完成 | 内置节点 handler |
| `backend/app/core/workflow/planner.py` | 🔄 部分完成 | DAG 校验和执行计划 |
| `backend/app/core/agent/tools/edit_workflow/` | ✅ 已完成基线 | 乾知统一编辑工具模块；借鉴参考项目的确定性 operation engine，不承诺源码或数据结构完全一致 |
| `backend/app/core/agent/tools/workflow.py` | ✅ 已完成 | 只读查询工具（5 个） |
| `backend/app/core/agent/copilot_payload.py` | ✅ 已完成 | system prompt 构建 + OpenAI tool schema |
| `backend/app/core/agent/tool_catalog.py` | ✅ 已完成 | 动态 tool catalog |
| `backend/app/core/agent/runtime.py` | ✅ 已完成 | AgentRuntime 多步 tool calling 循环 + 错误回灌自修正 |
| `backend/app/core/agent/tools/registry.py` | ✅ 已完成 | 工具注册 + 参数防御（_strip_unknown_fields） |
| `backend/app/core/agent/subagent.py` | ✅ 已完成 | 子智能体框架（SubAgentDefinition + SubAgentRegistry + run_subagent + 追踪） |
| `backend/app/core/agent/agents/__init__.py` | ✅ 已完成 | 子智能体注册中心 |
| `backend/app/core/agent/agents/workflow_agent.py` | ✅ 已完成 | workflow 子智能体定义 |
| `backend/app/core/agent/agents/knowledge_agent.py` | ✅ 已完成 | knowledge 子智能体定义 |
| `backend/app/core/agent/abort.py` | ✅ 已完成 | AbortManager + AbortSignal，外部取消运行中任务 |
| `backend/app/core/agent/dynamic_tools/*` | ✅ 已完成 | 动态工具体系（service/registry_provider/schema_builder/executors） |
| `backend/app/core/agent/tools/file/*` | ✅ 已完成 | 14 个文件工具 + parser |
| `backend/app/core/agent/tools/web_search.py` | ✅ 已完成 | 联网搜索（SearXNG） |
| `backend/app/core/agent/tools/discovery.py` | ✅ 已完成 | 工具发现（search_tools/load_tool_detail） |
| `backend/app/core/file_system/*` | ✅ 已完成 | 文件系统核心（service/storage/schemas） |
| `backend/app/api/v1/model.py` | ✅ 已完成 | 默认模型设置 API（PUT /model/catalog/default） |

### Model / Repository 层

| 文件 | 状态 | 职责 |
| :--- | :--- | :--- |
| `backend/app/models/model_config.py` | ✅ 已完成 | `model_configs` 与 `model_provider_configs` ORM、目录唯一约束 |
| `backend/app/models/workflow.py` | ✅ 已完成 | workflow/node/edge ORM |
| `backend/app/models/workflow_run.py` | ✅ 已完成 | run/step_run ORM |
| `backend/app/repositories/model_repository.py` | ✅ 已完成 | 模型配置、显式默认和启用状态仓储 |
| `backend/app/repositories/model_provider_repository.py` | ✅ 已完成 | 工作区供应商实例仓储 |
| `backend/app/repositories/workflow_repository.py` | ✅ 已完成 | 工作流定义仓储 |
| `backend/app/repositories/workflow_run_repository.py` | ✅ 已完成 | 工作流运行记录仓储 |
| `backend/app/repositories/conversation_repository.py` | ✅ 已完成 | 会话/消息仓储 + 自建 conversations 表结构 |
| `backend/app/models/workspace_file.py` | ✅ 已完成 | 工作区文件 ORM（workspace_files 表） |
| `backend/app/models/dynamic_tool.py` | ✅ 已完成 | 动态工具 ORM（dynamic_tools 表） |
| `backend/app/models/workflow_checkpoint.py` | ✅ 已完成 | 工作流检查点 ORM |
| `backend/app/models/agent_runtime_state.py` | ✅ 已完成 | Agent 运行时状态 ORM |
| `backend/app/models/workspace_mcp.py` | ✅ 已完成 | MCP 服务器和工具 ORM |
| `backend/app/models/workspace_skill.py` | ✅ 已完成 | Skill ORM |
| `backend/app/repositories/dynamic_tool_repository.py` | ✅ 已完成 | 动态工具仓储 |
| `backend/app/repositories/workflow_checkpoint_repository.py` | ✅ 已完成 | 工作流检查点仓储 |
| `backend/app/repositories/workspace_mcp_repository.py` | ✅ 已完成 | MCP 仓储 |
| `backend/app/repositories/workspace_skill_repository.py` | ✅ 已完成 | Skill 仓储 |

### DB / 运维

| 文件 | 状态 | 职责 |
| :--- | :--- | :--- |
| `backend/sql/init.sql` | 🔄 部分完成 | 本地初始化 SQL |
| `backend/migrations/env.py` | 🔄 部分完成 | Alembic 环境 |
| `backend/migrations/versions/20260612_0001_workflow_run_records.py` | ✅ 已完成 | 运行记录迁移 |
| `docker/docker-compose.yaml` | 🔄 部分完成 | 本地/部署服务编排 |
| `docker/docker-compose.bundle.yaml` | ✅ 已完成 | 生产交付多容器编排 |
| `scripts/dev.ps1`, `scripts/dev-stop.ps1` | ✅ 已完成 | 本地一键启停 |
| `scripts/build.ps1` | ✅ 已完成 | 多镜像 bundle 构建 + ZIP 导出 |

---

## 五、开发优先级排序

### 已标注的旧兼容代码（后续重构可删除）

| 位置 | 当前作用 | 是否主路径 | 删除前提 |
| :--- | :--- | :--- | :--- |
| `backend/app/api/v1/workflow_generate_stream.py` 中 `POST /generate/stream` 的 `conversation_id + workflow_id` 编辑分支 | 兼容旧前端仍通过生成 SSE 入口复用编辑流 | 否 | 前端完全切到 `/workflows/{workflow_id}/copilot/edit/stream`，并完成编辑链路回归 |
| `backend/app/services/workflow_service.py` 的 `list_workflows/get_workflow/save_workflow` 内存实现 | DB 失败时的开发期 fallback | 否 | Alembic baseline、DB 初始化和本地环境稳定后，API 层不再需要 memory fallback |
| `backend/app/services/model_service.py` 的 `get_config()` | 兼容旧“单默认 llm 配置”取值方式 | 否 | 调用方全部迁移到 `get_default_config(model_type)` 或 `resolve_config()` |

说明：

- 这些点位已经在源码附近加了 `Deprecated compatibility` / `Deprecated dev fallback` 注释。
- 现阶段先标注，不直接删；避免误伤仍在跑的兼容链路。

### 当前下一个小目标：V1 客户演示闭环（2026-07-21）

目标：在当前主从 Agent、SSE、多轮会话和稳定编辑协议基线上，通过可重复的平台整体验收，修复所有影响主链可信度和连续性的错误。完整生产化能力进入 V2，权威顺序见 [`WORKFLOW_PRODUCTION_PROGRESS.md`](WORKFLOW_PRODUCTION_PROGRESS.md)。

交付项：

| 子任务 | 优先级 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| 会话历史读取 | P0 | 已完成 | `ConversationRepository.list_messages()` + 前端按 workflowId 加载历史 |
| AgentRuntime 注入历史 | P0 | 已完成 | Copilot edit 构造 messages 时注入历史 user/assistant |
| 编辑 SSE 流 | P0 | 已完成 | `POST /workflows/{workflow_id}/copilot/edit/stream` 输出步骤、活动、子智能体、工具事件 |
| 监督与自动重试 | P0 | 已完成 | 未调用 workflow / edit_workflow 或无 diff 时自动 retry 1 次 |
| 变更预览/确认 | P0 | 部分完成 | 已支持 `apply=false` / dryRun、确认/取消；待补人工审核策略与持久化 |
| checkpoint / summary / memory 压缩 | P0 | 部分完成 | checkpoint 已实现；继续验证长会话压缩和恢复 |
| edit_workflow 稳定协议 | P0 | 已完成 | 已删除模型侧 connect/disconnect/validate，统一使用 params.connections，固定引擎闭环不可回退 |
| V1 平台整体验收 | V1-P0 | 已落地门禁 | `pnpm accept:v1` 覆盖迁移、权限关键回归、类型检查、浏览器核心模块和工作区资产持久化 |
| baseHash 最低冲突保护 | V1-P0 | 部分完成 | 演示中旧 preview 不覆盖已变化画布；完整 revision 进入 V2 |
| 基础一致保存与停止体验 | V1-P0 | 部分完成 | 不出现半张图，停止后前端不继续应用变更，失败可重试或恢复 checkpoint |
| revision、事务幂等、完整权限和跨实例恢复 | V2-P0 | 待补 | 详见 V2 工作流生产化 PRD，不作为当前 V1 演示退出条件 |

---

## 六、Agent 稳定性优化（2026-06-26）

### BP-10：工具参数防御（Harness Engineering）

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| _strip_unknown_fields | ✅ 已完成 | registry.py 验证前自动剥离 schema 未声明的 extra 字段，解决 mimo 多传 workflowId 导致校验失败 |
| System prompt 参数约束 | ✅ 已完成 | copilot_payload.py 新增规则 8：只传工具声明的参数，运行时自动注入 |
| 缺失 import 修复 | ✅ 已完成 | workflow.py 补全 get_node_definition 导入 |

**根因**：mimo 工具调用能力弱，调用 `get_block_type_metadata` 时额外传了 `workflowId`；同时 runtime.py 第 285 行会往所有工具调用注入 `workflowId`。`BaseSchema(extra="forbid")` 直接拒绝多余字段。

**Sim 对比**：Sim 将上下文数据放入 `params._context` 字段隔离，且用 Claude/GPT-4 强模型，不存在此问题。

### BP-11：Agent Loop 错误自修正

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| 工具失败不中断循环 | ✅ 已完成 | 错误结果回灌 messages，LLM 可在下一轮自我修正 |
| 连续失败保护 | ✅ 已完成 | consecutive_failures 计数器，连续 3 轮全部工具失败才停止 |
| 计数器重置 | ✅ 已完成 | 任意工具成功即归零 |

**之前**：工具失败 → break → 循环结束 → 返回错误
**之后**：工具失败 → 结果回灌 → 继续循环让 LLM 修正 → 直到成功或达到终止条件

**终止条件**（满足任一即停）：
1. 模型不再返回 tool_calls
2. 达到 maxSteps 上限（默认 5）
3. 连续 3 轮全部工具失败

### BP-12：多模型兼容性改造 ✅

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| `_coerce_operations` 别名表化 | ✅ 已完成 | 统一别名表，覆盖 OpenAI/Qwen/DeepSeek/Gemini/Claude/mimo 等字段名变体 |
| `tool_choice` 自动降级 | ✅ 已完成 | 优先 `"required"`，API 400 时降级 `"auto"` 并缓存 |
| `_lint_workflow` invalidReferences | ✅ 已完成 | 校验 end 节点 `{{xxx.output}}` 引用的节点 ID 是否存在 |
| LLM 节点默认值去硬编码 | ✅ 已完成 | temperature/maxTokens 改为 placeholder，fallback 到配置中心 |
| 主智能体 prompt 精简 | ✅ 已完成 | 精简为规划调度（4 条规则），编辑细节下沉到子智能体 |
| 子智能体 prompt 完善 | ✅ 已完成 | 新增编辑规则（操作格式、connections、LLM 变量引用等） |
| autolayout API | ✅ 已完成 | `POST /workflows/{id}/autolayout`，复用 `autolayout.py` |
| 知识库检索节点重构 | ✅ 已完成 | 改为调用 `KnowledgeService.retrieve()` API，移除底层 RAG 模块直接 import，输出增加 document_id/document_name |

### 第一批：Copilot 编辑闭环基础（历史已执行批次）

1. **P0-1 文档和编码修复** — 修复乱码文档和 Copilot 中文字符串。
2. **P0-2 Copilot 会话上下文闭环** — 按 workflowId 加载历史消息并注入 AgentRuntime。
3. **P0-3 LLM Tool Planner** — 模型基于工具 schema 输出 toolCalls，规则 planner 仅兜底。
4. **P0-4 `edit_workflow` 稳定协议** — add/edit/delete/insert/extract + params.connections；建边、校验和布局由代码自动执行，dryRun 预览不持久化。
5. **P0-5 Workflow Lint 与可用性兜底** — 保存前校验并返回用户可读错误。
6. **P0-6 变更预览与确认** — `apply=false` dryRun，确认后 apply。

### 第二批：执行与日志继续补强（P0）

7. **BP-6 节点级运行日志细化** — step inputs/outputs/error/duration 展示继续优化。
8. **BP-7 节点真实执行补强** — HTTP/API、LLM token/cost、Webhook 输入协议。
9. **BP-5 执行控制** — timeout/retry/idempotency/cancel。

### 第三批：高可用和实时体验（历史规划，优先级已由生产化基线覆盖）

10. **BP-13 Celery worker** — 长任务异步化。
11. **BP-14 SSE/轮询事件** — Copilot 和执行状态统一事件流。
12. **BP-8 checkpoint/resume** — 补齐乾知长流程恢复能力。

---

## 六、Dify/n8n/Sim 对标差距分析

| 维度 | 参考项目做法 | 千智当前 | 差距 |
| :--- | :--- | :--- | :--- |
| 执行器 | Dify GraphRuntimeState / n8n WorkflowExecute | 已有 GraphPlanner + handler | 缺异步、恢复、取消、重试 |
| 节点契约 | n8n INodeType.execute / Dify Node._run | 已有 NodeHandler | 缺输入输出 schema 和系统测试 |
| 运行记录 | Dify workflow/node execution persistence | 已写 run/step | 缺运行中事件和前端绑定 |
| 节点定义源 | Sim block registry | 前后端各自定义 | 需要统一 NodeRegistry/schema |
| 工具集成 | n8n 大量 nodes / Sim tools | 只有模拟 handler | 真实工具和 credentials 待补 |
| Copilot | Sim edit_workflow + stream | 已有生成/编辑 SSE、主从子智能体、会话历史注入、监督重试、dryRun/confirm、checkpoint 与 params.connections 固定编辑闭环 | 重点补生成失败 E2E、审核策略持久化、长会话治理与审计 |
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
| 缺营销业务实体层 | 高 | 当前更多是通用 workflow 数据，没有选题/脚本/线索/试用等标准实体 |
| 缺统一 callback / task state 体系 | 高 | 成片、发布、试用开通都需要生产级长任务机制 |
| 审计链路未贯通到营销闭环 | 高 | 评论私信、留资、试用、告警链路还缺企业级回查能力 |
| 业务查询未接入 Redis 缓存 | 中 | 当前除 embedding 向量外，所有数据库查询（知识库列表、文件列表、文档列表等）均直查 PostgreSQL，无缓存层。单用户阶段影响不大，多用户后需接入 |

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

### 2026-07-02 会话、流式、时区与模型配置同步

- **workspace 会话持久化闭环**：`POST /api/v1/conversations/conversations` 支持 `surface/scope_type/scope_id`，新对话页可以创建 `workspace_agent` conversation，后续消息可按 conversation 回放。
- **消息顺序修复**：conversation message 读取改为按 `created_at + id` 稳定排序，避免同秒写入时助手回复显示到用户提问上方。
- **Agent Chat Stream 收敛**：`POST /api/v1/agents/chat/stream` 已从“最终结果分块输出”升级为“实时步骤/活动/子智能体事件流 + 最终 chunk/done”，前端新对话可直接展示执行过程；provider token 级流式仍待补。
- **上海时区统一**：后端 DB session、API 时间格式化、Docker Postgres 启动参数、`init.sql` 均统一到 `Asia/Shanghai`；前端展示通过统一 datetime util 消费。
- **模型配置保存治理**：模型配置保存从全量删除重建改为 upsert + 删除缺失配置，保留已有记录 `created_at`，降低配置变更对审计和排序的影响。
- **验证记录**：已验证前端 type-check、后端路由存在性和数据库时区；仍需补覆盖 `/agents/chat/stream`、conversation replay、模型配置保存的最小集成测试。

### 2026-07-01 Agent 通用入口继续对齐 Sim

- **前端无感兼容**：保留 `POST /api/v1/workflows/generate/stream`、`POST /api/v1/workflows/{workflow_id}/copilot/edit`、`POST /api/v1/workflows/{workflow_id}/copilot/edit/stream` 三条既有工作流入口，继续作为兼容 facade，不要求前端调整用户习惯。
- **通用入口主链**：新增 `/api/v1/agents/chat` 作为统一 agent chat 入口，工作流 copilot 已通过该主链执行。
- **Dispatcher + Handler Registry**：`backend/app/services/agent_chat_service.py` 已改为 branch dispatcher，`backend/app/services/agent_chat_handlers/workflow_copilot_handler.py` 承载 `workflow_copilot` 分支逻辑，后续可继续挂 `workspace_agent`、`file_agent`、`knowledge_agent`。
- **workspace_agent 首版闭环**：已新增 `backend/app/services/agent_chat_handlers/workspace_agent_handler.py`，工作区级通用对话可通过 `/api/v1/agents/chat` + `surface=workspace_agent` 走通；会话 scope 同步泛化到 `surface/scope_type/scope_id`。
- **file_agent / knowledge_agent 首版闭环**：已新增 `file_agent_handler.py` 与 `knowledge_agent_handler.py`；`file_agent` 真实解析上传附件，`knowledge_agent` 真实调用知识库检索。
- **日志补强**：agent turn 已补 `surface/scope/attachments/resourceRefs/model/tokens/durationMs` 级别日志，并同步落到 conversation message metadata，便于后续排错和运维追踪。
- **当前仍未完全对齐 Sim 的部分**：缺统一 abort/resume/checkpoint lifecycle、跨 surface 的统一持久化 trace tree、消息治理快照/PII 脱敏/导出检索、前端级 workspace 通用 chat 体验整合。

### 2026-06-25 API/HTTP 节点对齐

- **API/HTTP 节点真实执行**：对齐 Sim 的 api block + http_request tool，httpx 发送真实请求。支持认证（basic/bearer/api_key）、cookies、useInput、saveTo、output 模式。输出 `{status, headers, output}`。
- **`get_block_type_metadata` 工具**：新增 Copilot 只读工具，LLM 可动态查询任意节点类型的完整 schema，从 `catalog.py` 读取，不在 system prompt 中硬编码字段。
- **Copilot 规则 7**：引导 LLM 用 `get_block_type_metadata` 查询节点字段，不猜测。

### 已完成

- 运行记录接口继续补齐到结构化数据，`run` / `step` 返回里已经带上 `inputs`、`outputs`、`error`、`durationMs`、`currentStep`、`progress`、`tokens`、`inputTokens`、`outputTokens`、`startedAt`。
- `WorkflowRun` 和 `WorkflowStepRun` 模型已按当前本地库做兼容调整，避免旧表结构导致写入失败。
- `workflow_step_runs` 在仓储层增加了本地开发环境兼容建表逻辑，减少"代码改了但库没迁移"带来的阻塞。
- 运行历史查询 API 和步骤详情 API 已经保留，后端链路是通的。

### 已验证

- `pnpm --filter @qianzhi/frontend type-check` 通过。
- FastAPI 相关导入检查通过。
- 后端 `run_workflow()` 的结构化返回字段检查通过。
- 2026-07-24 二次运行输入问题已定位为前端旧 `workflowInput` 序列化优先级导致；后端开始节点仅在运行入参为空时回退节点默认值，当前执行口径保持不变。

### 仍需验证

- 浏览器里真正点一次“运行流程”，确认运行记录已经能稳定落库。
- `GET /api/v1/workflows/{workflow_id}/runs` 是否能稳定回填前端日志面板。
- `GET /api/v1/workflows/runs/{run_id}/steps` 是否能把单次运行的 step 明细完整渲染出来。

### 下一步小目标

先把“运行一次工作流 -> 后端落库 -> 前端读取历史记录”重新闭环跑通，再继续推进 P0 节点真实执行和高可用队列化。

---
# 2026-07-24 数据表后端首版

- 新增 `data_tables`、`data_table_rows` 模型与迁移，按 workspace 隔离，支持表 schema、metadata、行数据 JSONB、软删除和行数统计。
- 新增 `/api/v1/tables` 系列接口：表 CRUD、列增改删、行查询/插入/批量插入/upsert/更新/批量更新/删除/按过滤删除、CSV 导入导出。
- 新增 `DataTableService`，实现 Sim 风格 filter/sort、列类型规范化、CSV 类型推断和安全导出；新增 `table.read/write/delete/import/export` 工作区 capability。
- 工作流节点目录新增 `table` 节点，运行时注册 `TableNodeHandler`；Super Agent 默认白名单新增 `table` 工具，可在对话中读取、查询和写入工作区数据表。
- `BP-23 数据表系统` 状态调整为“部分完成”：V1 首版可用，后续继续增强数据库下推过滤、唯一约束、公式列、触发器和大表分页性能。
### 2026-07-24 数据表 Sim 对齐补强
- 新增 `POST /api/v1/tables/{table_id}/import-csv`，支持在当前数据表中追加 CSV；CSV 新增字段会自动补列，旧行自动补空值，追加过程沿用表最大行数限制和列类型归一化。
- 数据表导入追加动作已写入审计日志 `data_table.csv_appended`，记录文件名和插入行数，方便运行记录与操作追踪。
- 验证：`python -m compileall app` 通过，`.venv\Scripts\python.exe -m alembic check` 通过，`git diff --check` 通过。
### 2026-07-24 数据表草稿与资源归属

- `data_table_rows` 增加 `is_draft`，支持必填列场景下先插入可编辑草稿、填写完成后自动提交校验。
- `data_tables`、`knowledge_bases`、`workspace_files` 补充资源归属字段；知识库补充创建者字段，创建 API 由当前工作区用户写入。
- 新增 Alembic `20260724_0020`，并同步 `backend/sql/legacy_init.sql` 和 Docker 初始化 SQL。
### 2026-07-24 数据表正式记录必填校验

- 草稿行补齐必填字段后自动转为正式记录；正式记录后续更新若清空必填字段，接口返回 `400 Column <name> is required`。
### 2026-07-24 团队共享文件删除权限

- `DELETE /files/workspace/{file_id}` 增加资源级角色校验：团队共享文件仅 `owner` / `admin` 可删除，普通编辑者即使具备通用文件删除能力也会收到 403。
- 修复权限异常被通用异常处理转换成 500 的问题，并将文件/文件夹归属入参限制为 `team | personal`。

### 2026-07-24 数据表必填约束二次校验

- 单行更新会对本次写入的必填字段立即校验，草稿补齐后自动转为正式记录；正式记录不能再次清空任一必填字段。
- 批量更新会基于每一行合并后的完整数据校验必填约束，避免批量接口绕过单元格规则。
- 普通新增与批量新增将纯空格字符串视为空值；只有显式草稿写入允许暂存未完成记录。
- 初始化 SQL 已同步 `data_tables`、`data_table_rows.is_draft` 与资源归属字段，Alembic 迁移为 `20260724_0019`、`20260724_0020`。
- 新增必填约束和团队文件删除权限定向回归测试 7 项；后端完整测试结果为 69 项通过、1 项跳过。

### 2026-08-04 数据库基线审计与清理

- 确认 Docker 和本地启动均通过 Alembic 执行迁移，没有挂载或执行中的 `init.sql`；两份 `legacy_init.sql` 仅保留作历史对照。
- 新增 Alembic `20260804_0035_cleanup_legacy_agent_tables_and_comment_data_tables` 与 `20260804_0036_drop_unreferenced_workflow_columns`。
- 删除空、无 ORM/API 引用且无外键依赖的遗留表 `agents`、`agent_runs`；保留仍被运行时或 RAG 使用的 `agent_runtime_states`、`rag_vectors`、`rag_keywords`。
- 删除无代码引用的遗留字段 `workflows.published_version_id`、`workflow_runs.updated_at`、`workflow_step_runs.updated_at`。
- 为 `data_tables`、`data_table_rows` 增加表注释与字段注释，并同步两份归档 SQL 基线。
- 验证结果：数据库迁移头为 `20260804_0036`，遗留表和字段已不存在，数据表注释已落库，`alembic check` 无待执行变更。
## 2026-08-10 工作流运行控制与恢复同步

- 流式运行已统一 `executionId` 与数据库 run ID，正常完成和客户端可见记录使用同一稳定标识。
- 客户端主动停止或连接断开会持久化 `cancelled` 运行记录，包含耗时、执行输入、调用人和取消原因；刷新后可从工作流运行历史查询。
- Checkpoint API 路由已提前到通用 `/workflows/{workflow_id}` 之前注册，避免字面量 `checkpoints` 被识别成工作流 ID。
- 新增 `tests/test_workflow_cancellation.py`，并由 `test_resource_router_protection.py` 固化 Checkpoint 路由顺序。
- 当前边界：取消记录已持久化终态，但取消前步骤的服务端增量快照仍是下一闭环，不在本条“已完成”范围内。
## 2026-08-10 取消步骤快照闭环

- 执行器在节点开始、跳过和完成时维护运行活动快照。
- 取消持久化会保留已完成步骤，并将当前 `running/pending` 节点收口为 `cancelled`；同时保留累计 token。
- `test_workflow_cancellation.py` 已验证客户端可见 ID、持久化 ID、完成步骤和当前取消节点一致。
- 活动快照当前为单进程 V1 能力；跨进程协调与恢复进入 V2。
## 2026-08-10 通用人工确认节点

- 新增 `human_approval` P0 节点及真实执行 handler。
- 节点执行前进入既有 `waiting_approval`、Checkpoint 和批准/拒绝恢复链路；批准后透传上游结果。
- 原第三方工具写审批保持不变，审批解析已扩展为同时支持显式人工确认节点。
- `test_workflow_human_approval.py` 覆盖审批契约、执行门禁和 Registry 暴露。

## 2026-08-10 Webhook 真实触发入口

- 新增 `POST /api/v1/external/workflow-apps/{workflow_app_id}/webhook`，只允许当前发布快照包含 Webhook 节点的流程应用触发。
- 复用流程应用 API Key、启用状态、不可变发布版本、输入契约、执行器、运行记录和审计日志，不建立旁路运行链。
- JSON 请求体支持按发布字段直接映射；契约声明 `body/query/headers/method` 时注入完整请求上下文，鉴权与 Cookie 等敏感头在日志和变量中脱敏。
- Webhook 运行写入 `invocation_source=webhook`，审计动作为 `workflow.app_webhook_called`。
- `test_workflow_external_api.py` 定向 7 项通过；工作流相关回归 43 项通过。

## 2026-08-10 定时触发管理（V1）

- 新增 `workflow_schedules`、迁移 `20260810_0042` 及工作流计划增删改查 API。
- 支持按分钟、每天、每周三种规则，使用 IANA 时区计算下一次执行时间，并支持固定输入参数。
- 应用生命周期启动单实例轮询器，到期运行沿用 `workflow_service.run_workflow`，运行来源记为 `schedule`。
- 每个计划保存下次执行时间、最近状态/错误及最近 10 次触发摘要。
- V1 不引入 Redis、Celery、分布式锁、选主、租约或故障转移；这些能力明确留在 V2。
- `test_workflow_schedule.py` 覆盖时间计算、时区、非法配置和路由。

## 2026-08-10 运行结果产物统一交付（V1）

- 运行结果新增统一 `artifacts` 契约，实时结果、历史列表和运行详情保持一致。
- 自动递归识别文件节点及嵌套输出中的 `file_*` 引用，按文件 ID 去重并保留名称、MIME 类型和大小。
- 结束节点结构化输出按节点分组交付，不新增重复产物存储表。
- `test_workflow_run_artifacts.py` 覆盖文件提取、嵌套去重、结构化输出和误识别保护。
- 产物归档、保留周期、跨存储复制与生命周期治理留在 V2。

## 2026-08-10 Loop 节点真实执行

- Loop 从长度统计占位实现升级为真实循环容器，每轮执行内部 DAG。
- 支持初始值、`loop.previous`、`loop.index`、五种退出判断、最大 100 次安全边界和逐轮 trace。
- Planner 对 Loop 内部子图和循环配置执行与 Iteration 同级的保存门禁。
- 旧 `listVariable` 配置继续只读兼容；新建和 Copilot 编辑统一使用 `config.loop` 容器契约。
- `test_node_catalog_contract.py` 覆盖条件退出与最大次数退出；相关后端 31 项通过。

## 2026-08-10 分类器节点模型语义

- 分类器的 `prompt/model/temperature` 已接入真实 LLM 调用，不再只是界面占位字段。
- 系统提示列出合法分类 ID 并约束模型只返回一个 ID，输出 handle 与 Planner 动态分支契约保持一致。
- 无模型、调用异常和不可识别回复回退现有关键词/正则规则，保证确定性可用性。
- `test_node_catalog_contract.py` 新增模型分类链路测试，定向 30 项通过。

## 2026-08-10 参数提取节点模型语义

- 参数提取节点接入真实 LLM 结构化抽取，提示中包含字段定义和用户补充指令。
- 模型 JSON 结果按声明类型转换，并继续执行必填字段门禁。
- 无模型、模型异常或返回非法 JSON 时自动回退正则/键值提取。
- `test_node_catalog_contract.py` 覆盖模型路径和规则降级路径，定向 32 项通过。

## 2026-08-10 JSON/List/变量聚合契约收敛

- JSON 与 List handler 已支持的真实操作全部补入节点目录，Copilot 可直接生成对应字段。
- 变量聚合从“聚合所有上游”补强为可选择变量引用，支持首个非空和收集全部两种模式。

## 2026-08-10 Template 节点 Jinja 语义闭环

- Template 节点接入沙箱化 Jinja，支持变量、循环、条件和内置过滤器，继续保持不调用模型的确定性执行语义。
- 修复完整运行链路中通用配置预渲染提前消费 Jinja 循环局部变量的问题；Template 源码现在由节点 handler 独占渲染。
- 启用严格缺失变量检查，变量拼写、模板语法和沙箱访问错误会写入失败步骤，避免静默输出残缺内容。
- Webhook 节点目录移除运行时未消费的 `path/method` 字段，统一声明发布流程应用生成的固定 POST 地址。
- `test_node_catalog_contract.py + test_workflow_external_api.py` 共 45 项通过。

## 2026-08-10 schedule_trigger 画布入口闭环

- 新增 `schedule_trigger` P0 入口节点及真实 handler，Planner 将其与 Start/Webhook 一样作为无上游工作流入口。
- 节点配置复用现有单实例计划服务，支持按分钟、每天、每周、IANA 时区、启停和固定 JSON 输入。
- 工作流保存时按 `source_node_id` 同步节点托管计划；节点变更执行更新，节点删除只清理托管计划，手工计划不受影响。
- 新增迁移 `20260810_0043_add_schedule_source_node`，并禁止从计划 API 直接修改或删除画布托管计划。
- 扩大回归 66 项通过，Alembic 保持单一 `20260810_0043` head。
- `test_node_catalog_contract.py` 覆盖三类节点关键操作，定向 34 项通过。
