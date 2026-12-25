# 插件、Skill 与 MCP 生态产品规划

> 文档元数据：文档版本 3.0｜适用产品版本 V3（继承的模块要求，需按现版验收）｜状态 补充参考；不进入默认上下文｜更新时间 2026-12-25｜上级入口 [模块索引](README.md)
>
> 原始版本/验收依据（历史，不代表 V3 当前交付）：文档版本 v2.0｜适用版本：V2｜状态：继承基线，企业生态治理增量持续规划｜更新时间：2026-09-07｜上级入口：[V2 产品规划](README.md)

> 本文仅保留仍有利用价值的需求、边界、接口和验收细节。旧 V1/V2 实现、排期、完成状态只作历史证据，现行判断以 [V3 产品总纲](../PRODUCT_DIRECTION.md)、[V3 工作包](../../product/v3-AgentOS-需求拆解与排期.md)、[代码事实](../../CODE_SYNC_BASELINE.md) 为准；未核实部分不得自动当成当前需求或已交付能力。


> 继承说明：V2 完整继承下文 V1 插件、Skill 与 MCP 产品要求，并增加真实租户、资源级授权、供应链安全、Webhook 和企业连接器治理。技术实现统一见[插件与集成架构](../../tech/integrations/PLUGIN_INTEGRATION_ARCHITECTURE.md)。

版本：V1.1

更新时间：2026-08-23（按 Registry 搜索、安装预览和当前 trace 能力复核）

状态：V1 接入、市场与应用层治理主链已封板；企业级生态治理进入 V2

版本边界：V1 用少量真实 Skill/MCP/Connector 证明扩展能力，并保留 OAuth、写动作审批、签名归档、静态扫描、升级/回滚和调用 Trace 的应用层安全基线；通用企业 Credentials、完整 MCP Host、七家真实租户全覆盖、独立恶意代码扫描和企业供应链治理进入 [V2 产品规划](README.md)。

## 1. 模块定位

插件与集成模块让工作区在不修改千智核心代码的情况下扩展 Agent 能力。产品统一管理三类对象，但不混淆其职责：

| 对象 | 作用 | 是否直接执行外部动作 |
| :--- | :--- | :--- |
| Skill | 可复用的任务说明、领域知识、参考资料和可选脚本 | 否；Skill 本身只提供方法与资源 |
| Tool / MCP | 带结构化输入输出的可执行动作或数据访问能力 | 是 |
| Plugin | 可安装、可版本化的分发单元，可组合 Skill、Tool、MCP 配置与元数据 | 取决于包内能力与权限 |

V1 的目标不是立刻建设完整商业市场，而是先完成“从主流开放生态安装 → 安全校验 → 工作区启用 → Agent 按需发现 → 可追踪更新”的闭环，并为后续发布、审核和商业化保留稳定模型。

## 2. 2026-07 主流平台调研

### 2.1 调研结论

1. `SKILL.md` 已成为跨平台可移植的最小公分母。OpenAI Codex 和 Anthropic 都采用“目录 + `SKILL.md` + 可选 scripts/references/assets”的文件系统包，并通过渐进式披露只预载名称和描述，选中后再加载完整说明与资源。
2. Skill 和工具必须分层。Skill 教 Agent“如何做”，MCP/函数工具让 Agent“能够执行”；不能因为安装了一段 Skill 文本就默认授予文件、网络或命令权限。
3. 主流生态同时支持公共市场、GitHub 和本地包。Dify 明确提供 Marketplace、GitHub、`.difypkg` 三种分发通道；SkillHub 提供命名空间、语义化版本、标签、搜索、审核和安全扫描。
4. 企业级竞争点不再是“能否调用工具”，而是来源可信、版本可回滚、权限最小化、敏感动作审批、运行可观测和质量评测。
5. MCP 不能只实现 `tools/list` 和 `tools/call`。完整平台还需要资源、提示、分页、结构化结果、OAuth、审批、会话恢复以及协议安全；服务端客户端必须防 SSRF，stdio 必须视为本地代码执行能力。
6. 长任务平台需要持久化与 Human-in-the-loop。LangGraph 把 checkpoint、恢复、HITL 和 time travel 作为运行时基础能力；这应与插件权限和高风险工具审批联动。

