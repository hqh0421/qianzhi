# 用户管理产品方案：ToC 基线与 ToB 演进

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 跨版本｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [文档总入口](../README.md)

更新时间：2026-08-23
状态：V1 ToC 基线已封板，ToB 企业能力进入 V2

## 1. 产品定位

千智当前采用面向个人和小团队的 ToC 用户管理模式：用户通过邮箱和密码自主注册，注册时创建自己的工作区并成为 Owner；一个账号可以加入多个工作区，在工作区内使用工作流、知识库、文件、模型和集成能力。

当前目标不是一次性建设完整 IAM 平台，而是先保证以下基础链路稳定：

- 用户能注册、登录、保持登录状态和安全退出。
- 未登录用户不能进入工作台，已登录用户不能停留在登录页。
- access session 失效后可以通过 refresh session 自动恢复。
- 用户只能访问自己加入的工作区及其资源。
- 工作区具备 Owner、Admin、Editor、Member、Viewer 五种固定角色与 capability API。
- 后续可以在不推翻当前账号和工作区模型的前提下升级为 ToB 企业管理。

## 2. 当前 ToC 模式

### 2.1 用户生命周期

```text
首次访问工作台
  → 无会话，跳转 /login
  → 登录已有账号，或注册账号并创建工作区
  → 后端创建可撤销数据库会话
  → 浏览器保存 HttpOnly access/refresh Cookie
  → 进入工作台并加载当前工作区
  → access 过期时自动 refresh
  → 主动退出后撤销会话并清理 Cookie
```

已支持：

- 邮箱密码注册、登录和退出。
- 注册时创建初始工作区和 Owner 成员关系。
- 登录状态跨刷新持久化。
- 忘记密码、重置密码、修改密码。
- 会话列表、单会话撤销、修改密码后撤销其他会话。
- 一个用户加入多个工作区。
- 工作区创建、切换、成员列表、邀请、角色变更、移除和所有权转移。

### 2.2 会话与 Cookie

| Cookie | 用途 | 可被 JavaScript 读取 | 生命周期 |
| :--- | :--- | :---: | :--- |
| `qianzhi_access_token` | 当前访问会话 | 否 | `AUTH_SESSION_HOURS` |
| `qianzhi_refresh_token` | 轮换访问会话 | 否 | `AUTH_REFRESH_SESSION_DAYS` |
| `qianzhi_workspace_id` | 当前工作区上下文 | 否 | 与 refresh session 一致 |

Cookie 使用 `HttpOnly`、`SameSite=Lax`；生产环境启用 `Secure`。后端数据库仅保存 token hash，退出、密码变更或成员移除时可以撤销会话。Bearer Token 暂时保留为兼容路径，但 Web 登录以 Cookie 为主。

### 2.3 路由守卫

- Next Middleware：没有 session Cookie 时，在页面渲染前跳转 `/login?next=原路径`。
- AuthBoundary：统一调用 `/auth/me` 校验后端真实会话；access 过期时自动 refresh。
- 登录页反向守卫：已登录用户访问 `/login` 时回到安全的 `next` 地址或工作台。
- 登录检查设置超时和最终状态收尾，避免页面永久停在“正在检查登录状态”。
- `/login`、`/forgot-password`、`/reset-password` 为公开页面；其他产品页面默认需要登录。

### 2.4 当前角色

| 角色 | 当前定位 |
| :--- | :--- |
| Owner | 工作区所有者，可管理成员并转移所有权 |
| Admin | 管理员，可管理普通成员和工作区资源 |
| Editor | 可创建、编辑和运行业务资源 |
| Member | 基础成员，主要使用已有资源 |

当前后端已经具备固定角色校验基础，但前端 capability 数据源、完整资源动作矩阵和全量越权测试仍需补齐。前端隐藏按钮只用于体验，后端鉴权始终是安全边界。

## 3. 当前数据模型

```text
User 1 ──< WorkspaceMember >── 1 Workspace
  │                                  │
  ├── AuthSession                    ├── Workflow / WorkflowRun
  ├── PasswordResetToken             ├── KnowledgeBase / Document
  └── WorkspaceInvitation            ├── WorkspaceFile
                                     ├── ModelConfig
                                     └── Skill / MCP / DynamicTool
```

核心表：

- `users`
- `workspaces`
- `workspace_members`
- `auth_sessions`
- `password_reset_tokens`
- `workspace_invitations`

`default` 工作区仅用于兼容和迁移旧的单工作区数据，不应作为新用户生产请求的长期客户端回退值。

当前代码口径：注册请求携带 `workspace_name`，事务内只创建一个初始工作区和一条 Owner 成员关系，不会固定创建“`default` + 新工作区”两个空间。迁移 `20260716_0013` 仅针对已有历史数据：当 `default` 下存在旧模型、知识库、工作流或文件资源时，为迁移时已有用户补充 `default` Owner 关系，以恢复旧资源可见性；迁移后新注册用户仍只有自己的初始工作区。

