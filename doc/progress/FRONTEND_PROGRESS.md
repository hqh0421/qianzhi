# 千智前端开发进度台账

更新时间：2026-08-03
参考项目：Sim（GitHub）、Dify（GitHub）、RAGFlow（GitHub）
开发基线：Next.js 15 + React + TypeScript + React Flow 11 + Zustand 5

当前主线：V1 客户演示版。优先保证统一对话、工作流、知识库、文件、预览和运行日志的视觉一致、反馈连续与真实场景闭环；企业级审计、多实例恢复和完整治理进入 V2。

### 2026-08-03 集成动作复选框与验证反馈

- 动作复选框保留受控状态，以服务端返回的绑定结果回写启停状态，并补充动作级可访问名称；请求期间当前连接动作区禁用，
  防止重复提交和状态乱跳。
- “验证”按钮增加“验证中…”状态，成功后显示“验证成功”或“验证完成，需要重新连接”，服务端错误继续在授权区展示。
- 前端全量 TypeScript 检查当前仍被既有 `frontend/lib/plugins.ts`、`frontend/lib/workflows.ts` 中的
  `WorkflowNodeType` 类型错误阻断，非本次集成页面改动引入。

### 2026-08-03 集成验收前端类型阻断清理

- 清理工作流插件市场中已经不在 `WorkflowNodeType` 基线内的旧入口，并将 fallback 工作流的旧
  `schedule/input/output` 类型映射到当前有效的 `start/variable/end` 类型。
- 验证：`pnpm --filter @qianzhi/frontend type-check` 通过；三方集成后端定向测试 `19 passed`。

### 2026-08-03 插件市场状态文案与真实授权状态同步

- 清理“授权能力将在下一阶段接入”旧占位文案；“我的插件”现在根据真实 Provider 配置和 Connection 状态显示
  “待配置应用”“应用已配置，等待建立连接”或“已连接 N 个个人账号/工作区应用”。
- 已安装插件仍保留版本、启停和卸载操作，授权动作统一在“应用授权”页按连接管理。
- 验证：`pnpm --filter @qianzhi/frontend type-check`、`git diff --check` 通过。

### 2026-08-03 集成中心信息架构重构

- “插件市场”只负责发现和安装；“我的插件”只负责已安装插件的启用、停用、版本和卸载，并通过“管理授权”跳转，
  不再重复展示厂商配置和 Connection 状态。
- “应用授权”集中负责 Gmail、飞书、钉钉的 Client 配置、账号/工作区 Connection、验证、断开和 Agent 动作权限。
- “自定义集成”成为独立一级入口，明确承载 MCP Server/Tool，用于内部 API、私有服务和市场之外的扩展能力，
  不再作为“我的插件”的隐藏高级区。
- 验证：`pnpm --filter @qianzhi/frontend type-check`、`git diff --check` 通过。

### 2026-08-03 integrations 页面样式统一

- 清理页面末尾对白底和超宽容器的重复覆盖，统一为浅灰工作台背景、1280px 内容宽度和稳定的响应式边距。
- 市场、我的插件、应用授权、自定义集成、Skills 与 MCP Registry 统一使用白色面板、8px 圆角、灰色边框、
  深色主按钮、统一输入框焦点态和状态标签。
- 新增四个一级入口后的移动端导航支持换行，避免窄屏下入口挤压和溢出。
- 验证：`pnpm --filter @qianzhi/frontend type-check`、`git diff --check` 通过。

### 2026-07-30 Gmail、飞书、钉钉 P0 集成中心

- 应用授权页支持为已配置的飞书、钉钉企业应用建立工作区共享连接，并展示连接状态、验证和断开入口。
- Gmail 个人连接展示搜索、正文、草稿、发送四个独立动作；飞书展示消息、多维表格读/新增/更新、文档五项动作；钉钉展示群消息与待办两项动作。
- 连接行按 Provider 展示可用动作；所有外发和写入动作明确标记“每次审批”，读取动作可独立启停，失效连接禁用动作与读取入口。
- 厂商配置表单按 Gmail OAuth Client ID、飞书 App ID、钉钉 AppKey 显示对应文案；Secret 更新留空继续由服务端保留密文。
- 验证：仓库现有 TypeScript 编译器执行 `tsc --noEmit -p frontend/tsconfig.check.json` 通过；与完整后端快照共同回归为 `214 passed, 1 skipped`。

### 2026-07-30 侧栏持久化操作与后台续写闭环

- 修复工作流原位重命名保存 422：普通画布保存会剥离仅用于列表展示的 `pinned/pinnedAt` 元数据；重命名改走只提交 `{name}` 的元数据 PATCH，不再触发旧工作流的节点/连线校验。
- 对话记录重命名改为原位输入，并修正通用侧栏规则的 CSS 优先级，使显示态与编辑态都保持原行图标、13px 字号和颜色；工作流原位输入保持列表原有 15px 字号及当前项字重。两者均支持 Enter/失焦保存、Esc 取消。
- 每个未置顶工作流显示固定 Workflow 图标，置顶项继续显示 Pin 图标；图标与名称使用稳定布局，长名称不会挤掉操作入口。
- 会话和工作流删除统一采用项目数据表同款危险确认弹窗，显示资源名称、不可恢复提示、关闭/取消/删除状态，不再使用 `window.confirm`。
- 工作流菜单补齐置顶/取消置顶，并用 Pin 图标标识置顶项；会话与工作流列表均按置顶时间优先、更新时间次优排序。
- 首次发送在启动 SSE 前创建真实会话并立即加入历史列表，再把草稿上下文迁移到正式会话上下文；切换到新对话后原请求继续输出，返回历史项可恢复完整结果。
- 对话历史加载失败时不再清空已有列表，侧栏显示紧凑错误状态和原位重试按钮；重试期间保留现有内容，避免误判为“暂无对话记录”。
- 浏览器验证：发送后历史立即出现并在后台完成；会话 Enter/失焦重命名、工作流元数据重命名、会话/工作流置顶与取消置顶均成功，未再出现 `greenlet_spawn`；两类删除确认弹窗通过。
- 浏览器计算样式验证：会话显示态与编辑态均为 13px/400/15.6px，工作流显示态与编辑态均为 15px/700，重命名不再发生字体跳变。
- 验证：前端 TypeScript 通过；会话、工作流元数据更新和上下文定向测试共 `18 passed`。

### 2026-07-30 侧栏列表操作修复

- 会话记录行改为“弹性标题列 + 固定操作列”，长标题只在自身区域省略，当前项、悬停项和触屏设备均可访问重命名、置顶/取消置顶、删除菜单。
- 移除“工作流列表”分组头部没有业务行为的省略号，只保留新建入口。
- 工作流行菜单改为列表内展开，不再使用会被侧栏滚动容器裁切的绝对定位弹层；点击列表外区域会自动关闭菜单。
- 工作流重命名改为原名称位置直接编辑，按 Enter 或移出光标时保存，按 Esc 取消，并通过既有 `/workflows/{id}/state` 接口持久化；失败时恢复原名称并提示。
- 验证：浏览器确认菜单展开、原位输入和回车保存正常；前端 TypeScript、`git diff --check` 与侧栏定向回归测试通过（`4 passed`）。

### 2026-07-30 会话切换续写与侧栏容量治理

- 修复会话历史异步加载覆盖流式快照的问题：切换会话时捕获目标 `contextKey`，历史响应只写回目标上下文；目标仍在生成时不使用持久化历史覆盖本地增量输出。
- 发送后切换到其他会话或工作区模块，原会话仍由独立 `AbortController + contextKey` 在后台接收输出；切回后直接恢复当前快照。
- 左侧栏采用“固定工作区头部 + 中部单滚动区 + 固定账户底部”：最近 100 条对话、资源和全部工作流共享一条纵向滚动，不再使用对话/工作流双滚动，也取消工作流只显示前 8 条的限制。
- 方案取舍：独立双滚动区容易产生滚轮焦点冲突；分页或独立管理页适合后续上百条数据；当前单滚动方案对现有信息量最直接，并保留折叠分组降低滚动距离。
- 会话三点菜单在当前项、鼠标悬停和触屏环境均可访问，继续提供重命名、置顶/取消置顶和删除。
- 会话标题展示兼容清理旧数据中的编号和 Markdown；后端标题生成同步清理这些格式，避免列表继续出现 `1. **标题**`。
- 右侧输入历史在窄视口下限制为最大 `340px`，避免单条记录时形成大面积空白；消息原位编辑器改为紧凑白底、8px 圆角和图标式取消/发送工具栏。
- 验证：前端 TypeScript 与 `git diff --check` 通过；会话上下文隔离、授权、回退和标题清洗定向测试 `11 passed`。

### 2026-07-30 对话输入历史与原位编辑

- 主对话区右侧新增“本轮输入”历史栏，只展示用户输入；支持点击定位原消息，并根据消息滚动位置同步当前高亮项。
- 输入历史不提供回退入口；用户从原消息的编辑按钮进入气泡内编辑，取消不改变消息，发送编辑结果时才执行尾部回退并重新请求。
- SSE 完成后重新读取持久化消息，使用数据库消息 ID 替换本地临时 ID，避免刷新前回退只能修改本地状态。
- 桌面端使用紧凑悬浮历史栏，窄屏使用遮罩抽屉；文本均做单行截断，底部输入区使用完整盒模型约束，避免横向溢出。
- 会话列表三点菜单支持重命名、置顶/取消置顶和删除，置顶结果由后端持久化。
- 已验证：前端 TypeScript 类型检查通过；真实页面桌面视口 `1280px` 下页面与底部输入区无横向溢出，原消息编辑、取消和输入历史定位正常。

### 2026-07-30 三方应用插件市场 M0

- `/integrations` 调整为“插件 / 技能 / 应用授权”一级结构；插件市场对接只读目录 API，
  提供搜索、分类和来源筛选、详情抽屉与加载/失败/空状态。
- 参考 Dify 的市场信息密度保留“市场 / 我的”视图；现有 Skill 管理完整保留，MCP Server/
  Tool 管理收纳到“我的插件 → 自定义集成”。