### 2.2 平台能力对比

| 平台/规范 | Skill 与生态 | Tool/MCP | 治理与运行时 | 对千智的启示 |
| :--- | :--- | :--- | :--- | :--- |
| OpenAI Codex | 开放 Agent Skills 标准；渐进式披露；Plugin 分发 Skill 与 Connector | MCP、工具搜索、Hooks、Subagents | 沙箱、审批、插件控制 | Skill 是创作格式，Plugin 是安装与分发格式 |
| Anthropic Claude | 文件系统 Skill；指令、元数据、脚本、模板；按需加载 | 标准工具调用与 MCP | VM/沙箱环境、工作区 Skill 版本 | 资源和脚本应随包保存，但执行必须进入受控环境 |
| SkillHub | 自托管注册中心；命名空间、版本、标签、搜索、RBAC、审核、扫描 | 面向多种 Agent 客户端分发 | 审计、评分、下载统计、S3/MinIO | 千智应通过 Registry Adapter 接入，而不是绑定单一市场 |
| Dify | Plugin Marketplace、GitHub、离线包；模型/工具/Agent Strategy 等插件类型 | 工具、MCP、运行时插件 | 签名、审核、隐私清单、工作区隔离 | 插件清单、签名、隐私和审核是生态规模化前提 |
| LangGraph / Deep Agents | 可复用 Skills、子智能体和文件系统上下文 | Tool middleware | durable execution、checkpoint、HITL、恢复 | 高风险工具审批必须与可恢复运行状态结合 |
| Semantic Kernel | 原生代码、OpenAPI、MCP 三种插件导入方式 | stdio、SSE/Streamable HTTP MCP | 企业依赖注入与 Agent 编排 | 适配层应覆盖 OpenAPI 与 MCP，而不是只做 HTTP 表单 |
| MCP 规范 | Prompts、Resources、Tools 三种服务端能力 | JSON-RPC、stdio、Streamable HTTP | OAuth、安全边界、用户同意、结构化内容 | 当前工具子集可用，但离完整 MCP Host 仍有明显差距 |

### 2.3 官方调研来源