当前工作区由请求头 `X-Workspace-ID` 优先、HttpOnly 工作区 Cookie 兜底解析。前端 localStorage 保存界面选择并写入请求头，因此资源“全部消失”排障时必须同时核对成员关系、资源 `workspace_id`、请求头、Cookie 和 localStorage。

## 4. ToC 上线前仍需完成

| 项目 | 优先级 | 完成标准 |
| :--- | :--- | :--- |
| 全量租户隔离回归 | P0 | 工作流、知识库、文件、模型、MCP/Skill、会话均通过跨工作区 IDOR 测试 |
| 会话安全 | P0 | 登录限流、设备/IP 元数据、异常登录记录和会话管理页完成 |
| CSRF 防护 | P0 | Cookie 鉴权写请求具备 CSRF token 或同等保护，并有自动化测试 |
| 固定角色矩阵 | P0 | 所有资源动作统一由后端 permission dependency 判定 |
| 审计日志 | P0 | 成员、权限、凭据、删除、登录安全事件可追踪且不记录敏感明文 |
| 工作区体验 | P1 | 重命名、头像、最近使用工作区、切换后资源刷新完整 |
| 邮件交付 | P1 | SMTP 配置、重置密码和邀请邮件在部署环境验收 |

## 5. ToB 企业级目标

ToB 模式不只是增加“企业版”菜单，而是新增组织身份、策略、审计、合规和生命周期管理。企业能力必须继续建立在当前 `User + Workspace + Membership + Session` 基线上。

### 5.1 组织与目录

- `Organization` 作为企业主体，一个组织管理多个工作区。
- 部门、用户组、岗位和成本中心同步。
- 企业域名认领和域名级注册策略。
- 企业管理员、组织管理员、工作区管理员分层。
- 员工入职、转岗、离职的自动账号生命周期。

### 5.2 企业身份

- OIDC/OAuth 2.0 单点登录。
- SAML 2.0 企业 SSO。
- 企业微信、飞书、钉钉身份接入。
- SCIM 2.0 用户、部门和用户组同步。
- MFA、强制密码策略、登录 IP/地域/设备策略。
- JIT Provisioning 和企业域自动加入。

### 5.3 企业授权

- 权限键与角色解耦的 RBAC。
- 自定义角色。
- 用户组到角色/工作区的批量绑定。
- 工作流、知识库、文件和凭据的资源级 ACL。
- `private / workspace / restricted` 三类资源可见范围。
- 条件访问策略，例如网络、设备、时间、数据等级。

### 5.4 治理与合规

- 不可篡改的登录、权限、成员、凭据和资源操作审计。
- 审计检索、导出、保留周期和告警。
- 数据保留、删除审批、离职交接和企业数据归属。
- API Key、模型密钥和插件凭据的轮换与访问审计。
- 配额、用量、预算、成本中心和账单。
- 私有化部署、备份恢复和组织级安全配置。

## 6. ToB 分阶段路线

| 阶段 | 目标 | 主要交付 | 进入条件 |
| :--- | :--- | :--- | :--- |
| B0 | ToC 多用户稳定 | 租户隔离、固定角色、CSRF、审计基线 | 当前阶段 |
| B1 | 团队版 | 用户组、工作区策略、资源 ACL、用量统计 | B0 安全门禁通过 |
| B2 | 企业身份 | OIDC/SAML、域名认领、MFA、JIT | 企业客户身份源明确 |
| B3 | 企业目录 | Organization、部门、SCIM、离职交接 | B2 身份模型稳定 |
| B4 | 治理合规 | 审计中心、告警、保留策略、审批、密钥治理 | B1–B3 数据完整 |
| B5 | 企业商业化 | 配额、预算、账单、授权许可、SLA | 用量口径和审计可信 |

## 7. 架构原则

1. 用户身份、工作区成员关系和资源归属分离，避免把角色写死在 token 中。
2. Cookie 只承载不可由浏览器脚本读取的会话凭证；数据库会话是撤销与追踪依据。
3. 所有资源查询必须带服务端验证过的工作区上下文，不能信任客户端任意传入的 `workspace_id`。
4. 权限先在后端执行，前端 capability 仅负责展示和交互。
5. ToB 能力按真实客户需求分阶段建设，不提前复制 Dify/Sim 的全部复杂度。
6. 审计、配额、企业目录必须建立在稳定的身份 ID、工作区 ID 和资源归属之上。

## 8. 关联文档

- 技术架构：[`docs/tech/platform/USER_MANAGEMENT_REFERENCE.md`](../tech/platform/USER_MANAGEMENT_REFERENCE.md)
- 开发进度：[`docs/progress/USER_MANAGEMENT_PROGRESS.md`](../progress/USER_MANAGEMENT_PROGRESS.md)
- 配置与密钥：[`docs/tech/platform/CONFIGURATION_STRATEGY.md`](../tech/platform/CONFIGURATION_STRATEGY.md)
- 产品总览：[`docs/HISTORY.md`（历史）](../HISTORY.md)
