# SaaS 连接器与授权架构方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

状态：V1 七家可运行 Connector/MCP 代码主链已封板；真实租户全覆盖与事件能力进入 V2
更新时间：2026-08-23
适用范围：Gmail、飞书、钉钉、Google Calendar、Outlook、GitHub、Notion，以及后续同类协作 SaaS 集成

> 本文同时记录目标架构与当前实现边界。当前代码已具备七家的目录、安装、加密应用配置、Connection/MCP、
> 动作绑定和统一调用 Trace；Gmail、Google Calendar、Outlook 使用个人 OAuth，飞书、钉钉使用工作区企业
> Connection，GitHub、Notion 使用官方托管远程 MCP。所有写动作固定逐次审批，令牌不进入 API、Agent 上下文
> 或调用 Trace。七家真实租户全覆盖、Webhook 和细粒度 Grant 属于 V2 门禁。
> 现状以 [代码事实基线](../../CODE_SYNC_BASELINE.md) 为准。

当前集成中心的信息架构已收口为：插件市场负责目录和安装，“我的插件”负责安装生命周期，应用授权负责
厂商配置/Connection/动作绑定，自定义集成负责 MCP Server/Tool；页面职责不改变连接器的服务端安全边界。

## 1. 结论

千智应建设**平台原生连接器（native connector）**，而不是让用户把钉钉、Gmail、飞书的 Token 或 OAuth 参数填入 `DynamicTool.config/auth_config`。连接器把厂商差异封装在后端 Adapter 中，对上只暴露统一的“连接、动作、资源、事件”协议；Agent 和工作流只引用连接 ID 与动作 ID，永不读取令牌。

首期选择“少而真”的三个连接器：

| 连接器 | 默认连接归属 | P0 动作 | 不在 P0 的能力 |
| :--- | :--- | :--- | :--- |
| Gmail | 用户个人连接 | 搜索/读取邮件、创建草稿、发送邮件 | 连接共享、全量同步、永久删除、域级委派 |
| 飞书 | 工作区企业应用连接 | 机器人发消息、读取/写入多维表格记录、读取文档 | 用户 OAuth、全量云文档同步、复杂审批、通讯录镜像 |
| 钉钉 | 工作区企业应用连接 | 机器人群消息、创建待办 | 用户 OAuth、日程、通讯录同步、审批流编排、开放平台所有 API |

发送邮件、发群消息、创建待办、写入多维表格均是副作用动作：当前固定进入 Agent 逐次审批，即使会话选择
`full_access` 也不能绕过。表格写入和待办要求稳定幂等键；读取类动作遵循最小 scope，不做后台全量抓取。
后台工作流尚无可信个人 actor，因此 P0 不加载这些连接器工具。

## 2. 为什么采用原生连接器

成熟项目给出的共同模式是：把“连接”作为独立对象，而不是把认证字段散落在每个工具中。

