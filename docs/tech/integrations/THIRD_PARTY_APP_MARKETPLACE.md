# 第三方应用插件市场结构与交付方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

状态：V1 市场、版本治理和应用层供应链主链已封板；企业级供应链与真实租户全覆盖进入 V2
更新时间：2026-08-23
范围：集成中心的插件市场、我的插件、技能与应用授权

> 本文定义目标结构，并标注当前 P0 实现边界。`/integrations` 已提供 Gmail、飞书、钉钉的官方目录、
> 工作区安装/启停/卸载、加密应用配置、个人或工作区 Connection，以及逐项动作开关。Gmail 已支持
> 搜索/正文/草稿/发送，飞书支持消息/多维表格/文档，钉钉支持群消息/待办；写动作由服务端固定逐次审批。
> 真实厂商租户联调、Webhook、版本升级审阅和社区市场不在本轮 P0。实现事实以
> [代码事实基线](../../CODE_SYNC_BASELINE.md) 为准。

当前页面职责：插件市场只处理发现/安装；我的插件只处理安装生命周期；应用授权处理三方应用配置、连接和动作；
自定义集成独立承载 MCP Server/Tool，不与官方 Connector 的授权状态混用。

## 1. 目标与原则

目标是把现有“技术配置页”演进为面向业务成员也能使用的集成中心，呈现为：

```text
集成中心
├─ 插件
│  ├─ 市场：发现、搜索、筛选、预览、安装
│  └─ 我的：已安装、待配置、待授权、已启用、可更新
├─ 技能
│  ├─ 内置技能
│  └─ 工作区技能
└─ 应用授权
   ├─ 我的账号：个人 Gmail（飞书/钉钉用户 OAuth 在 P1）
   └─ 工作区连接：企业应用、机器人、共享服务账号
```

这三层不能混用：

| 对象 | 用户看到的含义 | 是否包含密钥 | 是否可直接被 Agent 调用 |
| :--- | :--- | :--- | :--- |
| 插件（Plugin） | 可安装的能力包，例如 Gmail、飞书、钉钉 | 否 | 否，需安装、配置与绑定动作 |
| 技能（Skill） | 教 Agent 如何完成任务的说明和资源 | 否 | 可按当前 `load_user_skill` 机制按需加载 |
| 应用授权（Connection） | 一个外部账号或企业应用的有效授权 | 是，加密保存 | 仅在动作绑定启用后可用 |
| 动作（Action / Tool） | 一个受 schema、权限和审批约束的外部操作 | 否，只引用 Connection | 是，按 Agent/工作流策略决定 |

基本原则：

1. 安装插件不等于获得第三方账号权限；OAuth、企业安装和 API Key 设置必须在“应用授权”完成。
2. Agent 与工作流只引用 `connection_id`、`action_id` 和已脱敏元数据，永不看到 client secret、access token 或 refresh token。
3. “官方”“已验证”“社区”是供应链状态，不能由卡片位置、下载量或发布者名称暗示。
4. 先交付内置受控目录和前三方连接器，再建设开放上传、市场发布和自动更新。

## 2. 当前基线与参考结论

当前前端 [IntegrationsHub](../../../frontend/features/integrations/components/integrations-hub.tsx) 已按“市场 / 我的 / 应用授权 / 自定义集成”划分职责；后端 `agent_registry` 管理工作区 Skill、MCP Server 和 MCP Tool。`DynamicTool.auth_config` 与 MCP `headers` 不作为 SaaS 市场凭据模型，官方连接器凭据由独立 Provider Config / Connection 边界加密保存。

本方案的结构取自以下本地参考快照：

| 参考项目 | 可借鉴结构 | 千智不照搬的部分 |
| :--- | :--- | :--- |
| Dify | 市场包含服务器预取、搜索/类型切换、卡片列表、安装权限守卫和安装向导；卡片悬停显露“安装 / 详情”动作 | 不引入 Plugin Daemon 与外置插件运行时 |
| n8n | Credential 是独立资源，并通过项目/成员关系共享；工作流只绑定凭据引用 | 不引入 npm 社区节点的任意代码安装能力 |
| LobeChat | MCP 市场通过分类、搜索、详情和安装提升发现效率，并在安装前提醒风险 | 不采用可由用户在浏览器直接填写 Authorization header 的模型 |
| Composio | `Auth Config` 与 `Connected Account` 分离；连接有私有/共享、别名、失效重连和多账号显式选择 | P0 不依赖 Composio 云服务，连接由千智后端托管 |

