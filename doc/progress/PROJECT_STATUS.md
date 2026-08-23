# 千智项目进度总览

更新时间：2026-08-23

## 2026-08-23 V1 代码—文档偏移审计与功能收口

| 项目 | 审计前文档 | 真实代码 | 校准结论 |
| :--- | :--- | :--- | :--- |
| Copilot 审批、预览、Checkpoint | 多处仍写“待补” | 已有持久化审批恢复、数据库预览事务、Checkpoint 创建/回滚及回归测试 | 文档落后，V1 已完成 |
| Workflow 停止与重试 | 写成“具备基础停止与恢复” | 流式断开停止已有；普通 Run 原来只有审批恢复 | 已补显式取消与失败/取消/过期运行重试 |
| 文件/模型引用影响 | 记录为未完成 | 原代码直接删除/停用 | 已补影响查询、确定性哈希、409 并发门禁、前端确认和知识文档失效状态 |
| 插件调用 Trace | 记录为未完成 | 原代码只有成功审计和 Outlook 写动作对账 | 已补 26 个官方动作的成功/失败、延迟、版本、来源采集、聚合检索和前端列表 |
| 七家真实租户、完整 Agent Trace、通用 Credential | 被混入 V1 待办 | PRD 明确 V1 只演示 1–2 个真实集成，完整生产治理进入 V2 | 从 V1 阻断项移除，继续在 V2/专项台账追踪 |
| 前端重构 | 历史流水台账与架构文档重复 | FR-010～FR-080 已完成；知识库四个路由仍是结构债务 | 重构已闭环，历史文档已合并删除 |

- Registry 搜索与安装预览已闭环：集成中心可搜索兼容 SkillHub API 的 Registry，先下载校验并展示哈希、大小、执行入口和信任状态，再确认安装。
- 当前 Alembic 单 head 为 `20260823_0053`；`0053` 修复发行包已 stamp 数据库遗漏的数据表索引/注释，真实 PostgreSQL 上 `upgrade/check/current` 全部通过。
- 完整后端回归 `564 passed, 1 skipped`；前端 TypeScript 与生产构建通过。Playwright 契约/交互回归已执行，真实平台注册与核心模块验收 `2 passed`，成员生命周期与权限边界验收 `3 passed`。
- 按当前 V1 PRD 边界，功能块不存在仍未闭环项；七家全部真实租户、完整 Agent iteration trace、通用 Credential、Webhook、跨实例恢复和评测阈值均为 V2/专项增强。

## 2026-08-23 V1 平台整体验收门禁

- 新增 `scripts/accept-v1.ps1` 和根命令 `pnpm accept:v1`，统一执行 Alembic 单 head、真实数据库升级、
  ORM/迁移差异、当前数据库 head、后端关键回归和前端类型检查。
- 新增真实浏览器验收，使用唯一账号注册工作区，验证 HttpOnly 登录态刷新恢复、核心模块受保护访问、
  用户智能体草稿真实落库及页面刷新后读取；未登录访问必须回到登录页。
- 客户场景脚本不再作为 V1 退出条件；Agent 固定评测集和质量阈值转入 V2。
- 已在真实 PostgreSQL/Redis/MinIO 基础设施上执行迁移门禁，并以真实 FastAPI + Next.js 完成注册、HttpOnly 登录态恢复、核心模块、用户智能体持久化、邀请令牌轮换/撤销、成员离开和所有权边界验收。

## 2026-08-11 智能体库 V1-2 基础链路

- **测试维护**：根目录 `tests/workflow/` 已纳入版本管理，修复 unittest 函数绑定和旧契约断言；工作流旧套件与新增智能体草稿契约测试合计 `138 passed`。
- **真实目录**：智能体页面继续直接读取运行时六个内置子智能体，不维护第二份运行定义。
- **用户智能体基础**：新增 `workspace_agents`、`Agent Draft Spec V1` 规范化、工作区隔离的草稿列表/保存、发布、停用和恢复 API；发布保存带 revision 的快照，运行模式固定为 `react`。
- **前端闭环**：智能体库新增用户智能体区，可新建草稿并执行发布、停用和恢复状态操作。
- **数据库双基线**：本地开发/已有数据库使用 Alembic `20260817_0051`；容器发行包首次启动使用 `dist/qianzhi-stack-latest/volumes/db/init.sql`，两处均已同步 `workspace_agents`，并增加一致性测试防止后续漏改。
- **不可变版本**：新增 `workspace_agent_revisions`；每次发布形成独立 revision，工作流节点绑定 `agentId + revision`，后续编辑或再发布不会改写旧节点行为。Alembic 与发行容器初始化 SQL 已同步。
- **统一 Agent 节点**：新增 `AgentDefinitionResolver`，统一解析系统智能体、用户发布版本和节点内临时智能体，并全部转换为 `SubAgentDefinition` 复用 `run_subagent()`。系统智能体首批开放 knowledge/research/file/data；workflow/skill 在节点内由服务端拒绝。
- **Agent 节点 UI**：节点配置面板新增动态智能体选择器，读取真实系统目录和当前工作区已发布用户智能体，不维护静态用户列表。
- **审批恢复**：Agent 节点内部工具触发审批时，工作流保存子智能体 resume snapshot，用户批准后从原节点继续执行，不把等待审批误记为失败。
- **Agent Binding**：新增工作区级版本绑定表与加入/移出 API；智能体库可将当前已发布 revision 加入超级智能体。AgentRuntime 每次请求只加载当前工作区启用绑定，并继续按发布快照的工具白名单执行；停用智能体会同时关闭绑定。
- **双创建入口**：智能体库支持手动创建/编辑 Draft Spec，也支持“超级智能体生成草稿”。生成器读取当前工作区真实工具目录，要求模型输出严格 JSON，服务端固定 `react` 并复核工具白名单；生成结果只回填表单，不自动保存或发布。
- **用户智能体独立会话**：已发布智能体可在智能体库直接打开“对话测试”；服务端固定运行当前不可变 revision，按 `agentId` 隔离并持久化会话，最近 20 条 user/assistant 消息进入后续轮次上下文，工具继续按发布快照白名单过滤，高风险工具支持保存 resume snapshot 后批准续跑。草稿和停用状态不能发起新会话。
- **Workflow Tool 不可变引用**：发布用户智能体时会把 `workflowRefs` 校验为当前工作区真实、启用且已发布的 Workflow Tool，并在智能体发布快照中写入 `workflowToolId + revisionId + revision 专属 registryName`；智能体节点、独立对话和超级智能体 Binding 运行时均加载该指定 revision 的工作流快照，不受 Workflow Tool 后续激活版本切换影响。不存在或停用的引用会阻止发布。
- **发布前真实试运行**：草稿卡片新增“试运行”，直接使用当前 Draft Spec 调用真实模型、真实工具白名单和临时固定的 Workflow Tool revision；试运行会话使用独立 `user_agent_trial` surface，不创建发布快照、不改变草稿状态、也不会加入超级智能体。高风险工具审批续跑规则与正式对话一致。
- **生成草稿迭代与 diff**：超级智能体生成器支持最多 10 轮补充要求；每轮将上一版 Draft Spec、历史要求和新要求一起提交，要求模型保留未被否定的配置并返回完整草稿。前端显示迭代轮数和本轮发生变化的字段，生成结果仍只回填表单，不自动保存或发布。
- **本轮验证**：独立会话、草稿真实试运行、Workflow Tool revision 固定、生成器多轮上下文、Resolver、节点执行、不可变版本、双 SQL 基线、Binding 定向测试 `31 passed`；前端 TypeScript 检查与后端 compileall 通过。此前工作流与相关回归合计 `216 passed`。
- **收口结论**：本节列出的智能体库 V1 功能块及其真实数据库迁移、平台注册、刷新持久化和权限边界浏览器验收均已完成；后续增强按 V2 边界管理。

