# 集成与插件市场进度台账

更新时间：2026-08-23
状态：V1 边界已闭环。11 个市场插件均具备配置入口，Gmail、飞书、钉钉、Google Calendar、Outlook、GitHub 与 Notion 为可运行 Connector/MCP；统一动作 Trace、OAuth 刷新锁、MCP 兼容门禁、写动作幂等/核销、签名归档、静态扫描、回滚 UI 与发布恢复已完成。七家真实租户全覆盖、其余 4 家运行接入和 P1 事件订阅继续作为 V2/专项增强。
主方案：[SaaS 连接器与授权架构](../tech/SAAS_CONNECTOR_ARCHITECTURE.md)、[第三方应用插件市场结构与交付方案](../tech/THIRD_PARTY_APP_MARKETPLACE.md)

> 本台账只记录三方应用插件市场、应用授权和 Connector 的实施状态。现有 Skill/MCP 能力仍由后端、前端和项目总览台账追踪；当前代码事实以 [代码事实基线](../CODE_SYNC_BASELINE.md) 为准。

## 2026-08-23 V1 统一调用 Trace

- 26 个官方动作已从“只在成功时写审计”升级为统一 Trace：成功/失败、耗时、错误码、安装版本、来源、连接和动作均可按工作区检索，并提供成功率和平均延迟聚合。
- “插件 · 我的”增加调用记录、关键词/状态筛选和刷新入口；请求参数、邮件正文、Token 与 Credential 不进入 Trace。
- V1 真实集成退出条件按总 PRD 校准为演示 1–2 个连接器；七家全部真实租户、Webhook、通用 Credential、SBOM/HSM 和企业供应链治理继续作为 V2/专项增强，不再阻断 V1 封板。

## 当前基线

| 能力 | 当前状态 | 证据 | 下一步 |
| :--- | :--- | :--- | :--- |
| 集成入口 | 11 个插件配置入口完成，七家 Connector/MCP P0 代码完成 | `/integrations` 提供 11 个目录插件并全部支持动态应用配置；Gmail、飞书、钉钉、Google Calendar、Outlook 开放原生 Connector，GitHub 与 Notion 开放官方托管远程 MCP，其余 4 个明确显示运行待接入 | 完成 GitHub/Notion 真实租户验收并推进钉钉用户授权 POC |
| Skill 市场接入 | 已有导入主链 | 支持 SkillHub、GitHub、URL、本地包安装与来源同步 | 继续作为技能页能力，不混入三方应用市场 |
| MCP 管理 | 已有工具子集 | MCP Server/Tool 管理、发现、HTTP 与受部署开关限制的 stdio | 已收纳到独立“自定义集成”入口 |
| 插件 Catalog 与安装记录 | M1 已完成，M4 应用层主链完成 | 代码内置 11 个目录插件；18 个不可变版本发布物具有 manifest、静态扫描报告和 Ed25519 签名；安装、升级和回滚均校验发布物，回滚预览展示连接/动作/工作流影响并需显式确认 | 将发布密钥和扫描迁移到 CI/HSM/KMS、制品仓库与独立恶意代码扫描平台 |
| 通用 Credentials/Connection | 11 家应用配置、七家运行 Connection 完成 | 统一 Provider Registry 覆盖 11 个插件的授权模式和动态字段；Gmail/Google Calendar/Outlook/GitHub/Notion 使用个人 OAuth，飞书/钉钉使用工作区企业应用 Connection；凭据和 Token 加密保存且不进入 API/Agent 上下文 | 将其余 4 家从 configuration_only 逐步升级为 OAuth/MCP/Connector，并补密钥轮换与真实租户复验 |
| Gmail Connector | P0 完成 | owner 可搜索/读取邮件、创建草稿和发送邮件；四个动作均需显式绑定，草稿/发送即使在 `full_access` 下也逐次审批 | 真实 Google 测试账号验收、增量授权与事件同步 |
| 飞书 Connector | P0 完成 | 工作区共享连接支持发消息、多维表格读/新增/更新和文档读取；写动作强制审批，表格写入要求幂等键 | 真实租户权限验收、Webhook 与资源级授权 |
| 钉钉 Connector | P0 完成 | 工作区共享连接支持机器人群消息和创建待办；写动作强制审批，待办使用 `sourceId` 幂等键，P0 禁止 @所有人 | 真实租户权限验收、事件回调与更多业务动作 |
| Google Calendar Connector | P0 代码完成 | 个人 Google OAuth/PKCE 连接支持查询日程、查询忙闲、创建和更新事件；写动作强制审批，创建事件使用幂等键 | 真实 Google 测试账号只读验收与专用测试日历写动作复验 |
| Outlook Connector | P0 代码完成 | 个人 Microsoft Entra OAuth/PKCE 连接支持 Graph Mail 搜索、纯文本正文、创建草稿和发送邮件；写动作在 `full_access` 下仍强制审批 | 真实 Microsoft 测试账号只读验收、组织同意策略和专用收件箱写动作复验 |
| GitHub 官方 MCP | P0 代码完成 | 个人 GitHub OAuth/PKCE Token 仅服务端加密保存；官方远程 MCP 固定只读 headers 和四个允许工具，动作仍需 owner 显式绑定 | 真实 GitHub OAuth App、私有测试仓库、组织 SSO/策略和远程 MCP 探针复验 |
| 市场治理 | IMP-M4 应用层主链完成 | 已实现可信公钥、Ed25519 签名信封 v2、确定性静态扫描、不可变发布物归档、MCP 兼容门禁、升级/回滚影响审阅、显式确认、安装行锁、持久化操作恢复记录和审计；市场卡片展示签名状态、最近旧版本回滚入口及发布记录 | 补 CI/HSM/KMS 托管、SBOM/恶意代码扫描、制品仓库灾备和跨版本数据库迁移回滚 |

## 统一管理范围

本文件是插件市场及三方应用集成的唯一进度台账。以下内容统一在本文件维护，不再建立同主题的独立台账：

- 插件 Catalog、市场卡片、详情抽屉、安装/卸载和版本信息。
- “我的”页面、安装状态、配置进度、应用配置弹窗和本地化配置流程。
- Gmail、飞书、钉钉、Google Calendar、Outlook 的 Connection、动作绑定、权限、连接抽屉和租户验收。
- 真实租户验收、浏览器回归、Webhook、刷新锁、资源授权和市场治理。

Skill/MCP 的通用能力仍由后端、前端和项目总览台账追踪；只有它们在插件市场页面中的入口或展示行为记录在本台账。

## 市场 Catalog 与详情

| 能力 | 状态 | 当前事实 | 后续 |
| :--- | :--- | :--- | :--- |
| Catalog 元数据 | 已完成基础版 | 卡片和详情包含版本、发布者、分类、标签、能力、配置要求和安装步骤；Gmail、飞书、钉钉、Google Calendar、Outlook 增加安全相关发布快照，记录动作、权限、数据分类和发布说明 | 将代码内快照迁移到签名 Catalog 发布物 |
| 常见插件目录 | 已完成（目录层） | 已接入钉钉、企业微信、微信、Outlook、Gmail、GitHub、Slack、Notion 等中文目录项 | 按 Connector 完成度逐个开放真实授权 |
| 安装与详情 | 已完成 | 市场保留“安装”和“详情”两块；“我的插件”对旧版本显示升级入口，升级弹窗展示版本差异、风险、依赖资源和发布说明；安装/升级/回滚均执行兼容性、静态扫描和签名校验，卸载先展示资源影响 | 将密钥与扫描迁移到 CI/HSM/KMS 和独立扫描平台 |
| 安装状态 | 已完成版本治理基线 | 真实状态以 `integration_installations` 为准；已安装版本不会被目录静默覆盖；18 个不可变发布物可验证并支持影响审阅、显式升级和最近旧版本回滚 | 补制品仓库灾备、跨版本数据库回滚和发布密钥轮换 |

## “我的”页面与配置体验

| 能力 | 状态 | 当前事实 | 验收关注 |
| :--- | :--- | :--- | :--- |
| 我的插件工作台 | 已完成基线 | 展示安装数、停用数、连接数，支持搜索及全部/待配置/已连接/已停用筛选；Gmail 邮件使用右侧列表/正文双栏抽屉，不再追加到页面底部 | 已完成空工作区桌面/移动端浏览器回归；带真实连接的抽屉数据态继续随租户验收复核 |
| 插件生命周期 | 已完成应用层基线 | 卡片内支持启用/停用、配置应用、查看详情、升级审阅、签名状态、版本回滚、发布记录和卸载；资源快照变化时拒绝旧确认，失败操作持久化脱敏恢复建议 | 补跨资源串行化以及管理员显式终止/重试中断操作 |
| 应用配置 | 11 个插件已完成统一基线 | 统一弹窗由后端 Provider Registry 下发字段、说明和步骤；Outlook 等多字段 Provider 可保存结构化加密凭据，未知字段被拒绝，Secret 留空保留且不回显；`setupStatus` 区分配置保存与运行连接 | 迁移到版本化 Credential Vault，并补真实租户失败重试与浏览器数据态回归 |
| 连接管理 | 已完成基线 | 连接数量和“连接管理”归属在对应插件卡片内，展开连接抽屉后查看验证、断开、租户验收和动作权限 | 移动端溢出、加载和空状态回归 |
| 非 Connector 插件 | 配置入口已完成，运行待接入 | 企业微信、微信、Slack、Teams 均可打开专属字段表单并安全保存；状态为 `configuration_saved`，市场显示“规划动作”，不会误报为已连接或动作可用 | 按账号授权与 MCP 集成方案接入真实 OAuth/MCP/Connector |

## 真实租户验收

### 当前结论

- 代码能力已完成：`POST /api/v1/integrations/connections/{connection_id}/acceptance` 为 Gmail、飞书、钉钉、Google Calendar、Outlook、GitHub 提供脱敏、只读验收。
- 真实租户结论仍未形成完整通过证据：Gmail 已有真实 OAuth 连接，2026-08-06 本地日志确认邮件列表和正文接口均返回 HTTP 200；但一键验收报告与写动作复验尚未留档。Google Calendar、Outlook 与 GitHub 尚未使用真实测试账号执行一键验收；飞书、钉钉仍缺真实企业租户凭据。Mock、单元测试和空工作区浏览器回归均不能替代真实租户验收。
- 安全边界已完成：验收不发 Gmail/Outlook 邮件、不创建草稿、不创建或更新 Google 日历事件、不执行 GitHub 写工具、不发送飞书消息、不写飞书多维表格、不发钉钉群消息、不创建钉钉待办。

### 自动检查项

| Provider | 检查内容 | 代码状态 |
| :--- | :--- | :--- |
| Gmail | 连接状态、Token lease、`gmail.readonly` Scope、`users/me/profile` 只读探针 | 已实现 |
| Google Calendar | 连接状态、Token lease、Calendar 双 Scope、`calendars/primary` 只读探针 | 已实现 |
| Outlook | 连接状态、Token lease、`Mail.Read`/`Mail.ReadWrite`/`Mail.Send`、`mailFolders/inbox` 只读探针 | 已实现 |
| GitHub | 连接状态、Token、`repo`/`read:user`、官方远程 MCP `get_me` 只读探针 | 已实现 |
| 飞书 | 连接状态、租户 Token 获取、企业应用令牌链路 | 已实现 |
| 钉钉 | 连接状态、企业应用 Token 获取、企业应用令牌链路 | 已实现 |
| 全部 | 写操作保护、`integration.connection_acceptance_checked` 审计、不返回 Secret/Token | 已实现 |

### 真实执行清单

- Gmail：真实测试邮箱 OAuth、只读探针、搜索/正文/草稿/发送动作绑定与审批；发送使用专用测试收件箱。
- Google Calendar：真实测试账号 OAuth、主日历只读探针、日程/忙闲查询及创建/更新动作绑定与审批；写操作使用专用测试日历。
- Outlook：真实 Microsoft 测试账号 OAuth、收件箱概况只读探针、邮件搜索/正文/草稿/发送动作绑定与审批；发送使用专用测试收件箱。
- GitHub：真实 OAuth App、个人授权、官方远程 MCP 当前账号探针、仓库搜索、文件读取和 Issue 列表；使用专用测试仓库，不记录仓库内容或 Token。
- 飞书：真实企业应用配置、租户验收、消息/多维表格/文档资源权限；写操作使用专用测试群和测试表。
- 钉钉：真实企业应用配置、租户验收、机器人群消息/待办权限；写操作使用专用测试群和测试用户。
- 每次记录工作区、Provider、Connection ID、时间、平台应用版本、管理员及截图/平台审计记录；不得记录 Secret、Token 或邮件正文。

### 真实验收门禁

