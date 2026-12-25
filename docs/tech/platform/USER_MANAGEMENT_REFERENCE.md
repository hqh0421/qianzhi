# 用户管理、工作区与权限参考方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

更新时间：2026-07-16
参考项目：Dify、RAGFlow

## 1. 目标与范围

千智已完成 ToC 用户管理基线：邮箱密码注册/登录、数据库会话、HttpOnly access/refresh Cookie、路由守卫、自动刷新、用户多工作区、固定成员角色、邀请和所有权转移。本文记录当前技术架构，并定义从 ToC 多用户产品升级为 ToB 企业多工作区产品所需的能力：

- 账号注册、登录、退出、找回/重置密码与 OAuth/SSO 扩展点。
- 用户可加入多个工作区；所有业务资源必须归属一个工作区。
- 成员邀请、角色分配、移除、禁用、工作区切换与所有权转移。
- 工作区级角色与工作流、知识库、文件、模型配置、MCP/Skill 等资源级授权。
- 租户隔离、审计、会话安全、凭据保护与配额统计。

当前阶段非目标：暂不建设组织层级、SAML/SCIM、企业用户组、自定义 RBAC、计费订阅和跨工作区资源共享。这些能力进入 ToB 路线，不与 ToC 基线混为同一完成状态。

## 2. 参考项目结论

| 维度 | Dify | RAGFlow | 千智采用方案 |
| :--- | :--- | :--- | :--- |
| 基础模型 | `Account`、`Tenant`、`TenantAccountJoin` | `User`、`Tenant`、`UserTenant` | `users`、`workspaces`、`workspace_members` |
| 多工作区 | 一个账号可绑定多个租户 | 一个用户可加入多个租户 | 必须支持，并保存最近使用工作区 |
| 默认创建 | 账号与初始工作区关联 | 注册事务内创建用户、租户、owner 关系、根目录和默认模型 | 注册事务内创建个人工作区与 owner 成员关系 |
| 固定角色 | owner/admin/editor/normal/dataset_operator | owner/admin/normal/invite | 首期 owner/admin/editor/member/viewer |
| 细粒度权限 | 权限键、角色、资源 ACL、访问策略 | 以租户成员角色和资源 team permission 为主 | 首期固定角色；二期引入权限键和资源 ACL |
| 成员生命周期 | 邀请、角色变更、移除、转移所有权 | invite → normal、移除成员 | 邀请 token + pending/active/disabled 状态 |
| 前端授权 | `my-permissions` 下发能力键，再计算 UI capability | Bearer token 与本地用户信息 | 后端最终鉴权；前端仅消费 capability 控制展示 |

关键代码依据：

- Dify：`reference-projects/dify/api/models/account.py`、`api/controllers/console/workspace/members.py`、`api/controllers/console/workspace/rbac.py`、`api/libs/workspace_permission.py`。
- RAGFlow：`reference-projects/ragflow/internal/service/user.go`、`internal/service/tenant.go`、`internal/service/team_permission.go`、`web/src/utils/authorization-util.ts`。

## 3. 推荐领域模型

```text
User 1 ──< WorkspaceMember >── 1 Workspace
                                  │
                                  ├── Workflow / WorkflowRun / Checkpoint
                                  ├── KnowledgeBase / Document / Segment
                                  ├── WorkspaceFile
                                  ├── ModelConfig / Credential
                                  └── WorkspaceSkill / WorkspaceMcpServer / WorkspaceMcpTool
```

### 3.1 核心表

| 表 | 核心字段 | 说明 |
| :--- | :--- | :--- |
| `users` | `id`、`email`、`password_hash`、`name`、`avatar`、`status`、`last_login_at` | 全局账号；邮箱全局唯一，密码只存强哈希 |
| `workspaces` | `id`、`name`、`slug`、`owner_id`、`status`、`settings` | 租户/工作区边界；`slug` 可用于 URL 和邀请 |
| `workspace_members` | `workspace_id`、`user_id`、`role`、`status`、`invited_by`、`joined_at` | 用户与工作区多对多关系；唯一键 `(workspace_id, user_id)` |
| `workspace_invitations` | `id`、`workspace_id`、`email`、`role`、`token_hash`、`expires_at`、`accepted_at` | 可审计的一次性邀请，token 不明文入库 |
| `auth_sessions` | `id`、`user_id`、`refresh_token_hash`、`expires_at`、`revoked_at`、`ip`、`user_agent` | 支持登录设备管理与会话撤销 |
| `audit_logs` | `id`、`workspace_id`、`actor_id`、`action`、`resource_type`、`resource_id`、`metadata` | 记录授权、成员、凭据、资源删除等高风险操作 |

所有现有业务主表均增加不可为空的 `workspace_id` 和联合索引；访问资源时必须以当前会话的 `workspace_id` 作为查询条件，不能只按资源 ID 查询。

### 3.2 资源归属迁移