## 历史基线（2026-08-17，当前结论以上方 2026-08-23 收口为准）

- **当前阶段**：V1 客户演示版持续收口；跨模块优先级以本页为准，专项证据见对应进度台账。
- **三方应用集成**：Gmail、飞书、钉钉、Google Calendar、Outlook、GitHub、Notion 七家 P0 主链已完成，包含市场安装、厂商配置、OAuth/企业 Connection、刷新/断开、
  26 个动作、可信 actor、动作级审批、跨进程刷新锁、MCP 兼容门禁、签名发布物、版本归档/回滚和发布事务恢复；当前缺口是真实租户验收、Webhook、资源级授权、
  CI/HSM/KMS 与独立扫描/制品仓库等平台化治理。
- **插件工作流与交互收口**：插件动作参数已按七家 Connector/MCP 的真实 schema 动态渲染并在执行前归一化；开始节点默认无必填 `query`，用户已给出的动作参数可作为非必填默认值；工作流预览不会再因模型反复传 `dryRun` 而重复委派。Gmail 邮件改为右侧抽屉，助手生成过程固定在回复顶部。
- **集成中心入口**：插件市场、我的插件、应用授权、自定义集成四类职责已拆分；MCP Server/Tool 不再隐藏在插件安装页。
- **当前质量门禁**：本轮集成目录/Provider、OAuth/MCP、发布治理、Graph RAG 和迁移基线回归 `89 passed, 1 skipped`；相关 Ruff、Python 编译、前端 TypeScript、Alembic 唯一 head/current/check 均通过。最近一次完整后端回归记录为 `501 passed, 1 skipped`，本轮不以定向回归替代完整回归。
- **事实来源**：代码、迁移和测试优先；跨模块实现摘要同步到[代码事实基线](../CODE_SYNC_BASELINE.md)。

- **Skill 与 Runner**：完整包已按工作区存入 MinIO；首个系统内置 `skill-creator`
  已加入仓库目录并在工作区首次使用时自动物化；Skill 子智能体可通过
  `load_user_skill` 加载通用指令，通过 `run_user_skill` 在独立 runner 执行声明式 Python
  入口；Skill 创建和迭代通过前置 `create_workspace_skill` / `inspect_workspace_skill`
  编排，产物注册为 `WorkspaceFile` 并在对话中提供鉴权下载。
- **信任门禁**：`run_user_skill` 现在只允许 `verified` 状态的 Skill 执行，未验证 Skill
  （包括 AI 生成的）无法执行，也不会出现在可用工具列表中。
- **Skill Runner 依赖扩展**：`backend/runtimes/skill_runner/pyproject.toml` 已添加大量常用
  Python 库（Pandas、NumPy、requests、openpyxl、python-docx 等），为后续内置 Skill 准备。
- **MinIO 工作区隔离**：新文件、知识库原文件、Skill 包和临时对象统一写入
  `workspace/{workspace_id}/{domain}/...`；跨工作区客户端 key 读取已拒绝，历史知识库对象
  保留数据库授权读取兼容。
- **三方应用 P0**：Gmail 个人 OAuth 与搜索/正文/草稿/发送、飞书工作区消息/多维表格/文档、
  钉钉工作区群消息/待办已贯通目录、安装、配置、Connection、动作绑定和 Agent Runtime；写动作固定逐次审批，
  真实厂商租户验收仍是上线门禁。

对应 PRD：V1 见 `doc/prd/v1/`，V2 见 `doc/prd/v2/`。
当前阶段：主攻 V1 高完成度演示版，优先打通并打磨 Agent、工作流、知识库和文件的真实场景闭环，用于客户交流；完整稳定性和生产级治理进入 V2。

## 2026-07-31 V1 超级智能体六领域架构冻结

- **产品入口不变**：用户仍只面对一个通用超级智能体入口，不需要选择内部 Agent。
- **执行层固定**：入口后采用“保守前置路由器 → 专业快速路径或超级智能体监督路径”。
- **当前快速路径**：只开放首轮、高置信、单领域、只读的 `research` / `knowledge` /
  `file` / `data` 请求；前两类固定回主智能体审核，后两类完整时可直返。
- **监督路径**：多轮、模糊、写操作、工作流、跨领域、附件/资源上下文、审批恢复和
  低置信请求进入超级智能体。
- **联网归属**：`web_search`、`web_fetch`、动态网页和公开 API 工具统一归
  `research` 子智能体，主智能体不直接调用。
- **主智能体工具面**：只保留六个领域子智能体入口和 `search_tools` / `load_tool_detail`，
  文件、数据表、Skill、工作流和联网内部工具都不能重新发现或直接调用。
- **结果门禁**：快速路径失败、内容为空、需要续传或审批时自动升级超级智能体；
  路由、升级、引用和 token 消耗保留在响应与执行事件中。
- **架构状态**：该方案已作为当前固定基线同步到跨版本产品总纲、V1 总览、Agent PRD、
  技术实现和代码事实基线。后续只有在固定评测证明新方案整体更优时才调整。

## 2026-07-29 信任门禁与 Skill Runner 依赖增强

- **信任门禁（P0）**：已在 `WorkspaceSkillRunnerService.run()` 中增加强制检查，
  只允许 `trust_status == "verified"` 的 Skill 执行；`build_run_tool()` 也只把 verified
  Skill 加入可用列表；AI 生成的 Skill 仍然标记为 `unverified` 被正确拦截。
- **测试覆盖**：新增 4 个信任门禁测试用例，完整回归 16 个测试全部通过。
- **Skill Runner 依赖**：已扩展 `pyproject.toml` 添加 50+ 常用库（数据处理、文档
  处理、可视化、网络请求等），更新 Dockerfile 增加系统依赖支持（libcairo、libpango
  等用于 PDF 生成等场景）。
- **信任门禁结论**：`run_user_skill` 已强制要求普通上传的可执行包为 `verified`；
  未验证包不会进入工具目录，直接调用也会被服务层拒绝，当前符合 V1 安全基线。

## 2026-07-27 Skill Runner、产物下载与内置 Skill 规划

- **执行链路**：带 `execution.runtime=python` 和合法入口的工作区 Skill 可由超级智能体
  调用 `run_user_skill`；纯指令 Skill 继续使用 `load_user_skill`。
- **独立运行时**：runner 已整理到 `backend/runtimes/skill_runner/`，拥有独立
  Dockerfile、依赖、测试和镜像，并已接入开发版与 bundle Compose。
- **产物闭环**：仅收集 `QIANZHI_SKILL_OUTPUT_DIR` 下的文件；后端复核路径、大小、
  SHA-256 后注册为 `WorkspaceFile`，超级智能体消息显示可下载文件卡片，历史会话恢复后
  仍可下载。
