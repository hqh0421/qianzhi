# 会话系统技术实现

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

更新时间：2026-07-30（补充后台续写、列表错误恢复与持久化管理）

## 1. 概述

千智会话系统提供通用的多轮对话管理能力，支持多种 Agent 场景（工作流 Copilot、工作区助手、文件助手、知识库助手）的会话隔离、消息持久化、并发控制、自动标题生成和输入约束校验。

核心能力：
- 多 surface 会话隔离（`workflow_copilot` / `workspace_agent` / `file_agent` / `knowledge_agent`）
- 会话与消息持久化（PostgreSQL）
- 会话级并发锁（防止同一会话并发执行）
- 自动标题生成（首轮对话后 LLM 生成）
- Chat 请求重放键暂不支持（显式拒绝；见第 8 节）
- 上下文压缩（长对话摘要）
- Agent Session 解析（统一入口 → Branch → Conversation）
- 工作区强隔离（所有会话必须具有非空 `workspace_id`）
- 空会话懒创建（未发送用户消息的新对话不落库）
- 本轮用户输入历史导航与发送时回退编辑
- 会话重命名、置顶排序与删除

## 2. 架构

```text
统一入口
  POST /api/v1/agents/chat
  POST /api/v1/agents/chat/stream
    → agent_chat_service.py (dispatcher)
    → agent_branch_resolver.py (surface → branch)
    → agent_session_service.py (resolve session)
    → conversation_lock_service.py (acquire lock)
    → handler (workflow_copilot / workspace_agent / ...)
    → conversation_title_service.py (auto title)
```

## 3. 数据模型

### Conversation (`conversations` 表)

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | String(80) | 主键，格式 `conv_{timestamp}_{uuid8}` |
| `surface` | String(50) | Agent 场景：`workflow_copilot` / `workspace_agent` / `file_agent` / `knowledge_agent` |
| `scope_type` | String(32) | 作用域类型：`workflow` / `workspace` / `global` |
| `scope_id` | String(128) | 作用域 ID（如 workflow_id 或 workspace_id） |
| `workflow_id` | String(128) | 关联工作流 ID（可空） |
| `workspace_id` | String(36) | 关联工作区 ID，非空外键，删除工作区时级联删除会话 |
| `user_id` | String(100) | 用户 ID（可空） |
| `key` | String(100) | 会话键，默认 `default` |
| `title` | String(200) | 会话标题，默认 `新对话` |
| `summary` | Text | 上下文压缩摘要 |
| `memory` | JSONB | 会话记忆（偏好、约束、决策） |
| `pinned_at` | DateTime | 置顶时间；为空表示未置顶 |
| `created_at` | DateTime | 创建时间 |
| `updated_at` | DateTime | 更新时间 |

唯一约束：`(workspace_id, surface, scope_type, scope_id, key)`

### ConversationMessage (`conversation_messages` 表)

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | String(80) | 主键，格式 `msg_{timestamp}_{uuid8}` |
| `conversation_id` | String(80) | 外键 → `conversations.id`（级联删除） |
| `surface` | String(50) | Agent 场景 |
| `scope_type` | String(32) | 作用域类型 |
| `scope_id` | String(128) | 作用域 ID |
| `workflow_id` | String(128) | 关联工作流 ID（可空） |
| `role` | String(20) | 角色：`user` / `assistant` / `tool` / `system` |
| `content` | Text | 消息内容 |
| `tool_calls` | JSONB | 工具调用记录 |
| `workflow_diff` | JSONB | 工作流变更 diff |
| `metadata` | JSONB | 扩展元数据 |
| `created_at` | DateTime | 创建时间 |

## 4. Agent 分支解析

`backend/app/services/agent_branch_resolver.py`

根据 `surface` 参数解析出 `AgentBranch`，包含 scope 信息：

| Surface | Scope Type | Scope ID | 说明 |
| :--- | :--- | :--- | :--- |
| `workflow_copilot` | `workflow` | `workflow_id` | 工作流级会话，需提供 `workflow_id` |
| `workspace_agent` | `workspace` | `workspace_id` | 工作区级会话，需提供 `workspace_id` |
| `knowledge_agent` | `workspace` | `workspace_id` | 知识库助手，需提供 `workspace_id` |
| `file_agent` | `workspace` / `global` | `workspace_id` 或 `"file-session"` | 文件助手 |