| 现有资源 | 改造 | 备注 |
| :--- | :--- | :--- |
| `workflows`、`workflow_runs`、`workflow_checkpoints` | 增加 `workspace_id` | run/checkpoint 必须校验其 workflow 属于当前工作区 |
| `conversations`、`agent_runtime_states` | 增加 `workspace_id` | 防止跨工作区回放会话或恢复状态 |
| `knowledge_*`、向量/关键词索引 | 增加或继承 `workspace_id` | 检索过滤必须进入 SQL 条件 |
| `workspace_files`、MinIO object key | 资源表保留 `workspace_id`，新对象使用 `workspace/{workspace_id}/{domain}/...` | 不以客户端路径或可变工作区名称作为隔离依据 |
| `model_configs`、MCP、Skill、动态工具 | 增加 `workspace_id` | 凭据通过后续 `credentials` 引用，不直接跨工作区复用 |

## 4. 角色与权限策略

### 4.1 首期固定角色

| 能力 | Owner | Admin | Editor | Member | Viewer |
| :--- | :---: | :---: | :---: | :---: |
| 工作区设置、删除、所有权转移 | ✓ | — | — | — | — |
| 邀请/移除成员、分配角色 | ✓ | ✓ | — | — | — |
| 管理模型、凭据、MCP/Skill | ✓ | ✓ | — | — | — |
| 创建/编辑/运行工作流 | ✓ | ✓ | ✓ | 运行已有资源 | 仅查看获授权资源 |
| 创建/编辑知识库与文件 | ✓ | ✓ | ✓ | 上传到获授权资源 | 仅查看/检索获授权资源 |
| 删除资源 | ✓ | ✓ | 创建者自己的资源 | — | — |

`owner` 不可被移除；工作区必须始终至少有一个 active owner。所有权转移需要二次确认、审计日志，并使旧 owner 降级为 admin。

### 4.2 二期 RBAC 与资源 ACL

参考 Dify，将“角色”与“权限键”解耦：角色由权限键集合组成，API 通过依赖项校验权限键，前端根据服务端返回的 capability 决定是否展示入口。建议权限键格式如下：

```text
workspace.member.manage
workspace.settings.manage
workflow.create / workflow.edit / workflow.run / workflow.delete
knowledge.read / knowledge.edit / knowledge.delete / knowledge.retrieve
file.read / file.write / file.delete
credential.manage
integration.manage
audit.read
```

资源 ACL 采用三个可读范围，和 Dify 的 `only_me` / `all_team_members` / `partial_members` 保持一致：

- `private`：仅创建者和管理员。
- `workspace`：全部工作区成员，仍受角色动作权限限制。
- `restricted`：创建者、管理员及显式成员/角色绑定。

首期不应直接复制 Dify 全量 RBAC；先保证工作区隔离和固定角色可靠，再为高价值资源（工作流、知识库、凭据）引入 ACL。

## 5. 认证与会话

### 5.1 当前实现

- Web 登录使用数据库可撤销的随机 access token + refresh token，浏览器通过 HttpOnly Cookie 持久化，默认 SameSite=Lax。当前代码仅在识别到HTTPS请求时为生产Cookie启用Secure，仍允许生产HTTP兼容路径；按[整体安全技术架构](PLATFORM_SECURITY_ARCHITECTURE.md)的SEC-P0要求，生产必须强制HTTPS且Secure不得降级。
- `auth_sessions` 只保存 access/refresh token hash、过期时间和撤销时间，不把原始 token 写入数据库。
- Next Middleware 负责无 Cookie 时的首跳重定向；全局 AuthBoundary 调用 `/auth/me` 验证服务端会话并触发自动 refresh。
- FastAPI `CurrentUser` / `WorkspaceContext` 依赖统一解析用户、工作区和成员关系；Bearer Header 暂时作为 API/SSE 兼容路径。
- 当前工作区优先来自 `X-Workspace-ID`，否则来自 HttpOnly 工作区 Cookie；两者都必须经过服务端成员关系验证，API 不信任未校验的客户端工作区 ID。
- 密码当前使用带随机 salt 的 scrypt；密码重置、邀请、刷新 token 均只保存 hash。
- 登录检查、刷新和退出均设置失败收尾，避免页面永久停留在登录状态检测。

### 5.2 后续安全收口

- Cookie 写请求补充 CSRF token 或同等级防护。
- 增加登录限流、IP/User-Agent/设备元数据、异常登录告警。
- 增加 session 设备管理 UI 和全量会话撤销测试。
- 企业阶段预留 OIDC/SAML identity provider 绑定；SCIM 和组织目录后置。

### 5.3 工作区选择