- Nango 将连接区分为 user-level 与 organization-level，并统一处理加密存储、刷新和失效状态；这与千智的用户/工作区双层权限天然匹配。[Nango API authorization overview](https://docs.nango.dev/guides)
- Dify 将 OAuth 客户端配置（管理员/部署方）与用户 OAuth 凭据分开，插件只通过运行时取得当前用户令牌，并由平台负责刷新。[Dify OAuth 工具插件指南](https://docs.dify.ai/zh/develop-plugin/dev-guides-and-walkthroughs/tool-oauth)
- 千智已有 `DynamicTool`、`WorkspaceMcpServer`、`WorkspaceSkill` 和延迟工具发现；新方案复用它们的目录与执行入口，但将敏感认证移到 Credentials/Connection 边界，避免现有 `auth_config` 和 MCP `headers` 成为明文密钥容器。

不建议在 P0 引入 Nango 作为运行时依赖。它可作为产品设计参照和后续可替换的 OAuth Broker 适配对象，但千智当前要兼顾私有化、国内协作平台、工作区隔离和审计，前三个连接器由本项目后端直接托管令牌更可控。若后续接入几十个海外 SaaS，再在 `OAuthProvider` 抽象后评估 Nango 或同类服务，不让业务层绑定其 SDK。

## 3. 目标架构

```mermaid
flowchart LR
    U["成员 / 管理员"] --> UI["集成中心"]
    UI --> API["FastAPI Integration API"]
    API --> OAUTH["OAuth / App 授权协调器"]
    OAUTH --> P["Gmail / 飞书 / 钉钉"]
    API --> C["Connection + Credential Vault"]
    C --> DB[("PostgreSQL\n元数据 + 加密密文")]
    C -. P1 .-> R[("Redis\nnonce / refresh lock")]
    API --> RUNTIME["Connector Runtime"]
    RUNTIME --> ADAPTER["Provider Adapter"]
    ADAPTER --> P
    RUNTIME --> TOOL["AgentToolRegistry\n延迟发现工具"]
    TOOL --> AGENT["AgentRuntime\nWorkflow 在 P1 接入"]
    P -. P1 .-> EVENT["Webhook / Push 事件"]
    EVENT -. P1 .-> CELERY["Celery 同步与重试"]
    CELERY --> DB
```

边界如下：

1. 前端只发起授权、查看连接状态、选择动作和审批；它不接触 `client_secret`、access token 或 refresh token。
2. `OAuthCoordinator` 生成并一次性消费授权 state，处理 PKCE、回调和 token exchange；`ConnectorRuntime` 在服务器内刷新令牌并调用厂商 API。
3. `ProviderAdapter` 是唯一了解厂商 URL、分页、限流、错误码、签名和 payload 的地方。通用层只处理统一接口、策略、审计和重试。
4. 所有工具从连接器目录派生为 `provider.action`，例如 `gmail.search_messages`；它们仍能进入现有 `search_tools` / `load_tool_detail` 延迟发现流程，但不写成用户可编辑的裸 HTTP 工具。

## 4. 统一领域模型

### 4.1 连接、凭据和权限

下表是完整目标模型。P0 已落地 `integration_installations`、`integration_provider_configs`、
`integration_oauth_states`、`integration_connections`、`integration_credentials` 和
`integration_action_bindings`；grant、订阅与独立执行记录留到 P1。所有查询都必须经过当前工作区上下文。

| 表 / 对象 | 关键字段 | 说明 |
| :--- | :--- | :--- |
| `integration_connections` | `id`, `workspace_id`, `provider`, `auth_mode`, `owner_user_id`, `display_name`, `status`, `external_account_id`, `external_tenant_id`, `granted_scopes`, `expires_at`, `last_verified_at` | 一个可用的外部账户/租户连接；`owner_user_id` 为空表示受控的工作区连接 |
| `integration_credentials` | `id`, `connection_id`, `secret_ciphertext`, `key_version`, `refresh_after`, `refresh_expires_at`, `rotation_version` | 仅存令牌或 API secret 的加密密文；业务表和 API 响应不保存明文 |
| `integration_connection_grants` | `connection_id`, `subject_type`, `subject_id`, `role` | 明确连接可由谁使用。用户邮箱默认仅 owner；企业机器人由管理员授权给工作区或指定 Agent |
| `integration_action_bindings` | `connection_id`, `action_id`, `enabled`, `exposed`, `approval_mode`, `allowed_agent_ids` | 连接已授权不等于所有动作都能被 Agent 调用 |
| `integration_subscriptions` | `connection_id`, `event_type`, `remote_subscription_id`, `secret_ref`, `cursor`, `status`, `expires_at` | Webhook/Push 的验签资料、同步游标和续期信息 |
| `integration_executions` | `workspace_id`, `connection_id`, `action_id`, `actor_type`, `actor_id`, `status`, `idempotency_key`, `request_meta`, `response_meta`, `error_code` | 可检索的调用审计；正文、附件、令牌均只保存脱敏摘要或受控文件引用 |

约束：`(workspace_id, provider, external_account_id, owner_user_id)` 去重；连接、凭据、订阅删除使用软删除和撤销状态，先撤销远端订阅/令牌，延迟清理本地密文。`owner_user_id` 不能仅靠前端筛选，必须由后端在每次工具执行时二次校验。

### 4.2 Provider Manifest 与 Adapter

平台内置 Provider 用代码注册，而非运行时让用户上传执行脚本。每个 Provider 定义：

```python
class ConnectorAdapter(Protocol):
    provider: str

    def authorization_spec(self, auth_mode: str) -> AuthorizationSpec: ...
    async def exchange_code(self, request: OAuthCallback) -> TokenSet: ...
    async def refresh(self, credential: CredentialLease) -> TokenSet: ...
    async def verify(self, connection: Connection) -> ConnectionIdentity: ...
    def list_actions(self, connection: Connection) -> list[ActionDefinition]: ...
    async def execute(self, action: ActionCall, credential: CredentialLease) -> ActionResult: ...
    async def handle_event(self, event: VerifiedEvent) -> None: ...
```

`ActionDefinition` 至少声明 `input_schema`、输出 schema、所需 scope、风险等级、是否幂等、是否可后台执行、数据分类和默认审批方式。厂商 API 的请求/响应模型放在 `backend/app/core/integrations/<provider>/`；通用服务放在 `backend/app/services/integrations/`。这与当前 `core/agent/dynamic_tools` 的执行器职责相邻，但不混入其通用 HTTP 配置。

## 5. 授权与密钥生命周期

### 5.1 OAuth / 应用授权通用流程

```text
成员点击“连接”
→ 后端验证 workspace membership 与 integration.manage/use 权限
→ 服务端创建 10 分钟、一次性的加密 state（workspace、成员、provider、连接类型、PKCE verifier）
→ 浏览器跳转厂商授权页
→ /api/v1/integrations/oauth/{provider}/callback 校验 state、redirect URI、PKCE
→ 后端交换 code，读取实际 granted scopes 和外部身份
→ 事务写入 Connection + 加密 Credential，审计 connection.created
→ 仅返回连接状态和展示名给前端
```

实施要求：

- 授权 state 必须不可猜测、一次性、绑定当前用户和工作区；回调不能接受前端传入的 `workspace_id` 作为信任来源。
- OAuth 客户端 ID/secret 属于部署级配置或企业自带应用配置，进入 Secret Manager / 加密凭据库，不进入 Git、浏览器、工作流定义、Agent 上下文或普通日志。
- access token 到期前由运行时懒刷新；飞书/钉钉 P0 使用数据库凭据行锁复核并更新 token，Gmail 沿用事务内刷新。
  P1 再增加 Redis 分布式锁覆盖跨进程并发。刷新失败将连接置为 `reauth_required`，不会无限重试或改用其他账号。
- 令牌字段按厂商实际返回的到期时间保存，预留至少 4 KB 密文空间。飞书当前文档明确 refresh token 仅能使用一次，刷新后必须原子持久化新 token，失败不能覆盖旧记录。[飞书：获取 user_access_token](https://open.feishu.cn/document/authentication-management/access-token/get-user-access-token?lang=zh-CN)
- P0 复用现有 `API_ENCRYPTION_KEY` 的 Fernet 能力；`key_version`、批量重加密与云 KMS/Secret Manager
  接入属于 P1 密钥轮换治理。

### 5.2 两类连接不能混淆

| 类型 | 用例 | `owner_user_id` | 谁能授权 / 使用 |
| :--- | :--- | :--- | :--- |
| `user_oauth` | Gmail 邮箱、飞书个人文档/待办、钉钉个人动作 | 必填 | 仅本人，或本人显式授权给指定 Agent/流程 |
| `workspace_app` | 飞书/钉钉企业自建应用、机器人、工作区共享服务账号 | 空 | `integration.manage` 管理员连接；按 grant 范围供成员/Agent 使用 |
| `enterprise_delegated` | Google Workspace 域级委派 | 空 | 仅企业管理员，P2 才支持，需租户级白名单、审计导出与法务确认 |

不能把用户 Gmail refresh token 设成“工作区通用密码”。也不能因工作区拥有飞书/钉钉机器人，就允许任何 Agent 向任意外部联系人发送消息。

## 6. 三个连接器的落地策略

### 6.1 Gmail

采用 Web Server OAuth Authorization Code + PKCE，连接默认归用户。首期只请求功能真正所需的 scope，并将 scope 按动作拆分为连接配置档：

| 配置档 | 建议 scope | 动作 | 风险 |
| :--- | :--- | :--- | :--- |
| 邮箱索引 | `gmail.metadata` 或 `gmail.readonly` | 搜索、读取元数据/正文 | 受限数据读取 |
| 邮件草稿 | `gmail.compose` | 创建、更新草稿 | 写入 |
| 邮件发送 | `gmail.send` | 发送已确认的邮件 | 外发副作用 |

Google 将 `gmail.readonly`、`gmail.compose`、`gmail.send` 等定义为 restricted/sensitive scope；restricted scope 的服务端存储或传输会触发更高审核要求。因此 P0 不申请 `https://mail.google.com/`，不做永久删除，不将邮件正文写入普通审计日志，也不把整箱邮件自动同步进向量库。[Gmail scope 指南](https://developers.google.com/workspace/gmail/api/auth/scopes)

授权请求使用 `access_type=offline`，并处理首次授权未返回 refresh token、用户撤销授权和 401。Google 要求 Web OAuth 使用合规的 HTTPS redirect URI，并建议在用户明确触发功能时采用增量授权；集成中心应先连“读取”，用户启用发送时再申请发送 scope。[Google Web Server OAuth](https://developers.google.com/identity/protocols/oauth2/web-server?authuser=2) [Google OAuth policies](https://developers.google.com/identity/protocols/oauth2/policies)

事件同步放在 P1：Gmail `watch` → Google Cloud Pub/Sub → 千智 webhook → 以 `historyId` 增量拉取；订阅续期、重复消息和 history 失效都由 Celery 处理，不在 HTTP 回调内同步邮件。

### 6.2 飞书

飞书 P0 只实现 `workspace_app`：企业机器人、多维表格和文档读取使用工作区自建应用。个人文档/待办的
`user_oauth` 作为 P1 方案保留；届时通过授权码交换 user access token，并以实际响应 scope 为准。
[飞书：获取 user_access_token](https://open.feishu.cn/document/authentication-management/access-token/get-user-access-token?lang=zh-CN)

P0 动作：

- `feishu.send_message`：仅允许调用时明确给出的 chat/user 标识；每次强审批，P0 拒绝 @all。
- `feishu.bitable.list_records` / `create_record` / `update_record`：写入需要确认，分页与字段映射由 Adapter 处理。
- `feishu.docs.read`：仅返回调用所需的受限片段和来源链接；不把整篇文档直接注入模型上下文。

事件订阅在 P1 增加，入口需要完成飞书 challenge 校验、签名/加密校验、事件去重和“快速 ACK、异步消费”。应用权限清单由 manifest 生成，配置页显示“已批准 / 实际授予 / 缺失”三种状态，避免 API 失败后才让用户猜权限。

### 6.3 钉钉

钉钉以企业自建应用/机器人作为 P0 主路径：管理员在当前工作区绑定应用并完成企业安装与权限审批，产生 `workspace_app` 连接；需要以个人身份处理的能力再单独走 `user_oauth`，不复用机器人 token。厂商端点、授权方式和权限项可能按应用类型/API 演进，因此 Adapter 不硬编码到工作流或前端，发布时以 [钉钉开放平台文档](https://open.dingtalk.com/document/) 对应 API 的最新权限说明为准。

P0 动作：

- `dingtalk.send_group_message`：仅向连接配置的群或用户在本次输入中明确选择的目标发送；群发、@全员和跨组织目标均强审批。
- `dingtalk.create_todo`：先预览主体、执行人和时间，再执行；重复调用复用 `sourceId` 关联远端对象。
  `dingtalk.create_calendar_event` 未进入 P0。

钉钉事件回调放 P1。应先验证厂商签名/加密 payload 和回调地址挑战，再把原始事件写入受控对象存储或最小事件表，Celery 根据事件 ID 去重、重试和续订；禁止让 webhook 内容直接成为 Agent 指令。

## 7. Agent、工作流与审计策略

### 7.1 工具名称和审批

工具名称稳定且带厂商前缀：`gmail.search_messages`、`gmail.create_draft`、`gmail.send_message`、`feishu.send_message`、`dingtalk.create_todo`。工具入参中的 `connection_id` 只允许从当前 actor 可见的连接列表选择，后端还要验证 action binding、scope、owner 和 grant。

| 动作级别 | 例子 | 默认策略 |
| :--- | :--- | :--- |
| `read_sensitive` | 读取邮件正文、读取飞书文档 | 允许，返回最小字段；记录访问审计 |
| `write_reversible` | 创建草稿、创建待办、写表格记录 | 每次审批；当前不允许 owner 或 `full_access` 关闭 |
| `send_external` | 发送 Gmail / 飞书 / 钉钉消息 | 每次审批，显示收件人、摘要和附件；禁止模型直接提交 |
| `admin_or_bulk` | 群发、组织目录写入、批量删除 | P0 不开放 |

审批记录必须固化调用参数摘要、用户决定、连接/动作版本与执行结果。需要恢复的 Agent 运行可复用现有 checkpoint 思路，但 token 不进入 checkpoint 和 LLM context。

### 7.2 事件与数据进入知识库的边界

P0 不做外部数据自动入库。P1 增加“连接器数据源”时，用户必须创建明确的同步规则：资源范围、字段白名单、频率、保留期、可见成员和是否允许 RAG。同步任务将数据转为工作区 `WorkspaceFile` 或知识库文档并保留原始来源链接、连接 ID、外部资源 ID 和权限快照；连接撤销后立即停止同步，并按规则删除或标记既有派生内容。

## 8. API、前端和兼容迁移

### 8.1 API 建议

新增 `/api/v1/integrations`，保持 `/api/v1/agents/registry` 对 Skill/MCP 的现有职责：

| 路由 | 说明 | 最低权限 |
| :--- | :--- | :--- |
| `GET /catalog` | 内置连接器、动作、scope、风险说明 | 成员 |
| `POST /connections/{provider}/authorize` | 发起 OAuth / 应用连接向导 | `integration.manage` 或本人 user OAuth |
| `GET /oauth/{provider}/callback` | OAuth 回调，仅校验 state | 浏览器回调 |
| `GET /connections` / `GET /connections/{id}` | 仅列出当前 actor 有权使用的连接 | 成员 |
| `POST /connections/{id}/verify` | 连通性/权限检测 | connection owner 或 `integration.manage` |
| `PATCH /connections/{id}/bindings` | 动作启用、Agent 可见性、审批策略 | `integration.manage` |
| `DELETE /connections/{id}` | 撤销授权、取消订阅、软删除 | connection owner 或 `integration.manage` |
| `POST /webhooks/{provider}` | 厂商回调；独立验签，不走 Cookie/CSRF | 厂商签名 |

所有常规路由沿用 `X-Workspace-ID`、工作区成员校验和 CSRF；OAuth callback / webhook 不能依赖前端工作区头，但必须通过已绑定的 server-side state 或厂商签名解析到唯一工作区。

### 8.2 前端体验

在现有集成中心新增“连接”一级对象，分别展示“可用动作”“授权范围”“归属（我/工作区）”“最后验证”“失效原因”。连接向导先让用户选身份类型与动作档，再显示厂商侧所需配置和 redirect URI；管理员保存应用 client 配置后，普通成员才会看到“连接我的账号”。

动态工具与 MCP 配置页面保留自定义 API 的用途，但当用户试图在 `auth_config`、MCP headers 中填写 `Authorization` / `client_secret` / `refresh_token` 时，UI 应引导其使用连接器凭据引用。迁移完成后，新增的动态工具只允许 `credential_ref`，不再接受明文 secret；旧配置只读兼容并在管理员确认后迁移。

## 9. 分阶段交付

| 阶段 | 交付 | 退出标准 |
| :--- | :--- | :--- |
| P0-A 凭据底座 | 安装/配置/OAuth state/Connection/Credential/动作绑定、加密与审计 | 代码完成；token 不进入 API/日志/LLM，跨工作区和跨用户访问由服务端拒绝 |
| P0-B Gmail | 用户 OAuth、read/draft/send、审批和失效重连 | 代码与自动化测试完成；真实 Gmail 测试账号读/草稿/发送/撤销为上线门禁 |
| P0-C 飞书/钉钉通知 | 工作区应用连接、机器人消息、飞书多维表格/文档、钉钉待办 | 代码与自动化测试完成；真实测试企业权限、幂等与审批联调为上线门禁 |
| P1 事件与同步 | Webhook/Push、Celery 消费、去重、订阅续期、受控数据源 | 重试不会重复写入；撤销连接立即停止后续同步 |
| P2 企业治理 | 域级委派、管理员审批、密钥轮换、数据保留、审批策略、指标告警 | 能满足企业租户的可追溯、撤销和导出要求 |

建议实施顺序为 Gmail → 飞书 → 钉钉。Gmail 最能验证 user OAuth、增量 scope、草稿/发送审批和令牌刷新这条通用主链；飞书、钉钉再复用工作区应用连接、机器人动作和回调能力。

## 10. 验收与测试矩阵

- 单元测试：每个 Adapter 的 token exchange/refresh、scope 映射、分页、错误映射、脱敏与幂等键。
- 安全测试：OAuth state 重放、跨 workspace/用户 connection ID、回调 open redirect、日志泄露、并发 refresh、撤销后继续调用、webhook 假签名与重放。
- 集成测试：Gmail、飞书、钉钉各用 sandbox/测试租户；成功、用户拒绝 scope、token 失效、权限缺失、429、5xx、重复事件和分页上限。
- Agent 回归：读操作不触发审批；外发动作停在 approval；批准后只执行一次；拒绝/超时不会发出外部消息。
- 工作流回归：同一 idempotency key 重跑不重复创建远端对象；连接失效时运行状态可解释并指向重新授权，而不是暴露厂商原始密钥或请求头。

## 11. 外部事实与参考

本文以 2026-07-30 可访问的官方资料为准，厂商 API、权限名和审核政策在开发前应再次核对。

- [Google Gmail OAuth（Web Server）](https://developers.google.com/workspace/gmail/api/auth/web-server)
- [Google Gmail scopes 与敏感度说明](https://developers.google.com/workspace/gmail/api/auth/scopes)
- [Google OAuth 2.0 policies](https://developers.google.com/identity/protocols/oauth2/policies)
- [飞书 user access token 与刷新规则](https://open.feishu.cn/document/authentication-management/access-token/get-user-access-token?lang=zh-CN)
- [钉钉开放平台文档](https://open.dingtalk.com/document/)
- [Nango：连接、用户/组织归属与令牌生命周期](https://docs.nango.dev/guides)
- [Dify：工具插件 OAuth 设计](https://docs.dify.ai/zh/develop-plugin/dev-guides-and-walkthroughs/tool-oauth)

相关千智文档：[插件与集成架构](PLUGIN_INTEGRATION_ARCHITECTURE.md)、[配置体系与密钥管理方案](../platform/CONFIGURATION_STRATEGY.md)、[V1 插件与集成规划（历史）](../../HISTORY.md)、[V2 工作流生产化](../../prd/modules/03-workflow-production.md)。

### 11.1 本地成熟项目快照

以下仓库已于 2026-07-30 以浅克隆形式保存在 `reference-projects/`，用于实现与评审时的源码对照。它们被 `.gitignore` 排除，不属于千智交付物或运行时依赖。

| 项目 | 快照 | 建议查阅路径 | 对本方案的价值 |
| :--- | :--- | :--- | :--- |
| Dify | `3a3ad6ad7c` | `reference-projects/dify/web/app/components/plugins/marketplace/`、`reference-projects/dify/web/app/components/plugins/install-plugin/` | 市场搜索/分类/类型切换、安装流程和 OAuth 配置分层 |
| n8n | `12f1fccc` | `reference-projects/n8n/packages/cli/src/credentials/`、`reference-projects/n8n/packages/@n8n/db/src/repositories/shared-credentials.repository.ts` | 加密凭据、项目内共享关系和运行时凭据解析 |
| LobeChat | `03d4b88a` | `reference-projects/lobe-chat/docs/usage/community/mcp-market.zh-CN.mdx`、`reference-projects/lobe-chat/apps/server/src/services/mcp/` | MCP 市场发现、安装反馈、客户端生命周期和风险提示 |
| Composio | `2cfdd90` | `reference-projects/composio/docs/api-overviews/connected-accounts.mdx`、`reference-projects/composio/python/composio/core/models/connected_accounts.py` | Auth Config / Connected Account 分层、私有/共享连接、重连和撤销 |

界面实现应以 Dify 的市场结构和 LobeChat 的 MCP 发现体验为主，凭据与授权状态以 n8n/Composio 的连接模型为主。不要将 LobeChat 文档中可直接填入 `Authorization` header 的自托管 MCP 示例照搬进千智 UI；本方案要求令牌只由 Connection/Credential Vault 解析。