| 门禁 | 状态 | 说明 |
| :--- | :--- | :--- |
| 代码与自动化检查 | 已完成 | 验收、目录、Connection、七家 Connector/MCP 定向回归已覆盖 |
| Gmail 真实只读验收 | 部分通过，待验收报告 | 邮件列表与正文真实接口已返回 HTTP 200，证明 API、Scope 和代理链路可用；仍需重新执行一键验收并保存脱敏报告 |
| Google Calendar 真实只读验收 | 待执行 | 需要可用的 Google 测试账号、启用 Calendar API 的 OAuth 应用和专用测试日历 |
| Outlook 真实只读验收 | 待执行 | 需要 Microsoft 测试账号、Entra Web 应用、委托权限同意和专用测试邮箱 |
| GitHub 真实只读验收 | 待执行 | 需要 GitHub OAuth App、测试账号、专用测试仓库及组织 OAuth/SSO 策略允许远程 MCP |
| 飞书、钉钉真实只读验收 | 待执行 | 需要可用的真实企业租户和平台应用配置 |
| 五家真实写操作验收 | 待执行 | 必须在动作绑定、审批和专用测试资源下执行 |
| 资源级 Grant 回读 | 未完成 | 飞书/钉钉尚未提供完整资源级授权回读 |

## 统一交互约定

1. 市场负责发现、详情和安装；“我的”负责已安装插件生命周期与配置进度。
2. 所有目录插件安装后都可进入应用配置；只有已具备运行 Connector/MCP 的 Provider 才显示账号授权、连接管理和动作入口。
3. 配置弹窗、连接抽屉和验收结果均在本地页面完成，不跳转外部 Marketplace。
4. Secret 只提交后端加密保存，前端不读取或回显；更新时留空表示保留原密文。
5. 连接失效只进入 `reauth_required`，不删除安装记录，也不静默切换其他账号。

## 2026-08-04 钉钉配置完成后的连接与验收闭环

- 钉钉完成 AppKey/AppSecret 配置后，“我的”页面按钮统一显示为“连接并验收”。
- 连接成功后自动展开钉钉连接抽屉，并调用现有只读租户验收接口；页面展示连接成功、验收通过或权限问题，避免用户还要自行寻找下一步。
- 该流程只获取/刷新企业应用访问令牌并执行验收检查，不发送群消息、不创建待办；钉钉写动作仍须单独启用并逐次审批。
- 失败时保留已建立连接和脱敏错误反馈，用户可通过“验证”或再次“连接并验收”重试。
- 待真实租户使用专用测试群和测试用户完成动作级验收；本地代码与前端类型回归通过后，再将钉钉真实只读门禁更新为已验收。

## 合并记录

2026-08-03：将原 `PLUGIN_MARKETPLACE_CATALOG_PROGRESS.md`、`INTEGRATION_CONNECTION_DRAWER_PROGRESS.md`、`INTEGRATION_UI_UX_PROGRESS.md`、`INTEGRATION_UX_CONFIGURATION_PROGRESS.md` 和 `REAL_TENANT_ACCEPTANCE_PROGRESS.md` 合并至本文件。后续所有插件市场、应用授权和三方 Connector 进展只更新本文件。

## 2026-08-04 市场导航布局与“我的”页面视觉修复

- 修复市场页面插件内容落入左侧导航栏的问题：`marketplaceSection` 使用两列布局时，标题、筛选和插件列表统一收纳到 `marketplaceMain` 右侧内容容器，避免 CSS Grid 自动排布造成导航与插件重叠。
- 顶部集成导航恢复文档流定位，插件内容不会在滚动或布局变化时滑入导航层下方。
- 收敛“我的”页面视觉层次：移除厚重选中/悬浮阴影，改为轻边框和浅背景反馈，保留键盘聚焦时的可识别状态。
- 代码证据：`frontend/components/workspace/integrations-hub.tsx`、`frontend/app/integrations/page.css`。
- 验证：本地 `frontend/node_modules/.bin/tsc.cmd --noEmit -p frontend/tsconfig.check.json` 通过；`git diff --check` 通过。`pnpm --filter @qianzhi/frontend type-check` 本次未完成，命令长时间无输出后停止，未发现代码错误证据。

## 2026-08-04 顶部固定导航与统一分类筛选

- 顶部“插件 / 技能 / 自定义集成”导航改为 sticky 固定，滚动市场和“我的”列表时保持可见。
- 移除市场和“我的”侧栏中的“添加插件”按钮，插件安装入口统一通过市场卡片详情完成，避免侧栏出现与页面任务无关的主操作。
- 分类查询移动为侧栏固定控件，并同时作用于“市场”和“我的”页面；“我的”页面不再缺少分类筛选上下文。
- 分类选择框改为轻边框、统一圆角、自定义下拉箭头和明确键盘聚焦态，去除厚重阴影。
- 代码证据：`frontend/components/workspace/integrations-hub.tsx`、`frontend/app/integrations/page.css`。
- 待验证：浏览器桌面/移动端回归，重点确认 sticky 导航、侧栏分类筛选和长列表滚动不遮挡内容。

## 2026-08-04 市场文案与“我的”页面视觉收敛

- 移除市场卡片和详情页中的“已验证/来源·发布者”展示行，避免将外部市场验证状态当作产品承诺；市场筛选不再展示来源选项。
- 清理 Catalog 中的外部市场详情回链、外部发布者标识和相关描述；微信改为“向当前工作区返回消息”的本地产品语义。
- 核对“企业微信”和“微信”：两者分别对应企业微信群机器人与微信机器人回调，能力、配置要求和 Catalog ID 均不同，因此保留两个；移除企业微信复用微信品牌图标的视觉歧义。
- “我的”页面统一为中性灰白工作台：减少蓝色、绿色、橙色等装饰色，统一边框、搜索框、筛选态、插件行和连接操作样式，仅保留必要的错误/待处理语义色。
- 验证：Catalog 定向测试 `6 passed`；前端 TypeScript 检查通过；`git diff --check` 通过。

## 2026-08-04 市场 11 个插件与统一视觉升级

- Catalog 当前固定为 11 个插件，全部标记为 `available`，每个插件均补齐版本、发布者、分类、能力、配置要求、安装步骤和图标标识，市场不再出现“即将接入”。
- 移除错误的上游安装量快照：Catalog 的 `installCount` 统一为 `0`，前端详情不再显示未经验证的“次数安装”，改为展示版本、动作数和安全策略；本地安装状态以工作区安装记录为准。
- 市场卡片、右侧详情面板和“我的”页面统一使用品牌图标组件，优先加载对应插件的原生 Simple Icons 品牌图标，加载失败时回退到 Catalog 图标。
- 右侧详情面板改为品牌首屏、版本/动作/安全策略摘要、能力、配置准备、安装步骤和底部固定操作区；配置说明仍留在本地页面，不跳转外部 Marketplace。
- “我的”页面统一卡片、图标、状态、配置进度和连接管理样式，保持 Gmail/飞书/钉钉连接抽屉的现有能力。
- 验证：`frontend/node_modules/.bin/tsc.cmd --noEmit -p frontend/tsconfig.check.json` 通过；`backend` 集成 Catalog 测试 `6 passed`；`git diff --check` 通过。`pnpm --filter @qianzhi/frontend type-check` 本次未采用，因环境在依赖解析阶段无响应。

## 2026-08-04 市场安装状态与顶部导航体验优化

- 集成中心新增统一 sticky 顶部导航层，滚动市场或“我的”内容时仍可切换插件、技能、自定义集成，并保留搜索和添加插件入口。
- 市场卡片将“可安装 / 已安装 / 已停用 / 即将接入”提升到插件标题区，以状态徽标明确区分目录可用性与本地安装状态；卡片底部仅保留分类和动作数量。
- “我的”页面继续沿用统一的白底、细边框、状态色和卡片节奏，增强统计区、筛选工具栏、空状态、安装列表与连接区域的视觉层级。
- 移动端导航、搜索、添加插件、统计卡片和安装列表改为纵向布局，避免按钮挤压和横向溢出。
- 代码证据：`frontend/components/workspace/integrations-hub.tsx`、`frontend/app/integrations/page.css`。
- 验证：本地 TypeScript 检查通过；桌面端、390×844 移动端截图检查通过；滚动后顶部导航保持固定；`git diff --check` 通过。
- 已知边界：本次浏览器验证使用无安装记录的空工作区，已安装卡片状态路径已由 DOM/CSS 和代码检查覆盖，带真实安装记录的工作区仍需补充回归。

## 2026-08-04 市场与“我的”页面视觉重设计

- 市场卡片移除无实际价值的省略号详情按钮，保留整张卡片点击打开本地详情抽屉，减少重复入口和视觉噪音。
- “市场 / 我的”左侧导航改为轻量导航区：使用图标、明确的选中态和分组间距；搜索、添加插件、分类筛选分别承担单一职责。
- 市场卡片统一为简洁白底、细边框、低饱和状态徽标和固定底部元信息，保留品牌图标、描述、分类、动作数量和安装状态。
- “我的”页面改为可扫描的插件工作台列表：统计、筛选、安装状态、配置动作和连接区域分层展示；主操作使用深色强调，停用/卸载等次级操作保持克制。
- 桌面端使用双栏布局，移动端自动切换为单栏布局，插件列表操作和连接管理不会横向溢出。
- 代码证据：`frontend/components/workspace/integrations-hub.tsx`、`frontend/app/integrations/page.css`。
- 验证：本地 TypeScript 检查通过，`git diff --check` 通过；未改变安装、配置、Connection、动作绑定和验收接口。
- 后续：补充带真实安装记录的桌面/移动端 Playwright 回归，重点检查连接抽屉、配置弹窗和详情抽屉的滚动与焦点管理。

## 里程碑

| ID | 目标 | 状态 | 验收摘要 |
| :--- | :--- | :--- | :--- |
| IMP-M0 | 市场信息架构 | 已完成 | 可浏览官方只读目录；市场、我的、授权与现有 Skill/MCP 高级入口共存 |
| IMP-M1 | 安装与版本记录 | 已完成（基础版） | Gmail、飞书、钉钉、Google Calendar、Outlook、GitHub 可安装、停用、卸载和显式升级；安装版本持久化，支持更新提示、版本 diff、影响分析、快照过期保护与审计 |
| IMP-M2 | OAuth 与连接生命周期 | 已完成（P0） | Gmail/Google Calendar/Outlook/GitHub OAuth/PKCE/个人 Connection，以及飞书/钉钉工作区应用 Connection、加密 token、刷新与断开已实现 |
| IMP-M3 | 企业 Connector 与受控动作 | 已完成（P0） | 七家共 26 个动作已接入 Agent Registry；owner/工作区权限、可信 actor、scope 和写操作审批均在服务端复核 |
| IMP-M4 | 市场治理 | 应用层主链已完成，平台级待续 | 权限 diff、影响快照、可信公钥、签名信封 v2、确定性静态扫描、MCP 兼容门禁、18 个版本归档和显式回滚 UI/API 已落地且 fail closed；CI/HSM/KMS、SBOM/恶意代码扫描、制品灾备和数据库迁移回滚待续 |

## 验证清单

- `integration.manage` 以外成员不能安装工作区插件、修改共享 Connection 或查看令牌元数据。
- 个人 Gmail/Google Calendar/Outlook/GitHub 连接不能被同工作区其他成员枚举或调用；飞书/钉钉 P0 仅提供管理员建立的工作区共享连接。
- 发送消息、邮件、待办、日程和表格写入必须经过动作级审批；安装或授权本身不能绕过审批。
- Connection 失效只进入 `reauth_required`，不会删除安装记录或让 Agent 静默改用其他账号。
- 插件更新若增加 scopes、动作或数据分类，必须经过版本差异审阅后才能启用。

## 2026-07-30 M0 市场信息架构

- 后端新增只读官方目录：`backend/app/services/integration_catalog_service.py` 与
  `GET /api/v1/integrations/catalog`。当前包含 Gmail、飞书、钉钉、Notion、Slack、Shopify，
  支持关键词、分类、来源筛选，并明确标记为“待接入”。
- 前端重构 `/integrations` 为“插件 / 技能 / 应用授权”结构：插件市场提供搜索、筛选、卡片、
  详情抽屉和“我的插件”空状态；原有 Skill、MCP Server 与 MCP Tool 管理能力继续可用。
- 本阶段没有安装、授权、令牌、凭据或外部 API 调用；任何“添加”入口仅进入现有自定义集成管理，
  避免将目录浏览误导为已连接能力。
- 验证通过：`backend/.venv/Scripts/python.exe -m pytest tests/test_integration_catalog_service.py`
  （3 passed）、`pnpm --filter @qianzhi/frontend type-check`、`git diff --check`。
- 已知边界：目录仍是代码内置静态数据，不含数据库版本、安装记录、权限审阅或真实 OAuth 回调；
  这些属于 IMP-M1 至 IMP-M4。

## 2026-07-30 M1 安装记录第一阶段

- 市场范围收敛为 Gmail、飞书、钉钉三个官方 Connector。目录卡片从“待接入”变为“可安装”，
  但安装后仍显示“待配置”，不会暗示任何第三方账号已连接。
- 新增 `integration_installations` 表、Alembic 迁移 `20260730_0022` 与本地初始化 SQL；安装记录
  以 `workspace_id + plugin_id` 唯一，包含版本、状态、启停、非敏感配置占位和安装人。
- 新增 `GET/POST /api/v1/integrations/installations`、`PATCH/DELETE /installations/{id}`；写操作需要
  `integration.manage` 和 CSRF，安装、启用、停用、卸载均写入审计日志。
- “我的插件”接入真实 API，支持停用、启用、卸载和错误反馈；应用授权页继续为空状态，防止未完成的
  Gmail OAuth、飞书/钉钉企业应用被误认为可用。