- 应用授权页明确处于未接入状态，目录卡片也显示“待接入”，避免产生已安装、已授权或可直接调用
  Gmail、飞书、钉钉的错误预期。
- 已验证：`pnpm --filter @qianzhi/frontend type-check` 通过。

### 2026-07-30 Gmail、飞书、钉钉安装记录 M1（第一阶段）

- 插件市场只展示 Gmail、飞书、钉钉，详情抽屉提供真实“安装插件”操作；安装后自动切换至“我的插件”。
- “我的插件”显示版本、待配置/已停用状态，并支持启用、停用和卸载；市场卡片同步显示当前工作区的
  安装状态，不以静态标签伪造已授权。
- 应用授权仍明确显示为空状态，直到 M2 加入 Connection 与 OAuth；前端不收集 token、client secret
  或自定义 Authorization header。
- 已验证：`pnpm --filter @qianzhi/frontend type-check` 通过。

### 2026-07-30 三方应用凭据配置 M2（底座）

- 应用授权页已不再是静态空状态：已安装的 Gmail、飞书、钉钉按“未配置 / 等待授权”展示，管理员可打开
  厂商应用配置表单并选择个人 OAuth 或工作区应用模式。
- Client Secret 只在保存时发送一次，已配置后仅显示状态；更新时空 Secret 表示保留服务端密文，前端不会
  回填或展示任何既有凭据。
- 账号连接、跳转 OAuth、重连和撤销按钮尚未出现，避免将厂商应用配置误认为用户账号授权。

### 2026-07-30 Gmail OAuth 个人连接 M2

- 应用授权页在 Gmail 厂商应用配置完成后显示“连接 Gmail”，已有连接时显示个人账号数量并支持“添加账号”。
- 浏览器只请求服务端生成的厂商授权 URL；OAuth 回跳后自动切换到应用授权页，展示成功、取消或失败结果。
- 页面不展示 Client Secret、access token 或 refresh token；飞书和钉钉继续只显示应用配置状态，直到各自企业授权链落地。

### 2026-07-30 Gmail 连接生命周期 M2

- 应用授权页按当前成员列出 Gmail 连接别名、状态和只读 scope 提示，支持手动刷新和带确认的断开操作。
- 刷新令牌已失效时页面显示“需重连”，不会显示或替换为其他成员的账号；仍不提供任何 Gmail 邮件动作入口。

### 2026-07-30 Gmail 只读预览 M3（第一步）

- 已连接 Gmail 增加“查看邮件”入口，可显示最近邮件或使用 Gmail 搜索语法查询；结果只展示主题、发件人、时间和摘要。
- 预览固定在应用授权页内，不展示邮件正文、附件或任何凭据；连接需重连时禁用读取入口。

### 2026-07-30 Gmail Agent 读取动作 M3

- 每个已连接 Gmail 账号均可独立启用或停用“Agent 读取”；开关只作用于当前成员自己的 Connection。
- 页面仍不展示绑定 ID、搜索词、邮件正文、附件或令牌；需重连的 Connection 禁用该操作。

### 2026-07-30 Gmail 邮件详情 M3

- Gmail 邮件预览中的摘要支持点击查看纯文本正文，正文过长会明确显示截断提示；界面不展示附件或 HTML 源码。
- 每个 Gmail 连接的 Agent 搜索和 Agent 正文读取改为两个独立开关，避免用户未确认时向 Agent 暴露邮件正文。

### 2026-07-27 Skill 安装与产物下载

- 集成中心 Skill 管理支持手工创建、本地包上传、SkillHub/GitHub/URL 安装、来源同步、
  启停和删除。
- 通用超级智能体从 `run_user_skill` 工具结果中提取 `WorkspaceFile.fileId`，显示文件名、
  类型、大小和下载按钮；历史会话重新加载后仍能恢复文件卡片。
- 下载复用 `/api/v1/files/workspace/{fileId}/download`，由后端执行当前工作区权限校验，
  前端不直接接触 MinIO 地址。
- Skills Tab 已识别 `sourceType=builtin`，展示“系统内置 / 已验证 / 版本 / 哈希 / 包大小”，
  隐藏编辑和删除动作，并提供“更新内置包”。独立“内置 / 已安装 / 自定义”分组、
  版本差异提示、停用和派生副本 UI 仍待补齐。

### 2026-07-24 模型配置失败前置提示
- `/settings/models` 在模型启用、设置为默认模型前会复用连接测试接口；如果返回“LLM 服务已响应，但没有返回文本内容。”等失败结果，前端会阻止启用/默认更新，并提示用户先修改模型配置后重新测试。
- `/logs` 继续消费工作区级运行记录接口；后端 stream 运行现已落库，前端刷新后可看到最新工作流运行、步骤 trace、错误详情和 token/耗时信息。

### 2026-07-23 文件库、资源选择与运行记录页面对齐

- `/files` 页面按 `/knowledge` 的浅灰背景、居中内容区、标题区、统计卡片和白色面板重做视觉层级，并补齐上传、新建文件、新建文件夹、下载、删除和文本文件编辑入口。
- 文件库列表支持关键词搜索、类型筛选和名称/大小/类型/创建时间/更新时间排序，交互上保持文件夹优先、面包屑进入/返回和会话上传来源标记。
- 新对话页 `+ 添加资源` 资源面板改为 Sim 式多列级联菜单，加载真实工作流、知识库、文件库、历史对话和运行记录；文件库只展示文件夹与文件，不在资源菜单内上传文件。
- 主输入框上方新增已选资源标签，按文件库、数据表、运行记录、对话、工作流和知识库显示图标与移除按钮；知识库引用按后端契约发送 `knowledgebase` 类型，纯知识库上下文走 `knowledge_agent`，混合资源或文件/日志/对话上下文走 `workspace_agent`。
- `/logs` 独立运行记录页接入工作流运行记录 API，支持搜索、状态筛选、排序、刷新、运行详情步骤加载和无 traceSpans 时的步骤级 trace 回退展示。

### 2026-07-22 模型供应商设置页 RAGFlow 对齐

- `/settings/models` 保持独立设置页外壳和简洁返回栏，不复用 `/settings/workspace` 的顶栏、侧栏与页面标题；模型管理区采用 RAGFlow 的 3/5 + 2/5 三分区结构。
- 供应商图标不再使用文字缩写：页面直接复用 RAGFlow 的 `public/iconfont.js` SVG Symbol 精灵以及 Gemini、LocalAI、StepFun、Avian 独立 SVG；RAGFlow 无品牌图标的入口使用其原生通用模型图标。
- 右侧供应商目录从 3 个扩展到 60 个与当前执行引擎相交的 RAGFlow 兼容入口，搜索后的 All / LLM / Text Embedding / Rerank 标签显示实时数量；供应商文档可直接打开。
- 新增可部署的 RAGFlow 模型预设快照：覆盖 65 个工厂中的 1001 条 LLM / Text Embedding / Rerank 模型；添加/编辑弹窗支持搜索选择并自动回填类型、上下文窗口和 Thinking 默认值，同时保留自定义模型兜底。
- 可选供应商卡片与 RAGFlow 一致支持整卡点击配置，悬停时显示黑色紧凑“+ 添加”按钮；不再在目录卡片上重复放置凭据按钮。
- 模型管理区字号和控件规格再次按 RAGFlow 收敛：区域标题 24px、目录标题 16px、正文/下拉 14px；主按钮统一 32px、紧凑添加按钮 28px，并统一黑白主色、4px 圆角和描边悬停反馈。
- 桌面端页面锁定视口高度并隐藏 body 级滚动，左侧配置区与右侧供应商列表分别使用独立滚动条；默认模型下拉按 RAGFlow TreeSelect 的 4px / 24px / 44px 三级缩进和 16px 叶子占位实现，无勾选高亮、无粗黑焦点框。
- 默认模型支持按 LLM / Text Embedding / Rerank 切换；下拉按 `供应商 -> default -> 模型` 树形分组，选中栏只显示供应商图标、模型名与灰色 `default`，并支持模型/供应商搜索及当前项高亮。
- 默认模型入口集中在顶部配置区，已配置模型行不再出现重复的“设为默认”按钮或默认状态标签。
- 已配置供应商按 `供应商 -> default 实例 -> 模型` 展示；实例使用同高紧凑的“隐藏模型/展示更多模型”与描边删除按钮，支持展开/收起和整体删除，展开后通过设置图标维护供应商级 URL/API Key，并管理模型启停、编辑、测试和删除。
- 支持供应商搜索、LLM / Embedding / Rerank 类型筛选、模型启用/禁用、按类型设置默认、删除确认，以及按模型 ID 隔离的连接测试反馈。
- OpenAI-API-Compatible 入口可配置私有部署或兼容网关；模型弹窗支持密钥留空继承供应商，且只为 LLM 展示温度、最大输出和思考模式。
- 保存失败时保留弹窗与输入内容并展示错误；保存成功后再触发自动测试，默认/启用操作使用后端返回的完整目录刷新页面。
- **剩余项**：补带登录态的真实浏览器多断点视觉回归和键盘操作 E2E、连接健康历史/最近验证时间 UI、通用 Credentials 选择器，以及与全局 UI 组件库进一步统一。

### 2026-07-16 工作区资源可见性与文件库界面

- 知识库和模型配置页面已改用统一 `lib/api.ts`，请求自动携带 `X-Workspace-ID`、Cookie 和写请求 CSRF token，避免页面绕过当前工作区上下文。
- 文件库页面已对齐知识库管理页的浅灰背景、居中内容区、标题区、主次按钮和白色卡片面板。
- 主页面会话上传返回正式 `file_*` 资产，文件库列表显示“会话上传”来源标签。
- 登录后前端保留仍有效的 localStorage 工作区选择；服务端 Cookie 可能指向列表第一项，实际资源请求以统一客户端发送的 `X-Workspace-ID` 为优先上下文。

## 状态说明