本地源码入口见 [参考项目调研索引](../../reference/reference-projects-research.md) 和 [SaaS 连接器与授权架构](SAAS_CONNECTOR_ARCHITECTURE.md)。

## 3. 信息架构与界面结构

### 3.1 顶层导航

桌面端采用与目标截图一致的紧凑工作台结构：顶部一级页签、下方二级视图、右侧检索和操作区。移动端一级页签横向滚动，筛选收进菜单。

```text
[插件] [技能] [应用授权]                         [搜索] [+ 添加插件]

插件页： [市场] [我的]                    [分类 v] [来源 v] [排序 v]
```

| 顶层页签 | 默认二级视图 | 首要任务 | 访问范围 |
| :--- | :--- | :--- | :--- |
| 插件 | 市场 | 找到并安装能力包 | 所有成员可浏览；管理员/编辑者安装 |
| 技能 | 内置技能 | 管理已有 Skill、安装或创建工作区 Skill | 沿用当前 Skill 权限 |
| 应用授权 | 我的账号 | 连接、重连、撤销、共享外部账号 | 个人连接仅 owner；工作区连接需 `integration.manage` |

不再把“MCP Server”和“MCP Tool”作为普通成员的一级入口；它们归入“我的插件 → 自定义集成”高级区，保留给管理员和开发者。这样既兼容现有能力，也避免业务用户把服务器地址、请求头和令牌当作常规配置。

### 3.2 插件市场

市场使用三列自适应网格（窄屏一列），每张卡片固定高度，避免描述或状态改变引起布局跳动。卡片内容为：

```text
[Logo]  插件名称                                 [状态 / + / ···]
        发布者与来源标记
        两行以内的业务说明
        分类 · 能力数 · 已安装版本（仅我的视图）
```

卡片主操作只表达当前状态：

| 状态 | 右上操作 | 点击后行为 |
| :--- | :--- | :--- |
| `available` | `+` 安装 | 打开安装抽屉，先展示权限与来源 |
| `installed` | `已安装` / 更多菜单 | 打开详情，允许配置、停用或卸载 |
| `configuration_required` | `待配置` | 打开应用配置或选择已有 Connection |
| `authorization_required` | `授权未完成` | 进入对应的 OAuth/企业应用连接向导 |
| `enabled` | `已启用` / 更多菜单 | 查看动作、账号、审批与 Agent 可见性 |
| `update_available` | `更新` | 先展示版本、权限和工具差异，再确认升级 |
| `blocked` | `不可用` | 展示原因：风险策略、缺失能力或管理员限制 |

“精选”来自平台配置的 Collection，不能将“官方”作为排序替代。筛选最少包括 `分类`（协作、邮件、CRM、电商、数据、开发）、`来源`（官方、已验证、社区、工作区私有）和 `支持类型`（Connector、MCP、Skill、复合插件）。搜索匹配名称、发布者、标签和描述，服务器分页；不在前端拉取全量市场记录。

### 3.3 详情与安装抽屉

点击卡片打开右侧详情抽屉，不直接安装。抽屉依次展示：

1. 版本、发布者、来源、许可证、哈希、信任状态和最近更新时间。
2. 插件提供的 Connector、MCP、Skill 和动作清单；每项标记读取、写入、外发、批量或管理员风险级别。
3. 所需 OAuth scopes、企业管理员权限、网络/文件/代码执行需求和隐私说明。
4. 安装或更新按钮。安装成功后进入“配置 → 授权 → 启用动作”，不自动授予账号访问权。

安装向导是可恢复的 stepper：`选择版本 → 审阅权限 → 安装包 → 配置应用 → 授权账号 → 选择动作与审批 → 启用`。用户取消或 OAuth 拒绝后保留已安装状态和明确原因，允许从失败步骤继续。