- 验证通过：目录与安装服务测试 `7 passed`、`pnpm --filter @qianzhi/frontend type-check`、
  `alembic upgrade head`、`alembic check`、`git diff --check`。
- 已知边界：目录和版本仍是代码内置的 `1.0.0`，无升级审阅；没有 Connection/Credential、OAuth state、
  厂商 API Adapter 或 Agent 动作绑定。这些按 IMP-M2/M3 实施。

## 2026-07-30 M2 应用凭据配置底座

- 新增 `integration_provider_configs` 表、Alembic 迁移 `20260730_0023` 与初始化 SQL；每条记录按
  `workspace_id + provider` 唯一，保存 Client ID、加密 Client Secret、授权模式和启用状态。
- `GET /api/v1/integrations/provider-configs` 只返回 Gmail、飞书、钉钉的“是否已配置”和授权模式；
  `PUT /provider-configs/{provider}` 要求 `integration.manage` 与 CSRF，且写入审计日志。任何读取 API
  都不回传 Client ID 或 Client Secret。
- 应用授权页已将已安装插件展示为“未配置 / 等待授权”，工作区管理员可填写应用凭据；首次配置强制提供
  Secret，且服务端必须配置 `API_ENCRYPTION_KEY`；后续更新留空会保留服务端密文，不会将旧 Secret
  送回浏览器。
- 验证通过：集成相关测试 `10 passed`、`pnpm --filter @qianzhi/frontend type-check`、`alembic upgrade head`、
  `alembic check`、`git diff --check`。
- 已知边界：尚无 `integration_connections`、`integration_credentials`、OAuth state、PKCE、回调、
  刷新/撤销或厂商 Adapter；保存应用凭据不代表可以访问 Gmail、飞书或钉钉账号。

## 2026-07-30 M2 Gmail OAuth 个人连接

- 新增 `integration_oauth_states`、`integration_connections`、`integration_credentials`，以及迁移
  `20260730_0024`、`20260730_0025`。原始 state 不落库；PKCE verifier 与 token bundle 均用
  `API_ENCRYPTION_KEY` 加密保存。
- 新增 `POST /api/v1/integrations/connections/gmail/authorize`、`GET /connections` 和不依赖浏览器会话的
  `GET /oauth/gmail/callback`。发起授权会校验当前工作区 Gmail 插件和应用配置；回调只按一次性 state
  恢复 workspace/user，随后交换 code 并写审计。连接列表仅返回当前成员自己的非敏感元数据。
- 首期仅请求 `https://www.googleapis.com/auth/gmail.readonly`，并使用 `access_type=offline`、精确的服务端
  redirect URI、`state` 和 S256 PKCE；不会在此阶段请求写邮件权限或调用 Gmail API。
- 应用授权页在管理员完成 Gmail 应用配置后提供“连接 Gmail / 添加账号”，授权返回后显示连接数量与结果。
- 部署前必须在 Google Cloud OAuth Client 中登记
  `${INTEGRATION_OAUTH_CALLBACK_BASE_URL}/api/v1/integrations/oauth/gmail/callback`，并设置
  `API_ENCRYPTION_KEY`；生产环境回调基地址必须为 HTTPS。
- 验证通过：相关服务测试 `14 passed`、`alembic upgrade head`、`alembic check`、
  `pnpm --filter @qianzhi/frontend type-check`、`git diff --check`。
- 已知边界：没有 token 懒刷新、远端 revoke、账号身份读取、Connection 删除/重连、动作绑定或 Gmail
  Adapter；飞书、钉钉仍未进入 OAuth/企业应用回调。授权成功不代表 Agent 已获邮件读取能力。

## 2026-07-30 M2 Gmail 刷新与断开连接

- 新增 `POST /api/v1/integrations/connections/{id}/refresh` 和 `DELETE /connections/{id}`；两条写路径均要求
  当前登录成员、CSRF 和同一 `workspace_id + owner_user_id`，并写入刷新、需重连或断开审计事件。
- 刷新使用加密存储的 refresh token 交换新 access token；厂商明确返回 `invalid_grant`/`invalid_token` 时，
  Connection 转为 `reauth_required`，不删除安装记录，也不让系统改用其他账号。正常刷新保留厂商未轮换时的旧 refresh token。
- 断开连接优先请求 Google revoke endpoint；已失效令牌视作完成撤销。网络或非预期厂商失败会回滚事务并保留本地
  Connection/Credential，用户可重试；远端确认后才级联删除本地加密 token。
- 应用授权页列出当前成员的 Gmail 别名、状态、刷新和断开操作。没有任何 Gmail 邮件读取、草稿或发送入口。
- 验证通过：集成相关测试 `17 passed`、`pnpm --filter @qianzhi/frontend type-check`、`git diff --check`。
- 已知边界：刷新尚未由 Connector Runtime 自动按需触发，也没有分布式刷新锁、连接共享、远端账号身份读取或
  飞书/钉钉企业连接。

## 2026-07-30 M3 Gmail 只读 Connector 首个动作

- 新增 `GmailConnectorService` 与 `GET /api/v1/integrations/connections/{id}/gmail/messages`。请求强制按
  `workspace_id + owner_user_id + connection_id` 获取 Connection，并经服务端受控 token lease 调用
  Gmail `users.messages.list` 与 `users.messages.get(format=metadata)`。
- 仅返回邮件 ID、线程 ID、From/To/Subject/Date、标签和 Gmail 摘要；不会返回 access token、refresh token、
  原始 MIME、附件或完整正文。检索词不进入审计日志，审计仅记录 provider 和结果数量。
- 当保存的 access token 在一分钟内到期时，Connector 会先使用已有刷新机制续期；失效 Connection 直接要求
  重新授权，不会换用其他连接。授权页为个人 Gmail Connection 提供最近邮件预览和关键词查询。
- 验证通过：集成相关测试 `20 passed`、`pnpm --filter @qianzhi/frontend type-check`、`git diff --check`。
- 已知边界：该动作尚未注册为 Agent/工作流 Tool；原因是运行时还未向工具执行器传递不可伪造的当前成员身份。
  后续将先完成 action binding 与可信 actor context，再接入邮件详情、草稿和发送审批。

## 2026-07-30 M3 Gmail 个人动作绑定与可信 Actor

- 新增 `integration_action_bindings`、迁移 `20260730_0027` 和初始化 SQL；`connection_id + action_id`
  唯一。首期仅提供只读 `gmail.search_messages`，默认未启用、未暴露。
- 新增 `GET /api/v1/integrations/action-bindings` 和
  `PUT /connections/{id}/actions/gmail.search_messages`。只有个人 Connection owner 能修改动作，且连接必须 active；
  所有变更进入审计日志。
- 启用后，Agent Registry 只为该 owner 生成固定 Connection 的延迟加载工具。工具直调 API 与 Agent Runtime
  从认证上下文注入不可伪造的 actor ID，执行前再次校验 owner，拒绝模型参数伪造和同工作区成员越权。
- 授权页已提供“启用/停用 Agent 读取”。动作只返回邮件摘要，执行审计不记录搜索词、正文、附件或令牌。
- 验证通过：集成相关测试 `22 passed`、`alembic upgrade head`、`alembic check`、
  `pnpm --filter @qianzhi/frontend type-check`、`git diff --check`。
- 已知边界：工作区聊天已传递可信成员 actor；工作流 Tool 节点仍不接受个人 Gmail 连接，避免没有可验证 owner
  的后台运行越权。共享 Connection、邮件详情、草稿、发送和写操作审批仍待后续里程碑。

## 2026-07-30 M3 Workspace Agent 可信成员贯通

- `POST /api/v1/agents/chat` 与流式聊天入口将认证后的成员 ID 作为服务端内部参数传给 Workspace Agent；
  该值不来自请求 body，也不会进入模型消息。
- Workspace Agent Runtime 用该 ID 加载 owner 绑定的 Gmail 延迟工具，并在工具执行时继续校验 actor 与
  Connection owner 一致。因此成员只能让 Agent 读取自己显式启用的 Gmail 账号，无法通过模型参数枚举或调用他人连接。
- 验证通过：集成市场、OAuth 生命周期、Gmail Connector、动作绑定和 Workspace Agent actor 传递回归
  `24 passed`；`alembic check`、`compileall` 与 `git diff --check` 通过。
- 已知边界：工作流 Tool 节点、异步任务和 Copilot 不携带个人身份，不加载个人 Gmail 动作；它们后续只能通过
  显式共享 Connection 与动作审批模型接入。

## 2026-07-30 M3 Gmail 邮件详情

- 新增 `GET /api/v1/integrations/connections/{id}/gmail/messages/{message_id}`，仍按当前工作区、当前成员和
  Connection owner 三重校验；审计只记录 provider，不保存 message ID、搜索词、正文、附件或令牌。
- `GmailConnectorService` 使用 Gmail `format=full`，仅递归提取首段 `text/plain` 正文，最长截断为 20,000
  字符；HTML/MIME 原文、附件数据和 access/refresh token 均不会返回给浏览器或 Agent。
- 新增独立的 `gmail.read_message` 动作绑定。账号本人必须显式启用，Agent Runtime 再以认证注入的 actor ID
  二次校验；它和 `gmail.search_messages` 分开启停，避免“可搜索”隐式扩大为“可读正文”。
- 应用授权页的邮件摘要可点击查看详情，并提供“启用/停用 Agent 正文”开关。
- 验证通过：集成相关测试 `25 passed`、`pnpm --filter @qianzhi/frontend type-check`、`alembic check`、
  `git diff --check`。
- 已知边界：没有 HTML 正文渲染、附件下载、线程聚合、草稿、发送或任何写操作；这些能力必须在动作级审批
  与范围升级审阅完成后再实现。

## 2026-07-30 Gmail、飞书、钉钉 P0 集成完成

- 新增迁移 `20260730_0029`，允许企业应用 Connection 与动作绑定使用空 `owner_user_id` 表示工作区共享；
  个人 Gmail 连接仍保留 owner 隔离，列表和执行器只在明确的共享连接路径放宽到当前工作区成员。
- 新增飞书、钉钉工作区企业应用连接、验证刷新和断开路径；建立连接仍要求 `integration.manage`，
  访问令牌通过 `EncryptedString` 加密保存，按数据库行锁执行到期刷新，API 响应不返回 Secret 或 token。
- Gmail 动作扩展为搜索邮件、读取纯文本正文、创建草稿和发送邮件；OAuth scope 收敛为
  `gmail.readonly`、`gmail.compose`、`gmail.send`，已有只读连接需要重新授权后才能启用写动作。
- 飞书动作覆盖消息、多维表格读取/新增/更新和文档读取；钉钉动作覆盖群消息与待办。所有写动作的
  `approval_mode` 固定为 `always`，工具安全层在 `full_access` 下仍强制审批；表格写入和待办要求幂等键。
- 三家执行器均从服务端可信 actor 解析可见 Connection；Gmail 写动作复核实际 scope，飞书/钉钉共享动作
  只有 `integration.manage` 可配置。连接刷新/断开也先按当前成员可见范围查询，避免连接 ID 枚举。
- 应用授权页可建立工作区连接、查看连接状态并逐项启停 Agent 动作；个人连接与工作区共享连接使用同一列表，
  但服务端继续按 owner 或 `integration.manage` 权限执行二次校验。
- 验证通过：完整后端测试 `214 passed, 1 skipped`；三家连接器与审批定向测试 `44 passed`；Ruff、
  Python `compileall`、前端 TypeScript、`alembic heads`（单 head `20260730_0029`）、
  `alembic upgrade head`、`alembic check` 与 `git diff --check`。
- 已知边界：尚未使用真实飞书/钉钉租户凭据做端到端验收，也没有 Webhook、分布式 token 刷新锁和资源级授权；
  Gmail 也尚未使用真实 Google 测试账号完成受限 scope 审核与发信验收。上述真实租户验收是上线门禁，
  Webhook、跨进程刷新锁、连接授权 grant 和市场升级治理属于 P1/M4，不计入本轮 P0 完成范围。

## 2026-08-04 工作流写动作运行前审批与钉钉节点开放

- 新增 `workflow_runs` 审批字段与 `20260804_0038` 迁移，工作流写动作状态为 `waiting_approval -> approved -> succeeded/failed`，拒绝与超时分别落为 `rejected`、`expired`。
- 工作流在执行钉钉群消息、钉钉待办等 `approvalMode=always` 动作前保存不可变 checkpoint，审批只允许发起人处理，并校验动作参数哈希，批准后从原节点恢复，不重复执行前置节点。
- 新增 `POST /api/v1/workflows/runs/{run_id}/approval`，前端工作流配置面板显示动作参数并提供“批准并继续 / 拒绝”操作；拒绝、过期和凭证失效均不会执行钉钉写动作。
- 工作流工具节点从当前成员可见的动态工具注册表加载 `dingtalk_send_group_message` 与 `dingtalk_create_todo`，继续沿用连接可见性、动作绑定和 actor 二次校验。
- 验证通过：Python `compileall`、前端 `npm.cmd run type-check`、Docker Alembic `No new upgrade operations detected`、`git diff --check`。
- 待真实租户验收：分别运行钉钉群消息和待办工作流，验证暂停、审批、恢复、拒绝、过期、审计记录与重复提交幂等行为。

## 2026-08-04 工作流自然语言编排接入第三方动作