- **当前吞吐**：每个 runner 实例使用全局锁串行执行一个任务；当前没有持久化队列、
  取消、重试和 Skill Run 数据表。
- **安全边界**：runner 是共享容器内的受限 Python 子进程，不是每次运行独立的强隔离
  沙箱；只适用于受控或已审核 Skill。
- **后续状态**：该阶段记录的 `verified` 强制门禁缺口已于 2026-07-31 修复；
  开放不可信脚本前仍须补齐审核/审批流、发布签名和每次运行独立的强隔离。
- **内置 Skill**：已实现仓库级目录、工作区幂等物化、`builtin + verified` 标记、
  MinIO 隔离存储和系统包保护；`skill-creator` 可在 runner 中生成标准 ZIP，并由对话
  文件卡片下载。专用创建 Tool 默认自动安装，更新前要求检查 `contentHash`，拒绝同名
  创建覆盖和检查后的过期更新；已完成真实创建—更新—检查回归。Word、PDF、XLSX、PPTX
  通用 Skill 仍待逐个适配。详见
  [`BUILTIN_SKILLS_ARCHITECTURE.md`](../tech/BUILTIN_SKILLS_ARCHITECTURE.md)。

## 2026-07-24 模型配置运行前拦截
- 设置页测试判定失败的模型不会再被继续启用或设为默认；工作流节点运行时也改为使用已解析模型配置中的真实模型标识，避免测试模型与实际调用模型不一致。
- OpenAI-compatible 模型调用兼容更多响应结构和 `max_tokens` 参数回退；工作流运行输入不再被 Start 默认值覆盖，并兼容 `{start.query}` 模板；流式运行记录已写入运行日志表，`/logs` 可查看真实执行 trace。

## 2026-07-23 文件库、资源选择与运行记录补齐

- **文件库体验**：`/files` 已按 `/knowledge` 统一页面风格，补齐搜索、类型筛选、排序、文件夹导航、上传、新建、下载、删除和文本编辑。
- **新对话资源选择**：`+ 添加资源` 可用 Sim 式多列级联菜单选择工作流、知识库、文件库、历史对话和运行记录，并在输入框上方展示已选资源；文件库菜单只展示已有文件夹/文件。此处记录的“数据表空态”已于 2026-07-24 被真实数据表列表取代。
- **运行记录页面**：新增 `/logs` 独立页面，前端接入真实工作流运行记录列表与详情步骤；后端提供工作区级 `/api/v1/workflows/runs` 查询接口，支持筛选、搜索和排序，前端在无 traceSpans 时回退展示步骤级 trace。
- **上下文兼容**：知识库资源引用类型改由前端发送 `knowledgebase` 以匹配后端契约，混合资源对话继续由工作区 Agent 处理，保证演示链路能引用文件、日志和历史对话类资源。

## 2026-07-22 模型供应商设置前后端升级

- **页面结构**：`/settings/models` 保持独立页面外壳和简洁返回栏，不复用 `/settings/workspace` 的顶栏与设置侧栏；内容区采用 RAGFlow 的 3/5 + 2/5 布局、右侧滚动目录和实例折叠交互。
- **RAGFlow 图标与目录**：60 个当前可执行类型的入口全部改用 RAGFlow 原始 SVG Symbol/独立 SVG 资源及其原生兜底图标；添加模型可搜索 65 个工厂中的 1001 条可执行类型预设。
- **前端能力**：供应商目录支持搜索、带实时数量的类型筛选、整卡点击配置、黑色紧凑“+ 添加”和文档链接；默认模型下拉按 `供应商 -> default -> 模型` 树形分组，选中栏显示真实供应商图标、模型名与灰色 `default`。
- **实例管理**：已配置区域对齐 `供应商 -> default 实例 -> 模型` 层级，使用同高紧凑的展开/收起与描边删除按钮，并支持实例设置以及模型启停、编辑、测试和删除。
- **后端目录**：新增与前端同 ID 的 RAGFlow 同步供应商清单，能力范围限定为当前运行时可执行的 LLM / Text Embedding / Rerank；非原生协议可配置兼容网关或完整地址。
- **数据模型**：新增工作区级 `model_provider_configs`，与 `model_configs` 分别保存供应商实例和具体模型；迁移同步加入模型自然键及活动默认模型唯一约束，`legacy_init.sql` 已补齐同等表结构、约束和存量回填。
- **一致性与安全**：目录保存使用工作区行锁和稳定的 `updatedAt` 版本戳；显式模型测试精确匹配、不回退默认密钥，并把存量密钥绑定到存量 endpoint；LLM、Embedding、Rerank 使用分类型严格探测，接口总超时 45 秒。
- **剩余项**：带登录态的真实浏览器多断点视觉回归和键盘操作 E2E、Provider 健康历史与诊断、token/cost、动态能力注册、通用 Credentials 与密钥轮换、PostgreSQL 并发/迁移集成测试。

## 2026-07-20 V1/V2 版本拆分

- **V1 当前目标**：构想验证、体验打磨、真实能力演示和客户交流，不按企业生产系统承诺交付。
- **V1 最低安全线**：不得出现坏图落库、半量保存、旧预览明显覆盖、密钥泄露、明显跨工作区读取和停止后继续应用变更。
- **V1 退出条件**：完成真实数据库迁移、权限边界和浏览器核心模块主链的可重复平台整体验收；客户场景脚本不再作为 V1 退出条件。
- **V2 目标**：版本并发、事务幂等、企业权限、凭据中心、队列恢复、审计告警、压力测试、发布回滚和私有化交付。
- **当前取舍**：只修复影响演示可信度、完整性和客户理解的 P0；不因提前建设完整 V2 治理拖慢 V1。

## 2026-07-16 代码事实同步

- **旧资源可见性**：新增 `20260716_0013`，在 `default` 存在历史资源时为迁移时已有用户回填成员关系；注册逻辑仍只创建一个初始工作区。
- **统一工作区请求**：知识库、模型和通用 API 使用统一客户端发送 `X-Workspace-ID`；服务端按请求头优先、Cookie 兜底并校验成员关系。
- **会话附件文件库化**：主页面上传直接创建 `workspace_files`，Agent 使用真实 `file_*` ID 和当前工作区读取；旧附件 URL 保留兼容。
- **文件库界面**：视觉已对齐知识库管理页，并显示会话上传来源。
- **仍未完成**：长 PDF 解析缓存、查询相关检索、页码引用、后续轮次自动复用和异步预解析。

## 2026-07-15 SkillHub 接入与生态能力审计

### 本轮已落地

- 从兼容 SkillHub API 的注册中心按 namespace、slug、版本或标签安装 Skill。
- 支持 GitHub `blob/tree` 和直接 `SKILL.md`、ZIP、`.skill` URL 安装。
- 标准 Agent Skill 包校验：zip-slip、文件数量、解压大小、UTF-8、YAML、入口和文本资源限制。
- Skill 来源、版本、包内路径、SHA-256、资源清单和 `unverified` 信任状态持久化；支持从原来源同步。
- `load_user_skill` 支持二次按需加载包内 UTF-8 文本资源；带合法 `execution.runtime: python`
  和入口声明的 Skill 可通过 `run_user_skill` 交给独立 `qianzhi-skill-runner` 执行。