### 3.4 我的插件与应用授权

“我的插件”按状态分组而非按市场分类：待配置、待授权、已启用、已停用、更新可用。每行可展开查看绑定的连接和动作；卸载前列出受影响的 Agent、Workflow 与数据同步。

“应用授权”是连接账户页，采用列表而非市场卡片。每行显示外部服务 Logo、账号别名（例如“工作 Gmail”）、归属（我/工作区）、实际 scopes、状态、最后验证、授权人和操作菜单。一个用户可拥有多个同类连接；当 Agent 无法可靠推断账号时，必须要求选择别名或 `connection_id`，不能默认为最近授权账号。

## 4. 领域模型与关系

```mermaid
flowchart LR
    CATALOG["Plugin Catalog\n平台目录"] --> VERSION["Plugin Version\n清单、签名、风险"]
    VERSION --> INSTALL["Workspace Plugin Installation\n工作区安装状态"]
    INSTALL --> CONFIG["Plugin Configuration\n非敏感配置"]
    INSTALL --> BINDING["Action Binding\n动作启用与审批"]
    CONNECTION["Integration Connection\n账号/企业应用"] --> CREDENTIAL["Encrypted Credential\n令牌密文"]
    CONNECTION --> BINDING
    BINDING --> TOOL["AgentToolRegistry\nprovider.action"]
    TOOL --> RUNTIME["Agent / Workflow Runtime"]
```

在 [SaaS 连接器与授权架构](SAAS_CONNECTOR_ARCHITECTURE.md) 的 Connection 六张核心表基础上，新增市场领域对象：

| 表 | 关键字段 | 职责 |
| :--- | :--- | :--- |
| `plugin_catalog_items` | `id`, `slug`, `publisher`, `source_type`, `category`, `icon`, `summary`, `trust_status`, `visibility` | 市场条目，不保存工作区私有状态 |
| `plugin_versions` | `id`, `plugin_id`, `version`, `manifest`, `package_hash`, `signature_status`, `release_notes`, `risk_summary` | 不可变版本与安全/兼容信息 |
| `workspace_plugin_installations` | `id`, `workspace_id`, `plugin_version_id`, `status`, `installed_by`, `config`, `enabled_at` | 工作区安装记录和非敏感配置；同一插件可保留历史版本 |
| `plugin_action_bindings` | `installation_id`, `connection_id`, `action_id`, `enabled`, `approval_mode`, `allowed_agent_ids` | 将插件动作连接到有效账号和执行策略 |
| `plugin_update_reviews` | `installation_id`, `target_version_id`, `diff_summary`, `reviewed_by`, `status` | 记录更新前的权限/动作差异审阅 |

`plugin_catalog_items` 和 `plugin_versions` 首期由代码内置 manifest + 迁移种子提供；`workspace_plugin_installations` 才是用户可见的“我的”。市场包中的 Skill、MCP 与 Connector 都是组件，不应各自再成为一个市场插件。

### 4.1 Manifest 最小契约

```yaml
id: qianzhi.gmail
version: 1.0.0
publisher: qianzhi-official
source: official
category: communication
components:
  - type: connector
    provider: gmail
    actions: [search_messages, create_draft, send_message]
permissions:
  oauthScopes: [gmail.readonly, gmail.compose, gmail.send]
  dataClasses: [mail_metadata, mail_content]
  sideEffects: [send_external]
```

Manifest 不得包含 access token、client secret、可执行 shell 命令或任意网络目标。代码型 Skill/MCP 仍走现有包校验、沙箱和出站 URL 策略；市场条目只记录其能力与风险声明。

## 5. 后端与运行时结构

### 5.1 API 边界

新增 `/api/v1/integrations`，保留 `/api/v1/agents/registry` 管理当前 Skill/MCP 的兼容接口。新市场不能以读写 `dynamic_tools.auth_config` 或 `workspace_mcp_servers.headers` 实现。