- 修复工作流 Copilot 子智能体工具白名单缺少租户级集成动作的问题。当前成员已启用的 Gmail、飞书、钉钉动作会注入工作流编排发现目录。
- 当用户输入“用钉钉群消息播报当前时间”等需求时，编排提示明确要求使用真实的 `dingtalk_send_group_message_<connection>` 工具名，生成 `type=tool` 节点并写入 `config.tool`，不再降级为普通说明节点或旧通信节点。
- 生成/编辑 SSE 入口补充可信 actor 传递，确保编排阶段读取的是当前成员可见插件；运行阶段仍由连接 owner、动作绑定和运行前审批共同校验。
- 时间播报建议编排为：`start -> datetime -> tool(dingtalk_send_group_message) -> end`，消息正文使用 `{{datetime.output}}`，运行时先进入审批，批准后才发送。
- 验证通过：Python `compileall`、`git diff --check`；前端本轮无结构改动，沿用已通过的 TypeScript 检查。

## 后续记录格式

每次实施完成后增加日期小节，记录：交付范围、代码/迁移/API 证据、测试命令与结果、已知风险、下一步。跨模块摘要同步到 [项目总览](PROJECT_STATUS.md)。

## 2026-08-03 本地 API_ENCRYPTION_KEY 配置修复

- 问题：钉钉应用配置保存时提示“服务端未配置 API_ENCRYPTION_KEY”，原因是本地 `backend/.env` 未设置用于加密
  Client Secret 的服务端密钥，不是钉钉 API 或 AppKey 校验失败。
- 修复：在本机 `backend/.env` 生成随机 32 字节 Fernet key；该文件已被 Git 忽略，不会进入提交或远端仓库。
  后端错误提示补充了配置文件和重启指引，`backend/.env.example` 增加生成命令与密钥保留说明。
- 验证：配置加载、加密/解密往返通过；本地 FastAPI 重启后 `GET /health` 返回 `{"status":"ok","service":"qianzhi-api"}`。
- 注意：生产或已有加密数据必须继续使用原来的 `API_ENCRYPTION_KEY`，不能用本次本地随机 key 覆盖；修改密钥前需执行密钥轮换方案。

## 2026-08-03 IntegrationConnection 异步响应序列化修复

- 问题：钉钉/飞书工作区连接保存或刷新后，接口返回 `IntegrationConnectionSchema` 时读取数据库
  `server_default/onupdate` 管理的 `updated_at`，可能触发
  `MissingGreenlet: greenlet_spawn has not been called`，导致连接已写入但前端收到 500/校验错误。
- 修复：`backend/app/api/v1/integrations.py` 在连接创建和刷新提交后，先在活动的 `AsyncSession` 中显式
  `session.refresh(connection)`；连接列表、创建和刷新响应统一先读取已加载字段构造普通字典，再交给 Pydantic，
  完全避免响应校验阶段从 ORM 属性触发隐式异步 IO。
- 回归测试：新增 `backend/tests/test_integration_connection_response.py`，并通过三家连接相关定向测试
  `11 passed, 1 skipped`；本次改动文件 Ruff、Python 编译检查和 `git diff --check` 通过。
- 全量测试：`240 passed, 1 skipped, 1 failed`；失败为既有会话授权测试找不到当前代码已不存在的函数名，
  与本次集成改动无关，待后续单独清理测试契约。
- 下一步：重新验证钉钉 Secret 保存和连接建立，再推进真实租户联调、Webhook、分布式刷新锁与资源级授权。

## 2026-08-03 IntegrationActionBinding 异步响应与授权交互修复

- 问题：动作启用/停用接口及动作列表仍直接把 `IntegrationActionBinding` ORM 对象交给 Pydantic，
  触发 `updated_at` 的 `MissingGreenlet`；前端因此表现为复选框无法稳定切换。
- 修复：动作绑定列表、Gmail 专用动作接口和通用动作接口统一在活动 Session 内读取字段构造普通响应字典；
  提交后的单条绑定先 `session.refresh()`，避免响应阶段隐式查询。
- 前端：动作复选框增加明确的可访问名称；动作启停显示成功反馈；“验证”按钮显示“验证中…”并在完成后显示
  “验证成功/验证完成，需要重新连接”，失败继续显示服务端错误。
- 验证：动作绑定与三家连接定向测试 `19 passed`，本次后端文件 Ruff、`compileall`、`git diff --check` 通过。
- 前端同步清理已移除工作流节点的残留类型入口后，全量 `pnpm --filter @qianzhi/frontend type-check` 已通过。

## 2026-08-03 插件市场安装状态文案同步

- 修复“我的插件”仍显示“授权能力将在下一阶段接入”的过期文案；现在根据应用配置和真实连接状态展示待配置、
  待建立连接或已连接数量，和当前 Gmail、飞书、钉钉 P0 能力保持一致。
- 验证：前端 TypeScript 与 `git diff --check` 通过。

## 2026-08-03 Catalog 版本来源收口

- `IntegrationCatalogItem` 增加严格三段式版本字段；Gmail、飞书、钉钉当前版本为 `1.0.0`。
- 安装服务从 Catalog 读取版本写入 `integration_installations`，消除安装服务中的版本硬编码，为后续更新提示、
  权限 diff 和回滚审阅提供稳定版本来源。
- 验证：目录/安装/连接/动作和节点注册定向测试 `14 passed`；完整后端 `255 passed, 1 skipped`。
- 尚未声称 M1 完成：版本仍是代码目录数据，数据库目录持久化、升级 API、diff 审阅和回滚仍待实施。

## 2026-08-03 集成中心信息架构重构

- 插件市场与应用授权职责拆分：市场只处理目录和安装生命周期；应用授权只处理 Gmail、飞书、钉钉的厂商配置、
  Connection 验证/断开和动作绑定，避免“我的插件”与“应用授权”重复。
- MCP Server/Tool 从“我的插件 → 高级配置”移到独立“自定义集成”入口，并明确其用途是内部 API、私有服务和
  非官方扩展，不属于三家官方 Connector 的授权流程。
- 验证：前端 TypeScript 与 `git diff --check` 通过。

## 2026-08-03 插件安装生命周期响应稳定性

- 发现插件安装记录接口仍直接把 `IntegrationInstallation` ORM 对象交给 Pydantic，安装或启停后可能在
  `updated_at` 上触发异步 SQLAlchemy `MissingGreenlet`。
- 修复安装记录列表、安装、启用/停用响应：在活动 Session 内读取字段构造普通字典，提交后的单条记录先显式刷新，
  与 Connection/ActionBinding 保持一致的响应边界。
- 回归验证：集成市场、安装记录、连接和动作绑定测试 `23 passed`；本次 API Ruff、前端 TypeScript、
  `git diff --check` 通过。

## 2026-08-03 “我的”页面重复授权区清理

- 清理集成中心底部重复的“应用连接与权限”聚合区；连接、动作开关、租户验收、验证、断开和 Gmail 邮件预览
  现在只从对应插件卡片的“连接管理”抽屉进入，避免同一 Connection 在页面出现两次。
- 插件卡片的配置进度不再显示硬编码的“2 应用待配置/3 账号待连接”，改为根据真实 Provider Config、active
  Connection 和 `reauth_required` 状态动态显示“应用待配置、账号待连接、已连接 N 个或需重连”。
- “管理授权”按钮按当前阶段改为“配置应用”或“管理连接”，与实际行为一致；非 Connector 插件仍只保留安装和详情。
- 验证：`frontend/node_modules/.bin/tsc.cmd --noEmit -p frontend/tsconfig.check.json`、`git diff --check` 通过。
- 尚未完成：桌面/移动端 Playwright 截图回归、统一 `setupStatus` 聚合接口、版本升级审阅和真实租户执行；这些继续在本台账追踪。

## 2026-08-04 插件市场与“我的”页面导航统一

- 顶部导航只保留产品级分类：插件、技能、自定义集成；插件内部的“市场 / 我的”改为左侧页面导航，避免全局导航、页面导航和操作入口混在同一横栏。
- 搜索和“添加插件”移动到市场/我的侧边导航中：市场搜索 Catalog，我的搜索已安装插件；添加插件始终回到市场。
- 市场卡片将“可安装 / 已安装 / 已停用”等状态与详情动作统一放到卡片右下角，和底部元信息、动作数量保持同一操作区，卡片结构更符合扫描习惯。
- “我的”页面与市场统一使用品牌图标、白底卡片、浅灰边界和深色主操作；保留配置进度、连接管理、动作权限和租户验收，不改变既有 API 行为。
- 响应式规则：桌面端使用左侧导航 + 内容区，移动端导航回落为顶部纵向面板，搜索、筛选和操作按钮不发生横向溢出。
- 验证：`frontend/node_modules/.bin/tsc.cmd --noEmit -p frontend/tsconfig.check.json`、`git diff --check` 通过。
- 待补：桌面/移动端 Playwright 截图回归，以及基于真实登录态的市场安装、我的筛选和配置弹窗交互验收。

## 2026-08-04 导航重叠与“我的”选中态修复

- 修复市场插件内容在顶部集成导航滚动层下透出或重叠的问题：顶部导航改为不透明背景，侧边市场/我的导航使用与顶部导航一致的 sticky 偏移。
- 优化“我的”选中态：移除厚重黑色填充和外部阴影，改为浅灰背景与内描边，保持选中状态清晰但不抢夺插件列表视觉焦点。
- 移动端继续使用静态子导航，避免 sticky 层在窄屏与插件卡片重叠。
- 验证：`frontend/node_modules/.bin/tsc.cmd --noEmit -p frontend/tsconfig.check.json`、`git diff --check` 通过。
- 后续：补桌面/移动端 Playwright 截图回归，重点检查滚动、长插件名称和配置弹窗打开时的层级关系。

## 2026-08-04 setupStatus 聚合状态接口

## 2026-08-04 工作流工具节点与插件动作入口

- 修复“添加节点”只显示静态节点、看不到已配置插件动作的问题：前端新增统一 `tool` 节点，工具页签从 `/api/v1/agents/tools` 加载当前成员可见的 Gmail、飞书、钉钉动作。
- 点击插件动作会直接创建 `type=tool` 节点，并写入真实 `config.tool` 与 `config.payload`；插件连接负责授权和密钥，工作流不再要求填写第三方 URL、Token 或 Secret。
- 后端节点目录同步登记 `tool` 类型，工作流 Copilot 增加插件动作和无输入任务规则：当前时间播报应使用 `start -> datetime -> tool -> end`，没有业务输入时不得保留必填 `start.query`。
- 验证：`python -m compileall -q backend/app`、前端 TypeScript 检查、`git diff --check` 通过。待浏览器回归：刷新页面后在“添加节点 -> 工具”确认钉钉群消息动作出现，并创建真实工具节点。

## 2026-08-04 Alembic 重复 revision 修复

- 修复迁移目录中重复的 `20260804_0035`、`20260804_0036` revision，保留既有数据库历史，将工作流 API Key 和工作流应用面配置迁移顺延为 `20260804_0039`、`20260804_0040`。
- 本地数据库当前版本为 `20260804_0038`；修复后将继续补齐缺失表/字段，目标为单一 head `20260804_0040`。
- 验证完成：本地数据库从 `20260804_0038` 升级至 `20260804_0040`；`alembic heads` 仅返回 `20260804_0040 (head)`，`alembic upgrade head` 可重复执行且无新增变更；`workflow_tool_api_keys` 表及四个工作流应用面字段已存在。

## 2026-08-04 dev.ps1 前端启动路径修复

- 修复 `scripts/dev.ps1` 中缓存路径赋值被上一行注释吞掉的问题，导致 `$nextDevDir` 为空并在 `Test-Path` 报错。
- 改用 `Join-Path` 构造 `.next-dev` 路径，并使用 `Test-Path -LiteralPath` 清理 Turbopack 缓存。

## 2026-08-04 本轮变更推送

- 已整理 Alembic 工作流 API Key 与工作流应用面迁移 revision，避免重复 revision，顺延为 `20260804_0039`、`20260804_0040`。
- 已补充前端开发启动脚本的 `.next-dev` 缓存处理，并完成本轮台账同步。
- 本条记录随当前工作区变更一并提交并推送至 Gitee `origin/v1`。

## 2026-08-04 统一配置状态刷新

- 接入已有 `GET /api/v1/integrations/setup-status` 聚合结果作为“我的”页面配置进度的优先数据源，避免卡片继续只读取 Provider Config 或本地连接列表。
- 安装、启用/停用、卸载、保存应用配置、建立工作区连接、刷新连接和断开连接后主动刷新聚合状态，页面会及时更新“应用已配置 / 账号待连接 / 已连接 / 需重连”等阶段状态。
- 聚合状态刷新失败时保留本地安装和连接结果，不阻断当前操作完成，避免状态摘要接口短暂异常放大为整个页面不可用。
- 代码证据：`frontend/components/workspace/integrations-hub.tsx`。
- 验证：本地 TypeScript 检查与 `git diff --check` 通过。

- 新增 `GET /api/v1/integrations/setup-status`，服务端统一聚合 Catalog、工作区安装记录、Provider 配置和当前成员可见 Connection。
- 每个插件返回安装状态、启用状态、版本、应用配置状态、连接总数、active 数量、需重连数量及统一状态：
  `not_installed`、`disabled`、`ready`、`needs_configuration`、`needs_connection`、`reauth_required`、`connected`。