- Skill 完整包按工作区存储在 MinIO；执行产物由后端校验后注册为 `WorkspaceFile`，
  可在通用超级智能体对话中通过工作区鉴权接口直接下载。
- MCP 首选协议更新为 2025-06-18，补充分页 tools/list、output schema、annotations 与 structured content。
- MCP 发现接口补齐工作区编辑权限；stdio 默认关闭；Skill/MCP 外部 URL 默认拒绝 HTTP、localhost 和私网。
- PRD 已加入 OpenAI、Anthropic、SkillHub、Dify、LangGraph、Semantic Kernel 和 MCP 官方能力调研与路线图。

### 当前判断

- Skill 已达到“安装、存储、加载、受控 Python 执行 MVP”，不是完整 Skill Marketplace；
  缺搜索预览、签名扫描、版本回滚、执行审批、运行审计和每次运行独立的强隔离沙箱。
- MCP 已达到“标准协议的 Tool 子集”，不是完整 MCP Host；缺 Resources、Prompts、OAuth、审批和新客户端能力。
- 集成中心七家 P0 主链、刷新锁、MCP 兼容门禁和 IMP-M4 应用层发布治理已完成；后续重点是 GitHub/Notion 真实租户与钉钉用户授权验收，以及 CI/HSM/KMS、独立扫描和开发者发布体系。

## 2026-07-13 MCP 协议 & Skill 增强

### 本轮已落地

- **MCP JSON-RPC 2.0 客户端**：`backend/app/core/agent/mcp_client.py`，实现 MCP Tool 核心子集（initialize / tools/list / tools/call / ping）
- **双传输支持**：`HttpMcpTransport`（HTTP/SSE）+ `StdioMcpTransport`（子进程 stdio），兼容 npm/npx/uvx 启动的 MCP 服务器
- **MCP 自动发现**：`POST /api/v1/agents/registry/mcp/discover` 端点，连接 MCP 服务器后自动发现所有工具
- **MCP Executor 双模式**：协议模式（JSON-RPC 2.0）+ 直连模式（兼容旧版 HTTP POST 配置）
- **Skill 参数替换**：`apply_skill_params()` 支持 `{{paramName}}` 占位符替换，支持嵌套访问 `{{payload.field}}`
- **Skill YAML frontmatter 解析**：`parse_frontmatter()` 解析 `---\n...\n---\n` 格式，兼容 Claude Code / Cursor Rules / GitHub Copilot 等开源 skill 格式
- **`load_user_skill` 增强**：支持 `params` 参数传入，自动替换 skill 内容中的占位符
- **测试覆盖**：`tests/test_mcp_client.py`（17 个测试）、`tests/test_skill_executor.py`（32 个测试）、`tests/test_mcp_e2e.py`（E2E 测试）

### 当前判断

- MCP 系统已从"简单 HTTP POST"升级为"标准 JSON-RPC 2.0 协议客户端"，支持 HTTP 和 stdio 两种传输
- 开源 MCP 服务器（如 `@modelcontextprotocol/server-filesystem`、`server-github` 等）现在可以通过 stdio 模式直接接入
- Skill 系统已支持参数替换和 YAML frontmatter，兼容主流开源 skill 格式
- 最大缺口：MCP 服务器动态注册（resources 和 prompts 发现）、Skill 执行沙箱

## 2026-07-06 新增需求

- **文件系统（P1）**：✅ 已完成。统一文件存储 + 14 个 Agent 工具 + 前端文件库页面，详见 `BACKEND_PROGRESS.md`
- **数据表系统（P1）**：该 2026-07-06 需求已于 2026-07-24 完成首版；工作区数据表、Agent/工作流读写、资源引用和导入导出已落地，触发器、工作流组、公式列与协作能力继续增强。
- **去掉自动追加上游输出**：agent/llm/router/api 四个 handler 移除自动追加上游输出逻辑，只用用户显式 `{{nodeId.output}}` 引用
- **集成插件中心（P1）**：🚧 七家 P0 代码主链完成。Gmail、飞书、钉钉、Google Calendar、Outlook、GitHub、Notion 已贯通目录、安装、授权/连接、26 个动作和写操作 HITL；版本 diff、签名归档、应用层回滚和失败恢复已落地，真实租户、Webhook、通用 Credential 和平台化社区治理待补

## 2026-07-06 近期代码同步

### 本轮已落地

#### 后端

- **文件系统完整实现**：`core/file_system/`（service/storage/schemas）+ `workspace_file` ORM + 8 个 Agent 文件工具 + 文件 API（upload/list/create/folder/delete/rename/move/download）；已修复 `session.commit()` 缺失导致数据未持久化
- **动态工具体系**：`core/agent/dynamic_tools/`（service/registry_provider/schema_builder + executors/），支持 HTTP/MCP/Skill 三类动态工具
- **Workspace MCP / Skill**：`workspace_mcp` + `workspace_skill` ORM + service + repository + agent_registry API
- **Checkpoint 体系**：`workflow_checkpoint` ORM + service + repository + API，支持保存/恢复/删除工作流状态快照
- **基础设施**：idempotency_service（幂等键）、context_compression_service（上下文压缩）、conversation_lock_service（并发锁）、abort.py（AbortManager + AbortSignal）
- **Agent 运行时状态**：`agent_runtime_state` ORM + service + Alembic 迁移，支持中断恢复
- **workspace_agent 升级**：已接入 AgentRuntime（runtime_service.py），含超级智能体 prompt 和工具白名单
- **联网搜索**：`web_search.py` 基于 SearXNG 聚合多搜索引擎
- **工具发现**：`discovery.py` 提供 search_tools / load_tool_detail 延迟加载

#### 前端

- **文件库页面**：`files/page.tsx` + `page.css`，表格展示、上传、新建、删除、搜索，样式对齐知识库页面
- **集成插件中心**：`integrations-hub.tsx`（Overview/Skills/MCP Tab）+ mcp-server-manager + mcp-tool-manager + skill-manager
- **工作流画布增强**：elkjs 自动布局（elk-layout.ts）、画布回放引擎（workflow-canvas-stream.ts）、动态输出端口（dynamic-outputs.ts）
- **Agent 注册 API 客户端**：`agent-registry.ts`，WorkspaceSkill / WorkspaceMcpServer / WorkspaceMcpTool 的 TypeScript 接口和 CRUD
- **NodePanel 扩展**：Agent 节点补齐 skill-selector、工具参数面板、executionMode

### 当前判断

- 文件系统模块已从"PRD 规划"推进到"基本可用"，含后端 API + 8 个 Agent 工具 + 前端页面
- 动态工具体系已建立，为后续插件/MCP/Skill 接入提供了统一框架
- Checkpoint/幂等/上下文压缩/并发锁等基础设施已落地，为多用户和高可用打下基础
- workspace_agent 已从"普通文本对话"升级为"接入 AgentRuntime 的超级智能体"
- 当前最大缺口：文件系统单元测试、动态工具端到端测试、并发锁压力测试

## 2026-07-07 Agent 流式输出 + 时间注入 + 对话体验优化

### 本轮已落地