## 5. Agent Session 解析

`backend/app/services/agent_session_service.py`

`resolve_agent_session()` 是统一入口，负责：
1. 调用 `resolve_agent_branch()` 解析 surface → branch
2. 通过 `ConversationRepository` 获取或创建默认会话
3. 校验会话归属（surface/scope_type/scope_id 必须匹配）
4. 返回 `AgentSessionContext`（含 branch + conversation + repository）

服务端以经过成员校验的当前工作区创建和查询会话。历史 `default` 工作区仅是可能的真实 workspace ID，不是所有 `workspace_agent` 会话的硬编码 scope。

消息 `metadata` 可以保存附件摘要、`file_*` ID、解析字符数和错误状态；当前不会把 10 万级完整解析正文持久化进历史消息。后续轮次自动复用文件内容仍需要会话附件关联和检索缓存能力。

默认标题规则：
- `workflow_copilot` → `工作流助手`
- `workspace_agent` → `工作区助手`
- `file_agent` → `文件助手`
- `knowledge_agent` → `知识库助手`
- 其他 → `新对话`

## 6. 会话并发锁

`backend/app/services/conversation_lock_service.py`

- 基于 `asyncio.Lock` 的进程内会话锁
- 同一会话 ID 同时只能有一个 Agent 执行
- 已锁定的会话会抛出 `ConversationLockError`
- 使用 `ConversationLockContext` 上下文管理器自动管理锁的生命周期

```python
async with ConversationLockContext(conversation_id):
    # Agent 执行逻辑
```

## 7. 自动标题生成

`backend/app/services/conversation_title_service.py`

- 触发时机：首轮 assistant 回复落库后
- 仅在标题为默认占位文本时生成（`新对话` / `工作流助手` 等）
- 已生成标题的会话不会被覆盖（`autoTitleGenerated` 标记）
- 生成方式：LLM 调用（优先）→ 规则 fallback（提取用户 prompt 首句）
- 标题限制：6-16 汉字最佳，最多 24 字符

## 8. Chat 请求幂等边界（2026-12-22 P0 安全收口）

旧进程内响应缓存仅使用客户端提供的键，未绑定已认证操作者、工作区、请求内容或当次授权检查，且在外层事务提交前缓存。该缓存已移除，防止跨租户/用户返回其他请求内容和返回未提交结果。

- `POST /api/v1/agents/chat` 与 `POST /api/v1/agents/chat/stream` 显式携带 `X-Idempotency-Key`（含空值）均在创建模型/会话执行前返回 HTTP 400，错误 `detail.code=chat_idempotency_unsupported`、`detail.retryable=false`；SSE 也返回普通 HTTP 错误，不开启流。
- 未携带该头的现有调用路径保持原有工作区认证、会话检查、锁和事务语义。不自动重试可能执行副作用的请求；网络中断后先查询状态、回执及人工确认，不应自动移除头重发。
- 该版本不声称 Chat 请求具备持久幂等或 exactly-once。后续恢复该契约须证明：认证 workspace/actor + endpoint/请求指纹绑定、同键异载荷冲突、当前对象权限重新校验、跨实例唯一约束与并行认领、业务结果/回执提交后可读、未知结果不盲目重发，以及明确保留与过期策略。
- 其它独立的工具副作用账本、工作流执行及集成动作幂等机制不受此次收口影响；其各自保证不得外推为整个 Chat 请求的 exactly-once。

## 9. 上下文压缩

`backend/app/services/context_compression_service.py`

- 长对话超过上下文窗口后，生成 `summary` 摘要
- 摘要存储在 `conversation.summary` 字段
- 后续对话注入摘要 + 最近 N 条消息
- 会话记忆（`memory` JSONB）保存长期偏好、约束和决策

## 10. Repository

`backend/app/repositories/conversation_repository.py`

核心方法：