- “我的”页面改用聚合结果计算配置进度和连接摘要，连接详情、动作权限、验收和 Gmail 邮件预览仍使用原有明细接口，避免敏感数据进入聚合响应。
- 代码证据：`backend/app/services/integration_setup_status_service.py`、`backend/app/schemas/integration_setup.py`、
  `backend/app/api/v1/integrations.py`、`frontend/lib/integrations.ts`、`frontend/components/workspace/integrations-hub.tsx`。
- 验证：后端定向测试 `8 passed`、Ruff、Python 编译检查、前端 TypeScript 和 `git diff --check` 通过。

## 2026-08-04 钉钉接入 Agent 与工作流执行链路

## 2026-08-04 本轮代码提交与远端同步

- 已完成工作流插件动作节点入口、钉钉动作动态加载、Copilot 插件动作编排规则和无输入任务规则。
- 已完成本地静态验证：Python `compileall`、前端 TypeScript 检查、`git diff --check`；相关后端测试 `15 passed`。
- 本条记录随本轮代码提交同步到 Gitee `origin/v1`。

## 2026-08-05 工作流插件动作入口通用化与可诊断提示

- “添加节点 -> 工具”只展示一个通用“插件工具动作”节点；具体动作在节点配置面板中从当前成员可见的集成目录选择，后续新增第三方应用无需增加新的节点入口。
- 区分“动作接口加载失败”和“当前没有可用动作”：前者提示刷新或检查登录状态，后者提示在集成中心完成连接并启用动作。
- 钉钉已配置但节点仍无动作时，优先检查连接状态为 `active`，并在对应连接的动作权限中启用群消息/待办动作；服务端仅会注册 `enabled=true` 且 `exposed=true` 的动作绑定。

## 2026-08-05 修复插件动作目录 404

- 修复工作流工具面板调用 `/api/v1/agent/tools` 少写复数路径的问题；后端实际路由为 `/api/v1/agents/tools`。
- 修复后，已通过租户验收且启用动作的钉钉连接可以正常进入动态工具目录，节点面板不再显示 `Not Found`。

## 2026-08-05 工作区 Agent 搜索集成动作

- 修复工作区 Agent 的专业子智能体快速路径只加载工作流工具、未加载当前成员集成动作的问题；现在会传递可信成员身份并加载可见的集成工具。
- `search_tools` 不再只覆盖固定应用白名单，后续新增集成动作会自动进入工作流子智能体的发现目录。
- “用钉钉群消息播报当前时间”现在可以先发现真实钉钉动作，再通过 `load_tool_detail` 获取参数并进入工作流编排。

- 钉钉工作区连接已可由 `IntegrationActionBindingService` 按动作绑定动态生成两个 Agent Tool：`dingtalk_send_group_message`、`dingtalk_create_todo`。
- 补齐工作流普通执行、流式执行、Agent 节点和 Workflow Tool 的可信成员透传：登录成员 ID 由服务端注入 `NodeExecutionContext`，工具节点不能从工作流配置伪造 actor。
- 工作流 Tool 节点现在可以加载当前工作区已启用且已暴露的钉钉动作；钉钉发送群消息和创建待办仍沿用 `approval_mode=always`，执行器二次校验连接可见性和 actor。
- 参考 Sim 的集成模型，保留“一个服务 = 动作集合 + 可选触发器”的边界：当前先接入 Action，Webhook/事件 Trigger 作为下一阶段，不把凭据或连接 ID直接暴露给模型。
- 代码证据：`backend/app/core/nodes/base.py`、`backend/app/core/nodes/handlers/_tool.py`、`backend/app/services/workflow_service.py`、`backend/app/api/v1/workflow_stream.py`。
- 下一步验收：在真实钉钉租户中启用动作绑定，创建“开始 -> 工具 -> 结束”工作流，分别验证群消息和待办的审批、执行、幂等、审计与失败回传；再实现钉钉事件 Webhook Trigger。
- 安全边界：工作流工具节点暂时拒绝 `approvalMode=always` 的集成写动作，避免绕过 Agent Runtime 审批；工作流写动作需要下一阶段增加“运行前审批 / 恢复执行”状态机后再开放。
- Agent 节点配置面板已改为从 `GET /api/v1/agents/tools` 动态加载当前成员可见的 Gmail、飞书、钉钉动作，按服务分组并标记需要审批的写动作；不再依赖硬编码动作列表。

## 2026-08-05 工作流钉钉写动作等待审批可见性

- 根据运行日志确认：开始节点和时间节点执行成功后，钉钉群消息节点在调用第三方 API 前进入 `waiting_approval`，因此不会出现该节点的 `Workflow node done` 日志；`Workflow run persisted ... steps=2` 是审批快照已持久化的证据，不是钉钉接口无响应。
- 保留钉钉群消息/待办的 `approval_mode=always` 安全策略；补充前端节点面板在工作流进入 `waiting_approval` 时自动切换到“运行结果”页，直接显示审批内容和“批准并继续”，避免用户误以为运行没有反应。
- 审批通过后调用 `POST /api/v1/workflows/runs/{run_id}/approval`，从保存的 checkpoint 恢复到钉钉工具节点，批准前不会发送群消息。
- 运行日志底部新增待审批横幅，直接显示“批准并继续/拒绝”按钮；不要求用户先选中钉钉节点或切换右侧面板即可处理暂停的工作流。
- 审批请求补充工作流节点 ID；右侧“上次运行”只在当前选中节点就是待审批节点时显示审批卡片，运行日志提供“定位审批节点”，避免开始节点显示钉钉审批。
- 修复工具节点空 JSON 参数阻断上游输入的问题：只有非空 `payload` 才覆盖上游输入；钉钉动作仍必须提供目标群 `robotCode/openConversationId` 以及消息 `title/text`，缺少时会在执行前返回字段校验错误，不会误发消息。
- 参考 Make、Zapier、n8n 的成熟做法，确定第三方资源采用“搭建时选择、运行时映射”：连接负责授权，节点配置负责选择目标群/机器人，消息标题和正文允许映射上游变量；不建议每次运行让用户手动填写 `robotCode` 和群 ID。
- 节点动作选择器现在读取工具 `inputSchema`，选中动作后显示必填参数和“固定资源/上游映射”提示，避免用户只看到运行时 Pydantic 报错。

## 2026-08-05 节点 Schema 与集成动作注册逻辑审计

- 明确两条注册链路：静态工作流节点由后端 `NODE_CATALOG` 与 `NodeRegistry` 注册，前端 `blocks/registry.ts` 负责画布入口和配置面板；第三方动作不新增节点类型，而是按当前成员身份动态生成 `AgentToolDefinition`，统一挂载到 `type=tool` 节点的 `config.tool`。
- 修复运行时工具目录只按动作绑定筛选、未再次校验连接状态的问题：已断开或待重新授权的连接仍保留管理记录，但不会继续进入 Agent/工作流运行时工具注册表。
- 发现待治理项：前后端各维护一份节点 schema，长期可能出现字段、端口和校验规则漂移；建议后续以前端消费 `/api/v1/workflows/node-schemas` 为主，保留前端 registry 仅作为图标、布局和交互补充。
- 该项已于 2026-08-06 关闭：通用插件节点已根据动作 `input_model` 渲染标题、真实字段名、必填项、数组、对象、枚举和可选参数；运行时继续按 schema 复核并兼容历史大小写字段。
- 验证：Python `compileall` 与 `git diff --check` 通过；定向 pytest 因本地环境缺少 `minio` 依赖未能完成收集，未推送远端。

## 2026-08-05 集成资源参数与 Gmail OAuth 网络验收

- 参数设计文档已归档为 `doc/tech/INTEGRATION_RESOURCE_PARAMETER_DESIGN.md`。采用“连接授权 + 搭建时资源选择 + 运行时业务字段映射”：连接保存凭据，工作流节点保存目标资源标识，标题、正文等业务字段可映射上游输出；不将 `robotCode`、`openConversationId` 等基础设施标识放入每次用户输入。
- 工作流和 Agent 均通过当前成员可见且连接状态为 `active` 的动作绑定生成工具；断开或待重新授权的连接保留管理记录，但不进入运行时工具目录。写操作继续逐次审批，审批快照持久化后才恢复执行。
- Gmail OAuth 回调统一使用 `http://localhost:3000/api/v1/integrations/oauth/gmail/callback`；令牌兑换失败已按 `invalid_client`、`invalid_grant`、回调不匹配、网络失败等安全错误码反馈，不暴露授权码、Client Secret 或令牌。
- Gmail 的令牌兑换、刷新、撤销请求支持专用 `INTEGRATION_OAUTH_PROXY_URL`。本地启动脚本新增 `-OAuthProxyUrl`，已对 `http://127.0.0.1:12334` 验证端口可达并可建立至 `oauth2.googleapis.com` 的 HTTPS CONNECT 通道。
- 当前状态：代码与本地网络前置条件已完成；真实 Gmail 账号授权、只读探针和写动作审批验收待使用轮换后的 Client Secret 发起全新授权流程后执行。不得在台账、日志或提交中记录 Secret。

## 2026-08-05 Gmail 真实租户只读探针网络修复

- 真实租户验收显示连接状态和写操作保护通过，但 Gmail 只读探针失败。根因是 OAuth 令牌交换已配置专用代理，`GmailConnectorService` 的 Gmail REST API 请求仍设置 `trust_env=False` 并直连。
- 修复：邮件列表、正文读取、草稿创建和邮件发送全部复用 `INTEGRATION_OAUTH_PROXY_URL`；代理仅改变到 Google 的网络路径，不改变动作绑定、授权范围或写操作逐次审批策略。
- 验证：通过 `httpx` 以 `http://127.0.0.1:12334` 访问 `gmail.googleapis.com`，返回未认证请求预期的 HTTP 401，证明 Gmail API HTTPS 通道可达；请重新执行“真实租户验收”确认只读账户概况探针通过。

## 2026-08-06 Gmail 重启配置修复与“我的插件”体验重构

- 修复本地 `dev.ps1` 在未传 `-OAuthProxyUrl` 时把 `INTEGRATION_OAUTH_PROXY_URL` 覆盖为空的问题；代理可持久配置在被 Git 忽略的 `backend/.env`，命令行参数仍具有更高优先级。`backend/.env.example` 同步给出回调地址和代理配置说明。
- Gmail 真实租户验收不再把 Gmail API 的所有拒绝压缩为“邮件查询失败”：401 明确提示重新授权，403 明确提示 Gmail API 启用或 Scope 不足，429 提示稍后重试，网络失败提示检查代理。凭据、Scope 已通过时会保留在验收报告中。
- “我的插件”调整为任务导向布局：应用设置作为顶层主操作，启用/停用与卸载降为生命周期操作；连接区突出“连接/添加账号”主按钮，将“管理连接”保留为次级入口；验收结果使用成功/失败状态卡片，移动端改为纵向易点击布局。
- 验证：PowerShell 解析、Python `compileall`、Gmail Connector/验收/OAuth 定向测试 `18 passed`、前端 `tsc --noEmit -p frontend/tsconfig.check.json` 与 `git diff --check` 通过。

## 2026-08-06 插件动作、工作流与交互体验收口

- “我的插件”中的 Gmail 邮件浏览从页面底部迁移为右侧工作区抽屉：左侧邮件列表、右侧正文、独立滚动、选中态、搜索、错误和空状态均在当前插件上下文内完成；移动端回落为上下分区。
- 通用插件工具节点改为读取动作 `inputSchema` 生成字段表单。必填和已配置字段优先展示，抄送、密送等未配置可选字段折叠；数组使用统一的增删控件，对象使用键值编辑器，UI 同时显示中文标题和真实 API 字段名。
- Gmail 的 `to`、`subject`、`bodyText`，飞书的 `receiveIdType/receiveId`，钉钉的 `robotCode/openConversationId` 等字段在工作流运行前统一归一化；兼容历史首字母大写写法，数组字段可接收单值，但最终仍由动作 Pydantic schema 严格校验。
- 工作流开始节点默认不再创建必填 `query`。Agent 先判断任务是否需要运行时输入；用户已经在需求中给出的动作参数保存为非必填 start 变量默认值，工具节点映射这些变量，只有确实需要每次补充时才设置“运行时必填”。默认值现可完整进入运行表单和开始节点执行。
- 修复工作流子智能体反复提交 `dryRun: true`：目标工作流、工作区和 dry-run 模式改由外层可信请求强制注入，模型不能覆盖；结构校验通过的 dry-run 被识别为等待用户确认的成功预览，不再重复委派或创建重复节点。
- 助手生成过程和工具调用时间线移动到回复正文之前；生成中的过程面板在滚动容器顶部保持可见，并按相对容器坐标定位，长会话不会误滚到会话开头。
- 插件矩阵复核：Gmail 4 个、飞书 5 个、钉钉 2 个 P0 动作均已接入同一 Agent/工作流执行、可信 actor、动作绑定和审批链路，未发现新的 P0 代码缺口。P1 Webhook/事件触发、资源级 Grant、跨进程刷新锁和 M4 版本治理仍按原里程碑保留，不能以本地测试替代。
- 真实 Gmail 只读补充证据：开发环境中同一 Connection 的邮件列表接口与邮件正文接口分别返回 HTTP 200；日志只记录路由、状态码和耗时，台账不记录邮件正文、Token 或 Secret。该证据不代表发信动作或一键租户验收报告已通过。
- 验证：集成、Connector、OAuth、动作绑定、工作流与权限定向测试 `69 passed, 1 skipped`；前端 `pnpm type-check` 通过；Python `compileall` 与 Ruff 非行长规则检查通过；浏览器桌面及 `390×844` 窄屏回归无横向溢出、无控制台错误；`git diff --check` 通过。