#### 后端

- **Agent 实时时间注入**：主智能体和子智能体的 system prompt 自动注入当前时间（`Asia/Shanghai`），每轮请求实时取 `datetime.now()`，LLM 可感知日期时间上下文
- **Provider 流式调用**：`OpenAICompatibleProvider` 和 `AnthropicProvider` 新增 `chat_completion_stream` 方法，使用 `stream=True` 逐 token 返回
- **Agent Runtime 流式模式**：`_call_model_streaming` 方法在 LLM 生成过程中通过 `progress_callback` 实时推送 `model_text_chunk` 事件，同时收集 tool_calls delta
- **SSE 端点实时转发**：`/agents/chat/stream` 新增 `model_text_chunk` 事件处理，文本片段实时推送给前端；保留 fallback 兜底机制
- **子智能体保持非流式**：子智能体通过 `_call_subagent_model` 走非流式调用，结果返回主智能体整合后流式输出

#### 前端

- **SSE 传输基线（2026-07-14 修订）**：已确认 Next.js rewrite/Route Handler 会反复出现流缓冲；主页面 Agent、工作流 Copilot 和工作流运行统一由浏览器直连 FastAPI。
- **对话消息紧凑排版**：消息间距从 16px 压缩到 4px，markdown 字号从 14px 降到 13px，行高从 1.7 降到 1.6，代码块/列表/表格间距全面收紧
- **Thinking 折叠区**：`LiveGenerationMessage` 默认收起，只显示一行摘要（`🧠 Thinking · 正在分析... ▶`），点击展开查看完整 Activity Feed
- **用户消息编辑/复制**：借鉴 ChatGPT/Claude 设计，用户消息 hover 显示复制和编辑按钮；编辑时消息文本回填输入框，该消息及后续对话清除后重新发送
- **Store 扩展**：`conversation.ts` 新增 `editUserMessage` 方法

### 当前判断

- Agent 对话流式已从"假流式（完成后切块发送）"升级为"真流式（token 级实时推送）"
- 对话界面视觉密度显著提升，Thinking 过程可选展开/收起，用户体验接近主流 Agent 平台
- 当前所有 SSE 流式端点禁止经过 Next.js 代理，详见 `doc/tech/SSE_TRANSPORT.md`。

---

## 2026-07-12 文件工具全面对齐 Sim

### 本轮已落地

#### 后端

- **修复现有 8 个文件工具 executor 接口**：原 executor 签名 `(params, context: dict)` 与 registry 的 `executor(payload, session)` 不兼容，工具从未真正可用。全部改为 `(payload: dict, session=None) -> AgentToolExecutionResult`，与 knowledge/web_search 工具一致。同时修复消费方 `handlers/_file.py`
- **file_fetch 增加 headers 参数**：对齐 Sim，支持下载需要认证的文件（如 Authorization Bearer token）
- **file_write 增加 content_type 参数**：对齐 Sim，支持显式指定 MIME 类型
- **新增 6 个文件工具**：`file_rename` / `file_delete` / `file_move` / `file_list` / `file_create_folder` / `file_patch`（search_replace / anchored 编辑），对齐 Sim Copilot 服务端文件操作
- **历史架构说明**：当时 `workspace_agent` 白名单曾开放 10 个文件工具；该设计已在
  2026-07-31 被六领域子智能体架构替代，现由 `file` 子智能体独占。

#### 对齐后工具覆盖

| 操作 | Sim | 千智 |
| :--- | :--- | :--- |
| 读取元数据 | file_read | file_read |
| 提取文本 | file_get_content | file_get_content |
| URL 下载（+headers） | file_fetch | file_fetch |
| 创建文件（+content_type） | file_write | file_write |
| 追加内容 | file_append | file_append |
| 压缩 | file_compress | file_compress |
| 解压 | file_decompress | file_decompress |
| 分享管理 | file_manage_sharing | file_manage_sharing |
| 重命名 | workspace_file(rename) | file_rename |
| 删除 | workspace_file(delete) | file_delete |
| 移动 | - | file_move |
| 列表 | - | file_list |
| 创建文件夹 | file-folders(create) | file_create_folder |
| Patch 编辑 | workspace_file(patch) | file_patch |

### 待用户决策的困难项

| 困难项 | 说明 | 困难原因 |
| :--- | :--- | :--- |
| 文档编译引擎 (doc-compile) | Sim 在 E2B 沙箱中执行 pptxgenjs/docx/reportlab/openpyxl 代码生成 PPTX/DOCX/PDF/XLSX | 需要沙箱基础设施、内容寻址缓存、LibreOffice 重算，是一个完整子系统 |
| 两步意图模式 (intent store) | Sim 用 Redis 存储文件编辑意图，防止并发子代理交叉写入 | 架构级改造，需要 Redis 集成、channelId 隔离、TTL 管理；当前单代理直接写入模式足够 |
| 完整分享系统 | Sim 支持 public/password/email/sso 4 种访问模式 + 持久公开链接 | 需要新建 DB 表存储分享配置、认证中间件、前端分享管理页面 |
| 嵌入图片引用校验 | Sim 检测内容中 `/api/files/view/<id>` 引用并验证归属 | 需要前端渲染一致性保证和引用检测逻辑 |

---

## 2026-07-12 并行工具执行对齐 Sim

### 本轮已落地

#### 后端

- **子智能体并行工具执行**：`SubAgentDefinition` 新增 `max_parallel_tools` 字段（默认 3，1 = 顺序执行）；`run_subagent` 工具执行循环重构为 `asyncio.gather` + `Semaphore` 并行模式，单个工具异常不中断其他并行工具（对齐 Sim 的 `Promise.allSettled`）
- **主智能体并行异常隔离**：`AgentRuntime` 的 `asyncio.gather` 从 `return_exceptions=False` 改为 `return_exceptions=True`，异常工具构造失败结果不中断其他工具
- **子智能体工具执行防御**：`_execute_single_tool` 内部 try/except 包装，防止单个工具异常传播到 `asyncio.gather` 导致整批失败

#### 对齐效果

| 维度 | Sim (Promise.allSettled) | 千智 (改动前) | 千智 (改动后) |
| :--- | :--- | :--- | :--- |
| 主智能体并行 | 所有 provider 原生支持 | 已有，但异常会中断整批 | 已有，异常隔离 |
| 子智能体并行 | 无子智能体 | 不支持 | 支持，异常隔离 |
| 并发控制 | 无限制 | Semaphore(max_parallel_tools) | Semaphore(max_parallel_tools) |
| 异常隔离 | allSettled 逐个捕获 | gather 异常会传播 | return_exceptions=True 逐个捕获 |

---

## 2026-07-10 阶段判断

### 本轮已落地