| 方法 | 说明 |
| :--- | :--- |
| `get_or_create_default()` | 获取或创建默认会话（key="default"） |
| `create()` | 创建新会话 |
| `get()` | 按 ID 获取会话 |
| `get_by_scope_and_key()` | 按 scope + key 获取会话 |
| `list_by_workflow()` | 列出工作流的所有会话 |
| `list_by_surface()` | 按 surface 列出会话 |
| `add_message()` | 添加消息（自动更新 `updated_at`） |
| `update_metadata()` | 更新标题/摘要/记忆 |
| `list_messages()` | 列出消息（按时间倒序，反转后返回） |
| `get_message()` | 在当前工作区与会话内读取指定消息 |
| `truncate_from_user_message()` | 删除指定用户输入及其后的会话尾部，并清理压缩摘要与记忆 |
| `delete()` | 删除会话及其消息 |
| `delete_by_workflow()` | 按工作流删除所有会话 |

特性：
- 表结构和字段变更统一通过 Alembic 迁移管理；Repository 只操作已迁移到当前版本的结构。
- 消息查询返回时间正序（`reversed` 倒序查询结果）

## 11. API 路由

`backend/app/api/v1/conversation.py`

| 端点 | 方法 | 说明 |
| :--- | :--- | :--- |
| `/workflows/{workflow_id}/conversations` | GET | 列出工作流的会话 |
| `/conversations` | GET | 列出会话（按 surface/scope_type/scope_id 过滤） |
| `/conversations` | POST | 创建通用会话 |
| `/workflows/{workflow_id}/conversations/default` | POST | 获取或创建工作流默认会话 |
| `/workflows/{workflow_id}/conversations` | POST | 创建工作流级会话 |
| `/conversations/{conversation_id}` | PATCH | 重命名会话或更新置顶状态 |
| `/conversations/{conversation_id}` | DELETE | 删除会话 |
| `/conversations/{conversation_id}/messages` | GET | 列出会话消息 |
| `/conversations/{conversation_id}/messages` | POST | 添加消息 |
| `/conversations/{conversation_id}/messages/{message_id}/tail` | DELETE | 回退到指定用户输入，删除该输入及其后的会话尾部 |