- [OpenAI Codex：Build skills](https://learn.chatgpt.com/docs/build-skills)
- [OpenAI Codex：Build plugins](https://learn.chatgpt.com/docs/build-plugins)
- [Anthropic：Agent Skills overview](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)
- [Anthropic：Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- [SkillHub：开源仓库与架构](https://github.com/iflytek/skillhub)
- [SkillHub：发布与版本 API](https://iflytek.github.io/skillhub/guide/skill-publish.html)
- [Dify：Plugin 类型与开发入口](https://docs.dify.ai/en/develop-plugin/getting-started/getting-started-dify-plugin)
- [Dify：Marketplace、GitHub、本地包三种发布方式](https://docs.dify.ai/en/develop-plugin/publishing/marketplace-listing/release-overview)
- [LangGraph：Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
- [LangChain：Human-in-the-loop](https://docs.langchain.com/oss/python/langchain/human-in-the-loop)
- [Semantic Kernel：Plugins](https://learn.microsoft.com/en-us/semantic-kernel/concepts/plugins/)
- [MCP：2025-06-18 规范](https://modelcontextprotocol.io/specification/2025-06-18/index)
- [MCP：安全最佳实践](https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices)

## 3. 当前实现完成度

评分说明：5 表示已达到主流平台成熟能力，3 表示核心链路可用，1 表示只有技术骨架，0 表示未实现。

| 能力域 | 当前等级 | 已实现 | 主要缺口 |
| :--- | :---: | :--- | :--- |
| Skill 运行时 | 4/5 | 工作区 CRUD、参数替换、frontmatter、按需加载、完整包对象存储、独立 Runner 与产物回传 | 更强依赖隔离、执行配额和企业审批 |
| 开源 Skill 接入 | 4/5 | SkillHub 搜索、版本/标签安装、安装前包预览，GitHub blob/tree、直接 URL、同步 | 批量安装、多 Registry 持久配置 |
| Skill 供应链 | 3/5 | 来源、版本、路径、SHA-256、包清单、大小/路径/UTF-8 校验、信任门禁 | 外部生态签名互操作、SBOM、恶意内容扫描、许可证与作者验证 |
| MCP Tool 子集 | 3/5 | initialize、分页 tools/list、tools/call、ping、HTTP/stdio、结构化结果元数据 | OAuth、审批、重试/恢复、完整 SSE 流 |
| 完整 MCP Host | 1/5 | 工具能力和基础会话 | Resources、Prompts、Sampling/Elicitation、Tasks |
| 安全与权限 | 4/5 | 工作区权限、逐跳出站门禁、私网/stdio 默认关闭、官方写动作逐次审批、加密连接、统一调用 Trace | 通用 Credentials、资源级 Grant、企业网络策略和完整审计中心 |
| 插件市场 | 4/5 | 11 个目录入口、18 个不可变签名发布物、版本 diff、升级/回滚、影响审阅、恢复记录 | 公共发布审核、评分统计、开发者门户、CI/HSM/KMS 和独立扫描 |

综合判断：V1 已形成开放 Skill 安装、受控执行、官方 Connector/MCP、应用层市场治理和调用追踪闭环；但不宣称具备公共商业 Marketplace、完整 MCP Host 或企业供应链平台，这些能力属于 V2。

## 4. V1 范围与已实现基线

### 4.1 集成中心

- Skill 手工创建、编辑、启停和删除。
- 从 SkillHub 注册中心按 namespace、slug、版本或标签安装。
- 对需要登录的 Registry 支持当次 Bearer Token 下载；Token 不持久化，后续由 Credential 服务托管。
- 从 GitHub `blob` 的 `SKILL.md` 或 `tree` 目录安装。
- 从直接 `SKILL.md`、`.zip` 或 `.skill` URL 安装。
- 展示来源类型、版本/引用和内容哈希，并允许从原来源同步。
- MCP Server 的添加、编辑、启停、删除和工具发现。
- MCP stdio 作为高权限部署能力默认关闭。
- 工具按工作区隔离，并区分启用和是否对 Agent 暴露。

### 4.2 Agent 使用

- Agent 启动时只获得 Skill 名称与描述，调用 `load_user_skill` 后加载完整 `SKILL.md`。
- Skill 包中的 UTF-8 文本资源通过 `resource_path` 二次按需加载，避免一次占满上下文。
- 创建或迭代工作区 Skill 时，超级智能体委派 Skill 子智能体，由其调用
  `create_workspace_skill`；该 Tool 只委托
  受信任的内置 `skill-creator`，默认安装生成结果。
- 更新前必须调用 `inspect_workspace_skill` 获取当前 `contentHash`，更新调用携带
  `existing_skill_name` 和 `existing_content_hash`；同名创建会被拒绝，防止静默覆盖。
- 安装后在下一次真实请求中试用；发现问题时携带 `iteration_notes` 重复“检查—更新—试用”闭环。
- Skill 参数在加载时替换，未提供的参数保留原占位符。
- Skill 安装不会自动执行包内脚本、二进制或安装依赖。
- MCP 工具输入使用 JSON Schema 生成校验模型。
- 工具结果统一转化为成功摘要、结构数据或错误信息。

### 4.3 供应链安全规则

- 公网 Registry 和 URL 默认只允许 HTTPS。
- 默认阻止 localhost、私有、链路本地和保留地址；私有化部署必须通过环境配置显式开放。
- 重定向逐跳重新校验，不自动信任最终地址。
- ZIP 拒绝绝对路径、`..`、反斜杠、重复路径和超量文件。
- 限制下载大小、文件数、解压总量、`SKILL.md` 和单个文本资源大小。
- `SKILL.md` 必须可按 UTF-8 解码；YAML frontmatter 必须可安全解析。
- 二进制和超限资源只进入清单，不进入 Agent 上下文。
- 当前外部 Skill 的 `trustStatus` 固定为 `unverified`，不得在 UI 中暗示已审核或官方背书。

## 5. 核心产品流程

### 5.1 安装 SkillHub Skill

```text
集成中心 → Skills → 选择 SkillHub
→ 填 registry / namespace / slug / version-or-tag
→ 下载并逐跳校验 URL
→ 校验和规范化 Skill 包
→ 展示来源、版本、哈希和风险状态
→ 用户启用 → Agent 按需加载
```

### 5.2 更新与回滚

外部 Skill 当前支持“从原引用重新同步”；官方市场插件已经支持版本差异审阅、显式升级和最近旧版本回滚。外部 Skill 的完整版本留存继续按以下 V2 流程建设：

```text
检测新版本 → 展示 changelog/权限差异/哈希差异
→ 用户确认 → 安装新版本 → 保留旧版本
→ 运行异常时一键回滚
```

### 5.3 MCP 接入

```text
添加 MCP Server → 校验网络目标与认证配置
→ initialize 协商 → 分页发现 tools
→ 选择启用/暴露 → Agent 调用
→ 高风险工具进入审批 → 结果与 trace 归档
```

## 6. 数据与接口要求

### 6.1 Skill 来源模型

每个已安装 Skill 至少记录：

- `sourceType`：`manual` / `skillhub` / `github` / `url`
- `sourceUrl`：Registry 或原始来源
- `sourceRef`：版本、标签或 Git ref
- `sourcePath`：包内 `SKILL.md` 路径
- `version`：Skill 声明或解析出的版本
- `contentHash`：原始 Markdown/包 SHA-256
- `packageManifest`：入口、文件清单、文本/二进制资源、验证警告、来源信息
- `trustStatus`：当前为 `unverified`，后续扩展 `verified` / `blocked` / `deprecated`

### 6.2 Registry Adapter 目标接口

后续各生态统一实现以下接口，避免业务代码绑定单一 SkillHub：

- `search(query, filters, cursor)`
- `get(namespace, slug)`
- `resolve(version_or_tag)`
- `download(resolved_version)`
- `verify(package, signature)`
- `check_updates(installed_ref)`
- `publish(package, channel)`

当前已经实现 SkillHub `search/download/resolve-by-path` 的最小适配和安装前包校验预览；发布、多 Registry 配置和更完整的签名互操作放入后续里程碑。

## 7. 验收标准

### 7.1 当前 P0 已实现验收

- 可从兼容 SkillHub API 的注册中心按 `latest`、自定义 tag 或语义化版本安装。
- 可从公开 GitHub `SKILL.md` 或 Skill 目录安装。
- 包含 `references/` 和 `scripts/` 的标准 Skill 包能够保留清单并按需加载 UTF-8 文本资源。
- ZIP 路径穿越、无 `SKILL.md`、非法 YAML、非 UTF-8、超限包被拒绝。
- 安装记录包含来源、版本和 SHA-256，可从原来源同步。
- 未经工作区编辑权限不能发起安装或 MCP 发现。
- 服务端 stdio MCP 未由部署者开启时返回拒绝。
- 现有 Skill 与 MCP 单元测试、前端类型检查通过。

### 7.2 V1 退出标准（已完成）

- [x] 集成中心可搜索兼容 SkillHub API 的开放 Registry，并先预览校验再安装。
- [x] 安装前展示来源、版本、哈希、包大小、可执行入口和信任状态；危险包、非法清单和越界路径被拒绝。
- [x] 演示所需真实 Connector/MCP 具备服务端加密连接、高风险动作审批和原运行恢复；V1 只要求 1–2 个真实集成，不要求七家租户全部验收。
- [x] Skill/Plugin 具备来源同步，官方市场插件具备版本差异、签名归档、升级与回滚主链。
- [x] 26 个官方 Connector 动作的成功率、延迟、错误、版本和来源可在统一 trace 中检索；请求参数、正文和凭据不写入 trace。

通用 Credential 保险库、七家真实租户全覆盖、Webhook/Resources/Prompts、SBOM/HSM、公共市场审核与企业供应链治理统一进入 V2，不再作为 V1 退出条件。

## 8. 分阶段路线

| 阶段 | 目标 | 关键交付 |
| :--- | :--- | :--- |
| P0 接入底座（已实现） | 能从开放生态安全安装并加载 | SkillHub/GitHub/URL、包校验、来源/哈希、同步、文本资源、MCP 入口加固 |
| P1 可用生态（V1 主链已完成） | 能发现、评估并受控使用 | Registry 搜索/预览、依赖与权限清单、官方连接器凭据、写动作审批；MCP Resources/Prompts 进入 V2 |
| P2 可信运行（应用层已完成） | 能安全升级和执行代码型能力 | 官方插件版本历史/回滚、签名、静态扫描、独立 Runner 和 OAuth 已落地；SBOM、独立扫描与企业沙箱治理进入 V2 |
| P3 开发者生态 | 能发布、治理和运营供给 | Plugin manifest/SDK/CLI、发布审核、评分、质量评测、统计、组织私有市场 |
| P4 商业生态 | 支持规模化供需与企业治理 | 计费分成、许可证策略、企业白名单、SLA、合规与审计导出 |

## 9. 明确不在当前版本自动开放的能力

- 不自动执行外部 Skill 包中的脚本或二进制。
- 不允许请求级参数绕过私网与 HTTP 限制。
- 不默认开放任意 stdio 命令、`npx -y` 或 `uvx` 下载执行。
- 不把“来自公共 Registry”视为“已验证安全”。
- 不在缺少版本留存时实现自动静默升级。
- 不把 MCP 的 tool 子集描述为完整 MCP Host。

## 10. V2 增补：协议对齐与跨渠道审批（2026-11-27）

> 来源：[Agent 平台竞品追踪 2026-Q4](../../product/competitive-analysis/agent-platforms-2026-Q4.md) §5.1 的 A2 / A3 / A6。本节只定义产品范围与验收，技术实现见技术主文件。与 §9 的关系：§9 约束的是"不夸大、不默认放开"，本节是把已规划的 V2 增量落到可验收的需求，两者不冲突。

| 需求 | 优先级 | 验收判据 | 状态 |
| :--- | :--- | :--- | :--- |
| 07/FR-V2-1 MCP 客户端对齐 2026-07-28 规范 | P1 | 对声明新协议版本的 MCP 服务端可正常发现与调用工具（经 `server/discover` 或等价探测完成版本选择）；服务端返回"需要补充输入"类结果时，用户看到明确的补充输入提示而不是无限等待；`tools/list` 结果按服务端给的缓存提示缓存，重复调用不重复拉取；对仅支持旧协议版本的服务端保持可用。**边界不变**：仍只做工具子集，不补已被规范弃用的 Roots / Sampling / Logging，不宣称完整 MCP Host | 已实现（2026-11-27 `3b459379`，v2.9.3：mcp_client 协商 / 无状态 / MRTR / ttl 缓存，协议回归 7 项；2026-12-10 状态回填，证据见映射表 v2.9.3 行） |
| 07/FR-V2-2 Skill 包对齐开放标准 | P1 | 现有 SKILL.md 包可被支持 Agent Skills 开放标准的客户端直接加载（以官方客户端实测为准）；千智可导入符合该标准的外部 Skill 包；导入时展示包声明的工具权限，超出工作区已授权范围的部分被拒绝；产品文档可如实声明"兼容 Agent Skills 开放标准" | 已实现（2026-11-27 `3b459379`，v2.9.3：workspace_skill_import allowed_tools，import 回归 58 项；v3.0 引擎对齐 H04 进一步收敛为唯一解析入口；2026-12-10 状态回填） |
| 07/FR-V2-3 审批送达企业 IM | P1 | 待审批事项可推送到企业微信 / 飞书 / 钉钉；用户可在 IM 内完成批准或拒绝，且**只有原发起人或有权限者**能操作（身份经校验，不接受匿名点击）；每条审批有送达与处理记录可查；IM 通道不可用时自动回退到千智界面内审批，审批不丢失 | 待开发（排期 v3.3——2026-12-10 自 v3.2 拆出，见映射表 v3.3 行） |

说明：

- **07/FR-V2-1 的动机是成本与正确性，不是追新版本号。** 规范原文写明确定性排序与缓存提示的目的是提升提示缓存命中率；旧握手已被删除，不对齐会随服务端升级逐步失效。
- **07/FR-V2-2 是声明与对齐，不是重做。** 千智的包格式本就与开放标准同源，缺的是字段对齐与兼容性实测。
- **07/FR-V2-3 与模块 12 的审批上限（12/4.1c）配套**：上限决定"哪些必须人批"，本条决定"人在哪里批"。

不在本节范围（理由见调研文档 §5.2）：MCP Apps 内嵌 UI、Agent Skills 分发的 MCP 服务端扩展、跨会话记忆库。

技术依据：[../../tech/PLUGIN_INTEGRATION_ARCHITECTURE.md](../../tech/integrations/PLUGIN_INTEGRATION_ARCHITECTURE.md)、[../../tech/CONFIGURATION_STRATEGY.md](../../tech/platform/CONFIGURATION_STRATEGY.md)。

## 11. V2 增补：开放接入面（2026-12-01，需求版本 v2.7）

> 来源：[Agent 组织形态产品实践调研](../../product/competitive-analysis/agent-org-forms-2026-12-01.md)与[产品方向总纲"Agent 组织化三层"节](../PRODUCT_DIRECTION.md)（2026-12-01 拍板项乙：随模块 07 立项）。与 §10 的关系：§10 是"千智作为客户端消费外部协议"，本节是"千智作为服务端被外部客户端消费"——方向相反，共用协议栈与治理闸门（核心决策 5：审批/ACL/Trace 不绕过）。

| 需求 | 优先级 | 验收判据 | 状态 |
| :--- | :--- | :--- | :--- |
| 07/FR-V2-4 千智作为 remote MCP Server | P1 | 用户可签发个人接入凭据并配置到支持远程 MCP 的本地客户端（Claude Desktop / Cursor / Cherry Studio 等主流客户端至少一家实测可用）；客户端可见工具为该用户可见集合的最小权限投影，一期至少覆盖知识库检索与 Workflow 调用两类；写动作走统一审批（挂起→批准后执行）；每次工具调用审计可回答"哪个用户、哪个客户端凭据、调了什么、何时"；凭据可随时撤销，撤销后既有连接立即失效。**边界**：一期不投影普通会话对话能力，不做 MCP Apps 内嵌 UI；协议对齐口径随 07/FR-V2-1 | 已实现（2026-12-03 `32bf6291`：个人接入凭据 + 协议面 + 工具投影，测试 7 项，发布合并至 v2.11.0；2026-12-10 状态回填，证据见映射表 v2.9.4 / v2.11.0 行） |
| 07/FR-V2-5 编外 Agent 注册 | P2 | 编外客户端按 [01/FR-V2-1](01-user-workspace.md) 注册为编外类型身份：台账可见（责任人/类型/状态）、计入配额与成本归因、可被责任人或管理员停用；停用或凭据撤销后接入立即失效并留审计。**边界**：不支持 MCP 的个人 Agent 产品不覆盖、不做适配器；客户端在本机的本地行为不在治理范围 | 待开发（排期 v3.2） |

说明：

- **分期口径**：FR-V2-4 是协议面，不依赖 AgentID 与 v3.0 持久化，排 v2.9.4；FR-V2-5 是组织面，依赖 01/FR-V2-1 身份对象与 08/FR-V2-2 台账，随组织层主体排 v3.2。叙事口径：v2.9.4 让编外客户端"连得上、管得住"，v3.2 让它"进组织"。
- 模型流量面由**自有网关独立产品**承接（不在千智内自建，2026-12-01 修正），千智侧集成需求（凭据联动/用量回流/策略下发）落[模块 06 §10](06-model-configuration.md)（06/FR-2），与 FR-V2-4 的接入凭据联动、审计同源。
- 管控边界（总纲"Agent 组织化三层"节）：不做第三方产品插件、不做端侧管控软件；不支持开放协议的个人 Agent 明确不覆盖。

技术依据：同 §10（[插件与集成架构](../../tech/integrations/PLUGIN_INTEGRATION_ARCHITECTURE.md)）。