| 状态 | 含义 |
| :--- | :--- |
| 已完成 | 已实现并可进入日常测试 |
| 部分完成 | 已有可用骨架或原型，仍未达到当前 V1 演示退出条件或后续 V2 生产要求 |
| 未完成 | 尚未开始 |

---

## 一、模块总览

| 模块 | 优先级 | 状态 | 参考项目对标完成度 |
| :--- | :--- | :--- | :--- |
| 1. 工作台外壳 | P0 | 已完成 | 90% |
| 2. 工作流画布 | P0 | 已完成 | 95% |
| 3. 节点库与配置 | P0 | 部分完成 | 80% |
| 4. Copilot 生成 | P0 | 部分完成 | 55% |
| 5. 执行状态可视化 | P0 | 部分完成 | 40% |
| 6. 运行日志面板 | P0 | 部分完成 | 80% |
| 7. 状态管理架构 | P0 | 部分完成 | 80% |
| 8. Undo/Redo | P0 | 已完成 | 95% |
| 9. 变量引用系统 | P0 | 部分完成 | 55% |
| 10. 快捷键体系 | P1 | 已完成 | 80% |
| 11. 模型配置 | P0 | 已完成基线 | 85% |
| 12. AI 回复渲染 | P0 | 已完成 | 90% |
| 13. 文件系统 | P1 | 已完成 | 60% |
| 14. 数据表系统 | P1 | 已完成首版 | 80% |
| 15. 集成插件中心 | P1 | 部分完成 | 55% |
| 16. 用户认证与工作区管理 | P0 | 部分完成 | 87% |

---

## 2026-07-15 用户认证、品牌与工作区 UI 同步

### 已落地

- **登录/注册入口**：`frontend/app/login/page.tsx` 已提供登录、注册切换、品牌化登录页和未登录入口；`forgot-password`、`reset-password`、`account/security` 页面已接入密码找回、重置和修改密码流程。
- **路由守卫**：`frontend/middleware.ts` 在无会话 Cookie 时将受保护页面重定向到 `/login?next=...`；`components/auth/auth-boundary.tsx` 在客户端二次校验真实会话，避免仅靠 Cookie 存在误判。
- **会话续期**：`frontend/lib/auth-session.ts` / API 客户端已支持 401 后 refresh token 轮换并重试原请求；登录、退出和超时收尾会清理本地工作区状态。
- **CSRF 请求头**：`frontend/lib/api.ts` 会从 `qianzhi_csrf_token` Cookie 读取 token，并在非 GET 请求中自动带上 `X-CSRF-Token`。
- **文件写请求保护**：文件库、对话附件、资源面板和节点文件上传使用统一 CSRF 请求头，配合后端 editor 权限校验。
- **工作区与成员管理**：`frontend/app/settings/workspace/page.tsx` 已提供工作区切换、创建、成员列表、角色变更、移除、Owner 转移、邀请创建/撤销等主链路；`frontend/app/invitations/accept/page.tsx` 已接入邀请接受页。
- **能力与审计展示**：工作区设置页已消费 capability API，按后端能力展示成员管理、Owner 转移和安全审计；账号安全页已提供设备会话列表和撤销入口。
- **品牌资源**：登录页和工作台侧边栏已改用 `frontend/public/brand/qianzhi-qiyuan-mark.png`，公司名统一为“千智启源 / Qianzhi Qiyuan”。
- **流式请求基线**：主页面 Agent、工作流 Copilot 和工作流运行仍坚持浏览器直连 FastAPI，避免 Next.js Route Handler / rewrite 造成 SSE 缓冲。

### 当前不足

- 工作区管理和成员管理 UI 已可用，但仍需继续打磨空状态、错误态、加载态、移动端和批量操作体验。
- 设备会话列表已形成基础视图，但仍缺 IP、User-Agent、当前设备标识和异常登录提示。
- 前端认证链路缺少 Playwright/E2E 覆盖，尤其是 refresh 续期、邀请接受、密码重置和未登录重定向。

## 2026-07-07 对话流式 + 体验优化

### SSE 传输基线（2026-07-14 修订）

- **已确认问题**：SSE 经过 Next.js rewrite 或 Route Handler 时多次出现响应缓冲，表现为一直停在首个步骤，完成后事件一次性涌出。
- **当前强制方案**：主页面 Agent、工作流 Copilot 生成/编辑、工作流运行全部由浏览器直连 FastAPI，不经过 Next.js，不允许失败后静默回退到 Next 代理。
- **配置入口**：浏览器后端 origin 使用 `NEXT_PUBLIC_API_BASE`；本地未配置时默认 `http://localhost:18080`。
- **验收标准**：浏览器 Network 中流式请求必须显示 FastAPI origin，并能在请求未结束时连续收到 `step/activity/chunk/heartbeat` 事件。
- **后续事项**：Next.js 流式代理仅作为待研究方案保留，未经专项验证不得恢复。

### 对话消息紧凑排版

- 消息间距：`margin-bottom` 从 16px 压缩到 4px
- Markdown 字号：从 14px 降到 13px，行高从 1.7 降到 1.6
- 段落/标题/列表/代码块/表格间距全面收紧（margin 减半）
- 用户消息气泡 padding 从 `8px 14px` 收紧到 `6px 12px`，圆角从 12px 改为 10px
- 消息列表 padding 从 `24px 16px` 改为 `16px 16px`

### Thinking 折叠区

- `LiveGenerationMessage` 组件新增 `useState` 控制展开/收起
- **默认收起**：只显示一行 `🧠 Thinking · 最新活动摘要 ▶`
- **点击展开**：显示完整 Activity Feed（带 fadeInUp 动画）
- Brain 图标从 32px 缩小到 26px，标题字号从 13px 降到 12px
- 活动列表图标从 20px 缩小到 18px，间距从 8px 压缩到 4px

### 用户消息编辑/复制

- `BasicMessageBubble` 新增 `onEdit` 回调和 `handleCopy` 方法
- 用户消息 hover 时右下角浮现复制（📋）和编辑（✏️）按钮
- 复制：点击后变 ✓ 确认图标，1.5 秒后恢复
- 编辑：消息文本回填输入框并聚焦，该消息及后续对话清除后重新发送
- `conversation.ts` 新增 `editUserMessage` 方法：返回消息内容并移除该消息及后续所有消息
- 按钮样式：默认 `opacity: 0`，hover 时 `opacity: 1`，22px 高度，灰色图标

---

## 2026-07-08 Agent 体验与会话隔离同步

### 2026-07-10 生成前保存与错误反馈修复

- **预保存改为非阻塞**：`generateWorkflow()` 在已有画布生成和空白画布生成前仍尝试同步当前 workflow，但保存失败后继续发起 SSE 生成，不再把“同步失败”当作“不能生成”。
- **真实错误提示**：保存 API 抛出的 `{ message }` 对象会读取并展示服务端信息，例如工作流结构无效；不再一律显示“请检查网络连接”。预保存调用使用静默模式，避免弹出与生成无关的提示。
- **避免空边误保存**：React Flow 边状态暂时为空且本地 workflow 尚有边时，保存请求复用已有边，避免把有效图覆盖成 `edges=[]`。
- **保存成功后再提交本地状态**：API 拒绝无效结构时，前端不再先更新本地 workflow，防止后续生成读到被污染的空边状态。
- **已有画布走专用编辑流**：`useGenerateStream` 新增 `mode: 'edit'`，已有工作流编辑请求改为 `/workflows/{workflowId}/copilot/edit/stream`，不再通过 `/generate/stream` 的兼容判断进入编辑模式。
- **预览事件完整透传**：generate/edit SSE 均解析并保留 `workflowPreviewId/workflowPreview/status`，使后端 dryRun 策略可被前端确认流消费，而不是在传输层丢失。

### Copilot 变更预览/确认流

- **工作流编辑改为先预览后确认**：现有工作流的 Copilot 编辑请求默认走 `dryRun=true`、`apply=false`，前端先展示待确认变更，不再在流式返回时直接写入画布。
- **确认应用精确落库**：用户点击“确认应用”后，前端携带后端返回的 `workflowPreviewId` 调用 `/workflows/{id}/copilot/preview/confirm`，由后端校验预览凭证和基线版本后保存同一份 workflow，再回放画布；避免确认时二次调用模型导致结果漂移。
- **取消不会污染画布**：用户取消预览会调用 `/workflows/{id}/copilot/preview/cancel` 释放后端预览态，并写入一条本地助手提示，当前画布和数据库不变。
- **上下文切换保护**：切换工作流或新建工作流对话时会清理待确认 preview，避免旧工作流的变更卡片跨上下文残留。
- **UI 入口**：`copilot-panel.tsx` 新增预览卡片，展示新增/更新/删除/连线变更数量、diff 摘要、取消和确认应用按钮。
- **企业人工审核开关规划**：后续在工作流 Copilot 面板或工作流设置里增加“人工审核 / 自动应用”开关。默认建议开启人工审核，开启时固定使用 dryRun + 预览确认；关闭时允许低风险场景直接应用，但前端必须明确展示当前模式，并保留 checkpoint 回滚入口。

### 当前不足

- 预览态尚未独立建表；后端已将 preview snapshot 写入会话消息作为恢复兜底，但多实例共享、权限字段和过期清理仍需数据库表或 Redis。
- 确认/取消消息目前主要服务前端交互，后端 conversation 里还没有独立的 preview-confirm event 结构化记录。
- 人工审核开关尚未产品化，当前工作流编辑默认走预览确认，但用户还不能在 UI 中显式切换“必须人工确认”和“自动应用”策略。

### 本轮已落地