- **edit_workflow 稳定协议**：模型 operation 收敛为 add/edit/delete/insert/extract，业务拓扑只通过 params.connections；独立 connect/disconnect/validate 已删除。
- **条件分支 ELSE 连线彻底修复**：`_evaluate_if_else_cases` 回退到 `_targetBranches` 最后一个 ID、`_repair_missing_branch_handles` 从节点 config 读取合法 handle、`_normalize_condition_config` 自动对齐 case_id 与分支 ID
- **子智能体结构化执行报告**：子智能体返回 successes/failures/skipped/workflowState，主智能体可据此精确续传
- **自动 DAG 校验**：workflow 子智能体完成后由代码只读运行 GraphPlanner + lint，不会为了校验再次调用 edit_workflow。
- **Sim 保存链路对齐**：编辑引擎自动执行 connections 建边、pending 恢复、DAG/schema、lint、targeted autolayout 和单次持久化；外层二次全图布局已删除。
- **开始节点变量修复**：`defaultValue` 覆盖 raw text 解析结果，两个执行路径都已修复
- **查询类工具错误不致命**：避免 LLM 自愈成功但仍返回 ok=False
- **ReAct 诊断续传**：`edit_workflow` 的 lint/DAG/跳过项作为模型 Observation 返回而非任务级失败；workflow 子智能体可继续修复，不会因 `all_errors` 被提前判失败。
- **预保存降级**：生成前的画布保存改为静默、非阻塞同步；保存失败不再中断生成，且 API 返回的结构错误会显示真实信息而不是统一网络错误。
- **生成基线保护**：带 `workflowId` 的请求不会再将已有工作流替换为空白 start/end 图；已有画布改走专用 Copilot 编辑 SSE。
- **预览隔离修复（2026-07-14）**：`dryRun` 作为运行上下文传递到 workflow 子智能体，并强制覆盖其 `edit_workflow` 工具参数；生成预览不再提前写库，确认阶段的 baseHash 校验只拦截真实并发修改。
- **生成策略对齐**：生成请求的 `apply/dryRun/maxSteps` 已传入 Copilot branch，dryRun 会返回 preview workflow 和凭证。

### 当前判断

- 工作流 Copilot 主链可用，条件分支编排和连线已修复，可进入真实业务试用
- edit_workflow 已对齐 Sim 的核心 operation/connection 语义，并增加多模型兼容防御层；最终可用性仍以生成、修复、保存的端到端回归为准
- 子智能体错误传递链路已增强，主智能体可根据结构化报告做精确续传规划
- 最大缺口仍在"长会话治理、可恢复性、统一审计链路"

### 接下来最急需做的事情

1. 继续测试条件分支多分支场景，验证弱模型生成质量
2. 完善主智能体续传逻辑，增加自动重试策略
3. 补 provider token 级流式、abort / resume / checkpoint 生命周期
4. 补最小回归测试集
5. 补错误码、日志字段、导出能力

---

## 2026-07-02 阶段判断

当前可以进入“真实场景试用”，但还不适合直接按“企业级稳定版”承诺交付。

### 已基本具备试用条件的能力

- 工作流生成与增量编辑
- 条件分支编排与连线
- 工作流运行日志与首版 trace
- 附件上传与文件解析首链路
- 知识库检索主链路
- 通用 agent chat 后端主入口
- 新对话页首版流式展示、workspace 历史会话落库与回放
- 前后端时间展示与数据库会话时区已统一到 `Asia/Shanghai`

### 试用前必须明确的边界

- 新对话页和助手页样式已开始收敛，但底层组件抽象尚未完全统一
- workspace 历史会话已具备列表、新建、回放主链路，重命名、删除确认、错误重试等治理能力仍需补
- Agent Chat 当前是接口/UI 层 chunk 流式，provider token 级真实流式仍未完全打通
- agent trace 的持久化和调试闭环还弱于 workflow run
- 中止、恢复、checkpoint 仍未完全对齐 Sim
- 凭据治理、脱敏审计、导出检索仍未完成

### 接下来最急需做的事情

1. 前端继续抽公共聊天组件：消息列表、输入框、附件区、停止回答、错误态复用同一套实现
2. 把 agent trace 做成和 workflow run 同等级的持久化与展示
3. 补 provider token 级流式、abort / resume / checkpoint 生命周期
4. 补最小回归测试集，至少覆盖真实试用要走的 5 条主链
5. 补错误码、日志字段、导出能力，便于一线排障和运维
6. 继续收口模型配置和凭据治理：用户 Key 入库加密、脱敏回显、配置变更审计

## 文档维护规则

- `doc/PROJECT_STATUS.md`：项目总台账，只记录模块级状态、前后端分工和当前优先级。
- `doc/tech/FRONTEND_ARCHITECTURE.md`：前端架构、重构结论和结构债务的唯一入口；功能进度统一写入本总览或对应专项台账。
- `doc/BACKEND_PROGRESS.md`：后端细节台账，小功能迭代完成后优先更新这里。
- `doc/prd/v1.md`：产品需求基线，只在需求边界、优先级或产品定位变化时更新。
- `doc/tech/*`：技术专题文档，执行引擎、节点体系、Agent、Copilot 对齐方案放这里。

## 状态说明

| 状态 | 含义 |
| :--- | :--- |
| 已完成 | 已实现并可进入日常测试 |
| 部分完成 | 已有可用骨架或原型，还缺生产化能力 |
| 未完成 | 尚未开始或只有文档规划 |
| 待验证 | 已开发，需要用户重点测试 |

## 当前开发基线

```text
前端：Next.js + React + TypeScript
后端：Python 3.12 + FastAPI
数据：PostgreSQL + SQLAlchemy + Alembic
任务：Redis + Celery（已接入）
对象存储：MinIO
部署：Docker Compose
架构：Controller -> Service -> Repository -> Model
```

本地入口：

- 前端工作台：http://localhost:3000
- 模型配置：http://localhost:3000/settings/models
- FastAPI：http://localhost:8000
- FastAPI 文档：http://localhost:8000/docs

## 模块总览