| API 组 | 典型路由 | 说明 |
| :--- | :--- | :--- |
| 市场目录 | `GET /catalog`、`GET /catalog/{slug}`、`GET /collections` | 分页、搜索、分类、来源、详情和版本元数据 |
| 安装管理 | `POST /installations`、`GET /installations`、`PATCH /installations/{id}`、`POST /installations/{id}/upgrade` | 安装、启停、配置、差异审阅与卸载影响分析 |
| 应用授权 | `POST /connections/{provider}/authorize`、`GET /oauth/{provider}/callback`、`POST /connections/{id}/verify` | 复用连接器 OAuth/企业应用授权主链 |
| 动作绑定 | `PATCH /installations/{id}/actions` | 选择 Connection、启用动作、设置审批和 Agent 可见性 |
| 运营事件 | `POST /webhooks/{provider}`、`GET /executions` | 厂商回调和脱敏调用审计 |

权限分层：成员可浏览目录并查看自己可用连接；`integration.manage` 可安装、配置工作区插件和共享 Connection；仅连接 owner 或管理员可撤销连接。所有资源按 `workspace_id` 过滤，OAuth callback 通过一次性 server-side state 解析工作区，不能信任浏览器参数。

### 5.2 代码模块建议

```text
backend/app/
  core/integrations/
    catalog/             # 内置 manifest、版本校验、搜索
    connectors/          # gmail / feishu / dingtalk ProviderAdapter
    policy/              # scope、风险、审批、Connection 可见性
  models/
    plugin_catalog.py
    plugin_installation.py
    integration_connection.py
  services/integrations/
    catalog_service.py
    installation_service.py
    connection_service.py
    action_binding_service.py
  api/v1/integrations.py

frontend/
  app/integrations/page.tsx             # 仅页面壳与路由状态
  components/workspace/integrations/
    marketplace/                         # 搜索、筛选、卡片、详情、安装向导
    installations/                       # 我的插件和升级审阅
    connections/                         # 账号列表、授权/重连、共享与撤销
    custom/                              # 现有 MCP/Skill 高级管理入口
```

现有 `SkillManager`、`McpServerManager` 与 `McpToolManager` 不必重写；先迁入 `custom/`，再由新的外层导航组织。Agent Tool Registry 在每次执行时根据“安装已启用 + 动作已绑定 + Connection 可用 + 当前 actor 有授权”派生 `provider.action`，而不是在安装时复制含密钥的 DynamicTool 记录。

## 6. 状态机与风险控制

### 6.1 安装与授权状态机

```text
available
  → installing → installed
  → configuration_required
  → authorization_required
  → ready_to_enable
  → enabled
  → disabled / reauth_required / update_available / blocked
  → uninstalling → uninstalled
```

状态由服务端计算，前端不得自行把“已安装”显示成“已启用”。`reauth_required` 保留安装和绑定，阻止实际调用；`blocked` 保留可审计原因，不删除历史执行记录。

### 6.2 风险策略

| 风险 | 市场与安装控制 | 运行时控制 |
| :--- | :--- | :--- |
| 未验证来源 | 标记 `unverified`，安装前展示来源/哈希；P0 可禁止 | 不自动暴露给 Agent |
| OAuth/令牌泄露 | 令牌只入 Credential Vault；API/日志脱敏 | Tool 只接收 connection 引用 |
| 外发副作用 | 显示收件人/数据范围和审批要求 | `send_external` 默认逐次审批 |
| 版本升级扩大权限 | 展示 scopes、动作和数据分类 diff | 未审阅版本不能切换为 enabled |
| MCP/脚本执行 | stdio、二进制、私网和网络权限显式标记 | 复用现有 SSRF、部署开关和 Skill Runner 策略 |

## 7. 交付分期