## 2026-08-10 插件版本升级审阅与资源影响分析

### 本轮完成

- IMP-M1 版本治理基础版完成：安装记录继续固定已安装 `version`，目录响应新增 `latestVersion` 与 `updateAvailable`；目录版本变化只产生提示，不静默覆盖现有安装。
- Gmail、飞书、钉钉增加不可变发布快照，记录动作、权限、数据分类与发布说明；保留 `0.9.0` 历史快照用于验证 `1.0.0` 升级差异。其他目录插件在没有历史快照时按“基线未知/高风险”处理，不伪造精确差异。
- 新增影响分析：按工作区统计安装关联的 Connection、已启用且暴露的动作绑定，以及引用该插件动作的工作流；同一工作流的多个节点合并展示。结果排序后连同当前安装版本生成 SHA-256 `impactHash`。
- 新增 `GET /api/v1/integrations/installations/{id}/impact`、`GET /installations/{id}/upgrade-preview` 和 `POST /installations/{id}/upgrade`。升级必须同时提交已审阅的当前版本、目录目标版本、影响哈希和 `confirmed=true`；版本或资源变化会返回冲突并要求重新预览。
- 卸载改为两阶段确认：前端先展示连接、动作和工作流影响；存在依赖时，后端 `DELETE /installations/{id}` 必须收到最新 `expectedImpactHash` 与 `confirmImpact=true`，防止只改前端确认文案就绕过门禁。
- “我的插件”对旧版本显示“当前 → 最新”及升级入口；审阅弹窗展示新增/移除动作、权限、数据分类、发布说明、风险级别和受影响资源。升级和卸载审计补充版本及影响数量，不记录 Secret、Token 或业务正文。
- 当前 Catalog 中三家 Connector 均为 `1.0.0`，所以新安装不会人为显示升级；历史安装或目录后续发布更高版本时入口自动出现。测试使用 `0.9.0 → 1.0.0` 验证流程，没有为了展示功能虚构新发布版本。

### 开源项目借鉴

