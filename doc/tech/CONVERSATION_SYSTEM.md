# 会话系统技术实现

更新时间：2026-07-16（补充工作区唯一约束、空会话懒创建和附件资产边界）

## 1. 概述

千智会话系统提供通用的多轮对话管理能力，支持多种 Agent 场景（工作流 Copilot、工作区助手、文件助手、知识库助手）的会话隔离、消息持久化、并发控制、自动标题生成和幂等去重。

核心能力：
- 多 surface 会话隔离（`workflow_copilot` / `workspace_agent` / `file_agent` / `knowledge_agent`）
- 会话与消息持久化（PostgreSQL）
- 会话级并发锁（防止同一会话并发执行）
- 自动标题生成（首轮对话后 LLM 生成）
- 幂等去重（基于 idempotency key）
- 上下文压缩（长对话摘要）
- Agent Session 解析（统一入口 → Branch → Conversation）
- 工作区强隔离（所有会话必须具有非空 `workspace_id`）
- 空会话懒创建（未发送用户消息的新对话不落库）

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
    → idempotency_service.py (cache response)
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

## 8. 幂等去重

`backend/app/services/idempotency_service.py`

- 基于 `idempotency_key` 的内存缓存
- 首次请求：执行并缓存结果（5 分钟 TTL）
- 重复请求：直接返回缓存结果
- 支持 SHA-256 去重模式（用于工作流运行）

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
| `delete()` | 删除会话及其消息 |
| `delete_by_workflow()` | 按工作流删除所有会话 |

特性：
- 内置 `_ensure_schema()` 自动建表和迁移（无需手动 Alembic 迁移）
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
| `/conversations/{conversation_id}` | DELETE | 删除会话 |
| `/conversations/{conversation_id}/messages` | GET | 列出会话消息 |
| `/conversations/{conversation_id}/messages` | POST | 添加消息 |

## 12. Agent Session API

`backend/app/api/v1/agent_session.py`

- `POST /agents/sessions/resolve` — 统一会话解析入口
- 接受 `surface`、`workflow_id`、`workspace_id`、`conversation_id`
- 返回 `AgentSessionInfo`（sessionId、surface、scopeType、scopeId、workflowId、workspaceId、title）

## 13. 相关文件

- `backend/app/models/conversation.py` — ORM 模型
- `backend/app/repositories/conversation_repository.py` — 数据访问层
- `backend/app/api/v1/conversation.py` — 会话 API
- `backend/app/api/v1/agent_session.py` — Agent Session API
- `backend/app/services/agent_session_service.py` — Session 解析服务
- `backend/app/services/agent_branch_resolver.py` — Branch 解析
- `backend/app/services/conversation_lock_service.py` — 并发锁
- `backend/app/services/conversation_title_service.py` — 标题生成
- `backend/app/services/idempotency_service.py` — 幂等去重
- `backend/app/services/context_compression_service.py` — 上下文压缩
- `backend/app/schemas/conversation.py` — Pydantic 模式
- `backend/app/schemas/agent_session.py` — Agent Session 模式