- **回答引用来源 UI**：`components/workspace/chat-shared.tsx` 已支持读取 assistant message `metadata.citations`，在回复下方展示“查看来源 N”按钮；展开后以卡片形式展示网页、知识库、文件来源，网页来源支持外链打开。
- **Agent Chat Stream 反馈稳定**：`LiveGenerationMessage` 折叠态改为固定高度单行展示，长详情省略；展开态只展示最近 8 条 activity，避免流式事件导致消息气泡高度持续跳变。
- **自动滚动抖动修复**：`chat-view.tsx` 与 `copilot-panel.tsx` 不再因为每条 `generationActivities` 更新就触发滚动；现在只在消息数量或生成状态变化时滚动，减少上下抽动。
- **activity 去重与截断**：`stores/conversation.ts` 对同一 `kind/title/stepId` 的 heartbeat/info/analysis 进行合并更新，活动历史保留最近 18 条，避免长任务期间 activity 列表无限增长。
- **工作区/主页面/工作流助手会话隔离**：`useConversationStore` 以 `workspace:{workspaceId}:chat` 与 `workspace:{workspaceId}:workflow:{workflowId}` 分别保存/恢复 messages、conversationId 和生成状态，避免跨工作区以及主页面与工作流助手历史串台。
- **上下文切换触发修正**：`app/page.tsx` 在切换到主聊天时显式切到 workspace context；切换到工作流时切到 workflow context；工作流历史加载 effect 仅在 `activeModule === 'workflow'` 时触发。

### 当前判断

- 后端 conversation 已按 `surface/scope_type/scope_id` 独立落库，前端本轮修复的是显示层缓存污染，不改变后端会话模型。
- 主页面 `workspace_agent` 与工作流右侧 `workflow_copilot` 仍是两个产品入口，但前端消息组件、流式反馈组件和引用展示已经进一步收敛。
- 引用来源目前是“卡片展开”形态，尚未做到正文内逐句脚注高亮；后续如果需要 GPT 风格内联编号，可在后端 `citations` 基础上增加 answer span 映射。

---

## 2026-07-06 近期代码同步

### 本轮已落地

#### 文件系统页面

- **文件库页面**：`frontend/app/files/page.tsx` + `page.css`，表格展示文件列表（名称/大小/类型/创建时间/删除）
- **上传功能**：通过隐藏 `<input type="file">` 触发，POST 到 `/api/v1/files/workspace/upload`，上传后刷新列表
- **新建文件/文件夹**：prompt 输入名称后创建
- **搜索过滤**：带 300ms 防抖的文件名搜索
- **样式对齐**：按钮尺寸、字体、间距已与知识库页面保持一致（padding: 9px 20px, font-size: 14px）
- **Bug 修复**：上传后不刷新（补 `res.ok` 检查）、创建文件缺 `content` 字段、后端 `session.commit()` 缺失

#### 集成插件中心

- **IntegrationsHub**：`components/workspace/integrations-hub.tsx`，Tab 式布局（Overview / Skills / MCP）
- **MCP 服务器管理**：`integrations/mcp-server-manager.tsx`，列表 + 新建/编辑表单 + 删除
- **MCP 工具管理**：`integrations/mcp-tool-manager.tsx`，列表 + 新建/编辑表单 + 删除
- **Skill 管理**：`integrations/skill-manager.tsx`，列表 + 新建/编辑表单 + 删除
- **注册表分区组件**：`integrations/registry-section.tsx`，标准化标题/描述/计数/创建按钮布局
- **注册表工具函数**：`integrations/registry-utils.ts`，safeJsonParse / formatJson

#### 工作流画布增强

- **elkjs 自动布局**：`components/workflow/utils/elk-layout.ts`，ELK layered 算法（BRANDES_KOEPF + LAYER_SWEEP）
- **画布回放引擎**：`lib/workflow-canvas-stream.ts`，将后端 WorkflowDiff 逐步应用到画布，支持延迟/中断/步骤回调
- **动态输出端口**：`components/workflow/dynamic-outputs.ts`，根据节点类型和配置计算输出端口
- **CanvasToolbar 增强**：新增网格布局按钮、缩放控制按钮

#### 前端 API 客户端

- **Agent 注册 API**：`lib/agent-registry.ts`，WorkspaceSkill / WorkspaceMcpServer / WorkspaceMcpTool 的 TypeScript 接口和 CRUD 调用

#### 对话消息区共享层首轮收敛

- **共享消息组件**：`components/workspace/chat-shared.tsx`，已抽出 `LiveGenerationMessage`、基础消息气泡、工作流消息气泡、附件列表
- **新对话页接入共享层**：`components/workspace/chat-view.tsx` 已改为复用共享消息组件，不再直接依赖 `copilot-panel.tsx` 内部实现
- **工作流助手页接入共享层**：`components/workspace/copilot-panel.tsx` 已改为复用共享消息组件，消息渲染和附件列表不再各自维护

#### 节点配置面板

- **NodePanel 大幅扩展**：Agent 节点补齐 skill-selector、工具参数面板、executionMode、多记忆模式条件显隐
- **文件值字段**：`components/workflow/editors/file-value-field.tsx`，文件选择上传组件

### 当前判断

- 文件系统前端页面已从"未完成"推进到"基本可用"，样式已对齐知识库
- 集成插件中心已建立 Tab 式管理框架，Skills/MCP 管理 UI 已可用
- 工作流画布的 elkjs 自动布局和画布回放引擎是本轮重要增强
- 当前最大缺口：集成插件中心接真实后端 API、文件系统单元测试、动态输出端口的边界 case

---

## 2026-07-02 关键同步

### 本轮已落地

- 新对话页已接入通用 Agent Chat，并通过 `use-agent-chat-stream.ts` 调用 `/api/v1/agents/chat/stream`
- 已新增资源/附件基础能力：
  - `frontend/hooks/use-agent-chat.ts`
  - `frontend/hooks/use-agent-chat-stream.ts`
  - `frontend/hooks/use-file-upload.ts`
  - `frontend/components/workspace/resource-palette.tsx`
- 已新增并接入 workspace 历史会话组件：`conversation-history.tsx`
- 新对话页采用懒创建：首条用户消息发送时解析或创建 `workspace_agent` conversation；空白新对话不落库，消息落库后可在历史会话中回放
- 用户消息先入队、助手消息流式更新，前端展示顺序已按消息序列修正
- 前端日期展示统一通过 `frontend/lib/datetime.ts` 使用 `Asia/Shanghai`
- 日志页已拆分为 run list / overview / trace 等子模块
- 工作流运行 trace 已可在前端日志面板查看

### 当前判断

- 工作流编辑区、条件分支、运行日志、trace 首版体验已具备试用条件
- “新对话页”和“助手页”样式已开始收敛，但还不是完全同一套组件抽象
- workspace chat 已接到通用 agent stream 和历史会话链路，资源链路与 agent trace 仍需继续收口
- 当前新对话页已可消费 `steps:init`、`step:*`、`activity`、`heartbeat`、`subagent:*`、`chunk`、`done` 事件，并复用 `ChatView` 的实时步骤/活动 UI；后端 provider token 级真实流式仍待补齐

### 当前最需要补的 P0

- 抽出新对话页与助手页的共用消息列表、输入框、附件区组件，避免 `chat-view.tsx` 和 `copilot-panel.tsx` 双份实现继续漂移
- 把资源选择补到真实 `resourceRefs` 参数链路
- 继续打磨 workspace 历史会话：重命名、删除确认、空状态、错误重试
- 继续补 agent 级 trace 展示、错误详情卡片、导出/复制能力

### 营销自动化场景新增 P0 需求（来自推广方案）

- 需要面向真实运营场景补前端承载，不只是画布编辑器：选题、脚本、成片任务、发布任务、评论私信、线索、试用、日报告警都需要可见入口和状态展示
- 评论 / 私信 / 企微培育 / 试用开通链路必须前端可追踪，至少能看到消息、决策分支、trace、人工接管状态
- 长任务必须有任务态展示：成片、发布、数据回采、试用开通不能只在 run 日志里看一次
- 人工校准 / 人工审核 / 高意向转人工必须有可操作的 UI 落点，不能只靠后端 stub
- 对外演示要能直接展示营销自动化模板，不应要求客户先理解底层节点再拼流程

## 2026-07-06 节点对齐同步

### 本轮重点

- 优先统一乾知前后端节点 schema，目标不是一次性补齐所有参考项目节点，而是先保证“智能体可稳定编辑、构建、续改工作流”。
- 当前优先级高于视觉细节的是：节点定义一致、字段名一致、条件显隐一致、Copilot 能看到足够但不过载的节点快照。

### 已落地

- Agent 节点前端 schema 已从单一 `instruction` 输入切到 `messages-input`，与后端 `catalog.py` 保持同型。
- Agent 节点配置面板已补齐 `skill-selector`、工具参数面板、`executionMode`、多记忆模式条件显隐。
- `SubBlockConfig.condition` 已支持 `string[]`，可覆盖 `conversationId` 等“一对多显示条件”。

### 当前判断

- 前端画布侧的 `sim` 节点编辑体验，已基本具备“让智能体和人工共用同一套节点 schema”的基础。
- 节点 schema 只服务于乾知承诺支持的节点和 Copilot 编辑闭环，不复刻 Sim 的全部 blocks/tool metadata 体系。

### 后续 P0

- 继续把节点类型、字段类型、默认值语义收敛到“后端 catalog 单一事实源”。
- 对 `tool-selector` / `skill-selector` 接真实后端目录，而不是长期维持前端静态枚举。
- 把更多 `sim` 风格复杂字段纳入统一 schema 渲染，而不是在 `node-panel.tsx` 里继续堆特例。

## 二、已完成模块

### FP-1：工作台外壳 ✅

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| 中文企业工作台布局 | ✅ 已完成 | 左侧导航 + 中间画布 + 右侧助手 |
| 左侧主导航 | ✅ 已完成 | 工作流、智能体、搜索、资源、帮助、模型配置 |
| 左侧导航折叠 | ✅ 已完成 | 折叠后画布区域扩大 |
| 工作流列表 | ✅ 已完成 | 显示工作流列表，支持选中 |
| 工作流列表操作 | ✅ 已完成 | 新建、重命名、复制、删除、省略菜单 |
| 空白工作流初始化 | ✅ 已完成 | 默认空白画布 |
| 底部帮助/模型配置入口 | ✅ 已完成 | 左侧导航底部 |
| 顶部"新对话"入口 | ✅ 已完成 | 左侧导航栏顶部，点击进入独立聊天界面 |
| 多轮任务会话面板 | ✅ 已完成 | 消息气泡 + AI/用户头像 + 生成动画 + 追问 |
| 独立聊天界面 | ✅ 已完成 | Sim "New chat" 风格，居中问候 + 建议操作 + 底部工具栏 |
| 首页默认 = 新对话 | ✅ 已完成 | 打开页面默认显示聊天界面 |