登录后加载用户工作区列表，服务端把列表第一项写入 `qianzhi_workspace_id` Cookie。切换工作区调用 `POST /api/v1/auth/switch-workspace`，后端重新校验成员关系并更新 Cookie。前端 localStorage 记录选中工作区，并由统一 API 客户端写入 `X-Workspace-ID`；请求头优先于 Cookie，但最终授权仍由后端 `require_member` 决定。排障时要注意 localStorage 与 Cookie 可能暂时指向不同的有效工作区。

## 6. 后端落地架构

```text
api/v1/auth + api/v1/workspaces
  → AuthService / WorkspaceService / AuthorizationService
  → UserRepository / WorkspaceRepository / AuditRepository
  → SQLAlchemy ORM + PostgreSQL
```

建议目录：

- `backend/app/models/user.py`、`workspace.py`、`auth_session.py`、`audit_log.py`
- `backend/app/repositories/user_repository.py`、`workspace_repository.py`
- `backend/app/services/auth_service.py`、`workspace_service.py`、`authorization_service.py`
- `backend/app/api/v1/auth.py`、`workspace.py`
- `backend/app/core/security/password.py`、`tokens.py`、`dependencies.py`

在现有 API 上，`WorkflowRepository`、`KnowledgeRepository`、文件服务、AgentRuntime、动态工具注册表都必须接收已验证的 `WorkspaceContext`。这比在 Controller 层补条件更可靠，也能覆盖后台任务和 SSE 流。

## 7. API 基线

| API | 用途 | 最低权限 |
| :--- | :--- | :--- |
| `POST /auth/register`、`POST /auth/login`、`POST /auth/refresh`、`POST /auth/logout` | 认证会话 | 公开/当前用户 |
| `GET /auth/me`、`PATCH /auth/me` | 当前用户资料 | 当前用户 |
| `GET /workspaces`、`POST /workspaces`、`POST /auth/switch-workspace` | 工作区列表、创建、切换 | 当前用户 |
| `GET/PATCH /workspaces/current` | 当前工作区配置 | member / owner |
| `GET/POST /workspaces/current/members` | 成员查询、邀请 | member / admin |
| `PATCH/DELETE /workspaces/current/members/{user_id}` | 改角色、移除成员 | admin |
| `POST /workspaces/current/invitations/{id}/accept` | 接受邀请 | 被邀请用户 |
| `GET /workspaces/current/capabilities` | 前端能力矩阵 | member |
| `GET /workspaces/current/audit-logs` | 审计查询 | owner/admin |

所有既有资源 API 在路径不变的前提下，均通过认证上下文自动按当前工作区过滤；不要把 `workspace_id` 暴露为可任意篡改的 body/query 参数。

## 8. 安全与验收门禁

- 每条资源读取、更新、删除都必须验证 `resource.workspace_id == current_workspace.id`。
- 后台 Celery 任务载荷传递 `workspace_id`、触发用户 ID 和 trace ID，并在 worker 端再次校验资源归属。
- SSE 建连、断线重连、run/step 查询、文件下载、MinIO 预签名 URL 都必须经过相同授权检查。
- 成员变更、角色变更、凭据读写、工作区切换、所有权转移和删除动作写入审计日志。
- API 测试至少覆盖跨工作区 IDOR、被移除成员会话失效、权限降级、邀请过期/重复接受和 owner 不可移除。

## 9. 分阶段路线

| 阶段 | 目标 | 关键交付 |
| :--- | :--- | :--- |
| UM-1 | 身份与工作区基础 | users/workspaces/members、密码登录、JWT/refresh、个人工作区 |
| UM-2 | 全链路租户隔离 | 所有业务表补 `workspace_id`、仓储过滤、对象存储前缀、Celery/SSE 透传 |
| UM-3 | 成员管理 | 邀请、角色、移除、工作区切换、审计日志 |
| UM-4 | 固定角色授权 | FastAPI 权限依赖、前端 capability、资源创建者约束 |
| UM-5 | RBAC/ACL | 自定义角色、权限键、工作流和知识库资源级访问策略 |
| UM-6 | 企业能力 | OAuth/SSO、SCIM、配额/计费、组织策略 |

## 10. 与当前项目的关系

当前认证、用户、工作区、成员和前端基础页面已经可测试；工作流、知识库、文件、模型配置、插件和 SSE 主链也已接入认证工作区上下文。剩余硬门禁是全量 IDOR/后台任务/对象存储测试、统一 permission capability、CSRF、审计日志和安全运营能力。

`default` 工作区仅用于旧单工作区数据的 bootstrap 迁移和兼容，不应成为新用户生产请求的客户端回退。ToB 产品规划详见 `docs/prd/USER_MANAGEMENT.md`。

注册代码只创建一个用户指定名称的初始工作区。迁移 `20260716_0013_backfill_default_workspace_members` 在 `default` 下存在历史模型、知识库、工作流或文件时，为迁移时已有用户补充 `default` Owner 成员关系，因此老用户可能同时看到兼容工作区和自己的初始工作区；迁移后新用户不会自动加入 `default`。