| 阶段 | UI/产品交付 | 后端交付 | 退出条件 |
| :--- | :--- | :--- | :--- |
| M0 信息架构 | 新顶层导航、市场/我的/授权空状态、静态官方卡片 | 只读内置 catalog | 截图式市场体验可浏览，且与现有 MCP/Skill 管理兼容 |
| M1 安装记录 | 卡片详情、安装向导、我的插件、状态标签 | catalog/version/installation 模型与 API | 安装、停用、卸载、更新提示均可审计 |
| M2 应用授权 | 连接账户页、Gmail 首个真实 OAuth、别名和重连 | Credentials/Connection、OAuth state/refresh、动作绑定 | 个人 Gmail 可安全授权、草稿、经审批发送和撤销 |
| M3 企业 Connector | 飞书/钉钉企业连接、工作区共享、审批与动作配置 | ProviderAdapter、企业权限校验、执行审计 | 带可信 actor 的 Agent 只能使用已授权动作；后台 Workflow 在 P1 接入 |
| M4 生态治理 | 社区来源、签名/扫描、版本 diff、精选运营 | 发布审核、信任状态、升级/回滚 | 未验证包不会静默升级或自动获得高风险权限 |

### 7.1 当前实现映射（2026-08-23）

- M0/M1 已完成：11 个目录插件具备市场、详情、安装、启停、卸载、升级审阅、资源影响确认和版本状态；Registry 安装先校验并预览哈希、大小、入口与信任状态。
- M2/M3 的 V1 主链已完成：统一 Provider 配置覆盖 11 家；Gmail、飞书、钉钉、Google Calendar、Outlook、GitHub 与 Notion 七家已具备可运行 Connector/MCP，官方动作经显式绑定、可信 actor 和写动作审批进入 Agent Runtime。
- M4 应用层主链已完成：18 个不可变发布物具备 Ed25519 签名、确定性静态扫描、兼容门禁、版本 diff、显式升级/回滚、操作恢复记录和统一动作 Trace。
- 调用 Trace 覆盖 26 个官方动作的成功/失败、耗时、错误码、安装版本和来源，不记录参数、正文、Token 或 Credential。
- V2 承接：七家真实租户全覆盖、其余四家运行接入、Webhook/Push、通用 Credential Vault、资源级 Grant、CI/HSM/KMS、SBOM/恶意代码扫描、制品仓库灾备和跨版本数据库回滚。

## 8. 验收标准

- 市场、我的插件、技能、应用授权四个视图职责清晰；业务用户不必编辑 JSON 或 HTTP headers 即可完成官方 Connector 的安装和授权。
- 所有市场卡片状态由 `installation + connection + action binding` 服务端聚合得到，搜索和筛选可分页。
- 同一用户可连接多个 Gmail 账号并以别名显式选择；飞书/钉钉 P0 使用管理员建立的工作区连接。
  不同用户不能枚举他人的 Gmail Connection，不同工作区不能枚举或使用对方的任何 Connection。
- 安装、配置、授权、启用、外发审批、更新和卸载均产生可检索审计事件；密钥、完整邮件正文、请求头不进入审计正文。
- 现有 SkillHub/GitHub/URL Skill 导入和 MCP 管理仍可使用，但被归类为高级自定义集成，不会因市场页改造失效。

## 9. 相关文档与本地代码

- [插件与集成架构](PLUGIN_INTEGRATION_ARCHITECTURE.md)：现有 Dynamic Tool、MCP、Skill 主链。
- [SaaS 连接器与授权架构](SAAS_CONNECTOR_ARCHITECTURE.md)：OAuth、Credential Vault、ProviderAdapter 和 Gmail/飞书/钉钉方案。
- [参考项目调研索引](../../reference/reference-projects-research.md)：Dify、n8n、LobeChat、Composio 与钉钉 DWS 的本地快照和源码入口。
- `reference-projects/dify/web/app/components/plugins/marketplace/`：市场搜索、卡片和安装权限守卫。
- `reference-projects/n8n/packages/@n8n/db/src/repositories/shared-credentials.repository.ts`：凭据共享关系。
- `reference-projects/lobe-chat/apps/desktop/src/main/controllers/McpInstallCtr.ts`：MCP 安装 schema 校验。
- `reference-projects/composio/docs/api-overviews/connected-accounts.mdx`：Connection 生命周期与私有/共享模型。
- `reference-projects/dingtalk-workspace-cli/`：钉钉官方工作空间 CLI 的认证重试、输入校验、分页和 Skill 组织方式。