---

### FP-2：工作流画布 ✅

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| React Flow 画布 | ✅ 已完成 | 画布、节点、边基于 React Flow |
| 节点拖拽移动 | ✅ 已完成 | 移动模式下节点可拖动 |
| 选择模式 | ✅ 已完成 | 支持选择节点和连线 |
| 手动连线 | ✅ 已完成 | 端点拖线连接两个节点 |
| 连线选中与删除 | ✅ 已完成 | 可单独删除边 |
| 节点菜单 | ✅ 已完成 | 省略按钮展开复制、启用/禁用、删除 |
| 节点重命名 | ✅ 已完成 | 支持修改节点名称 |
| 缩放与 Ctrl+滚轮 | ✅ 已完成 | 按钮缩放和快捷缩放 |
| 全屏画布 | ✅ 已完成 | 全屏查看画布 |
| 画布右键菜单 | ✅ 已完成 | 右键弹出操作菜单 |
| 节点拖拽创建 | ✅ 已完成 | 从节点库拖到画布 |
| 节点点击创建 | ✅ 已完成 | 点击节点库条目添加到画布 |
| 框选/批量操作 | ✅ 已完成 | 手/鼠标模式切换 + 框选 + 批量删除 + H/V 快捷键 |
| 画布撤销/前进 | ✅ 已完成 | CanvasToolbar 撤销/重做按钮 + Ctrl+Z/Shift+Z |
| 保存工作流 | ✅ 已完成 | 画布工具栏保存按钮 + Ctrl+S + 自动保存开关 + Toast |
| 键盘快捷键 | ✅ 已完成 | Ctrl+Z/Shift+Z/S、H/V 模式切换、Delete 删除 |
| 节点复制粘贴 | ✅ 已完成 | Cmd+C 复制选中节点、Cmd+V 粘贴到画布中心偏移位置 |
| 全屏画布 | ✅ 已完成 | 工具栏全屏按钮切换，Esc 退出；全屏隐藏所有侧边栏 |
| 浮动节点库 | ✅ 已完成 | 工具栏 "+" 按钮触发浮动面板，替代原侧边栏；点击/拖拽添加节点 |
| 缩放控制 | ✅ 已完成 | 工具栏放大/缩小/适应画布按钮，替代原左下角 Controls |
| 单输出点 | ✅ 已完成 | 所有节点统一一个输出点，不管定义了几个输出端口（条件分支等） |
| **elkjs 自动布局** | ✅ 已完成 | 工具栏网格布局按钮，用 ELK layered 算法（BRANDES_KOEPF + LAYER_SWEEP），对齐 Dify |
| **节点 handle 对齐** | ✅ 已完成 | input/output handle 统一居中（50%），连线水平对齐 |

---

### FP-8：Undo/Redo 系统 ✅

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| undo-redo store（快照模式） | ✅ 已完成 | 纯栈管理，最大 50 步，深拷贝快照 |
| 画布操作快照 | ✅ 已完成 | 添加/删除节点、添加/删除连线、拖动节点、修改配置 |
| DB 加载节点 undo | ✅ 已完成 | loadFromSnapshot 确保 DB 节点进入 undo 栈 |
| Cmd+Z/Cmd+Shift+Z | ✅ 已完成 | 撤销/重做 |
| 工具栏按钮联动 | ✅ 已完成 | CanvasToolbar 撤销/重做按钮 |
| auto-save 不干扰 undo | ✅ 已完成 | 比较节点内容，跳过无变化的 loadFromSnapshot |

---

### FP-10：模型配置 ✅

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| 模型配置页面 | ✅ 已完成 | 独立设置页；直接对齐 RAGFlow 3/5 + 2/5 默认模型 / 可选供应商 / 已配置模型布局 |
| 紧凑交互样式 | ✅ 已完成 | 参考 Dify 收紧卡片、模型行、开关和弹窗，并补 focus-visible 与无障碍 switch 状态 |
| 读取配置 | ✅ 已完成 | 页面进入加载后端配置 |
| 保存配置 | ✅ 已完成 | 保存供应商与模型目录；显示保存中/测试中/最近保存状态，失败时保留弹窗输入 |
| 测试连接 | ✅ 已完成 | 走后端真实测试接口，反馈按模型 ID 隔离，避免同名模型串状态 |
| OpenAI-compatible | ✅ 已完成 | 支持兼容接口 |
| 多 Provider 目录 | ✅ 已完成 | 支持 OpenAI / Anthropic / Ollama 默认入口和工作区自定义供应商 |
| 供应商级配置 | ✅ 已完成 | 自定义供应商可填写地址模式和 API Key；模型密钥留空时继承供应商配置 |
| 多模型类型 | ✅ 已完成 | 支持 LLM / Text Embedding / Rerank |
| 目录搜索与筛选 | ✅ 已完成 | 60 个当前可执行类型的 RAGFlow 兼容供应商；支持搜索、类型筛选、实时数量和文档入口 |
| 模型编辑能力 | ✅ 已完成 | 支持新增、编辑、删除确认、测试连接和启用/禁用；模型弹窗按类型显示相关字段 |
| 地址模式切换 | ✅ 已完成 | 支持根地址补全和完整地址直连 |
| 默认模型选择 | ✅ 已完成 | RAGFlow 树形搜索下拉展示供应商图标、模型名和 default 状态；Embedding/Rerank 可清除，LLM 保持必选，操作后以服务端完整目录为准 |
| 视觉与交互 E2E | 未完成 | 补桌面/平板/移动断点、键盘导航、弹窗错误和并发冲突回归 |
| 连接健康历史 | 未完成 | 后端持久化后展示最近验证时间、状态和诊断入口 |
| 通用 Credentials 选择器 | 未完成 | 供应商/插件/MCP 统一引用已保存凭据，支持授权和轮换 |
| 调用成本记录 | 未完成 | 记录 token 消耗和费用 |

## 三、未完成模块