Agent 公共对话入口另见[Native LangGraph 适配](NATIVE_GRAPH_RUNTIME.md#运行事件与持久重放)：同步 `/agents/chat` 与 SSE `/agents/chat/stream` 对 `waiting_approval` 均按可恢复业务状态提交，不按失败回滚；SSE 保持 `step:* / activity / chunk / approval:required / done` 公共协议，内部 Native 事件不直接泄漏给产品层。

## 12. 输入历史与原位编辑

- `ChatView` 右侧展示当前会话中的用户输入，点击条目可滚动定位原消息；当前所在输入使用蓝色文字和短横标记。
- 桌面端历史栏以紧凑悬浮层展示，窄屏改为右侧抽屉；历史条目只负责定位，不提供回退或编辑菜单。
- 已发送用户消息通过原消息气泡内的编辑按钮进入原位编辑；取消时不改变会话，提交编辑结果时才调用尾部删除 API 并重新发送。
- 服务端同时校验工作区、会话和消息归属，仅允许从 `role=user` 的消息回退。
- 回退会删除所选用户消息及其后的 assistant/tool 消息，并清空 `summary` 与 `memory`，防止重新发送时继续使用已废弃的压缩上下文。
- 回退到第一条用户输入时，会话标题恢复为 `新对话`；其他位置保留现有标题。
- SSE 完成后前端重新加载持久化消息，使本地临时消息 ID 替换为数据库消息 ID，保证后续回退可以命中服务端记录。
- 操作写入 `conversation.rewound` 审计事件，审计元数据只保留会话 ID 和删除数量，不记录用户输入正文。

### 12.2 内核线程同步回退（模块 02 FR-1，2026-11-21 落地）

消息表裁尾只重置了前端可见状态；执行内核的 checkpoint 线程是另一份对话状态（模型实际消费的上下文），必须同步回拨，否则模型从旧快照恢复、上下文与可见消息错位（挂起审批成孤儿）。实现口径：

- **线程范围**：持久线程只有 `workspace_supervisor` 一条（线程 id = `digest(["qianzhi-native-runtime-v1", "workspace_supervisor", workspace_id, conversation_id, actor_user_id])`，与 `GraphRuntime._config` 同构）。fast-path 子代理是一次性执行无跨轮线程；委派子代理的子线程按 call 派生、跨轮不复用，均不在回退范围。
- **时点对齐**：快照与消息同库同钟（`created_at` 均为 PG `now()`），且用户消息先落库、其 run 的快照后写入——"目标用户消息时刻之前的最后一个快照"即上一轮完成态。store 新增 `latest_snapshot_before(thread_id, cutoff)`。
- **回拨机制**：快照表的 latest 原由 `(step, checkpoint_id)` 序决定，回拨不能改 step（会把后续轮快照永久压在下面），改为**显式指针表 `agent_thread_latest`**（thread_id PK → checkpoint_id）；`save_snapshot` 推进指针、新增 `rewind_latest_to` 回拨指针、`load_latest` 先读指针（悬空自愈回退 step 序）。历史快照行全保留，回退可再撤销（回到回退前指针）。
- **孤儿审批**：未决挂起必然属于被删除的尾段（挂起轮没有终态回复，其后不可能有更晚的轮）；`delete_undecided_approvals(thread_id)` 只清未决行，已决行保留作审批审计。
- **顺序与失败语义**：内核回拨先于消息删除的 commit——回拨异常则裁尾事务整体回滚（500），不允许"消息删了、上下文没回"的半程状态；反之 commit 失败是反向错位（上下文已回退、消息未删），重试裁尾即收敛（回拨幂等）。实现：`app/services/workspace_agent/conversation_rewind.py`，端点接线与审计字段（`kernelRewound`/`kernelCheckpointId`/`kernelThreadDeleted`/`kernelRewindSkipped`）见 `app/api/v1/conversation.py`。
- **产物不在此机制内**：文件/工作流/RPA 副作用不随上下文回退（02/FR-2 分级方案另立，见模块 02 §10.1）；02/FR-3 回退影响提示随前端改造跟进。
- store 的 `setup()` 同步改 additive（`CREATE TABLE IF NOT EXISTS` + 形状校验，仅 Phase 2 旧形态才重建）——快照历史承载回退与时间旅行，不能随部署清空。

### 12.3 产物回退分级（模块 02 FR-2，2026-11-21 落地）

对话回退 ≠ 世界回退。裁尾端点在删除前读取被删 assistant 消息行上的 `tool_calls` JSONB（`list_assistant_tool_calls_from`——产物分类的唯一事实源，agent_tool_executions 账本无 arguments 列），按副作用可逆性归类（`conversation_rewind.classify_truncated_tool_call`）：

| 类别 | 工具 | 处置 |
| :--- | :--- | :--- |
| 可自动撤销 | `file_write`（新建文件，result.data.id 可寻址） | `POST /conversations/{id}/rewind/artifacts/undo` → `FileService.delete_file` 软删 |
| 部分可逆 | file_append/patch/rename/move/compress/manage_sharing/create_folder/delete/fetch | 清单留痕 + UI 提示，不自动撤销（撤销需改前内容，tool_calls result 未携带） |
| 可恢复 | `edit_workflow` | 依赖**执行前 checkpoint** 回滚：`WorkflowCheckpointService.revert_to_checkpoint`（undo 端点按 conversation 取 "Before agent edit" 标记的最后一个 checkpoint） |
| 不可逆 | run_workflow / run_browser_task / cancel_browser_task 及其余未知工具 | 只留痕（审计 + 前端显著标识），不自动处理 |

配套改动：**agent 的 edit_workflow 工具执行前创建 pre-edit checkpoint**（`executor.py`，label `Before agent edit`，与 copilot 链路 `copilot_service.py:119` 同语义；dry_run 不建）——此前 agent 工具链无 checkpoint，工作流类"按版本快照恢复"无数据。清单随裁尾响应 `artifacts` 字段返回并写入 `conversation.rewound` 审计；撤销动作单独审计 `conversation.rewound_artifacts_undone`。前端（FR-3）：回退前 `confirm` 影响摘要（本地统计被删消息数 + 三类产物计数 + 不可逆显著标识），裁尾后二次确认一键撤销（撤销失败逐条报错不互相阻断）。

**已知边界**：① pre-edit checkpoint 机制 2026-11-21 起才有——此前历史轮次的工作流变更无 checkpoint，undo 报 `no_pre_edit_checkpoint`；② 部分可逆文件操作与外部动作的精确撤销需改前内容落账本（18/FR-10 影子事件流若落地可天然提供），当前仅留痕。

会话列表管理：

- `PATCH /conversations/{conversation_id}` 支持名称和置顶状态更新，受工作区归属、`workflow.run` 与 CSRF 保护。
- `pinned_at` 记录置顶时间；列表先按置顶时间倒序，再按最近更新时间倒序。
- 更新写入 `conversation.updated` 审计事件，只记录变更字段，不记录会话名称。
- 工作流列表采用同样的元数据 PATCH 更新名称或置顶状态；重命名不提交整张工作流图，因此不会被无关的节点结构校验阻断。
- 首次发送会在 SSE 启动前创建真实会话并迁移草稿上下文；用户切换页面后，原会话仍按独立 `contextKey` 在后台续写。
- 历史列表加载失败时保留屏幕上的已有记录，显示明确错误和重试按钮，不把网络错误伪装成空列表。
- 自动标题会清理模型输出中的编号、Markdown 和“对话标题”前缀；前端对已有脏标题做兼容展示清理。

### 12.1 会话切换期间的持续生成

- 每次流式请求以发起时的 `contextKey` 为归属，并使用独立 `AbortController`；切换可见会话不会取消其他上下文的请求。
- Chunk、步骤、活动和完成事件始终显式传入原始 `contextKey`，因此后台会话快照可持续更新。
- 选择历史会话时捕获目标 `contextKey`；消息历史响应显式写回该目标，不能隐式写入后来切换到的当前会话。
- 如果目标快照仍为 `isGenerating=true`，忽略持久化历史响应，避免较旧的数据库消息覆盖正在增长的本地流式内容。
- Agent 流正常完成后只同步 `workspace + conversation` 事件游标；异常 EOF 或网络错误时，按该游标短时重放最新 Native run。投影只合并步骤、活动与终态，完整正文和审批 metadata 在结束生成态后从会话消息重新加载。
- 重放前同时校验 `conversationId`、请求发起时的 `contextKey` 与 `isGenerating`；分页重叠事件按数据库事件 ID 去重。`failed/aborted/running` 不触发成功完成回调。

### 12.2 侧栏容量方案

| 方案 | 优点 | 问题 | 结论 |
| :--- | :--- | :--- | :--- |
| 对话、工作流分别滚动 | 每组高度稳定 | 双滚动焦点混乱，小屏可用性差 | 不采用 |
| 整个侧栏统一滚动 | 逻辑简单，所有项目可达 | 长列表需要更多滚动 | 当前采用 |
| 分页/搜索/独立管理页 | 适合上百条资源 | 增加导航和状态复杂度 | 后续增强 |

当前页面固定工作区头部和账户底部，仅中部导航、最近 100 条对话、资源和工作流区域滚动；分组折叠状态继续写入本地存储。工作流列表不再截断为前 8 条。

## 13. Agent Session API

`backend/app/api/v1/agent_session.py`

- `POST /agents/sessions/resolve` — 统一会话解析入口
- 接受 `surface`、`workflow_id`、`workspace_id`、`conversation_id`
- 返回 `AgentSessionInfo`（sessionId、surface、scopeType、scopeId、workflowId、workspaceId、title）

## 14. 相关文件

- `backend/app/models/conversation.py` — ORM 模型
- `backend/app/repositories/conversation_repository.py` — 数据访问层
- `backend/app/api/v1/conversation.py` — 会话 API
- `backend/app/api/v1/agent_session.py` — Agent Session API
- `backend/app/services/agent_session_service.py` — Session 解析服务
- `backend/app/services/agent_branch_resolver.py` — Branch 解析
- `backend/app/services/conversation_lock_service.py` — 并发锁
- `backend/app/services/conversation_title_service.py` — 标题生成
- `backend/app/services/agent_chat_service.py` — Chat 重放键拒绝和分发
- `backend/app/services/context_compression_service.py` — 上下文压缩
- `backend/app/schemas/conversation.py` — Pydantic 模式
- `backend/app/schemas/agent_session.py` — Agent Session 模式
- `frontend/components/workspace/conversation-input-history.tsx` — 当前会话输入历史定位
- `frontend/components/workspace/chat-view.tsx` — 历史定位、滚动联动和发送时回退