| 模块 | 责任 | 优先级 | 状态 | 当前判断 |
| :--- | :--- | :--- | :--- | :--- |
| 1. 工作台外壳 | 前端 | P0 | 已完成 | 中文工作台、新对话、工作流列表、模型配置入口已形成稳定基线 |
| 2. 工作流画布 | 前端 | P0 | 已完成 | 节点、连线、缩放、拖拽、选择、保存、撤销/重做、批量操作已可日常使用 |
| 3. 节点库与配置 | 前端 + 后端 | P0 | 部分完成 | 前端节点库、右侧配置面板、上次运行视图、下一步节点交互已可日常测试；后端 NodeRegistry schema 输出和凭据选择仍待补齐 |
| 4. Copilot 工作流生成/编辑 | 前端 + 后端 | P0 | 部分完成 | 生成与增量编辑主链路已打通；工作流级会话、新对话、SSE 阶段反馈、thinking 对话流、当前画布复用、主从子智能体展示、dryRun 预览确认与 checkpoint 兜底已接入；仍需人工审核开关、预览态持久化和更完整的生产审计 |
| 5. AgentRuntime | 后端 | P0 | 部分完成 | 已有工具目录、节点目录、主从子智能体、tool loop、监督重试和 trace；主智能体和子智能体均已支持并行工具执行（对齐 Sim 的 Promise.allSettled 模式）；memory 压缩、更多子智能体仍待补 |
| 6. 工作流执行引擎 | 后端 | P0 | 部分完成 | run/step 记录、SSE 状态流、部分真实节点已具备；异步、重试、取消、更多真实节点待补 |
| 7. 运行日志 | 前端 + 后端 | P0 | 部分完成 | 底部运行日志已简化为日志主视图，节点上次运行结果可在右侧查看；错误卡片、复制、耗时/token 统计待补 |
| 8. 模型配置 | 前端 + 后端 | P0 | 已完成基线 | RAGFlow 三分区管理 + 紧凑交互；供应商实例/模型目录、凭据继承、启用/默认策略、乐观并发和严格连接探测已打通 |
| 9. 知识库 / RAG | 前端 + 后端 | P0 | 已完成 | 知识库 CRUD、文件上传、异步解析、向量检索、删除清理、MinIO 存储已形成基线 |
| 10. 插件与工具集成 | 前端 + 后端 | P1 | 部分完成 | SkillHub/GitHub/URL 和 MCP Tool 子集可用；三方应用已有专用加密 Credential 与强制审批，通用 MCP Credential、完整 MCP 和生态治理待补 |
| 11. Sandbox / 对象存储 | 后端 + 运维 | P0 | 部分完成 | Dify sandbox 与 MinIO 已接入；依赖管理、网络策略、浏览器沙箱待补 |
| 12. 用户与工作区 | 前端 + 后端 | P0 | ToC 基线可测试 | 注册登录、HttpOnly Cookie、自动 refresh、全局路由守卫、个人资料/账号安全、工作区/成员/邀请/Owner 转移已验证；IDOR 核心矩阵已验收，CSRF/后台任务/对象存储端到端验收、统一权限矩阵边缘接口与 ToB 企业身份待补 |
| 13. 配置体系与密钥管理 | 后端 + 运维 | P0 | 部分完成 | 系统配置走 env；模型 BYOK 与三方应用 Connection 使用专用加密字段；通用插件/MCP Credential、key version 和密钥轮换待补 |
| 14. 文件系统 | 前端 + 后端 | P1 | 已完成基线 | 后端 CRUD + 14 个 Agent 文件工具 + 会话附件正式资产 + 前端文件库页面；解析缓存与生命周期治理待补 |
| 15. 集成插件中心 | 前端 + 后端 | P1 | 七家 P0 与应用层发布治理完成 | Gmail/飞书/钉钉/Google Calendar/Outlook/GitHub/Notion 的目录、安装、应用配置、OAuth/企业连接、26 个动作、写操作 HITL、刷新锁、兼容门禁、签名发布物、版本回滚和失败恢复已完成；真实租户联调、Webhook、其余 OAuth/MCP 与平台化供应链治理待补 |
| 16. 动态工具体系 | 后端 | P1 | 已完成 | HTTP/MCP/Skill 三类动态工具注册、Schema 构建、执行器已实现 |
| 17. 工作流 Checkpoint | 后端 | P0 | 已完成 | workflow_checkpoint ORM + service + repository + API |
| 18. Agent 运行时状态 | 后端 | P0 | 已完成 | agent_runtime_state ORM + service + Alembic 迁移，支持中断恢复 |

## 前后端分工

### 前端

| 模块 | 优先级 | 状态 | 当前任务 | 依赖 |
| :--- | :--- | :--- | :--- | :--- |
| Copilot 会话 UI | P0 | 部分完成 | 已支持历史消息加载、新对话、thinking 对话流、阶段反馈、主/子智能体与工具调用展示；workspace 新对话已接历史会话和首版流式；后续继续补公共组件抽象、人工审核开关和 checkpoint 回滚体验 | 后端 conversation API |
| 变更预览/确认 | P0 | 部分完成 | 已支持 dryRun 生成预览、前端确认/取消、后端确认落库；仍需补人工审核开关、预览态持久化和结构化确认事件 | 后端 dryRun/apply |
| 工作流画布 | P0 | 已完成基线 | 在稳定基线上继续收敛细节和交互一致性 | 无 |
| 节点配置 | P0 | 部分完成 | 右侧面板已拆分、下一步链路已读取真实画布连接；继续优化 schema 表单、变量引用、凭据选择 | 后端 NodeRegistry schema |
| 运行日志 | P0 | 部分完成 | 独立日志页已升级为 Sim 式列表 + 右侧 Overview / Trace 详情，支持搜索、筛选、排序、刷新、导出和概览统计；agent iteration trace、脱敏仍待补 | 后端 step detail + trace persistence |
| 知识库页面 | P0 | 已完成基线 | 已有原始文件预览/下载、检索测试、切分规则和统计；继续增强引用定位与解析可观测性 | 后端知识库扩展 API |
| 模型供应商设置 | P0 | 已完成基线 | RAGFlow 3/5 + 2/5 三分区、60 个当前可执行类型供应商入口、1001 条模型预设、可搜索默认模型下拉、启用/默认、凭据继承已落地；补带登录态视觉回归、键盘 E2E、健康历史和 Credentials 选择器 | 模型目录 API、健康状态 API |

### 后端

| 模块 | 优先级 | 状态 | 当前任务 | 输出给前端 |
| :--- | :--- | :--- | :--- | :--- |
| Copilot 会话上下文 | P0 | 部分完成 | 每个 workflow 独立 conversation，支持默认会话、新建会话、历史消息加载，AgentRuntime 注入历史 user/assistant 消息；workspace_agent conversation 已可独立落库回放 | conversationId、messages、toolCalls、workflowDiff |
| LLM Tool Planner | P0 | 已完成基线 | 主 Agent 已基于工具 schema 自主规划 toolCalls，规则主要下沉为监督/兜底，不再是主路径 planner | toolCalls、assistant content |
| edit_workflow 工具 | P0 | 已完成基线 | 模型使用 add/edit/delete/insert/extract + params.connections；代码执行 deferred/pending、DAG/schema、lint、targeted autolayout 和持久化 | workflowDiff、lint、errors |
| Workflow Lint | P0 | 部分完成 | 校验并修复 AI 生成/编辑后的 workflow | 用户可读错误和建议 |
| AgentRuntime | P0 | 部分完成 | 多步 tool loop、tool result 回灌、trace；workflow run trace 已持久化，agent iteration trace 仍待补 | tool trace |
| 执行引擎 | P0 | 部分完成 | 节点真实执行、错误结构、timeout/retry | run/step 数据 |
| 知识库 / RAG | P0 | 已完成基线 | 保持 MinIO 上传、索引、检索、删除链路稳定，并继续补查询日志、切分规则、统一总表 | 文档、片段、检索结果、状态 |
| 模型目录与 Provider | P0 | 已完成基线 | `model_provider_configs`、模型覆盖/继承、目录唯一约束、`updatedAt` 并发、默认/启用策略和严格探测已落地；继续补健康历史、token/cost 和数据库集成回归 | 脱敏目录、默认/启用结果、测试诊断 |
| 配置体系 | P0 | 部分完成 | 模型 BYOK 已加密并支持供应商继承；继续梳理 env / DB / public 边界，补插件/MCP 通用 Credentials 与密钥轮换 | 脱敏配置、凭据引用 |

## 当前优先级排序

当前主线为“V1 平台收口”，按主链可信度排序：