### FP-3：节点库与节点配置 🔄

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 节点库（30个） | ✅ 已完成 | — | 折叠、拖拽/点击添加 |
| 配置面板 | ✅ 已完成 | — | schema 表单渲染 + 右侧面板拆分为独立组件 |
| 变量选择器 | ✅ 已完成 | — | 输入 {{ 触发变量选择 |
| 启用/禁用开关 | ✅ 已完成 | — | 切换节点启用状态 |
| 条件显隐 | ✅ 已完成 | — | SubBlockConfig.condition 按字段值动态显隐（datetime 已验证） |
| 节点上次运行视图 | ✅ 已完成 | — | 右侧面板拆出“设置 / 上次运行”，运行结果与配置分离 |
| 下一步节点交互 | ✅ 已完成 | — | 右侧配置面板读取真实画布连线，显示当前链路并支持继续添加并行节点 |
| 凭据选择器 | 未完成 | P1 | 密钥不明文，选择已保存的凭据 |
| 节点配置校验 | ✅ 已完成 | — | SubBlockConfig.required + validateSubBlock() 实时校验 + 红色边框/错误提示 |

---

### FP-4：Copilot 工作流生成 🔄

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 自然语言生成工作流 | ✅ 已完成 | — | 新建空白画布时优先复用当前 workflowId，不再额外创建新画布 |
| 生成步骤反馈 | ✅ 已完成 | — | 5 步阶段（analyzing/planning/building/configuring/validating）+ activity 摘要 |
| 自动保存到 DB | ✅ 已完成 | — | 生成完成后自动保存 |
| 错误处理 | ✅ 已完成 | — | 超时、解析失败、业务错误 |
| 防重复提交 | ✅ 已完成 | — | loading 态禁用发送 |
| 增量编辑工作流 | 部分完成 | P0 | 当前有工作流时改走 `/workflows/{workflowId}/copilot/edit`，在现有画布上增量修改 |
| **多模型兼容** | ✅ 已完成 | — | schema 扁平化（`flatten_json_schema`）、别名表化 coercion、tool_choice 降级 |
| 工具调用过程展示 | 部分完成 | P0 | 对话流里显示 thinking、阶段切换、模型输出摘要和节点编辑结果，详细参数展示待补 |
| 变更预览与确认 | 部分完成 | P0 | 已接入 dryRun 预览卡片、确认应用、取消预览；仍需补人工审核开关和预览态持久化 |
| SSE 流式输出 | ✅ 已完成 | P1 | 前端通过 `/api/workflows/generate/stream` 接收实时 chunk、step、activity 事件 |
| 同阶段 heartbeat 折叠 | ✅ 已完成 | — | 同一 step 的"持续处理中"会合并更新，不再重复刷屏 |
| 子智能体事件渲染 | ✅ 已完成 | — | subagent:started/model_step/tool_started/tool_completed/completed 五种事件，Bot/Wrench 图标 |
| Copilot 会话持久化 | 未完成 | P1 | 聊天记录和 checkpoint 入库 |

---

### FP-5：执行状态可视化 🔄

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| 节点边框状态样式 | ✅ 已完成 | 运行中（蓝脉冲）/成功（绿勾）/失败（红叉）/跳过（灰） |
| 节点状态绑定 | ✅ 已完成 | 从 run API 读取 step_runs 映射到节点 |
| 运行进度条 | ✅ 已完成 | RunProgressBar 组件，画布顶部居中显示当前节点名和进度百分比 |
| 执行按钮状态 | 部分完成 | 顶部工具栏按钮已有 disabled/运行中文案，细粒度 loading 仍可继续优化 |
| 单节点调试状态 | 部分完成 | 顶部工具栏提供调试/执行入口，右侧冗余调试区已删除 |

**依赖**：后端 `workflow_runs` / `workflow_step_runs` 表 + API

---

### FP-6：运行日志面板 🔄

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| 底部日志面板 | ✅ 已完成 | 可折叠面板 |
| 外层 Tab 简化 | ✅ 已完成 | 底部改为纯“运行日志”，移除冗余“输入数据/输出结果”外层切换 |
| 运行记录列表 | ✅ 已完成 | 左侧历史记录列表 |
| 节点级输入输出 | ✅ 已完成 | 字段化视图；对无输入端口节点显示固定配置执行态，不再强制用户填表 |
| 右侧节点运行结果 | ✅ 已完成 | 节点面板内可查看上次运行状态、输入、输出、错误、运行元数据 |
| Logs Trace 面板 | ✅ 已完成（首版） | 日志侧边栏已支持 Overview / Trace，工作流 run 可查看树形 trace spans 与详情 pane |
| Markdown 渲染 | ✅ 已完成 | 输出结果渲染 markdown |
| LLM 节点配置 | ✅ 已完成 | 右侧配置面板使用系统提示词文本框、LLM 模型下拉、上下文/视觉/结构化输出开关；模型下拉只展示已启用的 LLM 类型模型 |
| Code 节点配置 | ✅ 已完成 | 按 Sim function 结构收敛为 Code、Language、Timeout Seconds；画布只保留一个输出连接点 |
| 运行耗时和 token | 未完成 | 总耗时、每节点耗时、token |
| 日志搜索 | ✅ 已完成 | terminal-panel 内置搜索框 + 高亮 + 上下导航 + 大小写切换 |
| 日志复制 | 未完成 | 日志内容可复制 |
| 错误堆栈展示 | 未完成 | 错误详情和堆栈 |

---

### FP-7：状态管理架构 🔄

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| workflowStore | ✅ 已完成 | — | 节点、边、选中、名称 |
| undoRedoStore | ✅ 已完成 | — | 快照栈管理 |
| canvasStore | ✅ 已完成 | — | 手/框选模式 + 全屏状态 + reactFlowInstance 缩放控制 |
| toastStore | ✅ 已完成 | — | 全局通知 |
| conversationStore | ✅ 已完成 | — | 对话消息管理 + workflow 上下文 |
| page.tsx 组件化 | ✅ 已完成 | — | 右侧面板、日志面板、运行状态已持续外提，主页面只保留组合与业务编排 |
| executionStore | ✅ 已完成 | — | 运行状态 + lastRunPath/lastRunEdges（对齐 Sim 持久着色）+ runWorkflow/runSelectedNode + buildRunPath |
| copilotStore | 未完成 | P1 | Copilot 输入、生成状态、会话历史 |
| uiStore | 未完成 | P1 | 面板折叠、菜单状态 |
| page.tsx useState 迁移 | ✅ 已完成 | — | 运行相关状态迁到 executionStore；右侧工作流面板拆到 `workflow-right-panel.tsx` |

---

### FP-9：变量引用系统 🔄

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| 变量选择器组件 | ✅ 已完成 | 下拉显示上游节点输出变量 |
| {{ 触发自动补全 | ✅ 已完成 | 输入 {{ 弹出变量列表 |
| 上游节点自动计算 | ✅ 已完成 | 根据边连接自动计算上游 |
| 变量类型提示 | 未完成 | 显示变量类型（string/number/object） |
| 变量引用高亮 | 未完成 | 编辑器中变量引用高亮显示 |

---

## 四、需求池

### 营销自动化场景 P0 需求池（新增）

| 编号 | 功能 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| FP-20 | 营销自动化模板入口 | 未完成 | 需要把选题采集、脚本生成、发布回采、评论私信、私域培育、日报告警沉淀成可直接创建的模板入口 |
| FP-21 | 长任务状态看板 | 未完成 | 需要展示成片任务、发布任务、试用开通、回采任务的状态、耗时、错误和重试入口 |
| FP-22 | 互动消息与线索追踪视图 | 未完成 | 需要展示评论/私信消息流、意图分类、高意向标记、线索同步状态、人工接管状态 |
| FP-23 | Agent Trace 审计面板增强 | 部分完成 | 当前只有 workflow run trace，仍需补 agent 会话 trace、消息治理快照、导出/复制、筛选 |
| FP-24 | 人工介入操作 UI | 未完成 | 需要承载人工校准、脚本审核、高意向人工接管、异常任务恢复等动作 |
| FP-25 | 业务实体详情页 / 抽屉 | 未完成 | 需要统一查看 topic/script/render task/publish task/lead/trial/report snapshot 等业务对象 |

### FP-26：节点库（集成插件重构）🔄

**需求**：侧边栏"集成插件"改为"节点库"，统一管理所有可用节点来源。

| 来源 | 说明 |
| :--- | :--- |
| 默认插件 | 已注册的 workflowPlugins（定时触发、Webhook、LLM、知识库等） |
| Skills | 预置技能（文件读写、代码执行、数据分析等） |
| MCP | Model Context Protocol 工具（外部服务接入） |
| 用户自定义 | 用户自行导入的插件（留按钮入口） |

**前端改动**：

| 改动项 | 文件 | 说明 |
| :--- | :--- | :--- |
| 侧边栏按钮重命名 | `app/page.tsx` | "集成插件" → "节点库"，图标改为 Blocks |
| IntegrationsModule 重构 | `components/workspace/integrations-module.tsx` | 分组展示：插件/Skills/MCP/自定义 |
| 导入插件按钮 | `integrations-module.tsx` | 底部"导入插件"按钮（跳转配置页或弹窗） |
| 节点库分类折叠 | `integrations-module.tsx` | 每个分类可折叠展开 |
| 节点拖拽到画布 | `integrations-module.tsx` | 支持拖拽节点到画布创建 |

**后端改动**：

| 改动项 | 文件 | 说明 |
| :--- | :--- | :--- |
| 插件注册表 | `plugins.py` / `models.py` | 新增 `plugins` 表（id, name, type, config, user_id） |
| 插件 CRUD API | `routers/plugins.py` | GET /plugins, POST /plugins, DELETE /plugins/{id} |
| 用户导入插件 | `routers/plugins.py` | POST /plugins/import（上传配置文件） |
| MCP 工具发现 | `routers/mcp.py` | GET /mcp/tools（发现可用 MCP 工具） |
| Skills 列表 | `routers/skills.py` | GET /skills（获取预置技能列表） |

**预估工作量**：前端 1 天，后端 1 天

---

### P1 需求池

| 编号 | 功能 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| FP-12 | Agent 页面 | 部分完成 | 有静态原型，需数据库化 |
| FP-13 | 插件配置页 | 部分完成 | 有节点外观，需专属配置表单 |
| FP-14 | 用户认证 | 部分完成 | 登录/注册、HttpOnly Cookie、refresh、忘记/重置/修改密码、路由守卫、CSRF、工作区/成员/邀请主链路已接入；完整 E2E、设备/IP 风控和权限矩阵边缘体验待补 |
| FP-15 | UI 组件库 | 未完成 | Button/Input/Select/Dropdown 统一组件 |
| FP-16 | SSE 流式输出 | 部分完成 | 运行状态、Copilot 生成流和新对话 Agent Chat Stream 已支持 step/activity/subagent/provider token chunk；更细粒度持久化 trace、断线恢复和统一事件总线待补 |
| FP-17 | 文件夹管理 | 未完成 | 工作流组织层级 |
| FP-18 | 搜索面板 | 未完成 | Cmd+K 全局搜索 |
| FP-27 | 文件系统 | 部分完成 | 文件上传组件、文件管理页面和工作区文件工具已接入；对象存储授权测试、下载隔离和更多文件工具配置体验待补 |
| FP-28 | 数据表系统 | 已完成首版 | `/tables` 列表与 `/tables/[tableId]` 工作台、列/行编辑、筛选排序、批量操作、CSV 导入导出和资源选择已落地；公式列、视图权限、实时协作、工作流组与高级条件构建器待增强 |

---

## 五、组件与文件清单

### 组件

| 组件 | 文件 | 说明 |
| :--- | :--- | :--- |
| Page | `app/page.tsx` | 主布局、状态管理、业务函数 |
| WorkflowCanvas | `components/workflow/workflow-canvas.tsx` | React Flow 画布 |
| WorkflowBlock | `components/workflow/workflow-block.tsx` | 自定义节点 + 省略菜单 |
| WorkflowEdge | `components/workflow/workflow-edge.tsx` | 自定义连线 |
| BlockPalette | `components/workflow/block-palette.tsx` | 节点库侧边栏（已废弃，由浮动面板替代） |
| FloatingBlockPalette | `components/workflow/floating-block-palette.tsx` | 浮动节点库面板（全屏/普通模式通用） |
| NodePanel | `components/workflow/node-panel.tsx` | 节点配置面板 |
| WorkflowRightPanel | `components/workflow/workflow-right-panel.tsx` | 右侧“助手 / 配置”容器 |
| NodeNextStep | `components/workflow/node-next-step.tsx` | 节点下游链路展示与并行追加入口 |
| CanvasToolbar | `components/workflow/canvas-toolbar.tsx` | 画布工具栏 |
| RunProgressBar | `app/page.tsx`（内联） | 运行进度条 |
| VariableSelector | `components/workflow/variable-selector.tsx` | 变量选择器 |
| MarkdownRenderer | `components/ui/markdown.tsx` | Markdown 渲染组件 |
| ToastContainer | `components/ui/toast-container.tsx` | Toast 通知容器 |
| ChatView | `components/workspace/chat-view.tsx` | 独立聊天界面 |
| CopilotPanel | `components/workspace/copilot-panel.tsx` | AI 助手面板 |
| ConversationHistory | `components/workspace/conversation-history.tsx` | workspace 会话列表、切换、回放入口 |
| ResourcePalette | `components/workspace/resource-palette.tsx` | 文件/知识库等资源选择入口 |
| TerminalPanel | `components/workspace/terminal-panel.tsx` | 终端/日志面板 |
| AgentsPage | `app/agents/page.tsx` | 真实系统内置子智能体与行业场景目录 |
| IntegrationsModule | `components/workspace/integrations-module.tsx` | 集成模块 |
| LogsModule | `components/workspace/logs-module.tsx` | 工作流运行日志入口 |
| Workflow Logs 子模块 | `components/workspace/logs/*` | run list / overview / trace tree / utils 模块化拆分 |
| IntegrationsHub | `components/workspace/integrations-hub.tsx` | 集成插件中心（Overview/Skills/MCP Tab） |
| McpServerManager | `components/workspace/integrations/mcp-server-manager.tsx` | MCP 服务器管理 |
| McpToolManager | `components/workspace/integrations/mcp-tool-manager.tsx` | MCP 工具管理 |
| SkillManager | `components/workspace/integrations/skill-manager.tsx` | Skill 管理 |
| RegistrySection | `components/workspace/integrations/registry-section.tsx` | 注册表分区通用组件 |
| FilesPage | `app/files/page.tsx` | 文件库页面 |

### Store

| Store | 文件 | 说明 |
| :--- | :--- | :--- |
| workflowStore | `stores/workflow.ts` | 节点、边、选中、名称 |
| undoRedoStore | `stores/undo-redo.ts` | 快照栈管理 |
| canvasStore | `stores/canvas.ts` | 手/框选模式 |
| toastStore | `stores/toast.ts` | 全局通知 |
| conversationStore | `stores/conversation.ts` | 对话消息管理 + workflow 上下文 |
| executionStore | `stores/execution.ts` | 运行状态 + lastRunPath + API 调用 |
| idb（工具） | `lib/idb.ts` | 轻量 IndexedDB 封装，预留日志持久化 |

---

## 六、设计原则

| 编号 | 原则 | 说明 |
| :--- | :--- | :--- |
| DP-1 | 按节点语义渲染输出点 | 普通节点默认单输出点；条件分支等多分支节点必须按 IF / ELIF / ELSE 渲染可变输出点，新增分支时同步新增可连线 handle。不能把所有节点强行压成单输出点。 |
| DP-2 | 浮动面板优先 | 节点库等辅助面板优先使用浮动弹出形式，而非固定侧边栏，最大化画布可视区域。工具栏按钮触发，点击外部/Esc 关闭。 |
| DP-3 | 大模型不可信（Harness Engineering） | Agent 工具调用参数校验在 registry 层统一做防御：自动剥离 schema 未声明的 extra 字段（_strip_unknown_fields），LLM 多传参数不会导致校验失败。System prompt 也明确要求只传工具声明的参数。 |

---

## 七、技术债

| 项目 | 严重度 | 说明 |
| :--- | :--- | :--- |
| page.tsx 仍有较多业务编排逻辑 | 中 | 右侧面板已拆分，剩余 generateWorkflow/handleChatSave 等仍可继续外提 |
| CSS 未模块化 | 中 | 所有样式在 page.css，应拆分到组件级 CSS Module |
| 无单元测试 | 高 | blocks、stores、lib 均无测试 |
| 无 E2E 测试 | 中 | 关键流程无自动化测试 |
| 缺营销自动化业务视图 | 高 | 当前强在工作流画布，弱在任务板、线索、互动、试用等运营视图 |
| 长任务前端承载不足 | 高 | 成片、发布、回采、试用开通缺任务态和重试/恢复入口 |
| 人工介入 UI 缺失 | 高 | 人工校准、审核、接管还没有稳定产品形态 |

---

## 本轮进度记录

### 2026-07-30 对话编辑、输入历史与会话管理回归
- 右侧输入历史移除“回退到此处并编辑”操作，仅保留消息定位；面板宽度、行高和字号按紧凑比例收敛。
- 已发送的用户消息支持在原消息气泡中二次编辑；取消编辑不会改变对话，只有发送编辑结果时才调用会话尾部回退并重新发起请求。
- 底部会话输入区补齐 `box-sizing`、宽度和最小宽度约束，修复窄视口与复杂工具栏下超出页面边距的问题。
- 会话列表三点菜单补齐重命名、置顶/取消置顶、删除；置顶时间由后端持久化并优先排序，新增 `20260730_0026` 数据库迁移。
- 验证范围：前端 TypeScript、会话授权测试、会话回退与列表元数据测试。

### 2026-07-27 数据表与文件库细节回归
- `/tables/[tableId]` 左上角返回文案收敛为“返回”；表头选择框居中；类型展示取消额外色块，统一为文本式标签。
- 布尔单元格改为白色背景勾选框，选中后只显示紫色勾和边框；文本/JSON 浮层编辑框使用纯白背景。
- 修复旧数据表列编辑保存问题：后端在重命名无 `id` 的旧列时同步迁移 row data key、`columnOrder`、`pinnedColumns` 与 `columnWidths`；前端保存列后刷新行数据。
- `/files` 视觉重做为更清爽的资源管理列表：头部白色面板、紧凑统计、浅色工具条、低噪声列表行、白底类型标签和更克制的弹窗/编辑器阴影。

### 2026-07-27 数据表制作台账（Sim 列编辑、选择列与弹窗统一）
- 对照 Sim 的 `ColumnConfigSidebar`，列菜单新增“编辑列”入口，列名、类型、必填、唯一统一迁移到右侧编辑抽屉；列菜单保留固定、左/右插入、移动和删除等高频操作。
- 页面原生 `prompt/confirm/alert` 已替换为项目内统一模态层，覆盖数据表重命名、删列、删行和详情页异步错误反馈。
- 对照 Sim 的行 gutter，最左侧选择列改为默认显示行号，hover 或选中后切换为勾选框；选中行仍保留底部批量操作条。
- 单元格编辑继续按 Sim 收敛：布尔列点击即切换勾选状态，日期列使用 date picker，文本列改为和 JSON 一样的浮层 textarea；编辑时原单元格不再额外上色。
- 搜索框焦点态去掉浏览器默认黑色外框，改为项目内浅紫色焦点态。

### 2026-07-27 数据表制作台账（Sim 扩展能力与类型单元格）
- 对照 `reference-projects/sim` 的 Enrichments Sidebar，将“扩展能力”从点选即预填列名，完善为“选择能力 -> 配置输出列名/类型 -> 映射输入字段 -> 创建列”的右侧面板流程；输出列会沿用当前新建入口的插入位置。
- 对照 Sim 的 `cell-content` / `inline-editors`，单元格点击后改为在当前单元格内原位编辑，不再弹出右下角编辑框；布尔列使用下拉，日期列使用日期输入，JSON 列使用代码风格 textarea，并增加 JSON 格式校验。
- 表格展示态补齐类型样式：布尔值以状态徽标展示，日期以日期胶囊展示，JSON 以等宽代码预览展示，数字使用 tabular numeric 风格；表头类型标签同步增加类型色块。
- 保存路径仍复用现有 `updateRow` 与 `addColumn` API，并对 Enter 保存和 blur 保存增加重复提交保护。

### 2026-07-27 数据表制作台账（Sim 插列与扩展能力回归）
- 对照 `reference-projects/sim` 的表格工作台：新建列保持“类型选择 -> 右侧配置”的路径，扩展能力继续作为同一个入口下的分流能力，当前先落地工作邮箱、邮箱验证、电话号码、公司域名、公司信息 5 个预设列。
- 修复向左/向右插列的位置一致性：后端新增列时同步维护 `metadata.columnOrder`，按当前展示顺序插入新列；删除列时同步清理 `columnOrder`、`pinnedColumns` 与 `columnWidths`，避免旧元数据导致刷新后列错位。
- 修复扩展能力创建位置残留：表头新建、尾部新建和扩展能力入口都会重置本次新建列的目标位置，扩展能力选中后沿用当前入口位置，不再被上一次左/右插列状态污染。
- 回归用例：补充数据表元数据单测，覆盖固定列场景下的展示顺序插入，以及删列后的列顺序、固定列和宽度清理。

### 2026-07-27 文件库、数据表与日志回归
- `/files` 资源区由卡片栅格改为 Sim 式可扫描列表：名称、类型、大小、归属、更新时间与操作同列展示，文件夹进入、筛选、排序、下载、编辑与删除行为保持不变。
- `/tables/[tableId]` 增加表头“新建列”入口和类型选择步骤；列菜单的向左/向右操作改为按当前展示顺序插入新列，保留列移动、固定、重命名、类型、必填和唯一约束。
- 单元格点击后进入带保存/取消语义的编辑面板；必填字段在前端高亮并在提交时阻止空值，仍由后端进行最终约束校验。批量选择行增加明确的选中状态。
- 运行日志容器修正为纵向工具栏与内容区布局，搜索框回到顶部工具栏，不再被压缩到列表左下角。
- 脚本目录增加职责说明；RAGFlow 模型目录同步脚本移动到 `scripts/catalog/`，并提供 `pnpm catalog:sync:ragflow` 命令。

### 2026-07-27 数据表 Sim 交互补齐
- 表格左侧仅保留 Sim 式全选和行选择框，移除独立 `#` 编号列及行详情操作列；右侧抽屉改为新建列和扩展能力入口。
- 新建行不再同时触发内联控件与编辑弹层保存，单元格统一通过右下角编辑器提交；必填和唯一仍是两个独立约束，`12` 与 `121` 按严格相等规则判断为不同值。
- 新建列的类型菜单加入扩展能力入口；右侧支持搜索工作邮箱、邮箱验证、电话号码、公司域名和公司信息预设，再带入列配置。

### 2026-07-24 工作流运行输入修复

- **开始节点 Value 优先级修复**：运行工作流和调试节点时，前端序列化输入改为优先读取开始节点当前 `defaultValue`，避免页面状态中残留的上一轮 `workflowInput` 覆盖用户刚在右侧配置面板填写的新值。
- **输入状态同步修复**：`syncWorkflowInputs()` 改为以开始节点配置值为准，只有配置值为空时才回退旧运行输入，解决“输入天气但后端仍收到你是谁”的问题。
- **验证记录**：`pnpm --filter @qianzhi/frontend type-check` 通过，`git diff --check` 通过。
# 2026-07-24 数据表前端首版

- `/tables` 已新增类 spreadsheet 管理页面，包含表列表、统计、创建/重命名/删除、CSV 导入导出、列新增/重命名/删除、行新增/删除和单元格编辑。
- 表格查询区已接入 Sim 式 filter/sort 基础能力：支持按列选择过滤字段、操作符、关键词，以及按列升/降序刷新列表。
- 新对话 `+ 添加资源` 的数据表分类改为读取真实数据表列表，引用后在消息资源标签与引用展示中识别为“数据表”。
- `FP-28 数据表系统` 状态调整为“部分完成”，首版页面与资源选择已完成，公式、视图、协作和高级条件构建器留作后续。
### 2026-07-24 数据表 Sim 对齐版
- `/tables` 重构为 Sim 风格资源列表页：资源标题、Import CSV/New table 操作、搜索、行数过滤、排序方向、资源表格列和行级菜单均已对齐。
- 新增 `/tables/[tableId]` 详情页：支持单元格内联编辑、筛选、排序、查找、列新增/重命名/类型修改/删除、列宽拖拽、列顺序调整、固定列、行新增/复制/删除、批量选择操作条和右侧行详情抽屉。
- `frontend/lib/tables.ts` 清理乱码并补齐前端数据表 API：当前表 CSV 追加导入、带鉴权 CSV 下载、批量插入/更新/删除等能力已暴露给页面复用。
- 验证：`pnpm --filter @qianzhi/frontend type-check` 通过，`git diff --check` 通过。
### 2026-07-24 数据表页面中文化与千智风格回归
- 数据表功能继续借鉴 `reference-projects/sim`，但页面视觉已从偏 Sim 的资源页风格调整回千智现有 `/knowledge`、`/files` 风格：浅灰背景、居中内容壳、紫色主按钮、12px 卡片圆角、统一输入框焦点态。
- `/tables` 和 `/tables/[tableId]` 的可见页面文案、按钮、菜单、筛选排序、空状态、tooltip 已统一为中文。
- 详情表格保留工作台需要的宽屏布局，同时主色、边框、按钮和抽屉样式已与项目现有资源页面保持一致。
- 验证：`pnpm --filter @qianzhi/frontend type-check` 通过，`git diff --check` 通过。

### 2026-07-24 数据表 Sim 细节补齐
- `/tables` 列表页新增“工作区 / 数据表”面包屑，创建者列改为 Sim 式头像 + 用户名展示；当前用户创建的数据表优先显示登录用户头像与名称。
- `/tables/[tableId]` 详情页顶部“新建列”改为右上角弹出表单，不再因列名为空导致按钮不可点击；弹窗内可设置列名、类型、必填和唯一。
- 列头菜单的“必填 / 唯一”复选框已改为可直接切换并调用列更新接口，菜单点击不会被外层关闭事件吞掉。
- 详情表格左侧选择列与序号列继续按 Sim 表格交互收敛，列类型标签改为中文展示，整体仍保留千智项目的紫色主按钮、浅灰页面背景和中文文案。
- 验证：`pnpm --filter @qianzhi/frontend type-check` 通过，`git diff --check` 通过。
### 2026-07-24 数据表草稿、资源归属与运行日志统一

- 数据表新增行支持草稿状态：必填列在用户逐格填写期间不再中断，补齐后自动转为正式记录。
- 数据表详情改为“返回数据表”入口；新建数据表改为千智统一模态框，包含名称、说明和团队共享/个人归属选择。
- 知识库创建向导补充资源归属选择；运行记录的概览、调用链和流式思考状态统一中文。
### 2026-07-24 数据表约束与运行记录界面收敛

- 正式数据行清空必填字段时会被前后端明确阻止；草稿行仍可逐格补齐。
- 列菜单的重命名改为菜单内输入并保存，必填/唯一更新增加错误反馈。
- 数据表列表增加团队共享/个人归属列；删除表改为项目内确认对话框。
- 运行记录统一中文标题、卡片圆角、选中态和信息密度，接近 Dify / Sim 的工作台呈现。
### 2026-07-24 资源权限筛选与流式空白修复

- 文件库、知识库、数据表均提供团队共享/个人归属筛选；文件库新建文件和文件夹改为统一模态框。
- 知识库创建向导的归属选项改为带权限说明的卡片式选择。
- 公共 Markdown 渲染器保留代码块并折叠普通流式文本中的冗余空行和行尾空白，改善新对话与工作流助手的输出密度。

### 2026-07-24 必填交互、资源布局与 Sim 式运行日志

- 数据表新增行后会自动聚焦第一项必填字段；缺失必填值的单元格和行详情字段使用红色边框、浅红底色与“必填”提示，保存错误改为页面内反馈，不再抛出未处理运行时异常。
- 文件库筛选工具条改为稳定的单行响应式网格，搜索、类型、归属、排序字段和排序方向不再被挤到异常宽度或下一行。
- 默认模型设置和工作流节点配置复用同一套分组模型选择器，支持搜索并按供应商、连接配置、模型三级展示；节点配置面板补齐宽度约束与文本截断，避免长模型名和节点 ID 溢出屏幕。
- 运行日志改为 Sim 式列表 + 右侧详情抽屉：支持工作流/智能体切换、搜索、状态筛选、排序、刷新、CSV 导出、概览统计、Overview/Trace、上下条切换和运行输入输出查看。
- 构建巡检额外修复 Next 15 动态 Route Handler 参数签名，以及重置密码页 `useSearchParams` 缺少 Suspense 边界的问题。
- 验证：前端独立 TypeScript 检查通过；生产构建已通过编译、类型检查和 19 个静态页面生成，最终 standalone 打包仅受当前 Windows 符号链接权限阻断；受浏览器登录态限制，本轮未执行认证后页面的自动截图回归。
## 2026-08-10 工作流运行控制与恢复同步

- 工作流运行期间主操作切换为“停止运行”；停止后运行和正在执行节点进入 `cancelled`，终端与日志统一显示“已停止”，不再遗留 `running/pending` 状态。
- 运行终端新增 Checkpoint 面板，可加载当前工作流检查点、执行恢复，并在成功后重新拉取工作流定义、回填画布、清理旧运行选择。
- 节点选择入口已消费后端 `handlerAvailable`，无真实执行器的节点不再允许从工具栏、浮动面板或快捷添加入口进入画布。
- 工作流迭代子图类型契约和节点 Registry 重复字段已修复，前端 TypeScript 类型检查通过。
## 2026-08-10 通用人工确认节点

- 节点库新增 P0“人工确认”，支持配置确认标题和说明。
- 运行终端审批文案改为通用业务确认，不再硬编码钉钉发送场景。
- 批准/拒绝继续复用现有运行审批操作；前端 TypeScript 类型检查通过。

## 2026-08-10 Webhook 真实触发入口

- 流程应用 API 对接页新增独立 Webhook 地址和复制入口，并明确发布快照必须包含 Webhook 节点。
- Webhook 沿用流程应用 API Key 和发布输入契约，界面说明与后端实际鉴权、校验行为一致。
- 前端 TypeScript 类型检查通过。

## 2026-08-10 schedule_trigger 画布配置闭环

- 节点库新增“定时触发”入口，支持启停、按分钟/每天/每周、执行时间、星期、时区和固定 JSON 输入配置。
- 节点明确为无上游入口，离线目录与后端动态 `flow` 契约保持一致。
- 计划管理页对节点生成的计划显示“画布托管”，不提供独立开关和删除按钮，避免与画布配置冲突。
- 前端 TypeScript 类型检查通过。

## 2026-08-10 定时触发管理（V1）

- 流程应用详情新增定时触发管理，可创建按分钟、每天和每周计划。
- 支持星期选择、计划启停、删除，并展示下次运行、最近状态和最近触发记录。
- 当前固定使用 `Asia/Shanghai`，后端已保留完整 IANA 时区能力；分布式调度相关界面不进入 V1。
- 前端 TypeScript 类型检查通过。

## 2026-08-10 运行结果产物统一交付（V1）

- 运行终端新增统一“运行产物”区域，实时运行和历史运行展示一致。
- 文件产物展示名称、MIME 类型和大小，支持携带当前身份与工作区信息打开或下载。
- 结束节点结构化输出集中折叠展示，并支持一键复制 JSON。
- 前端 TypeScript 类型检查通过。

## 2026-08-10 Loop 节点真实配置

- Loop 配置面板新增初始值、最大循环次数、退出运算符和条件值。
- 支持初始化并编辑循环体内部子图，内部可使用 `loop.previous` 和 `loop.index`。
- 前端 Loop 字段改为消费后端规范 `loop-config`，与 Copilot 和执行器保持同一契约。
- 前端 TypeScript 类型检查通过。

## 2026-08-10 分类器节点模型配置

- 分类器配置补齐模型选择和 Temperature；分类提示词现在与后端真实模型调用一致。
- 分类列表继续生成动态分支端口，模型结果与关键词降级结果使用同一端口契约。

## 2026-08-10 参数提取节点配置

- 参数提取不再缺席前端节点库，新增待提取文本、参数定义、提取指令、模型和 Temperature 配置。
- 配置字段与后端目录及 Copilot 使用同一命名契约；前端 TypeScript 检查通过。

## 2026-08-10 JSON/List/变量聚合专用配置

- 三类节点正式加入前端节点库，不再使用单个泛化 JSON `config` 字段。
- JSON 支持操作、输入、路径和写入值；List 支持常用读取、切片、过滤与连接参数。
- 变量聚合支持选择分支变量以及首个非空/收集全部模式。

## 2026-08-10 Template 节点 Jinja 配置收敛

- Template 配置明确标注 Jinja 语义，补充变量引用、循环、条件、过滤器的示例和帮助说明。
- 编辑区扩展为适合多行模板的高度；缺失变量或语法错误由后端节点明确返回失败状态。
- Webhook 画布配置不再展示实际运行时未生效的路径和方法字段，与发布应用固定 POST 地址保持一致。
- 前端 TypeScript 类型检查通过。