- Dify 本地参考：`reference-projects/dify/web/app/components/plugins/update-plugin/from-market-place.tsx` 在升级确认框中并列展示原版本与目标版本，并在用户确认后跟踪升级任务；`plugin-detail-panel/detail-header/hooks/use-detail-header-state.ts` 通过 `latest_version !== version` 判断更新提示；后端实现位于 `reference-projects/dify/api/core/plugin/plugin_service.py`。线上对应代码：[Dify 插件市场升级弹窗](https://github.com/langgenius/dify/blob/main/web/app/components/plugins/update-plugin/from-market-place.tsx)；其 [v1.3.0 发布说明](https://github.com/langgenius/dify/discussions/18612) 也明确增加插件新版本 UI 提示。
- n8n 本地参考：`reference-projects/n8n/packages/workflow/src/versioned-node-type.ts` 为不同节点版本保留独立实现，`reference-projects/n8n/packages/workflow/src/workflow.ts` 按工作流节点保存的 `typeVersion` 解析实现。线上对应代码：[VersionedNodeType](https://github.com/n8n-io/n8n/blob/master/packages/workflow/src/versioned-node-type.ts) 与 [workflow.ts](https://github.com/n8n-io/n8n/blob/master/packages/workflow/src/workflow.ts)。
- 本项目只借鉴治理模式，没有复制上游代码：采用 Dify 的“明确提示 + 当前/目标版本 + 显式确认”，并吸收 n8n 的“运行资产继续绑定既有版本”原则；在此基础上增加权限/数据分类差异、工作区资源影响和快照哈希门禁，适配本项目的 Connection、Action Binding、Workflow 与审计模型。

### 代码与验证证据

- 后端：`backend/app/services/integration_catalog_service.py`、`backend/app/services/integration_installation_service.py`、`backend/app/schemas/integration_installation.py`、`backend/app/api/v1/integrations.py`。
- 前端：`frontend/lib/integrations.ts`、`frontend/components/workspace/integrations-hub.tsx`、`frontend/app/integrations/page.css`。
- 测试：完整集成模块回归 `49 passed`；本次 Python 文件 Ruff 全部通过，`compileall` 通过；本次两个前端文件的 TypeScript 定向编译诊断通过，`git diff --check` 通过。
- Web 全量 `tsc --noEmit` 当前仍被本轮之外的既有问题阻断：`frontend/blocks/registry.ts` 存在重复对象属性，`frontend/components/workflow/editors/iteration-config-editor.tsx` 的 Edge 类型与可空 `sourceHandle` 不一致；输出未指向本次集成文件。仓库 ESLint 9 尚未提供 `eslint.config.*`，不能作为本轮通过证据。

### 剩余边界与下一步

- 该阶段记录在本轮前尚未完成 IMP-M4；2026-08-11 已补 Ed25519 签名归档、兼容门禁、确定性静态扫描和显式回滚 UI/API 主链。当前扫描覆盖发布目录白名单、符号链接、大小、标识符、动作命名空间及元数据约束；SBOM、病毒/恶意代码或容器扫描、CI/HSM/KMS 密钥托管与灾备演练仍待实施。
- 影响哈希继续提供资源快照乐观并发保护；2026-08-11 已增加安装记录行锁、独立开始记录、主事务成功提交和失败后独立事务恢复记录，能串行化同一安装的升级/回滚。连接、动作与工作流的独立变更尚未统一遵循安装锁协议，后续需扩展资源变更锁或串行化事务门禁。
- 当前严格 SemVer 只接受三段数字版本，不处理预发布标签；后续 Catalog 服务化时统一引入成熟 SemVer 解析与升级通道策略。
- 下一实现顺序：将 M4 应用层能力接入 CI/KMS 与制品平台，随后推进 P1 Gmail/飞书/钉钉事件 Webhook；真实租户验收仍按本台账门禁独立执行。

## 2026-08-10 11 个插件统一应用配置与 MCP/账号授权调研

### 本轮问题结论

- 根因确认：市场有 11 个插件，但后端 `IntegrationProvider`、Provider Config Service 和前端配置入口只注册 Gmail、飞书、钉钉，导致 Outlook 等 8 个插件只能安装/查看详情，无法打开应用配置。
- 本轮新增统一 Provider Registry，覆盖 Gmail、飞书、钉钉、企业微信、微信公众号、Outlook、GitHub、Slack、Notion、Google Calendar、Microsoft Teams 的授权模式、动态凭据字段、说明、步骤和运行类型。
- 前端移除三家白名单和固定双字段表单。所有已安装插件均有“配置应用/应用设置”入口，Outlook 可填写 Tenant ID、Client ID、Client Secret，Slack/Teams/微信等按各自字段动态渲染。
- 结构化凭据继续经过现有模型的服务端加密列保存；更新时空值保留旧密文，Overview/API 不返回任何凭据值，未知字段直接拒绝，审计只记录字段名。
- Gmail、飞书、钉钉继续标记为 `native_connector`；其余 8 个标记为 `configuration_only`。聚合状态新增 `configuration_saved`，市场把动作数标为“规划动作”，详情和“我的插件”明确提示“运行连接待接入”，不把可配置误报为可运行。
- 当前结构化凭据暂时复用现有加密 `client_secret` 列保存白名单 JSON，没有新增明文字段；长期应迁移到独立、版本化的 Credential Vault。

### 开源方案与决策

- 账号授权与 MCP 接入方案已归并到[插件集成架构](../tech/PLUGIN_INTEGRATION_ARCHITECTURE.md)和[SaaS 连接器架构](../tech/SAAS_CONNECTOR_ARCHITECTURE.md)。
- 安全结论：不实现第三方账号密码收集。用户点击连接后应在 Google、Microsoft、钉钉、GitHub 等官方页面输入账号、密码和 MFA，本项目只接收 OAuth 授权码/Token；API Key/Webhook 由管理员最小权限配置。
- 钉钉：优先借鉴本地 `reference-projects/dingtalk-workspace-cli` 的浏览器登录、Device Flow、多账号 Profile、Token 刷新和 MCP 服务发现；该仓库来自钉钉官方开源组织。
- Google：保留现有 Gmail OAuth 基础设施，Google Calendar 优先复用同一 Token/Scope 模型；Google 官方 `google/mcp` 已列出 Workspace 开源 MCP，可作为后续广覆盖参考。
- GitHub/Notion：优先评估官方 MCP Server；GitHub 支持浏览器 OAuth/设备码/PAT，Notion 支持 stdio/Streamable HTTP 和 Integration Token。
- Microsoft：企业租户评估官方 Mail/Calendar/Teams 远程 MCP；普通 Outlook/Teams 以 Microsoft Graph OAuth Connector 兜底。
- 通用平台：Nango 最适合作为多租户 OAuth Broker 候选但需 Elastic License/免费版能力评审；Activepieces 适合借鉴 Piece→MCP 与审批；Composio 可最快覆盖长尾插件但依赖托管后端和外部令牌托管，只作为显式启用的可选云模式。

### 代码证据

- Provider 注册与安全保存：`backend/app/services/integration_provider_registry.py`、`backend/app/services/integration_provider_config_service.py`、`backend/app/schemas/integration_provider_config.py`。
- 状态与目录能力：`backend/app/services/integration_setup_status_service.py`、`backend/app/services/integration_catalog_service.py`、`backend/app/schemas/integration_setup.py`、`backend/app/schemas/integration_catalog.py`。
- API 与审计：`backend/app/api/v1/integrations.py`。
- 前端：`frontend/lib/integrations.ts`、`frontend/components/workspace/integrations-hub.tsx`。
- 测试：`backend/tests/test_integration_provider_config_service.py`、`backend/tests/test_integration_setup_status_service.py`、`backend/tests/test_integration_catalog_service.py`。

### 验证

- 全部集成相关后端回归：`53 passed, 1 skipped`；跳过项为既有环境条件测试。
- 本轮 Python 文件 Ruff 检查全部通过。
- 本次两个前端文件的 TypeScript 定向编译诊断通过。
- Web 全量 TypeScript 仍被本轮之外既有问题阻断：`frontend/blocks/registry.ts` 重复对象属性，以及 `frontend/components/workflow/editors/iteration-config-editor.tsx` Edge 类型不兼容；错误未指向集成文件。
- 项目 ESLint 9 未提供 `eslint.config.*`，因此不能把 ESLint 作为通过证据。

### 下一步顺序

1. Outlook 实现 Microsoft Entra Authorization Code + PKCE 和 Graph Mail 验收。
2. GitHub 接官方 MCP OAuth；Notion 接官方 MCP sidecar/HTTP。
3. 钉钉以 dingtalk-workspace-cli 做 Device/OAuth + 服务发现 POC，同时保留当前企业 App Connector。
4. Nango 自建版做多租户 OAuth POC并完成许可证评审；Activepieces/Composio 只作为 sidecar或可选云模式评估。

## 2026-08-10 Google Calendar 1.0.0 原生 Connector

### 本轮完成

- Google Calendar 从 `0.1.0 configuration_only` 升级为 `1.0.0 native_connector`。新安装直接使用 1.0.0；已安装 0.1.0 不会被静默提升，必须先审阅新增的 4 个动作、2 个 OAuth Scope 和 3 类数据分类后显式升级，旧版在聚合状态中不会误显示为可连接。
- 复用 Gmail 的 Google Authorization Code + PKCE 基础设施，但为 Calendar 使用独立回调 `/api/v1/integrations/oauth/google-calendar/callback`、独立一次性 state 和 `calendar.readonly` / `calendar.events` Scope。Token 只保存在服务端 Connection Credential 中，支持过期前刷新、撤销和 `reauth_required`。
- 新增 Calendar API Adapter：查询事件、查询多个日历忙闲、创建事件、更新事件。返回值只保留事件 ID、标题、时间、有限长度说明、参与人状态和链接，不返回访问令牌；创建事件从幂等键生成稳定的 Google event ID。
- 新增 4 个显式动作：`google-calendar.list_events`、`google-calendar.find_free_time`、`google-calendar.create_event`、`google-calendar.update_event`。读取动作不要求审批；创建和更新在动作绑定、Agent Runtime 与 `full_access` 模式下仍逐次强制审批。
- 新增只读租户验收：校验连接、Token、双 Scope，并调用 `calendars/primary`；验收不会创建或更新日程。插件中心支持保存 Google OAuth Web 应用、显示准确回调地址、发起个人授权、管理连接、执行验收和逐项启停动作。
- 兼容 0.1.0 已保存的结构化 OAuth 配置：升级后可继续读取旧 JSON 白名单凭据，用户下次保存时迁移到原生双字段存储格式，不要求重新暴露或手工复制 Secret。

### 安全与运行边界

- 本项目不收集 Google 账号密码或 MFA；用户只在 Google 官方授权页登录。本项目保存的是工作区管理员配置的 OAuth Client 与用户授权后返回的 Token。
- `calendar.events` 只作为创建/更新动作的服务端 Scope 门禁；连接存在并不自动开放动作，动作必须由连接 owner 显式启用。个人 Calendar Connection 不能被同工作区其他成员枚举或调用。
- 创建事件要求 8 字符以上幂等键，参与人地址规范化并去重；更新事件至少包含一个变更字段，开始/结束时间必须同时提交。401、403、404、409、429 和 Calendar API 未启用均返回脱敏、可操作的错误信息。
- 当前仅完成代码与自动化验收，尚未使用真实 Google 测试账号形成 Calendar 一键验收报告，也未执行专用测试日历的创建/更新复验，因此不能标记真实租户通过。

### 代码与验证证据

- 后端：`backend/app/services/google_calendar_connector_service.py`、`backend/app/services/integration_oauth_service.py`、`backend/app/services/integration_action_binding_service.py`、`backend/app/services/integration_acceptance_service.py`、`backend/app/api/v1/integrations.py`。
- 目录与兼容：`backend/app/services/integration_catalog_service.py`、`backend/app/services/integration_provider_registry.py`、`backend/app/services/integration_provider_config_service.py`、`backend/app/services/integration_setup_status_service.py`。
- 前端：`frontend/lib/integrations.ts`、`frontend/components/workspace/integrations-hub.tsx`。
- Calendar、既有集成与数据库修复迁移定向回归：`54 passed`；本轮相关 Python 文件 Ruff 检查通过，`git diff --check` 通过。
- 数据库检查已关闭既有漂移：新增前向修复迁移 `20260810_0045`；统一迁移链为工作流调度 `0042/0043`、Graph RAG `0044`、API Key schema 修复 `0045`。本地 PostgreSQL 已校准并升级至唯一 head `20260810_0045`；`workflow_tool_api_keys.created_at/updated_at` 已收紧为非空，`key_prefix` 索引已补齐；工作流调度模型补回 `uq_workflow_schedules_workflow_source_node` 唯一约束，与 `0043` 迁移保持一致。`alembic check` 返回 `No new upgrade operations detected`。
- 后端全量回归最终为 `413 passed, 1 skipped`；同步更新 SSE/路由/Workspace Agent 的旧测试契约，并为普通 `/agents/chat` 补齐可信 actor 上下文回归，当前仅有 `.pytest_cache` 目录 ACL 导致的非功能性警告。
- Web 全量 TypeScript 检查 `pnpm --filter @qianzhi/frontend type-check` 已通过。

### 下一步顺序

1. 使用专用 Google 测试账号和测试日历执行 OAuth、只读探针、查询/忙闲、创建/更新及审批全链路验收，只记录脱敏报告。
2. 实现 Outlook 的 Microsoft Entra Authorization Code + PKCE、Graph Mail 只读验收和受控邮件动作。
3. 接入 GitHub 官方 MCP OAuth 与 Notion 官方 MCP sidecar/HTTP；随后推进钉钉用户授权/服务发现 POC。
4. 延续 IMP-M4 的签名发布物、兼容性门禁、版本归档和回滚；真实租户与供应链治理不得由单元测试替代。

## 2026-08-11 Outlook 1.0.0 原生 Connector

### 本轮完成

- Outlook 从 `0.2.6 configuration_only` 升级为 `1.0.0 native_connector`。新安装直接使用 1.0.0；旧安装必须审阅新增的 4 个动作、Graph 委托权限和数据分类后显式升级，不会被静默提升。
- 新增 Microsoft Entra v2 Authorization Code + S256 PKCE：按应用配置选择租户端点，使用独立回调、一次性 state 和服务端 PKCE verifier；Token 仅以现有 Connection Credential 加密保存，支持过期前刷新、refresh token 轮换和 `reauth_required`。
- 新增 Microsoft Graph Mail Adapter：搜索邮件、读取纯文本正文、创建草稿和直接发送邮件。返回数据经过白名单裁剪，正文最多 20,000 字符，不返回 access/refresh token。
- 新增 4 个显式动作：`outlook.search_messages`、`outlook.read_message`、`outlook.create_draft`、`outlook.send_message`。读取动作不要求审批；草稿和发送在 `full_access` 下仍逐次强制审批，并在绑定与执行时复核连接 owner、可信 actor 和 Scope。
- 新增只读租户验收：校验连接、Token 和 `Mail.Read`、`Mail.ReadWrite`、`Mail.Send`，调用收件箱概况探针；验收不会创建草稿或发送邮件。
- 修复原生 Provider 配置存储只兼容双字段的问题：Outlook 的 Tenant ID、Client ID、Client Secret 使用结构化加密格式保存，Secret 留空更新可保留旧值，未知字段仍被拒绝。
- 集成中心支持保存 Entra Web 应用、展示准确回调地址、发起个人授权、管理连接、执行验收和逐项启停 Outlook 动作。

### 官方契约与安全边界

- 实现遵循 Microsoft 官方的 [OAuth 2.0 Authorization Code + PKCE](https://learn.microsoft.com/en-in/entra/identity-platform/v2-oauth2-auth-code-flow)、[Microsoft Graph 委托授权](https://learn.microsoft.com/en-us/graph/auth-v2-user)和 [refresh token 生命周期](https://learn.microsoft.com/en-us/entra/identity-platform/refresh-tokens)契约。
- 本项目不收集 Microsoft 账号密码或 MFA；用户仅在 Microsoft 官方登录页完成身份验证。本项目保存管理员配置的 OAuth Client 和授权后返回的 Token。
- 采用 Microsoft Graph 委托权限而非应用权限。连接存在不代表动作自动开放，所有动作仍需连接 owner 显式绑定；个人 Outlook Connection 不能被同工作区其他成员枚举或调用。
- `Mail.ReadWrite` 只开放草稿创建，`Mail.Send` 只开放发送；收件人地址在服务端校验、规范化和去重。Graph 错误被映射为脱敏消息，不透出上游响应体或凭据。
- 当前断开操作删除本地加密 Credential 并禁用连接。Microsoft 没有面向应用的单 refresh token 精确撤销接口，因此断开不宣称会退出用户全部 Microsoft 会话；组织管理员仍可通过 Entra 撤销用户授权。
- P0 不支持附件、HTML 正文、共享邮箱/代理邮箱和事件订阅。草稿/发送现要求调用方提供执行幂等键：成功结果可持久化回放；相同键不同内容拒绝；处理中、进程中断或上游超时等结果不确定状态 fail closed，要求人工核对邮箱后处置，不再自动重试。
- 当前仅完成代码与自动化验收，尚未用真实 Microsoft 测试账号形成一键验收报告，也未执行专用测试邮箱的草稿/发送复验，不能标记真实租户通过。

### 代码与验证证据

- 后端：`backend/app/services/outlook_connector_service.py`、`backend/app/services/integration_oauth_service.py`、`backend/app/services/integration_action_binding_service.py`、`backend/app/services/integration_acceptance_service.py`、`backend/app/api/v1/integrations.py`。
- 目录与配置：`backend/app/services/integration_catalog_service.py`、`backend/app/services/integration_provider_registry.py`、`backend/app/services/integration_provider_config_service.py`。
- 前端：`frontend/lib/integrations.ts`、`frontend/components/workspace/integrations-hub.tsx`。
- Outlook 专项回归 `16 passed`；全部集成与 Connector/安全回归 `93 passed`；后端全量回归 `432 passed, 1 skipped`。前端 TypeScript 检查通过。
- Outlook 本轮复用现有加密 Credential/Connection 表，无需新增迁移。后续 Graph RAG `20260811_0046` 已应用到本地数据库；本轮同步迁移列注释到 ORM 元数据后，数据库与唯一 head 一致，`alembic check` 返回 `No new upgrade operations detected`。

### 下一步顺序

1. 使用专用 Microsoft 测试账号、Entra Web 应用和测试邮箱执行 OAuth、只读探针、搜索/正文、草稿/发送及审批全链路验收，只保存脱敏报告。
2. 接入 GitHub 官方 MCP OAuth 与 Notion 官方 MCP sidecar/HTTP；随后推进钉钉用户授权/服务发现 POC。
3. 推进 Outlook/Gmail P1 邮件事件订阅，并在真实测试邮箱验收中复核人工核销与原执行键安全重试。
4. 延续 IMP-M4 的签名发布物、兼容性门禁、版本归档和回滚。

## 2026-08-11 GitHub 1.0.0 官方远程 MCP Connector

### 本轮完成

- GitHub 从 `0.3.7 configuration_only` 升级为 `1.0.0 native_connector`。旧安装不会静默升级，必须审阅新增的 4 个动作、`repo`/`read:user` Scope 和三类数据分类后显式升级。
- 新增 GitHub OAuth App Web Flow + S256 PKCE：使用独立回调、10 分钟一次性 state 和服务端 verifier；用户只在 GitHub 官方页面登录，本项目不收集 GitHub 密码或 MFA。
- OAuth access token、可选 refresh token 和过期时间只保存在现有加密 Integration Credential 中，不写入可通过 MCP 管理 API 回显的 `workspace_mcp_servers.headers`。
- 新增 GitHub 官方远程 MCP 适配器，固定访问 `https://api.githubcopilot.com/mcp/`，并在服务端强制 `X-MCP-Readonly: true`、限定 `context,repos,issues` toolset 和四个工具允许清单。
- 新增 4 个显式只读动作：`github.get_me`、`github.search_repositories`、`github.get_file_contents`、`github.list_issues`。所有动作仍需 Connection owner 显式绑定，执行时复核可信 actor、连接状态和 Scope。
- 新增只读租户验收：检查 Token、`repo`/`read:user`，再调用官方 MCP `get_me`；验收不会创建 Issue、修改文件、创建 PR 或调用其他写工具。
- 插件中心支持配置 GitHub OAuth App Client ID/Secret、显示回调地址、发起授权、管理连接、执行验收和逐项启停四个 MCP 动作。

### 官方契约与安全边界

- GitHub 官方说明远程 MCP Server 要求 Authorization Token，但服务器本身不提供登录服务，宿主应用必须通过 GitHub App/OAuth App 或 PAT 取得 Token，参见 [Host Integration Guide](https://github.com/github/github-mcp-server/blob/main/docs/host-integration.md)。
- 远程服务端点、OAuth/PAT 两种接入方式和本地 Server 方案来自 [GitHub 官方 MCP Server](https://github.com/github/github-mcp-server)；远程配置 headers 和只读开关来自 [Remote Server 文档](https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md)。
- P0 选择 GitHub OAuth App，是为了实现“配置 Client ID/Secret 后用户点击登录”的产品流程。OAuth App 的 `repo` Scope 较宽，不能像 GitHub App installation permissions 那样细分到只读 Contents/Issues；因此服务端同时强制远程 MCP 只读模式和工具允许清单。后续企业版应优先迁移 GitHub App 并限制仓库安装范围。
- 官方 MCP 工具名可能随上游演进；当前只允许四个已核对的稳定工具，不自动暴露远程服务发现到的其他工具。返回文本最多 30,000 字符，不返回 Token，也不记录仓库正文到集成审计。
- OAuth App Token 通常长期有效；如果上游返回 GitHub App 风格的过期 Token/refresh token，当前生命周期服务支持刷新和 refresh token 轮换。断开时先调用 GitHub OAuth Application Token 撤销接口，再删除本地 Connection；远程撤销失败不会阻止本地断开。
- 当前仅完成代码与 Mock 自动化验收，尚未用真实 GitHub OAuth App、私有测试仓库、组织 SSO/OAuth App 策略形成验收报告，不能标记真实租户通过。

### 代码与验证证据

- OAuth 与 MCP：`backend/app/services/github_oauth_service.py`、`backend/app/services/github_mcp_connector_service.py`。
- Catalog、配置、动作与验收：`backend/app/services/integration_catalog_service.py`、`backend/app/services/integration_provider_registry.py`、`backend/app/services/integration_action_binding_service.py`、`backend/app/services/integration_acceptance_service.py`。
- API 与前端：`backend/app/api/v1/integrations.py`、`frontend/lib/integrations.ts`、`frontend/components/workspace/integrations-hub.tsx`。
- GitHub 专项回归 `9 passed`；全部集成相关回归 `108 passed, 1 skipped`；当前后端全量回归 `454 passed, 1 skipped`；前端 TypeScript 检查和 GitHub 相关 Ruff 均通过。
- 数据库和仓库唯一 head 均为 `20260811_0046`。本轮 GitHub 复用现有加密 Credential/Connection 表，无新增迁移；同步 Graph 0046 列注释到 ORM 元数据后，`alembic check` 返回 `No new upgrade operations detected`。

### 下一步顺序

1. 使用专用 GitHub OAuth App、测试账号和测试仓库执行登录、`get_me`、仓库搜索、文件读取、Issue 列表及动作绑定全链路验收，只保存脱敏报告。
2. 接入 Notion 官方远程 MCP/OAuth，复用本轮“加密 Connection Token + 托管 MCP allowlist”适配模式。
3. 推进钉钉用户授权/服务发现 POC，并保留现有企业 App Connector。
4. 完成 OAuth 刷新分布式锁、MCP 上游工具版本兼容检查，以及 IMP-M4 签名发布物、版本归档和回滚。

## 2026-08-11 Notion 托管 MCP、钉钉用户授权 POC 与 IMP-M4 收口

### 本轮完成

- **运行 Connector/MCP 增至 7 家、动作增至 26 个**：Notion 1.0.0 从 configuration-only 升级为官方托管 MCP 原生连接；剩余 configuration-only 为企业微信、微信、Slack、Microsoft Teams 4 家。
- **Notion OAuth/MCP**：完成 Protected Resource/Authorization Server 元数据发现、动态客户端注册、PKCE、`resource` 参数、加密 OAuth state metadata、加密 Connection Token/refresh token、刷新/撤销、前端 OAuth 回归和三动作显式绑定；上游新增工具不会自动进入 Agent。
- **GitHub 全链路验收入口**：验收请求可提供专用测试仓库参数并显式启用四个只读动作绑定，按生产 Agent 工具路径执行 `get_me`、仓库搜索、文件读取和 Issue 列表；验收结果不保存账号、仓库、文件、Issue 或 MCP 原始输出。当前环境没有专用 OAuth App/测试账号/测试仓库，真实调用仍为 BLOCKED，脱敏报告见 `doc/acceptance/GITHUB_MCP_ACCEPTANCE_2026-08-11.md`。
- **钉钉用户授权 POC**：新增受管理员保护的服务发现接口；默认返回官方能力离线基线，启用时只允许 `dws schema --all --format json`，具有 20 秒/5 MB 限制，只保存 Schema SHA-256。现有企业 App Connector 保留，未改写其凭据和动作。
- **OAuth 刷新分布式锁**：Gmail、Google Calendar、Outlook、GitHub、Notion、飞书/钉钉企业连接刷新统一使用 Redis owner-token 锁；Redis 不可用时回退到现有数据库凭据行锁。
- **MCP 兼容门禁**：客户端首选协议升级到 `2025-11-25`；GitHub/Notion 每次连接后检查协商协议、tools/list、语义别名和 object 输入 Schema，不兼容时 fail closed。
- **IMP-M4**：归档 18 个不可变版本 manifest、静态 scan report 和 Ed25519 signature；签名信封 v2 同时覆盖 manifest/scan SHA-256、key ID 与签署时间。安装/升级/回滚前必须校验目录快照、文件白名单、扫描结论、可信公钥生命周期和签名。市场卡片展示签名状态并提供最近旧版本回滚入口，影响审阅确认后才允许执行；私钥不写入仓库，后续发布通过 `backend/scripts/publish_integration_release.py` 从外部密钥注入。
- **数据库**：新增 `20260811_0048`，`integration_oauth_states.oauth_metadata` 使用 `EncryptedString(4096)`；本地 PostgreSQL 已从 `0047` 升级到单一 head `0048`，打包 init.sql 已同步幂等 guard。

### 验证证据

- 后端针对性测试：签名扫描/密钥生命周期与安装回滚联合回归 `16 passed`；最终全量回归：`484 passed, 1 skipped`。
- 前端：`npm run type-check` 通过。
- Alembic：单一 head `20260811_0048`，本地数据库 current 为 `20260811_0048`。
- 签名归档：18 个 manifest、18 个 scan report、18 个 signature；全量签名/扫描验证，以及 manifest、scan、额外文件和撤销密钥篡改拒绝测试通过。
- 方案文档：`doc/tech/NOTION_MCP_DINGTALK_USER_AUTH_POC.md`。

### 仍待真实环境完成

1. 使用专用 GitHub OAuth App、测试账号和测试仓库执行真实登录与四项 MCP 调用；当前不能用 Mock/单测替代真实租户结论。
2. 使用专用 Notion 测试工作区完成官方 OAuth、Token 刷新、`get_self/search/fetch` 真实调用和撤销回归。
3. 安装并固定受信任 `dws` 版本，在钉钉测试租户完成浏览器回环/设备码登录、Profile 隔离和只读服务发现。
4. 发布密钥应迁移到 CI/HSM/KMS，并补 SBOM、病毒/恶意代码或容器扫描、平台托管密钥轮换、跨版本数据库迁移回滚与灾备演练；本轮完成的是 IMP-M4 的应用层签名、静态扫描和回滚主链，不等同于完整供应链平台。
## 2026-08-11 IMP-M4 签名扫描、密钥生命周期与回滚 UI

### 本轮完成

- 安装记录 API 新增 `releaseSignatureStatus`、`releaseManifestSha256`、`rollbackAvailable` 和 `rollbackTargetVersion`；默认选择严格小于当前版本的最近不可变归档，缺少旧版本或签名异常时关闭回滚入口。
- “我的插件”卡片显示发布签名验证状态；存在可回滚版本时，可打开影响审阅弹窗查看当前/目标版本、连接、动作绑定、工作流、移除动作、权限和数据范围，显式确认后才调用回滚 API。
- 发布归档升级为签名信封 v2：签名同时覆盖 manifest 与 scan report 的 SHA-256、key ID 和签署时间；发布目录只允许 `manifest.json`、`scan.json`、`signature.json`，拒绝符号链接、超限文件和未归档可执行文件。
- 静态扫描固定检查插件/版本标识符、动作 ID 命名空间、动作/权限/数据分类数量与长度等约束。可信密钥支持 `active`、`retired`、`revoked`/禁用状态和有效期；active/retired 可验证历史签名，撤销、禁用或签署时间越界均 fail closed。
- 基线脚本支持 `--refresh-signatures` 生成 v2 归档；发布脚本只接受与 active 可信公钥匹配的外部 Ed25519 私钥，归档路径已存在时拒绝覆盖。

### 验证与剩余边界

- Ruff 通过；前端 `npm run type-check` 通过；后端全量回归 `484 passed, 1 skipped`。
- 18 个已归档版本均具有 manifest、scan report 和 signature；已覆盖合法验证、manifest/scan 篡改、额外文件、撤销密钥、自动选择最近旧版本和无旧版本拒绝。
- 当前为仓库内应用层确定性静态扫描，不替代独立 SBOM、病毒/恶意代码或容器扫描；私钥仍需由 CI/HSM/KMS 注入，制品仓库 WORM/灾备和数据库迁移回滚仍待平台化。
- GitHub、Notion 与钉钉真实租户验收仍需要专用账号、应用和测试资源；本轮没有以 Mock 或自动化测试替代真实验收结论。
## 2026-08-11 Outlook 写动作持久化幂等

### 本轮完成

- outlook.create_draft 与 outlook.send_message 新增必填 idempotencyKey；同一次用户确认或工作流重试必须复用同一键，不再依赖单进程内存缓存。
- 新增 integration_action_executions 持久化记录和 20260811_0049 迁移。唯一键按 Connection、Action 和执行键 SHA-256 隔离；数据库不保存原始执行键、收件人、主题或正文，只保存请求摘要、最小结果和安全错误码。
- 远程调用前使用独立短事务提交 in_progress 占位，并发请求只能有一个执行者。成功后保存最小结果并支持安全回放；同一执行键对应不同请求摘要时直接拒绝。
- Microsoft Graph 明确且非 408 的 4xx 拒绝记为 failed，允许修复原因后复用同一执行键重试；408、5xx、网络超时、连接中断、成功响应无法解析或进程在回写前中断均保持 uncertain/in_progress 并 fail closed，禁止自动重发。
- 打包数据库初始化脚本增加 0049 兼容 guard；仅在工作区、用户和 Connection 基础表存在时创建执行表，正式部署仍以 Alembic 为准。

### 验证与剩余边界

- 新增成功持久化、成功回放、远端调用不重复、结果不确定阻断、明确拒绝可重试、执行键内容冲突、408/5xx 不确定性和状态决策测试；定向回归 13 passed，后端全量回归 492 passed, 1 skipped，相关 Ruff 检查通过。仓库与本地 PostgreSQL 均为唯一 head 20260811_0049，alembic check 返回 No new upgrade operations detected。
- uncertain 或超过 5 分钟的 in_progress 记录现可由具有 integration.manage 权限的管理员在人工核对“草稿箱/已发送”后核销；系统不自动清理或自动推断结果，核销成功、确认未执行和后续原键重试均保留审计边界。
- 本轮未执行真实 Microsoft 租户写入，不能替代专用测试邮箱下的 OAuth、审批、草稿和发送全链路验收；P1 邮件事件订阅仍未完成。
## 2026-08-11 Outlook 不确定写入管理员人工核销

### 本轮完成

- 新增受 integration.manage 能力保护的待核销列表与核销 API；写操作同时要求 CSRF，普通成员不能读取或修改其他用户的个人 Outlook 写入记录。
- 列表只返回执行记录 ID、动作、状态、尝试次数、安全错误码和时间，不返回收件人、主题、正文、请求摘要、原始执行键或执行键哈希。
- uncertain 记录可在人工检查邮箱后核销；in_progress 必须超过 5 分钟保护期，避免管理员与仍在运行的 Graph 请求竞态。
- “确认已执行”按动作强制匹配证据：创建草稿只能选择 draft_found，发送邮件只能选择 sent_item_found；核销后状态变为 succeeded，相同执行键仅回放最小结果。
- “确认未执行”必须选择 not_found，核销后状态变为 failed，允许在重新审批后使用原执行键重试。状态变化使用行锁，已核销记录拒绝重复处理。
- 每次核销写入 integration.action_execution_reconciled 审计，记录 Connection、动作、证据类型、决议和最终状态，不记录邮件内容。
- 插件中心 Outlook 连接抽屉新增“待核销写入”入口，展示保护期、脱敏记录和两个显式确认动作；提交前再次提示管理员先检查草稿箱或已发送。
- 同步补齐后端 IntegrationActionId Schema 中既有 Outlook、GitHub 和 Notion 动作，避免这些动作绑定响应被旧 Literal 契约拒绝。

### 验证与剩余边界

- 人工核销隔离、脱敏、保护期、证据匹配、成功回放、确认未执行后重试、非 Outlook 拒绝和权限/CSRF 契约定向回归 19 passed；后端全量回归 501 passed, 1 skipped，相关 Ruff 与 Web TypeScript 检查通过。仓库与本地 PostgreSQL 均为唯一 head 20260811_0049，alembic check 返回 No new upgrade operations detected。
- 本轮复用 20260811_0049 执行表，无新增迁移。仍需在专用 Microsoft 测试邮箱中执行真实 Graph 超时/人工核对/核销/原键重试演练；自动化测试不能替代该真实租户结论。
- Outlook/Gmail P1 邮件事件订阅仍未完成。
## 2026-08-11 IMP-M4 发布事务行锁与失败恢复记录

### 本轮完成

- 升级和回滚在最终版本、影响哈希和签名校验前，使用 “SELECT ... FOR UPDATE” 锁定当前工作区的安装记录；同一安装的并发发布操作不再同时越过版本检查。
- 新增 “integration_release_operations” 与 Alembic “20260811_0050”。每次升级/回滚先由独立短事务写入 “in_progress”；版本变更、动作停用、成功状态和成功审计在同一主事务提交；主事务失败或提交前异常时，回滚后由独立事务记录 “failed”。
- 恢复记录只保存工作区、安装、插件、操作类型、起止版本、影响摘要哈希、稳定错误码和恢复建议；不保存原始异常、凭据、Token、配置或发布物内容。未知错误统一收敛为 “internal_error”。
- 新增 “GET /api/v1/integrations/installations/{installation_id}/release-operations”，要求 “integration.manage”，按工作区和安装隔离，最多返回最近 50 条。
- “我的插件”新增“发布记录”面板，展示升级/回滚版本、时间、完成/失败/执行中状态和脱敏恢复原因；超过 5 分钟仍为 “in_progress” 的记录显示“执行中断待复核”，提示先核对安装版本再重新获取预览。
- 发布操作开始、失败以及既有成功操作均写入审计，审计只包含 Operation ID、安装/插件、版本、稳定错误码和恢复动作。

### 验证与剩余边界

- 发布治理定向回归 “17 passed”；本轮提交前将集成目录/Provider、OAuth/MCP、发布治理、Graph RAG 和迁移基线合并复验为 “89 passed, 1 skipped”，相关 Ruff、Python 编译和 Web TypeScript 检查通过。
- 发布操作表由 “20260811_0050” 提供；随后 Workspace Agent 迁移顺延为 “20260817_0051”，仓库保持唯一 Head。首次验证发现并修复 PostgreSQL 63 字符索引名限制，失败迁移因事务 DDL 完整回滚；重跑后 “alembic check” 返回 “No new upgrade operations detected”。打包 “init.sql” 已同步两类表及幂等索引。
- 后端全量 pytest 本轮在收集阶段因本地虚拟环境缺少既有依赖 “trafilatura” 被阻断，27 个依赖 Web Fetch/Workflow 导入链的测试未执行；本轮没有将该环境阻断误报为代码回归或全量通过。
- 安装行锁已串行化同一安装的升级/回滚，但连接、动作绑定和工作流资源写入尚未统一获取该锁。下一阶段应让影响资源变更遵循同一锁协议，或为最终影响校验采用可验证的串行化事务，并增加崩溃后 “in_progress” 记录的管理员显式终止/重试操作。
- CI/HSM/KMS、SBOM、独立恶意代码扫描、制品仓库灾备和跨版本数据库迁移回滚仍是 IMP-M4 平台化待办；本轮不将应用层恢复记录等同于完整供应链平台。