1. **平台整体验收**：真实数据库迁移 → 权限边界 → 注册与会话恢复 → 核心模块访问 → 工作区资产持久化。
2. **修复 V1 P0**：坏图、丢图、旧图覆盖、重复节点/边、自然语言假成功、长时间无反馈和不可理解错误。
3. **统一体验**：主页面、工作流、知识库、文件、预览和日志的视觉、加载、空状态与错误反馈一致。
4. **封板回归**：以 `pnpm accept:v1` 作为平台级门禁；固定 Agent 评测集和质量阈值进入 V2。
5. **反馈回收**：记录缺失能力、部署/数据/采购约束，用真实反馈确定 V2 优先级。

Agent 深度 Trace、完整审核策略、跨实例 preview、数据表平台、企业 Credentials、队列恢复和审计告警属于 V2，不作为当前 V1 演示退出条件。

配置方案见：`doc/tech/CONFIGURATION_STRATEGY.md`
Agent 方案见：`doc/tech/AGENT_TECH_IMPLEMENTATION.md`

## 最近验证记录

| 项目 | 结果 |
| :--- | :--- |
| 前端 type-check | 通过 |
| 模型目录 schema / 授权 / 连接校验定向测试 | 24 项通过 |
| FastAPI app 导入 | 通过 |
| Copilot 增量编辑后端 MVP | 通过 |
| Copilot 增量编辑前端接入 | 已接入生成/编辑双 SSE 路径，浏览器直连 FastAPI；禁止 Next 流式代理 |
| 工作流 run/step 记录 | 已具备后端查询能力 |
| 日志节点级详情 | 已有基础，底部日志与右侧上次运行已拆开，样式仍可继续优化 |
| 工作流开始节点输入 | 已修复前端旧 `workflowInput` 覆盖开始节点当前 Value 的问题 |
| 知识库上传解析 | 通过 |
| 知识库检索召回 | 通过 |
| 知识库删除清理 | 已修复文档/片段/向量/MinIO 清理链路 |
| 文档路径落库 | `knowledge_documents.path` 已接入 |

## 当前已知问题

| 问题 | 优先级 | 处理方式 |
| :--- | :--- | :--- |
| Copilot 人工审核仍未配置化 | P0 | dryRun/预览确认已接入；继续补人工审核开关、预览态持久化、确认/拒绝结构化审计 |
| 长会话缺 summary/checkpoint | P0 | ✅ checkpoint 已实现，summary/context_compression 已实现 |
| 生成时历史坏图触发保存门禁 | P0 | 已修复已有图被空白基线覆盖；预保存不阻断生成。继续补 ReAct 修复路径和最终保存门禁端到端回归 |
| 日志详情中的触发来源与成本字段未结构化落库 | P1 | 当前详情已对齐 Sim 交互，后续由执行入口补充 trigger/cost 字段并纳入筛选导出 |
| 配置体系尚未完全对齐参考项目 | P0 | ✅ 模型供应商级加密凭据、模型覆盖/继承和脱敏回显已完成；后续补通用 Credentials、健康历史、插件/MCP 凭据与密钥轮换 |
| 知识库查询日志 | P1 | ✅ 已通过 `knowledge_queries` 落库并提供列表/统计 API |
| 知识库处理规则 | P1 | ✅ 已接入 `knowledge_process_rules` 和分段预览；继续补规则版本治理 |
| 向量/关键词存储 | P1 | ✅ 已使用统一总表并按 `kb_id/workspace_id` 隔离 |
| 原始文件回溯 | P0 | ✅ 已基于 `knowledge_documents.path` 提供预览/下载接口和前端入口 |
| 文件系统 session.commit() 缺失 | P0 | ✅ 已修复，6 个写操作端点已补 commit |
| workspace_agent 未接入 AgentRuntime | P0 | ✅ 已接入，含超级智能体 prompt 和工具白名单 |
| 幂等/并发控制缺失 | P0 | ✅ idempotency_service + conversation_lock_service 已实现 |
| 工作流二次运行沿用旧输入 | P0 | ✅ 前端运行参数已优先读取开始节点当前 Value，旧页面状态仅作为空值兜底 |

## 后续原则

- 新业务 API 默认写在 `backend/app/api/v1`，不继续扩大 Next Route Handlers。
- 前端继续使用 `/api/v1/*`，由 Next rewrites 代理到 FastAPI。
- 后端坚持 `api -> services -> repositories -> models` 分层。
- Agent/Copilot 相关代码必须模块化，避免把 planner、memory、tool loop 都堆到一个文件。
- 新增节点必须同步节点定义、前端 schema、后端 handler、运行测试。
- 文档、接口、页面都保持 UTF-8 中文，避免乱码扩散。
# 2026-07-24 数据表系统首版补齐

- **数据表系统**：参考 `reference-projects/sim` 补齐首版可用闭环，新增工作区级数据表 ORM、Alembic 迁移、表/行/列 API、CSV 导入导出、过滤与排序查询、批量插入/更新/删除、upsert，以及 `table` Agent 工具和工作流 Table 节点。
- **前端页面**：新增 `/tables` 独立页面，支持数据表列表、创建、重命名、删除、列管理、单元格编辑、行增删、CSV 导入导出、搜索、filter 和 sort；首页资源入口已跳转到数据表页面。
- **对话资源**：`+ 添加资源` 的数据表分类已接入真实 `/api/v1/tables` 列表，Workspace Agent 会加载被引用表的 schema 和前 5 行预览作为上下文。
- **当前边界**：首版已满足 V1 演示和工作流读写需求；公式列、视图权限、单元格协作、强唯一约束和大表数据库下推过滤仍留到后续增强。
### 2026-07-24 数据表 Sim 对齐版完成
- 数据表从单页原型升级为 Sim 一致的信息架构：`/tables` 是资源列表，`/tables/[tableId]` 是表格工作台详情页。
- 表格详情页已具备 V1 工作台能力：筛选、排序、查找、内联编辑、列菜单、列宽、列顺序、固定列、行详情、批量选择、CSV 导入导出。
- 后端补齐当前表 CSV 追加导入接口，前端导出改为带鉴权下载，避免依赖裸链接丢失登录态。
- 验证记录：后端 compileall、Alembic check、前端 type-check、diff whitespace check 均通过。

### 2026-07-24 资源工作台与运行日志体验收口

- 数据表必填列完成前端聚焦/高亮和后端单行、批量、正式新增二次校验，草稿编辑与正式约束的边界已明确。
- 文件库筛选布局完成响应式修复；工作流节点复用设置页的分组模型选择器，长文本溢出已约束。
- 独立运行日志页完成 Sim 式表格列表和右侧详情抽屉，已有运行记录可按工作流/智能体、状态、时间和关键词浏览，并支持 CSV 导出。
- 资源归属、创建者、团队删除权限、流式文本空白收敛及对应初始化 SQL 已同步进入本轮版本。
- 构建巡检修复 Next 15 动态 API 路由参数与重置密码 Suspense 兼容问题；团队文件权限 403 不再被转换为 500；后端完整测试 69 项通过、1 项跳过。

### 2026-08-04 数据库基线审计

- 数据库清理已通过 Alembic `20260804_0035`、`20260804_0036` 完成。
- 经过代码、ORM、外键和数据量核对，已删除遗留 `agents`、`agent_runs` 表及 3 个无用工作流字段。
- `data_tables`、`data_table_rows` 已补充表和字段注释，归档 SQL 基线已同步。
- 运行验证通过：数据库迁移头一致，`alembic check` 无 schema drift。
