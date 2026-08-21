# 前端无样式变更重构进度台账

更新时间：2026-08-19

状态：进行中

主方案：[前端无样式变更重构方案](../tech/FRONTEND_REFACTOR_ARCHITECTURE.md)

视觉基线：FR-000-02 本记录所在提交（包含已合入的首页/工作区 UI，4 张截图）

责任范围：`frontend` 的代码结构、模块边界、状态职责、数据访问和测试保护。默认不包含任何 UI、样式、文案或资源调整。

## 当前基线

| 能力 | 状态 | 代码证据 | 已验证 | 风险或下一步 |
| :--- | :--- | :--- | :--- | :--- |
| 工作区设置视觉基线 | 已完成 | `frontend/app/settings/workspace`、`frontend/public/workspace-ui`、提交 `b6b1b05` | TypeScript、diff check、页面人工验收 | 后续重构不得改变当前视觉 |
| 重构技术方案 | 已完成 | `doc/tech/FRONTEND_REFACTOR_ARCHITECTURE.md`、提交 `6a218a4` | 文档结构和实施顺序已审查 | 按步骤执行 |
| FR-000 冻结基线 | 已完成 | `frontend/e2e/refactor-visual-baseline.spec.ts` 及 3 张基线截图 | TypeScript；Playwright `3 passed`；截图人工检查 | 执行 FR-001 |
| FR-000-02 当前设计基线刷新 | 已完成 | 3 张受产品 UI 变更影响的截图；文件页截图保持 | TypeScript；定向 `9 passed`；完整视觉/交互 `17 passed` | 执行 FR-070-02-09 |
| FR-001 模块依赖清单 | 已完成 | `doc/tech/FRONTEND_MODULE_DEPENDENCY_INVENTORY.md` | 代码静态清单与边界分级 | 执行 FR-010-01 |
| FR-010 纯代码抽离 | 已完成 | FR-010-01 至 FR-010-06 已完成 | TypeScript；纯模型 `17 passed`；视觉 `3 passed` | 执行 FR-020-01 |
| FR-020 Feature API 门面 | 已完成 | conversations、workflows、workspaces 三个门面 | TypeScript；API 契约；视觉基线 | 执行 FR-030-01 |

## 不可破坏约束

- 不修改现有样式文件；
- 不修改现有视觉资源；
- 不修改 `className`、DOM 结构、可见文案和响应式行为；
- 不修改路由、API 契约、测试定位器、Cookie 和 LocalStorage key；
- 每完成一步立即更新本台账，不允许集中补写；
- 每一步必须提供基线提交、结果提交、测试证据和回滚点。

## 当前验收门禁

- 功能门禁：现有页面、工作流、会话、文件、知识库、集成与设置功能保持原行为。
- 权限门禁：登录、工作区隔离、成员角色和 owner/admin 能力保持原行为。
- 质量门禁：TypeScript、`git diff --check`、定向测试、视觉对比和样式冻结检查通过。
- 提交门禁：只暂存当前步骤文件；工作区其他未提交修改不得进入重构提交。
- 交接门禁：台账必须明确写出下一步唯一入口和禁止修改范围。

## 步骤状态

| 步骤 | 状态 | 基线提交 | 结果提交 | 负责人 | 允许修改范围 | 验证证据 | 下一步 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| FR-000 | 已完成 | `6a218a4` | 本记录所在提交 | Codex | 测试、截图、测试配置、台账；不改生产行为 | TypeScript；Playwright `3 passed`；样式冻结通过 | 执行 FR-001 |
| FR-000-02 | 已完成 | `8498ce5` | 本记录所在提交 | Codex | 仅 3 张当前设计截图与台账；不改生产代码/CSS/public | TypeScript；files model/API `9 passed`；完整视觉/交互 `17 passed` | 执行 FR-070-02-09 |
| FR-001 | 已完成 | `c5f6083` | 本记录所在提交 | Codex | 文档 | 模块、状态、API、副作用和 CSS 耦合清单 | 执行 FR-010-01 |
| FR-010-01 | 已完成 | `2d3954f` | 本记录所在提交 | Codex | 首页 3 个纯函数、测试、import、台账 | TypeScript；定向 `3 passed`；视觉 `3 passed` | 执行 FR-010-02 |
| FR-010-02 | 已完成 | `7526576` | 本记录所在提交 | Codex | workflow preview 纯函数、测试、import、台账 | TypeScript；定向 `6 passed`；视觉 `3 passed` | 执行 FR-010-03 |
| FR-010-03 | 已完成 | `25f14d9` | 本记录所在提交 | Codex | starter variables 纯函数、测试、import、台账 | TypeScript；定向 `9 passed`；视觉 `3 passed` | 执行 FR-010-04 |
| FR-010-04-01 | 已完成 | `649ceab` | 本记录所在提交 | Codex | 错误消息、会话消息映射、storage key、测试、import、台账 | TypeScript；定向 `12 passed`；视觉 `3 passed` | 执行 FR-010-04-02 |
| FR-010-04-02 | 已完成 | `a7df268` | 本记录所在提交 | Codex | block type、canvas snapshot、测试、import、台账 | TypeScript；定向 `14 passed`；视觉 `3 passed` | 执行 FR-010-05 |
| FR-010-05 | 已完成 | `cb0e660` | 本记录所在提交 | Codex | 发布默认值、节点运行变量、测试、import、台账 | TypeScript；定向 `16 passed`；视觉 `3 passed` | 执行 FR-010-06 |
| FR-010-06 | 已完成 | `f44d0da` | 本记录所在提交 | Codex | workspace shell 纯类型、初始常量、import、测试、台账 | TypeScript；定向 `17 passed`；视觉 `3 passed` | 执行 FR-020-01 |
| FR-020-01 | 已完成 | `61cd75f` | 本记录所在提交 | Codex | conversations API 门面、路径契约测试、首页调用、台账 | TypeScript；定向 `19 passed`；视觉 `3 passed` | 执行 FR-020-02 |
| FR-020-02-01 | 已完成 | `215b43b` | 本记录所在提交 | Codex | workflow schema/CRUD API 门面、契约测试、首页调用、台账 | TypeScript；定向 `21 passed`；视觉 `3 passed` | 执行 FR-020-02-02 |
| FR-020-02-02 | 已完成 | `758cbf2` | 本记录所在提交 | Codex | workflow publication API 门面、契约测试、首页调用、台账 | TypeScript；定向 `22 passed`；视觉 `3 passed` | 执行 FR-020-03 |
| FR-020-03-01 | 已完成 | `2f0ded3` | 本记录所在提交 | Codex | 首页工作区列表门面、契约测试、调用、台账 | TypeScript；API 契约 `6 passed`；视觉 `3 passed` | 执行 FR-020-03-02 |
| FR-020-03-02 | 已完成 | `b55a06c` | 本记录所在提交 | Codex | 设置页工作区/成员/邀请/角色/审计门面、测试、调用、台账 | TypeScript；契约 `3 passed`；成员 `2 passed/1 known failed`；视觉 `3 passed` | 复核 FR-020 收口 |
| FR-020-04 | 已完成 | `c3a875a` | 本记录所在提交 | Codex | 删除首页无引用 API import、调用覆盖审计、台账 | 两个目标页面无直接 API 调用 | 执行 FR-030-01 |
| FR-030-01 | 已完成 | `f2f5494` | 本记录所在提交 | Codex | RunProgressBar 组件、首页 import、台账 | TypeScript；视觉 `3 passed` | 执行 FR-030-02 |
| FR-030-02 | 已完成 | `dda0015` | 本记录所在提交 | Codex | SidebarResourceLinks、首页 import、台账 | TypeScript；视觉 `3 passed` | 执行 FR-030-03 |
| FR-030-03 | 已完成 | `5986241` | 本记录所在提交 | Codex | SidebarAccountFooter、首页 import、台账 | TypeScript；视觉 `3 passed` | 执行 FR-030-04 |
| FR-030-04 | 已完成 | `4171af4` | 本记录所在提交 | Codex | WorkspacePicker、首页 import、台账 | TypeScript；视觉 `3 passed` | 执行 FR-030-05 |
| FR-030-05 | 已完成 | `b2cd7d2` | 本记录所在提交 | Codex | SidebarPrimaryNav、首页 import、台账 | TypeScript；视觉 `3 passed` | 执行 FR-030-06 |
| FR-030-06 | 已完成 | `f3383d8` | 本记录所在提交 | Codex | SidebarFlowAppsLink、首页 import、台账 | TypeScript；视觉 `3 passed` | 执行 FR-030-07 |
| FR-030-07 | 已完成 | `d498312` | 本记录所在提交 | Codex | SidebarConversationStatus、首页调用、台账 | TypeScript；视觉 `3 passed` | 执行 FR-030-08 |
| FR-030-08 | 已完成 | `5723173` | 本记录所在提交 | Codex | SidebarDeleteDialog、首页调用、台账 | TypeScript；视觉 `3 passed` | 执行 FR-030-09 |
| FR-030-09 | 已完成 | `fb9e60b` | 本记录所在提交 | Codex | SidebarConversationRow、首页 props、交互门禁、台账 | TypeScript；视觉/交互 `4 passed` | 执行 FR-030-10 |
| FR-030-10 | 已完成 | `0ae01b8` | 本记录所在提交 | Codex | SidebarWorkflowRow、首页 props、交互门禁、台账 | TypeScript；视觉/交互 `5 passed` | 审计 FR-030 下一叶子 |
| FR-030-11 | 已完成 | `969a54f` | 本记录所在提交 | Codex | SidebarConversationGroup、首页 props、台账 | TypeScript；视觉/交互 `5 passed` | 执行 FR-030-12 |
| FR-030-12 | 已完成 | `2f6e3ed` | 本记录所在提交 | Codex | SidebarWorkflowGroup、首页 props、台账 | TypeScript；视觉/交互 `5 passed` | 收口 FR-030 |
| FR-030 | 已完成 | `f2f5494` | 本记录所在提交 | Codex | 12 个无状态叶子/分组步骤 | TypeScript；视觉/交互持续零差异 | 执行 FR-040-01 |
| FR-040 | 已完成 | `d1b0170` | 本记录所在提交 | Codex | 布局/模块/折叠/会话列表/工作流列表/删除 controllers | TypeScript；定向/视觉/交互持续通过 | 执行 FR-050-01 |
| FR-040-01 | 已完成 | `0c57f1b` | 本记录所在提交 | Codex | useWorkspaceLayoutState、首页调用、台账 | TypeScript；视觉/交互 `5 passed` | 执行 FR-040-02 |
| FR-040-02 | 已完成 | `d47b4e0` | 本记录所在提交 | Codex | useSidebarCollapseState、首页调用、交互门禁、台账 | TypeScript；视觉/交互 `6 passed` | 执行 FR-040-03 |
| FR-040-03 | 已完成 | `93d06fd` | 本记录所在提交 | Codex | useWorkspaceModuleController、首页调用、交互门禁、台账 | TypeScript；视觉/交互 `8 passed` | 执行 FR-040-04 |
| FR-040-04 | 已完成 | `d88d27c` | 本记录所在提交 | Codex | useConversationListController、首页调用、API/交互门禁、台账 | TypeScript；视觉/交互 `9 passed` | 明日执行 FR-040-05 |
| FR-040-05-01 | 已完成 | `1da4473` | 本记录所在提交 | Codex | createBlankWorkflow、纯函数测试、首页 import、台账 | TypeScript；定向 `18 passed`；视觉/交互 `9 passed` | 执行 FR-040-05-02 |
| FR-040-05-02 | 已完成 | `cbb3bbf` | 本记录所在提交 | Codex | useWorkflowListController、首页调用、API/交互门禁、台账 | TypeScript；视觉/交互 `10 passed` | 审计 FR-040 下一 controller |
| FR-040-06 | 已完成 | `3bc94be` | 本记录所在提交 | Codex | useSidebarDeleteController、首页调用、删除交互门禁、台账 | TypeScript；视觉/交互 `10 passed` | 审计 FR-040 收口 |
| FR-040-07 | 已完成 | `01e1f9b` | 本记录所在提交 | Codex | useWorkspaceLayoutState 右栏页签、首页调用、交互门禁、台账 | TypeScript；视觉/交互 `10 passed` | 收口 FR-040 |
| FR-050 | 已完成 | `55a2f60` | 本记录所在提交 | Codex | 5 个工作台/会话/工作流壳层步骤 | TypeScript；视觉/交互持续 `10 passed` | 执行 FR-060-01 |
| FR-050-01 | 已完成 | `a3907b8` | 本记录所在提交 | Codex | WorkspaceSidebarShell、首页 props、视觉门禁、台账 | TypeScript；视觉/交互 `10 passed` | 执行 FR-050-02 |
| FR-050-02 | 已完成 | `db7e54b` | 本记录所在提交 | Codex | WorkflowStudioShell、首页 slots、视觉门禁、台账 | TypeScript；视觉/交互 `10 passed` | 执行 FR-050-03 |
| FR-050-03 | 已完成 | `de595dc` | 本记录所在提交 | Codex | WorkspaceContentShell、首页 slots、视觉门禁、台账 | TypeScript；视觉/交互 `10 passed` | 审计 FR-050 收口 |
| FR-050-04 | 已完成 | `c93e05e` | 本记录所在提交 | Codex | ChatWorkspace、首页 props、视觉门禁、台账 | TypeScript；视觉/交互 `10 passed` | 执行 FR-050-05 |
| FR-050-05 | 已完成 | `e795a31` | 本记录所在提交 | Codex | WorkspaceShell、首页 slots、视觉门禁、台账 | TypeScript；视觉/交互 `10 passed` | 收口 FR-050 并进入 FR-060 |
| FR-060 | 已完成 | `36277a8` | 本记录所在提交 | Codex | 四个 Store 责任域、10 个渐进 adapter/迁移步骤 | 类型/定向/视觉/样式冻结持续通过 | 执行 FR-070-01 |
| FR-060-01 | 已完成 | `36277a8` | 本记录所在提交 | Codex | Store 职责、消费者、冻结契约与迁移顺序 | 文档审计 | 执行 workspace shell adapter |
| FR-060-02 | 已完成 | `e02aa54` | 本记录所在提交 | Codex | workspace shell fullscreen adapter、首页迁移、定向测试 | TypeScript；定向 `1 passed`；视觉/交互 `10 passed` | 执行 FR-060-03 |
| FR-060-03 | 已完成 | `16386df` | 本记录所在提交 | Codex | workflow canvas mode/instance adapter、定向测试 | TypeScript；定向 `1 passed`；视觉/交互 `10 passed` | 执行 FR-060-04 |
| FR-060-04 | 已完成 | `a27d5cf` | 本记录所在提交 | Codex | toolbar canvas/undo adapter、定向测试 | TypeScript；定向 `2 passed`；视觉/交互 `10 passed` | 执行 FR-060-05 |
| FR-060-05 | 已完成 | `a5b24f3` | 本记录所在提交 | Codex | workflow editor selectedNodeId adapter、3 个叶子消费者 | TypeScript；定向 `1 passed`；视觉/交互 `10 passed` | 执行 FR-060-06 |
| FR-060-06-01 | 已完成 | `e639010` | 本记录所在提交 | Codex | conversation view adapter、ChatView 单一消费者 | TypeScript；定向 `1 passed`；视觉/交互 `10 passed` | 执行 FR-060-06-02 |
| FR-060-06-02 | 已完成 | `6093f68` | 本记录所在提交 | Codex | conversation view adapter、CopilotPanel 单一消费者 | TypeScript；定向 `1 passed`；视觉/交互 `10 passed` | 执行 FR-060-07 |
| FR-060-07-01 | 已完成 | `eb87c87` | 本记录所在提交 | Codex | execution active-workflow read adapter、workflow list controller | TypeScript；定向/API `4 passed`；视觉/交互 `10 passed` | 审计 FR-060-07 下一只读调用方 |
| FR-060-07-02 | 已完成 | `31a9854` | 本记录所在提交 | Codex | execution page adapter、首页响应式 state/actions | TypeScript；定向 `1 passed`；视觉/交互 `10 passed` | 审计 FR-060 收口 |
| FR-060-06-03 | 已完成 | `f066957` | 本记录所在提交 | Codex | conversation context ID 只读 adapter、首页响应式读取 | TypeScript；定向/API `3 passed`；视觉/交互 `10 passed` | 执行 FR-060-05-02 |
| FR-060-05-02 | 已完成 | `efd82b1` | 本记录所在提交 | Codex | workflow history availability adapter、首页读取 | TypeScript；定向 `1 passed`；视觉/交互 `10 passed` | 执行 FR-060-08 |
| FR-060-08 | 已完成 | `18a407a` | 本记录所在提交 | Codex | Store 直连复扫、风险归类、依赖清单收口 | 文档审计；运行代码零改动 | 执行 FR-070-01 |
| FR-070 | 进行中 | `db7e7de` | - | Codex | 其他大模块 | 工作区设置、文件页、智能体页、模型设置已收口 | FR-070-05 集成中心审计 |
| FR-070-01 | 已完成 | `db7e7de` | 本记录所在提交 | Codex | 工作区设置页九步渐进拆分 | TypeScript、定向/API、视觉/交互与样式冻结持续通过 | 执行 FR-070-02-01 文件页审计 |
| FR-070-01-01 | 已完成 | `db7e7de` | 本记录所在提交 | Codex | 页面职责、DOM/API 冻结、九步迁移顺序 | 文档审计；运行代码零改动 | 执行 FR-070-01-02 |
| FR-070-01-02 | 已完成 | `a7e4f8f` | 本记录所在提交 | Codex | 工作区设置纯 model、页面调用、定向测试 | TypeScript；model/API `7 passed`；视觉/交互 `10 passed` | 执行 FR-070-01-03 |
| FR-070-01-03 | 已完成 | `5c7d4de` | 本记录所在提交 | Codex | WorkspaceConfirmationDialog、页面 props、弹窗交互门禁 | TypeScript；视觉/交互 `11 passed` | 执行 FR-070-01-04 |
| FR-070-01-04 | 已完成 | `61a56d8` | 本记录所在提交 | Codex | WorkspaceInvitationsSection、页面 props/callbacks | TypeScript；视觉/交互 `11 passed` | 执行 FR-070-01-05 |
| FR-070-01-05 | 已完成 | `7f85282` | 本记录所在提交 | Codex | WorkspaceMembersSection、权限谓词/测试、页面 callbacks | TypeScript；model `5 passed`；视觉/交互 `11 passed` | 执行 FR-070-01-06 |
| FR-070-01-06 | 已完成 | `6d2ee27` | 本记录所在提交 | Codex | WorkspaceAuditSection、页面 props/callbacks、筛选交互门禁 | TypeScript；视觉/交互 `12 passed` | 执行 FR-070-01-07 |
| FR-070-01-07 | 已完成 | `7c9e602` | 本记录所在提交 | Codex | WorkspaceSettingsShell、页面 children/props | TypeScript；视觉/交互 `12 passed` | 审计 FR-070-01-08 controller |
| FR-070-01-08-00 | 已完成 | `57cca7a` | 本记录所在提交 | Codex | controller 闭包/输入输出审计 | 文档审计；运行代码零改动 | 执行 FR-070-01-08-01 |
| FR-070-01-08-01 | 已完成 | `e8fc837` | 本记录所在提交 | Codex | useWorkspaceSettingsController、页面组合、mock/API/视觉门禁 | TypeScript；model/API `8 passed`；视觉/交互 `12 passed` | 执行 FR-070-01-09 收口 |
| FR-070-01-09 | 已完成 | `3fc0c84` | 本记录所在提交 | Codex | 工作区设置职责/依赖/行数/API/CSS/public/门禁复扫 | 文档审计；代码门禁复用 `3fc0c84` 的完整证据 | 执行 FR-070-02-01 文件页审计 |
| FR-070-02 | 已完成 | `249c414` | 本记录所在提交 | Codex | 文件页十步渐进拆分 | TypeScript；model/API `9 passed`；完整视觉/交互 `17 passed`；CSS blob 不变 | 执行 FR-070-03 智能体页审计 |
| FR-070-02-01 | 已完成 | `249c414` | 本记录所在提交 | Codex | 496 行页面职责、22 组 state、请求/DOM/CSS 与九步顺序 | 文档审计；运行代码零改动 | 执行 FR-070-02-02 |
| FR-070-02-02 | 已完成 | `2405fcc` | 本记录所在提交 | Codex | 文件页 mock、桌面截图、查询/筛选/导航/CRUD 交互门禁 | TypeScript；文件页 `4 passed`；完整视觉/交互 `16 passed` | 执行 FR-070-02-03 纯 model/types |
| FR-070-02-03 | 已完成 | `c6136da` | 本记录所在提交 | Codex | files DTO/filters/size/kind/type/editable/filter-sort-stats 纯 model | TypeScript；model `6 passed`；完整视觉/交互 `16 passed` | 执行 FR-070-02-04 API 门面 |
| FR-070-02-04 | 已完成 | `685dd49` | 本记录所在提交 | Codex | files API path/request 门面与页面等价调用 | TypeScript；model/API `9 passed`；完整视觉/交互 `16 passed` | 执行 FR-070-02-05 Header/Stats/Controls |
| FR-070-02-05 | 已完成 | `af7248a` | 本记录所在提交 | Codex | FilesPageHeader/FilesOptions 无状态展示边界 | TypeScript；model/API `9 passed`；完整视觉/交互 `16 passed` | 执行 FR-070-02-06 FileList |
| FR-070-02-06 | 已完成 | `4ff0a50` | 本记录所在提交 | Codex | FilesList loading/empty/grid rows 无状态展示边界 | TypeScript；model/API `9 passed`；完整视觉/交互 `16 passed` | 执行 FR-070-02-07 Dialogs |
| FR-070-02-07 | 已完成 | `4560dac` | 本记录所在提交 | Codex | FilesEditor/Create/DeleteDialog 无状态展示边界 | TypeScript；model/API `9 passed`；完整视觉/交互 `16 passed` | 执行 FR-070-02-08-00 controller 审计 |
| FR-070-02-08-00 | 已完成 | `af54f1e` | 本记录所在提交 | Codex | 22 组 state、ref、effect、memo、actions 闭包/输入输出审计 | 文档审计；运行代码零改动 | 执行 FR-070-02-08-01 |
| FR-070-02-08-01 | 已完成 | `d7099de` | 本记录所在提交 | Codex | useFilesController、97 行页面组合、folder/ref 闭包门禁 | TypeScript；model/API `9 passed`；完整视觉/交互 `17 passed` | 执行 FR-070-02-09 收口 |
| FR-070-02-09 | 已完成 | `805a2df` | 本记录所在提交 | Codex | 文件页职责、所有权、依赖、API、行数、CSS/public 与门禁复扫 | 文档审计；复用当前 TypeScript、定向 `9 passed`、完整 `17 passed` 证据 | 执行 FR-070-03 智能体页审计 |
| FR-070-03 | 已完成 | `bfd2488` | 本记录所在提交 | Codex | 智能体页十二步渐进拆分 | TypeScript；model/API `10 passed`；联合视觉/交互 `22 passed`；CSS blob 不变 | 执行 FR-070-04-01 模型设置页审计 |
| FR-070-03-01 | 已完成 | `bfd2488` | 本记录所在提交 | Codex | 477 行页面、19 state、11 API、DOM/CSS/副作用与十二步顺序 | 文档审计；运行代码零改动 | 执行 FR-070-03-02 冻结基线 |
| FR-070-03-02 | 已完成 | `6b138e6` | 本记录所在提交 | Codex | 智能体 mock、桌面截图、搜索/draft/status/binding/run/approval 门禁 | TypeScript；智能体 `5 passed`；联合视觉/交互 `22 passed` | 执行 FR-070-03-03 纯 model/types |
| FR-070-03-03 | 已完成 | `c9cb078` | 本记录所在提交 | Codex | agents DTO、draft/generation/search/scenario/run 纯 model 与兼容 type re-export | TypeScript；model `6 passed`；联合视觉/交互 `22 passed` | 执行 FR-070-03-04 agents API 门面 |
| FR-070-03-04 | 已完成 | `51d6c96` | 本记录所在提交 | Codex | 11 个 agents 请求/path/payload 门面与综合 lib 兼容 re-export | TypeScript；model/API `10 passed`；联合视觉/交互 `22 passed` | 执行 FR-070-03-05 Header/Search/Builtin section |
| FR-070-03-05 | 已完成 | `8655865` | 本记录所在提交 | Codex | AgentsHeaderBuiltinSection 无 wrapper 展示边界 | TypeScript；model/API `10 passed`；联合视觉/交互 `22 passed` | 执行 FR-070-03-06 Draft form |
| FR-070-03-06 | 已完成 | `2318810` | 本记录所在提交 | Codex | AgentDraftForm 无状态受控展示边界 | TypeScript；model/API `10 passed`；联合视觉/交互 `22 passed` | 执行 FR-070-03-07 Workspace agent grid |
| FR-070-03-07 | 已完成 | `035813a` | 本记录所在提交 | Codex | WorkspaceAgentGrid 卡片/状态/actions 无状态展示边界 | TypeScript；model/API `10 passed`；联合视觉/交互 `22 passed` | 执行 FR-070-03-08 Runner |
| FR-070-03-08 | 已完成 | `6d8313a` | 本记录所在提交 | Codex | WorkspaceAgentRunner transcript/approval/composer 无状态展示边界 | TypeScript；model/API `10 passed`；联合视觉/交互 `22 passed` | 执行 FR-070-03-09 Scenario section |
| FR-070-03-09 | 已完成 | `5858195` | 本记录所在提交 | Codex | AgentsScenarioSection 常量/icon/grid 无状态展示边界 | TypeScript；model/API `10 passed`；联合视觉/交互 `22 passed` | 审计 FR-070-03-10-00 controller |
| FR-070-03-10-00 | 已完成 | `099fea1` | 本记录所在提交 | Codex | 19 组 state、mount effect、两个 memo、actions 闭包/输入输出审计 | 文档审计；运行代码零改动 | 执行 FR-070-03-10-01 controller |
| FR-070-03-10-01 | 已完成 | `e24ea6d` | 本记录所在提交 | Codex | useAgentsController、90 行页面组合、请求/CRUD/run 闭包 | TypeScript；model/API `10 passed`；联合视觉/交互 `22 passed` | 执行 FR-070-03-11 阶段收口 |
| FR-070-03-11 | 已完成 | `803be7c` | 本记录所在提交 | Codex | 智能体页职责/所有权/依赖/API/行数/CSS/public/门禁复扫 | 文档审计；复用 `803be7c` 完整门禁证据 | 执行 FR-070-04-01 模型设置页审计 |
| FR-070-04 | 已完成 | `78f3bb6` | 本记录所在提交 | Codex | 模型设置页十一步渐进拆分 | TypeScript；model/API/页面 `14 passed`；联合视觉/交互 `27 passed`；CSS blob 不变 | 执行 FR-070-05-01 集成中心审计 |
| FR-070-04-01 | 已完成 | `78f3bb6` | 本记录所在提交 | Codex | 24 行路由、820 行主组件、13 state/1 ref/2 effect/4 memo、API/DOM/CSS 与十一步顺序 | 文档审计；运行代码零改动 | 执行 FR-070-04-02 冻结基线 |
| FR-070-04-02 | 已完成 | `a961a93` | 本记录所在提交 | Codex | 模型设置 auth/API mock、桌面截图、搜索/筛选/CRUD/default/toggle/test/modal 门禁 | TypeScript；模型设置 `5 passed`；联合视觉/交互 `27 passed` | 执行 FR-070-04-03 纯 model/types |
| FR-070-04-03 | 已完成 | `1318abc` | 本记录所在提交 | Codex | 表单 types/mapping、provider/catalog 查找更新、搜索/筛选/统计/default/options 纯 model | TypeScript；model+页面 `11 passed`；联合视觉/交互 `27 passed` | 执行 FR-070-04-04 API 门面 |
| FR-070-04-04 | 已完成 | `280278f` | 本记录所在提交 | Codex | 四类 model settings path、typed payload/response 与 8 个等价调用点 | TypeScript；model/API/页面 `14 passed`；联合视觉/交互 `27 passed` | 执行 FR-070-04-05 叶子组件归属 |
| FR-070-04-05 | 已完成 | `c0b6519` | 本记录所在提交 | Codex | ProviderIcon/DefaultModelSelect/ProviderCard feature 归属与消费者 imports | TypeScript；model/API/页面 `14 passed`；联合视觉/交互 `27 passed` | 执行 FR-070-04-06 弹窗归属 |
| FR-070-04-06 | 已完成 | `5343594` | 本记录所在提交 | Codex | 546 行 provider modals 全量 feature 归属与全部导出保留 | TypeScript；model/API/页面 `14 passed`；联合视觉/交互 `27 passed` | 执行 FR-070-04-07 页面展示壳 |
| FR-070-04-07 | 已完成 | `8420aed` | 本记录所在提交 | Codex | 185 行 ModelSettingsView notices/default/configured/catalog/modals 无状态展示壳 | TypeScript；model/API/页面 `14 passed`；联合视觉/交互 `27 passed` | 审计 FR-070-04-08-00 controller |
| FR-070-04-08-00 | 已完成 | `5c0ed01` | 本记录所在提交 | Codex | 13 state、pending queue ref、2 effect、4 memo、15 actions 闭包/输入输出审计 | 文档审计；运行代码零改动 | 执行 FR-070-04-08-01 controller |
| FR-070-04-08-01 | 已完成 | `f5f0319` | 本记录所在提交 | Codex | useModelSettingsController、8 行适配器、queue/CRUD/default/toggle/test 闭包 | TypeScript；model/API/页面 `14 passed`；联合视觉/交互 `27 passed` | 执行 FR-070-04-09 路由/feature 所有权复扫 |
| FR-070-04-09 | 已完成 | `6a6c985` | 本记录所在提交 | Codex | 8 行适配器 feature 归属、24 行 route 直连 feature、app-local/依赖复扫 | TypeScript；model/API/页面 `14 passed`；联合视觉/交互 `27 passed` | 执行 FR-070-04-10 阶段收口 |
| FR-070-04-10 | 已完成 | `5a306ba` | 本记录所在提交 | Codex | 模型设置职责/所有权/依赖/API/行数/CSS/public/门禁复扫 | 文档审计；复用 `5a306ba` 完整门禁证据 | 执行 FR-070-05-01 集成中心审计 |
| FR-070-05 | 已完成 | `f1a11ed` | 本记录所在提交 | Codex | 集成中心 model/API/view/controller/route 渐进拆分与收口 | TypeScript；API/model/页面 `7 passed`；样式冻结 | 执行 FR-070-06-01 知识库详情审计 |
| FR-070-05-01 | 已完成 | `f1a11ed` | `ea02993` | Codex | 1521 行 IntegrationsHub、51 state、2 effect、29 actions、API/DOM/CSS/public 与最小迁移顺序 | 文档审计；运行代码零改动 | 执行 FR-070-05-02 冻结基线 |
| FR-070-05-02 | 已完成 | `ea02993` | `07ed54d` | Codex | 集成中心 auth/API mock、市场桌面截图、搜索/分类/详情/安装/我的页门禁 | TypeScript；集成中心 `3 passed` | 执行 FR-070-05-03 纯 model/types |
| FR-070-05-03 | 已完成 | `07ed54d` | `4b38d95` | Codex | integrations view types、labels/actions、发布状态与“我的插件”筛选纯 model | TypeScript；model+页面 `6 passed` | 执行 FR-070-05-04 API 门面 |
| FR-070-05-04 | 已完成 | `4b38d95` | `ad18699` | Codex | 30 个 integrations feature API/type compatibility exports 与主组件导入迁移 | TypeScript；API/model/页面 `7 passed` | 执行 FR-070-05-05 Header/Tab/Catalog |
| FR-070-05-05-01 | 已完成 | `ad18699` | `ee277d9` | Codex | IntegrationsHeader breadcrumb/一级 tab/context 无状态展示边界 | TypeScript；API/model/页面 `7 passed` | 执行 FR-070-05-05-02 插件 subnav |
| FR-070-05-05-02 | 已完成 | `ee277d9` | `6873e75` | Codex | PluginSubnav view tabs/meta/search/category 无状态展示边界 | TypeScript；API/model/页面 `7 passed` | 执行 FR-070-05-05-03 Catalog |
| FR-070-05-05-03 | 已完成 | `6873e75` | `c6489e8` | Codex | PluginCatalog title/feedback/grid 与 IntegrationBrandIcon 展示边界 | TypeScript；API/model/页面 `7 passed` | 执行 FR-070-05-06 Mine/Installation/Release |
| FR-070-05-06-01 | 已完成 | `c6489e8` | `e34a6b8` | Codex | PluginMineHeader title/stats/filter toolbar 无状态展示边界 | TypeScript；定向 `6 passed`；视觉复验 `1 passed` | 执行 FR-070-05-06-02 Installation rows |
| FR-070-05-06-02-01 | 已完成 | `e34a6b8` | `1da7a85` | Codex | PluginMineNotices/Empty/NoMatches 无状态展示边界；外部品牌图门禁等待 | TypeScript；API/model/页面 `7 passed` | 审计 FR-070-05-06-02-02 Installation row |
| FR-070-05-06-02-00 | 已完成 | `1da7a85` | `fae3a95` | Codex | installation row 派生值、callbacks、发布记录与连接区闭包审计 | 文档审计；运行代码零改动 | 执行 FR-070-05-06-02-02-01 row summary/lifecycle |
| FR-070-05-06-02-02-01 | 已完成 | `fae3a95` | `8bdd7a5` | Codex | PluginInstallationSummary 基础信息/checklist/status/lifecycle 无状态展示 | TypeScript；API/model/页面 `7 passed` | 执行 FR-070-05-06-02-02-02 Release operations |
| FR-070-05-06-02-02-02 | 已完成 | `8bdd7a5` | `4dd2550` | Codex | PluginReleaseOperations loading/empty/list/status/error 无状态展示 | TypeScript；API/model/页面 `7 passed` | 审计 FR-070-05-07 Provider/Connection/Mailbox |
| FR-070-05-07-00 | 已完成 | `4dd2550` | `97be14a` | Codex | Provider/Connection/Mailbox state/actions/DOM 闭包与迁移顺序 | 文档审计；运行代码零改动 | 执行 FR-070-05-07-01 Connection summary |
| FR-070-05-07-01 | 已完成 | `97be14a` | `39673a7` | Codex | PluginConnectionSummary summary/OAuth/workspace connect/toggle 无状态展示 | TypeScript；API/model/页面 `7 passed` | 执行 FR-070-05-07-02 Inline connection rows |
| FR-070-05-07-02 | 已完成 | `39673a7` | `2f7d42f` | Codex | PluginConnectionRows identity/actions/commands/acceptance/reconciliation 展示 | TypeScript；API/model/页面 `7 passed` | 执行 FR-070-05-07-03 Gmail mailbox |
| FR-070-05-07-03 | 已完成 | `2f7d42f` | `7f84597` | Codex | GmailMailboxDrawer form/list/reading/overlay 无状态展示 | TypeScript；API/model/页面 `7 passed` | 执行 FR-070-05-07-04 Provider config modal |
| FR-070-05-07-04 | 已完成 | `7f84597` | `fb6a1fd` | Codex | ProviderConfigModal guide/fields/callback/actions/overlay 无状态展示 | TypeScript；API/model/页面 `7 passed` | 审计 FR-070-05-08-00 controller |
| FR-070-05-08-00 | 已完成 | `fb6a1fd` | `6e582f4` | Codex | 50 state、2 effect、25 actions 与 controller 闭包/输出审计 | 文档审计；运行代码零改动 | 执行 FR-070-05-08-01 controller |
| FR-070-05-08-01 | 已完成 | `6e582f4` | `4a51c03` | Codex | useIntegrationsController 整体迁移 state/effects/derived/actions，页面等名解构 | TypeScript；API/model/页面 `7 passed`；后续修正 CR | 执行 FR-070-05-08-02 换行门禁修正 |
| FR-070-05-08-02 | 已完成 | `4a51c03` | `87e1146` | Codex | controller hook 5 行 CR 尾随字符清理与门禁复验 | TypeScript；API/model/页面 `7 passed`；diff clean | 执行 FR-070-05-09 route/feature 复扫 |
| FR-070-05-09 | 已完成 | `87e1146` | `4e348dc` | Codex | IntegrationsHub 迁入 feature、route 直连 feature、legacy consumer/样式复扫 | TypeScript；API/model/页面 `7 passed`；diff/style clean | 执行 FR-070-05-10 阶段收口 |
| FR-070-05-10 | 已完成 | `4e348dc` | 本记录所在提交 | Codex | 集成中心职责/所有权/依赖/API/行数/CSS/public/门禁收口复扫 | TypeScript；API/model/页面 `7 passed`；审计 clean | 执行 FR-070-06-01 知识库详情审计 |
| FR-070-06 | 已完成 | `3660820` | 本记录所在提交 | Codex | 知识库详情 model/API/view/controller/route 渐进拆分与收口 | TypeScript；API/model/页面 `7 passed`；样式冻结 | 执行 FR-070-07-01 数据表详情审计 |
| FR-070-06-01 | 已完成 | `3660820` | `55d84f3` | Codex | 1299 行、42 state、8 effect、16 fetch、DOM/CSS/API 与最小迁移顺序审计 | TypeScript；既有全局视觉/交互 `14 passed`、3 个已知失败 | 执行 FR-070-06-02 冻结专项基线 |
| FR-070-06-02 | 已完成 | `55d84f3` | `ceb87f1` | Codex | 知识库详情 auth/API mock、桌面截图、manual/segment/settings characterization | TypeScript；知识库详情 `3 passed`；style clean | 执行 FR-070-06-03 纯 model/types |
| FR-070-06-03 | 已完成 | `ceb87f1` | `4cbb086` | Codex | knowledge types、content/strategy 常量、tab/polling/content helper 与纯测试 | TypeScript；model/页面 `6 passed`；style clean | 执行 FR-070-06-04 feature API facade |
| FR-070-06-04 | 已完成 | `4cbb086` | `af15d30` | Codex | 13 个 knowledge detail Response-preserving API facade 与页面零直接 fetch | TypeScript；API/model/页面 `7 passed`；style clean | 审计 FR-070-06-05-00 展示功能块 |
| FR-070-06-05-00 | 已完成 | `af15d30` | `3892d51` | Codex | 1243 行页面 Header/Sidebar/Documents/Settings/Segments/Modal props/DOM 边界审计 | TypeScript；API/model/页面 `7 passed`；运行代码零改动 | 执行 FR-070-06-05-01 Header/Sidebar |
| FR-070-06-05-01 | 已完成 | `3892d51` | `625287b` | Codex | KnowledgeDetailTopBar/Sidebar 无状态展示与父级 tab/selDoc callbacks | TypeScript；API/model/页面 `7 passed`；style clean | 执行 FR-070-06-05-02 Documents |
| FR-070-06-05-02 | 已完成 | `625287b` | `115ec04` | Codex | KnowledgeDocumentsView toolbar/table/empty/rows/pagination 无状态展示 | TypeScript；API/model/页面 `7 passed`；style clean | 执行 FR-070-06-05-03 Segments |
| FR-070-06-05-03 | 已完成 | `115ec04` | `bc9150d` | Codex | KnowledgeSegmentsPanel 与 KnowledgeSegmentEditModal 受控展示 | TypeScript；API/model/页面 `7 passed`；style clean | 执行 FR-070-06-05-04 Modals |
| FR-070-06-05-04 | 已完成 | `bc9150d` | `6ddbbf0` | Codex | KnowledgeManualDocumentModal/KnowledgeConfirmModal 受控展示 | TypeScript；API/model/页面 `7 passed`；style clean | 执行 FR-070-06-05-05 Settings |
| FR-070-06-05-05 | 已完成 | `6ddbbf0` | `82c4bb5` | Codex | 452 行 KnowledgeSettingsView 与 process/reindex typed controlled props | TypeScript；API/model/页面 `7 passed`；style clean | 审计 FR-070-06-06-00 controller |
| FR-070-06-06-00 | 已完成 | `82c4bb5` | `dc50d48` | Codex | 685 行 page、42 state、8 effect、2 ref、3 callback、19 actions/controller 闭包审计 | TypeScript；API/model/页面 `7 passed`；运行代码零改动 | 执行 FR-070-06-06-01 controller |
| FR-070-06-06-01 | 已完成 | `dc50d48` | `643ef10` | Codex | 618 行 useKnowledgeDetailController 整体迁移、252 行 page 等名组合 | TypeScript；API/model/页面 `7 passed`；page 零 state/effect/fetch；style clean | 执行 FR-070-06-07 route/feature 复扫 |
| FR-070-06-07 | 已完成 | `643ef10` | `66a2d4d` | Codex | 248 行 KnowledgeDetailPageView feature 归属、14 行 route adapter | TypeScript；API/model/页面 `7 passed`；ownership/style clean | 执行 FR-070-06-08 阶段收口 |
| FR-070-06-08 | 已完成 | `66a2d4d` | 本记录所在提交 | Codex | 知识库职责/所有权/依赖/API/行数/CSS/public/门禁收口复扫 | TypeScript；API/model/页面 `7 passed`；审计 clean | 执行 FR-070-07-01 数据表详情审计 |
| FR-070-07 | 已完成 | `d828798` | 本记录所在提交 | Codex | 数据表详情 model/API/view/controller/route 渐进拆分与收口 | TypeScript；API/model/页面 `7 passed`；样式冻结 | 执行 FR-070-08-01 工作流节点面板审计 |
| FR-070-07-01 | 已完成 | `d828798` | 本记录所在提交 | Codex | 1495 行、page 41 state/2 effect/2 memo/1 ref、内嵌编辑器/API/DOM/CSS 审计 | TypeScript；既有全局视觉/交互 `14 passed`、3 个已知失败 | 执行 FR-070-07-02 冻结专项基线 |
| FR-070-07-02 | 已完成 | `692330e` | 本记录所在提交 | Codex | 稳定 table/rows API mock、桌面截图、查找与 draft-row 请求契约 | TypeScript；table detail `2 passed`；style clean | 执行 FR-070-07-03 纯 model/types |
| FR-070-07-03 | 已完成 | `0078a8b` | 本记录所在提交 | Codex | table detail types/constants/value/filter/sort/blank-row 纯 model | TypeScript；model/页面 `6 passed`；style clean | 执行 FR-070-07-04 feature API facade |
| FR-070-07-04 | 已完成 | `6972686` | 本记录所在提交 | Codex | 12 个 transport-identity-preserving table detail API facade 出口 | TypeScript；API/model/页面 `7 passed`；style clean | 执行 FR-070-07-05-00 cell editor 归属审计 |
| FR-070-07-05-00 | 已完成 | `aaef266` | 本记录所在提交 | Codex | 四个内嵌 cell editor/display 的 props/state/effect/API/DOM 迁移边界审计 | TypeScript；API/model/页面 `7 passed`；运行代码零改动 | 执行 FR-070-07-05-01 cell editors 归属迁移 |
| FR-070-07-05-01 | 已完成 | `e9d8a26` | 本记录所在提交 | Codex | 四个 cell editor/display 原段迁入 feature components | TypeScript；API/model/页面 `7 passed`；style clean | 审计 FR-070-07-05-02 header/toolbar/grid 展示块 |
| FR-070-07-05-01A | 已完成 | `171db86` | 本记录所在提交 | Codex | 清理 cell components 单一 EOF 空行告警 | TypeScript；页面 `2 passed`；diff clean | 审计 FR-070-07-05-02 header/toolbar/grid 展示块 |
| FR-070-07-05-02-00 | 已完成 | `791b021` | 本记录所在提交 | Codex | header/options/grid/action/drawer/picker/dialog DOM 与 props 边界审计 | TypeScript；既有专项门禁保持；运行代码零改动 | 执行 FR-070-07-05-02-01 toolbar |
| FR-070-07-05-02-01 | 已完成 | `918eb58` | 本记录所在提交 | Codex | 受控 TableDetailToolbar + filter panel 功能块 | TypeScript；API/model/页面 `7 passed`；style clean | 执行 FR-070-07-05-02-02 header |
| FR-070-07-05-02-02 | 已完成 | `37d88d5` | 本记录所在提交 | Codex | 受控 TableDetailHeader（CSV + column picker/composer） | TypeScript；API/model/页面 `7 passed`；style clean | 执行 FR-070-07-05-02-03 grid/action bar |
| FR-070-07-05-02-03 | 已完成 | `64ef27f` | 本记录所在提交 | Codex | 受控 TableDetailGrid + ActionBar 功能块 | TypeScript；API/model/页面 `7 passed`；style clean | 执行 FR-070-07-05-02-04 column/row drawers |
| FR-070-07-05-02-04 | 已完成 | `64ef27f` | `9f4a20e` | Codex | 受控 TableColumnConfigDrawer + TableRowDrawer | TypeScript；API/model/页面 `7 passed`；style clean | 执行 FR-070-07-05-02-05 enrichment drawer |
| FR-070-07-05-02-05 | 已完成 | `9f4a20e` | `6cd1339` | Codex | 受控 TableEnrichmentDrawer + enrichmentOptions + EnrichmentOption type | TypeScript；API/model/页面 `7 passed`；style clean | 执行 FR-070-07-05-02-06 dialog |
| FR-070-07-05-02-06 | 已完成 | `6cd1339` | `3dcf4bc` | Codex | 受控 TableDetailDialog overlay + 页面零 lucide-react import | TypeScript；API/model/页面 `7 passed`；style clean | 审计 FR-070-07-06-00 controller |
| FR-070-07-06-00 | 已完成 | `87f2537` | 本记录所在提交 | Codex | 42 state/2 effect/2 memo/29 actions/死状态审计 | 文档审计；运行代码零改动 | 执行 FR-070-07-06-01 controller |
| FR-070-07-06-01 | 已完成 | `beabf44` | `52bd30b` | Codex | 660 行 useTableDetailController、157 行 page 组合 | TypeScript；API/model/页面 `7 passed`；page 零 state/effect/fetch | 执行 FR-070-07-07 route/feature |
| FR-070-07-07 | 已完成 | `52bd30b` | `dd3f6b7` | Codex | 151 行 TableDetailPageView feature 归属、11 行 route adapter | TypeScript；API/model/页面 `7 passed`；ownership clean | 执行 FR-070-07-08 阶段收口 |
| FR-070-07-08 | 已完成 | `dd3f6b7` | 本记录所在提交 | Codex | 数据表职责/所有权/依赖/API/行数/CSS/public/门禁收口复扫 | TypeScript；API/model/页面 `7 passed`；审计 clean | 执行 FR-070-08-01 工作流节点面板审计 |
| FR-070-08 | 已完成 | `a4fa67c` | 本记录所在提交 | Codex | 工作流节点面板 model/API/components/controller/route 渐进拆分与收口 | TypeScript；style clean | 执行 FR-070-09-01 工作流编辑器核心审计 |
| FR-070-08-01 | 已完成 | `a4fa67c` | 本记录所在提交 | Codex | 1651 行、7 state/6 effect/16 子组件、API/DOM/CSS 审计 | 文档审计；运行代码零改动 | 执行 FR-070-08-02 纯工具与类型 |
| FR-070-08-02 | 已完成 | `5a53173` | `8f73376` | Codex | 11 纯函数、4 类型、AVAILABLE_TOOLS 常量迁入 features/workflows | TypeScript；1651→1474 行；style clean | 执行 FR-070-08-03 API hooks |
| FR-070-08-03 | 已完成 | `08e0212` | `369f9cb` | Codex | useLlmModels/useIntegrationTools hooks 迁入 features/workflows/hooks | TypeScript；1474→1406 行；style clean | 执行 FR-070-08-04 VarInput |
| FR-070-08-04 | 已完成 | `369f9cb` | `a0491c0` | Codex | VarInput 245 行迁入 features/workflows/components | TypeScript；1406→1020 行；style clean | 执行 FR-070-08-05 集成组件 |
| FR-070-08-05 | 已完成 | `a0491c0` | `6eccfc6` | Codex | IntegrationStringList/PayloadEditor/ToolSelector 151 行迁入 features/workflows/components | TypeScript；style clean | 执行 FR-070-08-06 字段渲染组件 |
| FR-070-08-06 | 已完成 | `6eccfc6` | `b4a9822` | Codex | ConfigField/ToolSelector/MessagesInput 等 10 组件 645 行迁入 node-panel-fields.tsx，node-panel.tsx 1651→373 行 | TypeScript；style clean | 执行 FR-070-08-07 controller hooks |
| FR-070-08-07 | 已完成 | `b4a9822` | `38d35d8` | Codex | useNodePanelController 161 行：3 state/3 effect/2 ref/12 derived/7 actions | TypeScript；style clean | 执行 FR-070-08-08 视图简化 |
| FR-070-08-08 | 已完成 | `38d35d8` | `288d7e5` | Codex | NodePanel 373→271 行使用 controller，去除内联 state/effect/ref | TypeScript；style clean | 执行 FR-070-08-09 feature 归属 |
| FR-070-08-09 | 已完成 | `288d7e5` | `4884381` | Codex | NodePanel 迁入 features/workflows/components，compat re-export | TypeScript；style clean | 执行 FR-070-08-10 消费者迁移 |
| FR-070-08-10 | 已完成 | `4884381` | `08038bc` | Codex | workflow-right-panel 直连 feature import，删除 compat stub | TypeScript；style clean | 执行 FR-070-08-11 阶段收口 |
| FR-070-08-11 | 已完成 | `08038bc` | 本记录所在提交 | Codex | 节点面板职责/所有权/依赖/API/行数/CSS/public/门禁收口复扫 | 文档审计；8 feature files 1747 行；style clean | 执行 FR-070-09-01 工作流编辑器核心审计 |
| FR-070-09 | 已完成 | `45c2b8a` | 本记录所在提交 | Codex | 工作流编辑器核心 model/hooks/components 渐进拆分与收口 | TypeScript；style clean | 执行 FR-080 收尾治理 |
| FR-070-09-01 | 已完成 | `45c2b8a` | 本记录所在提交 | Codex | 15 组件 4482 行、canvas-toolbar 6 state/3 effect、floating-palette 4 state/2 effect、publish-dialog 386 行、run-dialog 351 行审计 | 文档审计；运行代码零改动 | 执行 FR-070-09-02 常量与类型提取 |
| FR-070-09-02 | 已完成 | `45c2b8a` | `28ee599` | Codex | 常量/类型迁入 canvas-editor.ts model（CANVAS/FLOATING_LABELS、IntegrationPaletteTool、UploadedRunFile、formatFileSize） | TypeScript；style clean | 执行 FR-070-09-03 canvas toolbar controller |
| FR-070-09-03 | 已完成 | `28ee599` | `85cc6ba` | Codex | useCanvasToolbarController 166 行：6 state/3 effect/2 memo/6 actions，canvas-toolbar 379→229 行 | TypeScript；style clean | 执行 FR-070-09-04 floating palette controller |
| FR-070-09-04 | 已完成 | `85cc6ba` | `a210cd6` | Codex | useFloatingPaletteController 132 行：4 state/2 effect/filter/sort/actions，floating-palette 252→120 行 | TypeScript；style clean | 执行 FR-070-09-05 feature 归属 |
| FR-070-09-05 | 已完成 | `a210cd6` | `3f862dc` | Codex | 4 组件迁入 features/workflows/components，compat re-exports | TypeScript；style clean | 执行 FR-070-09-06 消费者迁移 |
| FR-070-09-06 | 已完成 | `3f862dc` | `effd83c` | Codex | page.tsx 直连 feature imports，删除 4 个 compat stubs | TypeScript；style clean | 执行 FR-070-09-07 阶段收口 |
| FR-070-09-07 | 已完成 | `effd83c` | 本记录所在提交 | Codex | 编辑器核心职责/所有权/依赖/API/行数/CSS/public/门禁收口复扫 | 文档审计；7 feature files 1491 行；style clean | 执行 FR-080 收尾治理 |
| FR-ROUTE-01 | 已完成 | `6fc22f0` | 本记录所在提交 | Codex | `/chat/new` 主工作台子路由与登录默认落点 | TypeScript；auth path `4 passed`；完整视觉/交互 `17 passed` | 登录默认落点已完成 |
| FR-080 | 已完成 | `83f91aa` | 本记录所在提交 | Codex | 清理 compat 导出、架构文档更新、循环依赖检查、类型/样式冻结全量验证 | TypeScript；style clean；120 feature files 8437 行 | 重构完成 |

## 2026-08-20 FR-070-05-01 集成中心审计

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`f1a11ed`。
- 结果提交：本记录所在提交。
- 目标：冻结集成中心职责、状态/副作用、API、DOM/CSS/public 耦合、测试缺口与后续最小迁移顺序；本步骤不修改运行代码。
- 路由边界：`frontend/app/integrations/page.tsx` 仅从 `qianzhi_workspace_id` hydration `workspaceId`，组合 `IntegrationsHub` 与 `ToastContainer`；不得改变 LocalStorage key、effect 时机或根 Fragment 顺序。
- 主组件事实：`frontend/components/workspace/integrations-hub.tsx` 1521 行；`IntegrationsHub` 持有 51 组 state、2 个 effect、29 个 load/refresh/open/handle 闭包；`IntegrationBrandIcon` 另持有单一图片失败开关。
- 副作用冻结：首个 effect 依赖 `category/catalogReload/query/workspaceId`，并行请求 catalog/installations/provider configs/setup status/connections/action bindings，以 `active` 标志抑制卸载后写入；第二个 mount effect 解析 OAuth query、生成既有反馈并调用 `history.replaceState` 清理查询参数。
- API 边界：当前从 `lib/integrations.ts` 直接导入 catalog、安装/启停/卸载、升级/回滚/发布记录、provider config、OAuth、connection、action binding、acceptance、Outlook reconciliation 与 Gmail mailbox 请求；迁移时必须保留所有 path/query/body/header、Promise 并发、刷新次数和错误文案。
- 展示边界：主页面包含顶部返回/一级 tab、插件市场/我的插件、Skill/MCP 管理、Catalog 详情、provider config、Connection/actions/acceptance、Gmail mailbox、升级/回滚与发布记录；CSS 全由 `frontend/app/integrations/page.css` 的既有选择器驱动，禁止增加 wrapper 或更改直接子级、className、role、ARIA、事件冒泡和可见文案。
- 样式与资源冻结基线：`frontend/app/integrations/page.css` blob `a0d4b73243a4179a54098c52b042d0cfb8fce1cd`；`frontend/public` tree 清单哈希 `b2b13b8453d989bbbb13cf24dd6db13dc176e3b0`。后续步骤不得修改 CSS 或 public。
- 测试缺口：当前没有集成中心专项 Playwright；FR-070-05-02 必须先新增稳定 workspace/auth/integrations mocks、桌面截图以及 tab/search/filter/install/config/connection/upgrade/rollback 基本交互门禁。
- 最小迁移顺序：05-02 冻结基线；05-03 纯 model/types；05-04 integrations feature API 门面；05-05 Header/Tab/Catalog 展示；05-06 Mine/Installation/Release 展示；05-07 Provider/Connection/Mailbox 展示；05-08-00 controller 审计；05-08-01 单一 controller 整体搬运；05-09 route/feature 所有权复扫；05-10 阶段收口。
- 明确禁止：修改 CSS/public、修复既有 OAuth/错误/并发行为、改变 DOM/文案、重写底层 transport、合并多个迁移步骤或纳入其他工作区修改。
- 门禁证据：TypeScript 通过；完整视觉/交互 17 项中 14 passed，3 项为基线提交前已存在的已知失败（workspace shell 12 像素差异；会话/工作流删除弹窗旧标题/确认定位器不再匹配当前已合入 UI）；本步骤生产代码零改动，未将既有失败归因于审计。
- 样式冻结门禁：相对 `f1a11ed` 无 frontend 生产差异，CSS/public 检查无输出；`git diff --check` 通过。
- 回滚方式：本步骤仅文档，可 `git revert <FR-070-05-01 结果提交>`。
- 下一步唯一入口：FR-070-05-02，只新增集成中心 mock、桌面截图和关键交互/API characterization；禁止修改生产 TS/TSX、CSS/public。
## 2026-08-20 FR-070-05-02 集成中心冻结基线

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`ea02993`。
- 结果提交：本记录所在提交。
- 实际修改：只新增 `frontend/e2e/integrations-baseline.spec.ts` 及其 Windows Chromium 截图；未修改任何生产 TS/TSX、CSS 或 public 资源。
- 冻结范围：workspace/auth 与六类首屏 integrations 请求 mock；市场桌面视觉；搜索 query、分类 category、插件详情打开/关闭；安装 `POST /integrations/installations` 的 `{ pluginId }` payload；安装后“我的”页可见性。
- TypeScript：`pnpm --dir frontend type-check` 通过。
- 定向/视觉：`E2E_BROWSER_PATH=...chrome.exe pnpm --dir frontend exec playwright test e2e/integrations-baseline.spec.ts --workers=1`，`3 passed`；快照非更新模式复验通过。
- 既有全量门禁：沿用 FR-070-05-01 已记录的 14 passed / 3 个任务开始前已知失败；本步骤未修改对应生产页面或既有测试/快照。
- 样式冻结：相对 `ea02993`，生产 CSS/public 无差异；新增截图仅位于 Playwright 测试快照目录；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-02 结果提交>`。
- 下一步唯一入口：FR-070-05-03，只提取集成中心纯 model/types 并补单元测试；禁止修改 DOM、文案、CSS/public 或请求行为。
## 2026-08-20 FR-070-05-03 集成中心纯 model/types

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`07ed54d`。
- 结果提交：本记录所在提交。
- 实际修改：新增 `frontend/features/integrations/model/integrations.ts`，迁移一级/二级 tab 与筛选类型、既有 labels/provider actions、发布操作状态派生和“我的插件”筛选；原组件改为等价 import/call。
- 等价约束：DOM、className、文案、事件、请求、副作用均未变；发布操作仍以严格大于 5 分钟判 stale，默认时间源仍为 `Date.now()`；筛选仍保留原有 truthy `activeConnectionCount` fallback 语义。
- TypeScript：`pnpm --dir frontend type-check` 通过。
- 定向/视觉：纯 model `3 passed`；集成中心页面基线 `3 passed`，合计 `6 passed`，截图非更新模式通过。
- 样式冻结：相对 `07ed54d` 无 CSS/public 变更；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-03 结果提交>`。
- 下一步唯一入口：FR-070-05-04，将 `lib/integrations.ts` 的现有调用经 feature API 门面等价转发；禁止修改 transport/path/query/body/时序、DOM 或样式。
## 2026-08-20 FR-070-05-04 集成中心 feature API 门面

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`4b38d95`。
- 结果提交：本记录所在提交。
- 实际修改：新增 `frontend/features/integrations/api/integrations.ts`，以直接 alias 形式导出主组件使用的 30 个请求函数及相关 DTO；`IntegrationsHub` 只切换 import source。
- 契约冻结：feature 函数与 `lib/integrations.ts` 导出逐项 identity 相等，没有新增 wrapper，因此 transport、path/query/body/header、异常与 Promise 行为原样保留。
- TypeScript：`pnpm --dir frontend type-check` 通过。
- 定向/视觉：API identity `1 passed`、纯 model `3 passed`、页面基线 `3 passed`，合计 `7 passed`。
- 样式冻结：相对 `4b38d95` 无 CSS/public 变更；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-04 结果提交>`。
- 下一步唯一入口：FR-070-05-05，只拆 Header/一级 tab/插件 subnav/catalog 无状态展示；必须原样保留节点顺序、className、role/ARIA、文案和事件。
## 2026-08-20 FR-070-05-05-01 集成中心 Header 展示边界

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`ad18699`。
- 结果提交：本记录所在提交。
- 实际修改：新增 `IntegrationsHeader`，原样迁移 breadcrumb、一级 tab 和 context；父组件只传 `primaryTab` 与原 setter。
- DOM 冻结：未增加 wrapper；根仍为 `.integrationsTopbar`，节点顺序、Link href、className、role/ARIA、文案、icon size 与 click 语义不变。
- 门禁：TypeScript 通过；API/model/页面合计 `7 passed`；市场截图非更新模式零差异。
- 样式冻结：相对 `ad18699` 无 CSS/public 变更；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-05-01 结果提交>`。
- 下一步唯一入口：FR-070-05-05-02，只拆插件 subnav（view tabs/meta/search/category）无状态展示。
## 2026-08-20 FR-070-05-05-02 集成中心插件 subnav 展示边界

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`ee277d9`。
- 结果提交：本记录所在提交。
- 实际修改：新增 `PluginSubnav`，迁移市场/我的 tab、meta、受控搜索和分类 select；父组件显式传入原 state/setter callbacks。
- 行为冻结：切换“我的”仍按原顺序清空 market query、category 后切 view；搜索仍按当前 view 写入对应 state；所有节点顺序、className、role/ARIA、文案和 icon size 不变。
- 门禁：TypeScript 通过；API/model/页面合计 `7 passed`；市场截图零差异。
- 样式冻结：相对 `ee277d9` 无 CSS/public 变更；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-05-02 结果提交>`。
- 下一步唯一入口：FR-070-05-05-03，只拆 Catalog title/loading/error/empty/grid 展示。
## 2026-08-20 FR-070-05-05-03 集成中心 Catalog 展示边界

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`6873e75`。
- 结果提交：本记录所在提交。
- 实际修改：新增 `PluginCatalog` 与 `IntegrationBrandIcon`，迁移 title、error/retry、loading、empty、grid/card 和图标失败回退；父组件只传 catalog 状态、installation map 与 callbacks。
- 行为冻结：卡片 click 与 Enter/Space 打开详情、Space preventDefault、重试 reload 自增、状态/icon/文案及外部 logo URL 原样保留；未增加 DOM wrapper。
- 门禁：TypeScript 通过；API/model/页面合计 `7 passed`；市场截图零差异。
- 样式冻结：相对 `6873e75` 无 CSS/public 变更；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-05-03 结果提交>`。
- 下一步唯一入口：FR-070-05-06，按子步骤拆 Mine header/filter/empty、Installation rows、Release 展示。
## 2026-08-20 FR-070-05-06-01 集成中心 Mine Header 展示边界

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`c6489e8`。
- 结果提交：本记录所在提交。
- 实际修改：新增 `PluginMineHeader`，迁移“我的插件”标题、三项统计和四个受控筛选 tab；父组件传入原派生计数、state 与 setter。
- DOM/行为冻结：Fragment 不产生 wrapper；原两个直接子节点、className、role/ARIA、文案、icon size 与筛选值不变。
- 门禁：TypeScript 通过；首轮 API/model/交互 `6 passed`，市场截图发生一次外部图标/开发渲染瞬态 1120 像素差异；未更新快照，立即以相同代码单独复验 `1 passed`。本步骤组件只在未显示的 Mine 分支，市场 DOM 未变化。
- 样式冻结：相对 `c6489e8` 无 CSS/public 变更；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-06-01 结果提交>`。
- 下一步唯一入口：FR-070-05-06-02，只拆 Mine feedback/empty/installation list rows，发布记录另列子步骤。
## 2026-08-20 FR-070-05-06-02-01 集成中心 Mine notices/空态

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`e34a6b8`。
- 结果提交：本记录所在提交。
- 实际修改：新增 `PluginMineNotices`、`PluginMineEmpty`、`PluginMineNoMatches`，原样迁移三类反馈与两个空态；父组件只传原字符串和浏览市场 callback。
- 视觉门禁稳定化：市场快照两次首次运行均在 Simple Icons 外部图片未完成时产生同一 1120 像素瞬态差异；未更新快照，只在既有基线截图前等待 `.marketplaceGrid img` 的 `complete && naturalWidth > 0`，随后完整专项 `7 passed`。
- DOM/行为冻结：Fragment 不产生 wrapper；className、role/status、heading、文案、icon size 和浏览市场 callback 不变。
- TypeScript：`pnpm --dir frontend type-check` 通过。
- 样式冻结：相对 `e34a6b8` 无 CSS/public 变更；测试快照未改；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-06-02-01 结果提交>`。
- 下一步唯一入口：FR-070-05-06-02-02，只拆 installation row 基础信息与 lifecycle actions；发布记录和连接区继续保持父组件所有权。
## 2026-08-20 FR-070-05-06-02-00 Installation row 闭包审计

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`1da7a85`。
- 结果提交：本记录所在提交。
- 目标：在移动 150+ 行 installation row 前冻结派生值、callbacks 与三块高风险后代；本步骤不修改运行代码。
- 行级输入：`installation/plugin/pending/configured/runtimeReady/nativeProvider/activeConnectionCount/reauthConnectionCount`；这些值继续由父 controller 状态和既有 map 派生，展示组件不得重新请求或持有副本。
- 基础/生命周期 callbacks：`openPluginSetup`、`handleOpenUpgrade`、`handleOpenRollback`、`handleToggleReleaseOperations`、`handleInstallationEnabled`、`handleUninstall`；必须保持 async void 包装、disabled 条件、按钮顺序与文案。
- 发布记录闭包：expanded/loading IDs、records map、`refreshReleaseOperations`、status/error presentation；作为 06-02-02-02 独立无状态后代，不并入 row summary。
- 连接闭包：五类 OAuth pending/actions、workspace connect/acceptance、expanded provider、`renderProviderConnections`；留到 FR-070-05-07，06-02-02-01 先以原 JSX slot/children 保持父级所有权。
- DOM 冻结：`.marketplaceInstallation` 仍直接包含 icon/copy/status/actions/release/connections，禁止为了组件化新增包裹层。
- 门禁：本步骤运行代码零改动；复用当前 TypeScript 与专项 `7 passed`；CSS/public 零变更。
- 回滚方式：本步骤仅文档，可 `git revert <FR-070-05-06-02-00 结果提交>`。
- 下一步唯一入口：FR-070-05-06-02-02-01，以无 wrapper row component/slots 搬运 icon/copy/status/lifecycle，发布记录与连接 JSX 作为 ReactNode 保持原顺序。
## 2026-08-20 FR-070-05-06-02-02-01 Installation summary/lifecycle

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`fae3a95`。
- 结果提交：本记录所在提交。
- 实际修改：新增 `PluginInstallationSummary` Fragment，迁移 icon、copy/checklist/version/signature、status 和 lifecycle actions；父组件显式传入原派生值与 callback wrappers。
- DOM 冻结：Fragment 不生成 wrapper；`.marketplaceInstallation` 的 icon/copy/status/actions/release/connections 直接子级顺序不变，className、ARIA、文案和 icon size 不变。
- 行为冻结：配置、升级、回滚、发布记录、启停、卸载按钮顺序、disabled 和原 `void`/Promise callback 边界保持一致；发布记录与连接 JSX 未移动。
- TypeScript：`pnpm --dir frontend type-check` 通过。
- 定向/视觉：API/model/页面合计 `7 passed`，截图非更新模式通过。
- 样式冻结：相对 `fae3a95` 无 CSS/public 变更；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-06-02-02-01 结果提交>`。
- 下一步唯一入口：FR-070-05-06-02-02-02，只提取 ReleaseOperations 展示，records/loading/refresh 继续由父组件注入。
## 2026-08-20 FR-070-05-06-02-02-02 Release operations 展示

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`8bdd7a5`。
- 结果提交：本记录所在提交。
- 实际修改：新增 `PluginReleaseOperations`，迁移 header/refresh、loading/empty/list、status/error/stale 文案；父组件继续持有 expanded/loading IDs、records map 与 refresh action。
- DOM/行为冻结：section 仍是 `.marketplaceInstallation` 中原位置的直接子级；ARIA live/label、按钮 disabled、日期 locale、错误 fallback 与 5 分钟 stale 判定不变。
- TypeScript：`pnpm --dir frontend type-check` 通过。
- 定向/视觉：API/model/页面合计 `7 passed`，截图非更新模式通过。
- 样式冻结：相对 `8bdd7a5` 无 CSS/public 变更；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-06-02-02-02 结果提交>`。
- 下一步唯一入口：FR-070-05-07，先审计 Provider/Connection/Mailbox 的 props/闭包，再按 connection summary、inline rows、mailbox、provider config 分小步迁移。
## 2026-08-21 FR-070-05-07-00 Provider/Connection/Mailbox 审计

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`4dd2550`。
- 结果提交：本记录所在提交。
- 当前事实：主组件 1196 行；该域持有 provider config 4 组、connection/acceptance/reconciliation 9 组、mailbox 7 组状态，并依赖 OAuth/workspace connect、binding、refresh/acceptance/disconnect、Outlook reconciliation、Gmail list/detail actions。
- 展示迁移顺序：07-01 installation connection summary/authorize/toggle；07-02 inline connection rows/action bindings/acceptance/reconciliation；07-03 Gmail mailbox drawer；07-04 provider config modal。每步只搬 JSX，状态与动作继续由父级注入。
- 事件冻结：OAuth pending/文案、expanded provider toggle、action checkbox disabled/approval、disconnect/refresh/acceptance、mailbox backdrop/stopPropagation/form submit、provider modal submit/overlay 均不得改变。
- DOM 冻结：connection summary/inline rows 继续处于 `.marketplaceInstallationConnections`；mailbox 与 provider modal 保持 shell 的直接后代及现有 role/ARIA。
- 明确禁止：在展示步骤移动 state/API、重写 `renderProviderConnections` 的派生语义、合并 mailbox/provider modal，或修改 CSS/public。
- 门禁：本步骤运行代码零改动；执行当前 TypeScript、专项视觉/交互与 CSS/public 冻结。
- 回滚方式：本步骤仅文档，可 `git revert <FR-070-05-07-00 结果提交>`。
- 下一步唯一入口：FR-070-05-07-01，只提取 installation connection summary 与 authorize/toggle actions；inline rows仍由父 render slot 注入。
## 2026-08-21 FR-070-05-07-01 Connection summary 展示

- 状态：已完成。
- 基线提交：`97be14a`；结果提交：本记录所在提交。
- 实际修改：新增 `PluginConnectionSummary`，迁移 summary、五类 OAuth、workspace connect 与 expanded toggle；父级注入原派生值、pending flags、callbacks 和 inline rows children。
- DOM/行为冻结：root/summary/actions/children 层级、按钮顺序、条件、disabled、文案、ChevronDown class/size 与 expanded 语义不变；children 不新增 wrapper。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；截图非更新模式通过。
- 样式冻结：相对 `97be14a` 无 CSS/public 变更；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-07-01 结果提交>`。
- 下一步唯一入口：FR-070-05-07-02，提取 inline connection rows/actions/acceptance/reconciliation；所有状态与 callbacks 由父级注入。
## 2026-08-21 FR-070-05-07-02 Inline connection rows 展示

- 状态：已完成。
- 基线提交：`39673a7`；结果提交：本记录所在提交。
- 实际修改：新增 `PluginConnectionRows`，整体迁移 provider rows、identity/status、action binding、commands、acceptance report 与 Outlook reconciliation；删除父级 render helper。
- 所有权冻结：connections/bindings、pending IDs、feedback/reports/executions maps 与全部 API actions 仍由父组件持有并注入；父级 binding map 因 toggle handler 继续保留。
- DOM/行为冻结：empty/row 直接子级、checkbox checked/disabled、命令顺序、审批与核销文案/日期/disabled 语义不变。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；截图通过；相对 `39673a7` 无 CSS/public 变更；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-07-02 结果提交>`。
- 下一步唯一入口：FR-070-05-07-03，只提取 Gmail mailbox drawer 展示与表单事件；mailbox state/load actions 继续由父级注入。
## 2026-08-21 FR-070-05-07-03 Gmail mailbox drawer

- 状态：已完成。
- 基线提交：`2f7d42f`；结果提交：本记录所在提交。
- 实际修改：新增 `GmailMailboxDrawer`，迁移 overlay/dialog、查询表单、反馈、邮件列表与正文 pane；父组件注入全部 mailbox state 与 load/close/select callbacks。
- DOM/事件冻结：backdrop mouse down close、dialog stopPropagation、form submit preventDefault 所有权、close button、受控 query、aria-pressed 和 loading/error/empty/detail 条件不变。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；截图通过；相对 `2f7d42f` 无 CSS/public 变更；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-07-03 结果提交>`。
- 下一步唯一入口：FR-070-05-07-04，只提取 provider config modal；provider form state/save action 继续由父级注入。
## 2026-08-21 FR-070-05-07-04 Provider config modal

- 状态：已完成。
- 基线提交：`7f84597`；结果提交：本记录所在提交。
- 实际修改：新增 `ProviderConfigModal`，迁移 header/guide/callback hints、credential fields、authorization mode、runtime notice、error/actions/overlay；父组件注入 form state、credential setter、close 与 submit。
- DOM/行为冻结：modal/form 直接层级、overlay mouse down、form stopPropagation/submit、字段 autocomplete/type/required/placeholder、callback URL、disabled 和文案不变。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；截图通过；相对 `7f84597` 无 CSS/public 变更；`git diff --check` 通过。
- 回滚方式：`git revert <FR-070-05-07-04 结果提交>`。
- 下一步唯一入口：FR-070-05-08-00，只审计剩余 state/effects/actions 与单一 controller 输入输出，不先移动运行代码。
## 2026-08-21 FR-070-05-08-00 Integrations controller 审计

- 状态：已完成。
- 基线提交：`fb6a1fd`；结果提交：本记录所在提交。
- 当前事实：主组件 1047 行，持有 50 组 state、2 个 effect、25 个 refresh/load/open/handle actions；首 effect 依赖 query/category/catalogReload/workspaceId 并带 active guard，OAuth effect 仅 mount 并 replaceState。
- 整体迁移结论：所有 state、两个 effects、四类 maps/filtered derived values 与 25 个 actions 必须作为单一 `useIntegrationsController(workspaceId)` 整体搬运；禁止按 API 域拆多个 hook，以免改变闭包、刷新次数和 pending 排他。
- controller 输出：页面组合所需 state/setters、catalog/installations/config/setup/connections/bindings maps、filtered installations、preview/modal/mailbox state，以及当前 callbacks；`servers/setServers` 可留 view adapter，因为仅服务 custom MCP 子页且无 integrations API。
- effect/事件冻结：并行 Promise.all 顺序与 active guard、OAuth query 解析/replaceState、mailbox 默认 query closure、upgrade/rollback preview confirmation、setup refresh fallback 均原样复制。
- 适配器约束：主组件只调用 hook 并组合现有 feature components/尚未拆的 upgrade/detail/custom views；不得借 controller 步骤修改 JSX、文案、CSS/public 或错误处理。
- 门禁：文档审计，运行代码零改动；当前 TypeScript、专项 `7 passed` 与样式冻结证据有效。
- 下一步唯一入口：FR-070-05-08-01，新增单一 `useIntegrationsController` 并整体搬运 state/effects/derived/actions；页面只解构，不分批提交闭包。
## 2026-08-21 FR-070-05-08-01 Integrations controller 整体迁移

- 状态：已完成。
- 基线提交：`6e582f4`；结果提交：本记录所在提交。
- 实际修改：新增 820 行 `useIntegrationsController`，机械迁移 50 state、2 effects、所有 derived maps/filter 与 25 actions；`IntegrationsHub` 以 134 个等名符号解构组合原 JSX，降至 571 行。
- 闭包冻结：controller 正文逐段复用原代码；Promise.all/active guard、OAuth replaceState、refresh/setup fallbacks、preview confirmation、connection/mailbox actions 和错误文案未改。
- 迁移纠错：首次脚本因 import 后使用旧偏移、第二次因主 return 未锚定而失败；两次均未提交，最终从 HEAD 精确恢复组件并以严格行首主 return 重做，随后统一为仓库 LF。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`，截图非更新模式通过；`git diff --check` 通过。
- 样式冻结：相对 `6e582f4` 无 CSS/public 变更。
- 回滚方式：`git revert <FR-070-05-08-01 结果提交>`。
- 下一步唯一入口：FR-070-05-09，复扫 route/feature 所有权、残留 app-local/legacy imports 与可继续下沉的纯展示；不得在复扫步骤修改行为或样式。
## 2026-08-21 FR-070-05-08-02 Controller hook 换行门禁修正

- 状态：已完成。
- 基线提交：`4a51c03`；结果提交：本记录所在提交。
- 原因：08-01 的 shell 命令未启用 fail-fast，`git diff --check` 报告 hook 中 5 行 CR 尾随字符后仍继续提交；逻辑、类型与视觉测试当时均通过，但 diff 门禁不完整。
- 修正：只将 `use-integrations-controller.ts` 的残留 CR 统一为仓库 LF；无代码 token、控制流、DOM、CSS/public 或快照变化。
- 门禁：`git diff --check` 无输出；TypeScript 通过；API/model/页面 `7 passed`；CSS/public 冻结无输出。
- 历史处理：不改写已推送提交，以本独立修正提交保留可审计记录；后续组合命令必须先显式确认门禁结果再提交。
- 下一步唯一入口：FR-070-05-09 route/feature 所有权复扫。

## 2026-08-21 FR-070-05-09 Route/Feature 所有权复扫

- 状态：已完成。
- 基线提交：`87e1146`；结果提交：本记录所在提交。
- 所有权调整：将唯一被 `/integrations` route 消费的 `IntegrationsHub` 从 legacy `components/workspace` 路径迁入 `features/integrations/components`；route 直接导入 feature，旧路径不再存在消费者。
- 依赖复扫：view 仅组合 feature components、controller、纯 model label 与 3 个 type-only DTO；不再直接持有 integrations transport、state、effect 或 API actions。
- 兼容边界：`frontend/lib/integrations.ts` 仍是 feature API facade/model types 的 transport/DTO 来源，留待 FR-080 全局消费者扫描后再决定清理，不在本步骤改动请求契约。
- 规模证据更正：提交前记录误将清理失效 imports 前的 571 行作为最终值；收口复算确认 `IntegrationsHub` 为 513 行，`useIntegrationsController` 为 820 行。该更正不涉及运行代码。
- 门禁：TypeScript 通过；API/model/页面 `7 passed` 且视觉基线未更新；`git diff --check` 通过；相对 `87e1146` 无 CSS/public 变更。
- 回滚方式：`git revert <FR-070-05-09 结果提交>`。
- 下一步唯一入口：FR-070-05-10 集成中心阶段收口，只复扫职责、所有权、依赖、API、行数、CSS/public 与门禁证据，不修改运行代码。
## 2026-08-21 FR-070-05-10 集成中心阶段收口

- 状态：已完成。
- 基线提交：`4e348dc`；结果提交：本记录所在提交。
- 职责与所有权：`/integrations` route 仅负责 auth/workspace adapter 和 feature view 挂载；15 个 integrations feature 文件持有 API facade、纯 model、controller 和展示组件；legacy hub 路径与消费者均为零。
- 依赖/API：view 中无 `useState/useEffect/useMemo/useCallback`、fetch 或 integrations API action；仅 feature API facade 与纯 model types 继续依赖 `lib/integrations.ts` 的兼容 transport/DTO，所有 path/query/body/header/刷新时序保持冻结。
- 规模：最终 `IntegrationsHub` 513 行，controller 820 行；此前 FR-070-05-09 记录的 571 行是失效 imports 清理前计数，已在本提交更正台账。
- 样式冻结：从阶段基线 `f1a11ed` 到 `4e348dc` 无 integrations CSS/public 文件变化；本步骤运行代码零改动。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`，视觉截图未更新；legacy import、view state/effect/API、CSS/public 扫描均无违规结果。
- 回滚方式：本步骤仅台账提交；运行代码回滚以各子步骤独立提交为单位执行。
- 下一步唯一入口：FR-070-06-01 知识库详情审计；先记录职责、状态/effect/API/DOM/CSS/public、现有门禁和最小迁移顺序，不修改运行代码或样式。
## 2026-08-21 FR-070-06-01 知识库详情审计

- 状态：已完成；本步骤运行代码零改动。
- 基线提交：`3660820`；结果提交：本记录所在提交。
- 当前规模：`app/knowledge/[id]/page.tsx` 1299 行、42 个 `useState` 调用、8 个 effect、3 个 callback；同目录 `page.css` 17369 bytes，另有 documents detail、hit-testing、statistics 子路由，尚无 `features/knowledge`。
- 职责混合：知识库/文档加载与轮询、单/多文件上传、手工文档、文档删除/下载、segment 查看/编辑/启停/复制、基本设置与二次确认、embedding/rerank 模型、process rule、reindex、四个 tab 的大段 JSX 集中在单页。
- API 边界：16 处直接 `fetch` 覆盖 knowledge base、documents/upload/manual/delete、segments CRUD、embedding/rerank models、process-rule、reindex-all；后续 facade 必须冻结 URL、method、headers/body、cache、并发/轮询/刷新次数和错误文案。
- 状态/effect 风险：document polling、kbId 切换、embedding 初始化/前值 ref、settings dirty tracking 与模型/rule 加载存在闭包耦合；controller 必须整体迁移，不能在展示拆分阶段移动副作用。
- 基线缺口：当前无知识库专项 Playwright；FR-070-06-02 先建立稳定 auth/knowledge/model mocks、固定视口截图及 tab/document/settings/segment 关键交互与请求契约，禁止先改生产代码。
- 最小顺序：专项基线 → 纯 model/types → feature API facade → header/tabs 与各无状态 section → modal/detail 展示 → 单一 controller → route/feature 所有权复扫 → 阶段收口。
- 门禁：TypeScript 通过；既有全局视觉/交互 17 项为 14 passed、3 个历史已知失败（workspace shell 12 pixels；会话删除旧按钮定位；工作流删除旧标题定位），与本审计零代码改动无因果关系；CSS/public 零变更。
- 下一步唯一入口：FR-070-06-02，只新增知识库详情 mock、桌面截图与 API/交互 characterization tests；不得修改生产 TS/TSX、CSS/public。
## 2026-08-21 FR-070-06-02 知识库详情专项基线

- 状态：已完成；生产 TS/TSX、CSS/public 零改动。
- 基线提交：`55d84f3`；结果提交：本记录所在提交。
- 新增门禁：稳定 auth/workspace、knowledge base/documents/segments、embedding/rerank/process-rule mocks；固定 1440×900 桌面截图 `knowledge-detail-page.png`。
- 行为/API 契约：覆盖详情与文档表加载、手工文档 POST body、segment panel/edit PUT、settings 模型/rule 加载、名称 dirty state 与保存按钮启用。
- 迭代记录：首次运行因缺少登录 cookie 被 auth guard 导向登录页，未生成快照；补齐与应用一致的 cookie/user/workspace mock 后 `3 passed`，随后非更新模式复验仍为 `3 passed`。
- 门禁：TypeScript 通过；知识库详情专项视觉/交互 `3 passed`；`git diff --check` 通过；相对 `55d84f3` 无生产 CSS/public 变化。
- 下一步唯一入口：FR-070-06-03，只提取知识库详情纯 types/constants/derived helpers 并补纯 model 测试；禁止修改 DOM、文案、CSS/public、请求与 effect 时序。
## 2026-08-21 FR-070-06-03 知识库详情纯 Model/Types

- 状态：已完成。
- 基线提交：`ceb87f1`；结果提交：本记录所在提交。
- 实际修改：新增 feature model，机械迁移 KnowledgeBase/Document/Segment/ModelConfigItem/Tab 类型、10 种内容类型视觉 token 与 9 种分块策略说明；页面改为导入，不改变值。
- 纯 helper：只提取初始 tab 选择、pending/processing 轮询判定和未知内容类型回退 text；调用点替换为等价函数。
- 逻辑/视觉冻结：状态所有权、8 个 effect、16 个 fetch、事件、JSX/DOM/className/文案、inline style、CSS/public 均未改变。
- 门禁：TypeScript 通过；纯 model 3 项与页面视觉/交互 3 项合计 `6 passed`；`git diff --check` 通过；相对 `ceb87f1` 无生产 CSS/public 变化。
- 下一步唯一入口：FR-070-06-04，建立 knowledge detail feature API facade 并将现有 fetch 等价转发；必须保持 URL、method、headers/body、cache、Promise/刷新/错误处理和调用时序。
## 2026-08-21 FR-070-06-04 知识库详情 Feature API Facade

- 状态：已完成。
- 基线提交：`4cbb086`；结果提交：本记录所在提交。
- 实际修改：新增 13 个 Response-preserving API facade，覆盖 knowledge base/documents/upload/manual/delete、segments、process rule、reindex 与 embedding/rerank models；页面 16 个调用点等价转发后零直接 fetch。
- 契约冻结：URL、method、`no-store`、JSON Content-Type/body、FormData、CSRF header、Response.ok/json/text 分支、串并行顺序、轮询/刷新次数、setTimeout 和错误文案均保持原页面控制。
- 逻辑/视觉冻结：facade 不解析 response、不捕获错误、不改变状态；页面 state/effect/actions、JSX/DOM/className/文案、CSS/public 零变化。
- 门禁：TypeScript 通过；API 1 项、纯 model 3 项、页面视觉/交互 3 项合计 `7 passed`；页面直接 fetch 扫描为空；`git diff --check` 与样式冻结通过。
- 下一步唯一入口：FR-070-06-05-00，只审计 Header/Sidebar/Documents/Settings/Segments/Modal 的 props、callbacks、直接 DOM 层级与最小无状态拆分顺序，不修改运行代码。
## 2026-08-21 FR-070-06-05-00 知识库详情展示功能块审计

- 状态：已完成；运行代码零改动。
- 基线提交：`af15d30`；结果提交：本记录所在提交。
- 当前规模：页面 1243 行；可见区直接结构为 TopBar、MainLayout（Sidebar + ContentArea + 可选 RightPanel）以及 3 个 sibling modal，拆分不得增加 wrapper。
- 无状态边界：TopBar 仅依赖 kb；Sidebar 依赖 kbId/tab 与 documents/settings 两个 callback；Documents 依赖 search/upload/loading/docs/paging 及 upload/manual/segment/download/delete callbacks；RightPanel/segment modal 依赖 selDoc/segs 与 edit/toggle/copy callbacks；manual/confirm modal 完全由 props/callback 驱动。
- 高风险边界：Settings 约 380 行，依赖 kb、model lists、process rule、retrieval fields、dirty/reindex/result 和多组 setters/actions；只允许整体作为受控 view 迁移，禁止在展示步骤移动 effect、初始快照、自动保存、showSaveConfirm/doSaveSettings/reindexAll 闭包。
- DOM/事件冻结：`.kbDetailPage` 直接子级、`.kdMainLayout` 的 Sidebar/ContentArea/RightPanel 顺序、所有 Link href、input/select 属性、inline style、overlay click/stopPropagation、window.confirm/open/clipboard 语义保持。
- 最小顺序：05-01 TopBar+Sidebar；05-02 Documents；05-03 RightPanel+segment modal；05-04 manual+confirm modals；05-05 Settings controlled view；随后 06 controller 整体迁移。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；CSS/public 与运行代码零变更。
- 下一步唯一入口：FR-070-06-05-01，只提取 TopBar 与 Sidebar 无状态展示；父页面保留 tab/selDoc 状态和切换 callback，不改变 DOM、文案、href、className 或 icon size。
## 2026-08-21 FR-070-06-05-01 Knowledge Detail Header/Sidebar

- 状态：已完成。
- 基线提交：`3892d51`；结果提交：本记录所在提交。
- 实际修改：新增 `KnowledgeDetailTopBar` 与 `KnowledgeDetailSidebar` 两个无状态功能块；页面只传 kb/kbId/tab 与 documents/settings callbacks。
- 状态/逻辑冻结：tab、selDoc 与 setters 仍由 page 持有；documents 点击仍按原顺序 setTab 后清 selDoc，settings 仍只 setTab；两个 Link href 和 active 条件不变。
- DOM/视觉冻结：组件根直接替代原 `.kdTopBar`/`.kdSidebar`，未增加 wrapper；节点顺序、className、文案、fallback、icon 与 size 完全保留；CSS/public 零变更。
- 门禁：TypeScript 通过；API/model/页面 `7 passed` 且截图非更新模式通过；`git diff --check` 与相对 `3892d51` 样式冻结通过。
- 下一步唯一入口：FR-070-06-05-02，只提取 Documents toolbar/table/pagination 无状态展示；父页面保留 search/upload/loading/docs/paging 状态及全部 actions。
## 2026-08-21 FR-070-06-05-02 Knowledge Documents View

- 状态：已完成。
- 基线提交：`625287b`；结果提交：本记录所在提交。
- 实际修改：原样迁移 Documents toolbar/search/upload、table header/loading/empty/rows/actions 与 pagination 到 `KnowledgeDocumentsView`；页面只传受控值和 callbacks。
- 状态/逻辑冻结：docSearch/loading/filteredDocs/docPage/docTotal 及所有 setters/actions 仍在 page；previous/next callback 继续按原顺序 setDocPage 后立即 loadDocs(true)，未修正既有闭包语义。
- DOM/视觉冻结：组件根直接替代 `.kdDocPage`，内部节点顺序、Link、input 属性、inline style、empty 文案、icon size 和 action 条件不变；CSS/public 零变更。
- 门禁：TypeScript 通过；API/model/页面 `7 passed` 且截图非更新模式通过；`git diff --check` 与相对 `625287b` 样式冻结通过。
- 下一步唯一入口：FR-070-06-05-03，只提取 RightPanel 与 segment edit modal 展示；page 保留 selDoc/segs/edit state 和 view/edit/toggle/copy/save callbacks。
## 2026-08-21 FR-070-06-05-03 Knowledge Segments View

- 状态：已完成。
- 基线提交：`115ec04`；结果提交：本记录所在提交。
- 实际修改：原样迁移可选 RightPanel 的 loading/empty/segment cards 与 segment edit modal 到 `KnowledgeSegmentsPanel`、`KnowledgeSegmentEditModal`。
- 状态/逻辑冻结：selDoc/segs/segsLoading/editingSeg/editContent/editKeywords/savingSeg 和 open/close/save/toggle/copy actions 全部继续由 page 持有；dangerouslySetInnerHTML、enabled toggle 和刷新行为未改。
- DOM/视觉冻结：两个组件根直接替代原 `.kdRightPanel`/`.kdModalLarge`，MainLayout sibling 顺序、modal sibling 位置、overlay click/stopPropagation、labels、inline style、icon size 不变；CSS/public 零变更。
- 门禁：TypeScript 通过；API/model/页面 `7 passed` 且截图非更新模式通过；`git diff --check` 与相对 `115ec04` 样式冻结通过。
- 下一步唯一入口：FR-070-06-05-04，只提取 manual document modal 与 confirm modal；父级保留所有 state、reset/save/revectorize callbacks。
## 2026-08-21 FR-070-06-05-04 Knowledge Modals

- 状态：已完成。
- 基线提交：`bc9150d`；结果提交：本记录所在提交。
- 实际修改：原样迁移 manual document modal 与 success/warning/error confirm modal 到 `KnowledgeManualDocumentModal`、`KnowledgeConfirmModal`，并复用显式 modal state type。
- 状态/逻辑冻结：manual name/content/show state 与 add/reset actions、confirm state/onSecondary/onConfirm callbacks 均留在 page；父级 callback 仍先关闭 modal 再调用原 action。
- DOM/视觉冻结：组件根直接替代原两个 `.kdModal` siblings；overlay dismissal、box stopPropagation、disabled 条件、按钮顺序/文案、warning icon 与全部 inline style 不变；CSS/public 零变更。
- 迁移纠错：首次按首个 closing div 截取确认弹窗留下旧 JSX 尾段，未提交；立即按页面根尾部重建并经 TypeScript/视觉门禁确认结构正确。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；`git diff --check` 与相对 `bc9150d` 样式冻结通过。
- 下一步唯一入口：FR-070-06-05-05，只整体迁移 Settings controlled view；所有 state/effect/initial snapshot/save/reindex actions 继续由 page 通过 props 注入。
## 2026-08-21 FR-070-06-05-05 Knowledge Settings View

- 状态：已完成。
- 基线提交：`6ddbbf0`；结果提交：本记录所在提交。
- 实际修改：从 page 精确截取并整体迁移 452 行 Settings controlled JSX；补充 KnowledgeProcessRule/KnowledgeReindexResult 纯类型，组件通过明确 props 接收所有值/setters/actions。
- 状态/逻辑冻结：kb/model lists/parser/process rule/retrieval/reindex/dirty/save 状态、8 个 effects、initial snapshot、loadKb/loadProcessRule/showSaveConfirm/reindexAll 均继续由 page 持有；组件不发请求、不持有 state/effect。
- DOM/视觉冻结：`.kdSettingsPageWrapper` 根及内部全部节点、field 顺序、input/select 属性、inline style、条件和文案由原文本机械搬运；CSS/public 零变更。
- 规模：page 从约 1000 行降至 686 行；Settings view 452 行。行数变化仅来自功能块所有权迁移。
- 门禁：TypeScript 通过；API/model/页面 `7 passed` 且非更新视觉截图通过；`git diff --check` 与相对 `6ddbbf0` 样式冻结通过。
- 下一步唯一入口：FR-070-06-06-00，只审计 page 剩余 state/effects/actions 的闭包、controller 输入输出与必须整体迁移的边界；运行代码零改动。
## 2026-08-21 FR-070-06-06-00 Knowledge Controller 审计

- 状态：已完成；运行代码零改动。
- 基线提交：`82c4bb5`；结果提交：本记录所在提交。
- 当前事实：page 685 行，仍持有 42 个 useState 调用、8 个 effects、2 refs、3 callbacks、19 个 load/upload/document/segment/settings/reindex actions，以及 filteredDocs/strategy visibility 派生值。
- 整体迁移边界：除 params/searchParams 与最终 JSX 组合外，所有 state/effect/ref/derived/actions 必须作为单一 `useKnowledgeDetailController(kbId, initialTab)` 原文搬运；禁止分批迁移 effect 闭包或在迁移时重写状态结构。
- 时序冻结：loadKb/loadDocs 首载、2 秒 polling、settings tab 三请求、embedding default/prev ref 自动保存、dirty JSON 比较、upload 串行、segment save 后刷新、save settings→process rule→可选 reindex、3/5 秒延迟刷新全部保持。
- 输出边界：controller 返回所有 controlled view props、setters 和 callbacks；page 只负责 useParams/useSearchParams、loading fallback、功能块组合与原条件/sibling 顺序。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；CSS/public 与运行代码零变更。
- 下一步唯一入口：FR-070-06-06-01，新增单一 controller 并整体机械搬运 state/effects/refs/derived/actions；页面只等名解构，不改变任何逻辑、请求、DOM 或样式。
## 2026-08-21 FR-070-06-06-01 Knowledge Controller 整体迁移

- 状态：已完成。
- 基线提交：`dc50d48`；结果提交：本记录所在提交。
- 实际修改：从 page 第一个 state 到 reindexAll action 原文整体迁入 618 行 `useKnowledgeDetailController(kbId, initialTab)`；page 以 75 个实际使用的等名输出组合现有功能块，降至 252 行。
- 闭包/逻辑冻结：42 state、8 effects、2 refs、3 callbacks、所有 load/upload/document/segment/settings/reindex actions 原文搬运；只将 tab 初值改为等价 hook 参数，不重写条件、依赖数组、请求、错误或定时器。
- 依赖方向：confirm modal state 纯类型从展示组件下沉 model；hook 仅依赖 feature API/model，不依赖 view；page 已无 useState/useEffect/useRef/useCallback 或直接 fetch。
- DOM/视觉冻结：page 的 badge、filteredDocs/strategy visibility 派生与全部 JSX 组合保持原位置；CSS/public 零变更。
- 门禁：TypeScript 通过；API/model/页面 `7 passed` 且非更新视觉截图通过；page state/effect/fetch 扫描为空；`git diff --check` 与相对 `dc50d48` 样式冻结通过。
- 下一步唯一入口：FR-070-06-07，复扫 route/page/feature 所有权、legacy/app-local imports、剩余职责和消费者；只做必要的 feature view 归属调整，不改逻辑或样式。
## 2026-08-21 FR-070-06-07 Knowledge Route/Feature 所有权

- 状态：已完成。
- 基线提交：`643ef10`；结果提交：本记录所在提交。
- 所有权调整：将 248 行功能组合迁入 `KnowledgeDetailPageView`；动态 route 缩为 14 行，只解析 params/searchParams、计算冻结的 initialTab、挂载 feature view 并保留原 `page.css` import。
- 依赖复扫：controller/API/model/components/view 均归属 `features/knowledge`；route 不持有业务 state/effect/action；feature view 只依赖 controller/model/components，不反向依赖 app route。
- DOM/逻辑冻结：feature view 直接返回原 `.kbDetailPage` 根，未增加 wrapper；kbId/initial tab 值、loading fallback、功能块条件和 sibling 顺序不变；CSS/public 零变更。
- 顺带格式修正：将 controller 函数声明与首个 state 从同一源码行拆为两行，无 token/逻辑变化。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；ownership 扫描仅 route 引用 feature view、view 引用 controller；`git diff --check` 与相对 `643ef10` 样式冻结通过。
- 下一步唯一入口：FR-070-06-08 阶段收口，只复扫职责、所有权、依赖、API、行数、CSS/public 与完整门禁证据，不修改运行代码。
## 2026-08-21 FR-070-06-08 知识库详情阶段收口

- 状态：已完成；本步骤运行代码零改动。
- 基线提交：`66a2d4d`；结果提交：本记录所在提交。
- 职责/所有权：14 行动态 route 仅持有 params/searchParams/initialTab/CSS adapter；9 个 knowledge feature 文件持有 247 行 view、619 行 controller、API/model 和 5 类展示功能块。
- 依赖/API：route 无业务 state/effect/action/fetch；feature 无反向 app import；所有直接 fetch 仅存在 `features/knowledge/api/knowledge-detail.ts` 的 13 个 Response-preserving facade。
- 逻辑/视觉：原 1299 行 page 的状态、副作用、请求、动作与 JSX 均按功能块等价迁移；无业务条件、调用时序、DOM、文案、CSS 或 public 资源变化。
- 门禁：TypeScript 通过；API/model/页面 `7 passed` 且非更新视觉截图通过；route/ownership/direct-fetch 扫描 clean；从阶段基线 `3660820` 到 `66a2d4d` 无生产 CSS/public 变化。
- 回滚方式：按 FR-070-06 各独立子步骤逆序 revert；本收口步骤仅更新台账。
- 下一步唯一入口：FR-070-07-01 数据表详情审计；只记录 page 职责、state/effect/API/DOM/CSS、现有门禁与最小功能块顺序，不修改运行代码。
## 2026-08-21 FR-070-07-01 数据表详情审计

- 状态：已完成；运行代码零改动。
- 基线提交：`d828798`；结果提交：本记录所在提交。
- 当前规模：`app/tables/[tableId]/page.tsx` 1495 行、`page.css` 28101 bytes；文件合计 51 state/8 effect/3 memo/6 ref，其中 page 本体自 545 行起持有 41 state/2 effect/2 memo/1 ref。
- 内嵌功能块：10 个纯 helper 后集中定义 CellEditor、CellEditDialog、InlineCellEditor、DisplayCell；page 混合 table/rows 查询、filter/sort、列 CRUD/pin/move/resize、行新增/复制/删除、CSV、cell edit、row drawer、column/enrichment/dialog/picker JSX。
- API 边界：20 余调用均来自 `lib/tables` 的 get/query/updateTable、column CRUD、row CRUD、CSV import/download；迁移 facade 必须保持参数、limit 1000、filter/sort、position、metadata、刷新次数和错误文案。
- 高风险：cell local draft/keyboard/blur/portal 时序、active cell/dialog/drawer 互斥、pointer resize listener/ref、selected rows/filter delete、column order/pinned metadata、dialog onConfirm Promise 闭包和 overlay 冒泡。
- 基线缺口：当前无 tables-detail 专项测试；FR-070-07-02 先建立稳定 auth/table API mocks、固定桌面截图和 filter/sort/cell/row/column/dialog 请求契约，禁止修改生产代码。
- 最小顺序：专项基线 → 纯 model/types → feature API facade → 既有 cell editors 归属迁移 → header/toolbar/grid/drawer/pickers/dialog 功能块 → 单一 controller → route/feature 所有权 → 收口。
- 门禁：TypeScript 通过；既有全局视觉/交互 17 项仍为 14 passed、3 个历史已知失败（workspace shell 12 pixels、会话删除旧按钮定位、工作流删除旧标题定位），与本审计零代码改动无因果关系；CSS/public 零变更。
- 下一步唯一入口：FR-070-07-02，只新增数据表详情 mocks、API/交互 characterization 与桌面视觉快照；不得修改生产 TS/TSX、CSS/public。

## 2026-08-21 FR-070-07-02 数据表详情专项基线

- 状态：已完成；生产代码零改动。
- 基线提交：`692330e`；结果提交：本记录所在提交。
- 新增基线：固定 1440×900 Windows Chromium 桌面视口，以稳定 table/rows API mock 锁定数据表详情截图。
- 交互契约：锁定本地查找仅过滤当前 rows；新增空行继续 POST `/tables/{tableId}/rows`，body 保持 `{ data: { name: null, score: null, active: null }, allowDraft: true }`。
- 请求边界：GET table 与 POST rows/query 保持既有路径；本步骤只在测试路由内响应，不修改 `lib/tables` 或生产调用点。
- 门禁：TypeScript 通过；首次更新生成截图后，非更新视觉/交互 `2 passed`；`git diff --check` 通过。
- 样式冻结：生产 `.css` 与 `frontend/public` 零变更；新增内容仅为 e2e 规格与 Windows Chromium 截图。
- 下一步唯一入口：FR-070-07-03，只迁移 table detail 纯 types/constants/value/filter/sort/blank-row helpers 并补纯测试，不迁移 state/effect/JSX/API。

## 2026-08-21 FR-070-07-03 抽离数据表详情纯 model

- 状态：已完成；不迁移 state/effect/JSX/API。
- 基线提交：`0078a8b`；结果提交：本记录所在提交。
- 迁移内容：原样迁移 column types、filter operators、TableDialog type，以及 column/value/parser/filter/blank-row/sort 纯函数至 `features/tables/model/table-detail.ts`。
- 调用方式：页面仅改为从 feature model 导入同名符号；调用参数、返回值、执行位置和文案均不变，页面由 1495 行降至 1402 行。
- 定向契约：新增 4 项纯测试覆盖列 identity/label/order/pin、blank row null、展示/编辑值、宽松与严格 parse 差异、filter payload。
- 门禁：TypeScript 通过；model + 非更新页面视觉/交互 `6 passed`；`git diff --check` 通过。
- 样式冻结：生产 CSS/public 零变更；DOM/className/文案/资源零变更。
- 下一步唯一入口：FR-070-07-04，只建立 response-preserving feature API facade 并将页面 import 迁入，不改变底层 `lib/tables`、请求 path/body/次数/时序。
## 2026-08-21 FR-070-07-04 数据表详情 feature API 门面

- 状态：已完成；底层 transport 实现零改动。
- 基线提交：`6972686`；结果提交：本记录所在提交。
- 迁移内容：新增 `features/tables/api/table-detail.ts`，原样 re-export 页面使用的 12 个 table/row/column/CSV 函数及相关 types；页面仅切换 import 来源。
- 契约保证：门面导出与 `lib/tables` 对应函数保持引用恒等，因此 path/query/body/header/默认 limit/Response、调用次数与时序不变。
- 门禁：TypeScript 通过；API identity + model + 非更新页面视觉/交互 `7 passed`；`git diff --check` 通过。
- 样式冻结：CSS/public/DOM/className/文案/资源零变更。
- 下一步唯一入口：FR-070-07-05-00，只审计现有 CellEditor/CellEditDialog/InlineCellEditor/DisplayCell 的 import、state/effect/API/DOM 边界与最小归属迁移，不修改运行代码。
## 2026-08-21 FR-070-07-05-00 数据表 Cell 编辑器归属审计

- 状态：已完成；运行代码零改动。
- 基线提交：`aaef266`；结果提交：本记录所在提交。
- 边界：CellEditor 135-247、CellEditDialog 248-317、InlineCellEditor 318-430、DisplayCell 431-450；page 本体自 452 行开始。
- 可整体迁移依赖：四组件只依赖 React local state/ref/effect、feature model helper、feature API `updateRow`、`Check` 图标及显式 props；不读取 page state，不闭包捕获 page action。
- 行为冻结：保留 required 校验文案、宽松/严格 parse 差异、focus/select/showPicker、blur/Enter/Escape/Ctrl+Enter、savingRef 防重、onSaved/onClose 次序、boolean checkbox 与所有 DOM/className/ARIA。
- 迁移方式：下一步整段移动至 `features/tables/components/table-detail-cells.tsx`，页面同名 import；不重写 JSX、不合并组件、不改变 API 调用。
- 门禁：TypeScript 通过；API/model/非更新页面视觉与交互 `7 passed`；CSS/public 零变化。
- 下一步唯一入口：FR-070-07-05-01，仅执行上述四组件整体归属迁移。
## 2026-08-21 FR-070-07-05-01 迁移数据表 Cell 编辑器归属

- 状态：已完成；组件逻辑与 JSX 原段迁移。
- 基线提交：`e9d8a26`；结果提交：本记录所在提交。
- 迁移内容：CellEditor、CellEditDialog、InlineCellEditor、DisplayCell 移入 `features/tables/components/table-detail-cells.tsx`；页面保留实际使用的 DisplayCell/InlineCellEditor 同名 import。
- 等价性：local state/ref/effect、updateRow 参数、校验/错误文案、focus/blur/key/picker 时序、onSaved/onClose 顺序、DOM/className/ARIA 均未改写。
- 规模：route page 从 1402 行降至 1086 行；未删除两个当前未引用但已存在的兼容组件。
- 门禁：TypeScript 通过；API/model/非更新页面视觉与交互 `7 passed`；`git diff --check` 通过。
- 样式冻结：CSS/public 零变更，视觉截图无差异。
- 下一步唯一入口：FR-070-07-05-02，先审计 header/toolbar/grid 的显式 props 与 DOM 直接子级，再分块迁移；不动 controller state/effect/actions。
## 2026-08-21 FR-070-07-05-02-00 数据表剩余展示块审计

- 状态：已完成；运行代码零改动。
- 基线提交：`791b021`；结果提交：本记录所在提交。
- DOM 边界：Header 639-707、Options/filter 708-754、Grid 755-878、ActionBar 879-887、Column drawer 888-926、Row drawer 927-975、Enrichment 976-1050、Dialog 1051-1083。
- 风险分层：Options 可先以受控 props/callback 整体迁移；Header 同时包含 file ref 与 column composer/picker；Grid 依赖 columns/table/rows/selection/editor/new-column picker；各 drawer/dialog 均保留 parent-owned state/action。
- 最小顺序：Toolbar/filter → Header → Grid/action bar → column/row drawers → enrichment/dialog；每步禁止新增 wrapper，保持 main 的直接子级顺序、条件渲染位置、事件冒泡和原 className。
- 门禁继承：上一运行步骤 TypeScript、API/model/页面 `7 passed`；纠正步骤非更新页面 `2 passed`；CSS/public 零变更。
- 下一步唯一入口：FR-070-07-05-02-01，只迁移 Options 与 filter panel 为受控 TableDetailToolbar，不动任何 state/effect/action 实现。
## 2026-08-21 FR-070-07-05-02-01 抽离数据表工具栏

- 状态：已完成；page 仍持有全部 state/effect/actions。
- 基线提交：`918eb58`；结果提交：本记录所在提交。
- 迁移内容：Options 与紧随其后的条件 FilterPanel 原样迁入受控 `TableDetailToolbar`，以 Fragment 保持 main 直接子级与顺序不变。
- 等价性：页面原 setState 与 loadEverything/loadRowsOnly 函数按原引用传入；toggle、clear 后立即 load 的闭包时序、find autoFocus、select options、icon/文案/DOM/className 均不变。
- 门禁：TypeScript 通过；API/model/非更新页面视觉与交互 `7 passed`；`git diff --check` 通过。
- 样式冻结：CSS/public 零变更，视觉截图无差异。
- 下一步唯一入口：FR-070-07-05-02-02，只迁移 Header（CSV controls + column picker/composer）为受控组件；不迁移 controller logic。
## 2026-08-21 FR-070-07-05-02-02 抽离数据表 Header

- 状态：已完成；page 继续持有 file ref、table/state 与全部 actions。
- 基线提交：`37d88d5`；结果提交：本记录所在提交。
- 迁移内容：Header、CSV input/buttons、header column type picker 与 new-column composer 原样迁入受控 `TableDetailHeader`。
- 等价性：file input ref 与 handleCsvChange 原引用传入；export 仍调用同一 facade；toggle/open/create/cancel setters 与 actions 原样传入；stopPropagation、autoFocus、条件位置、DOM/className/icon/文案不变。
- 门禁：TypeScript 通过；API/model/非更新页面视觉与交互 `7 passed`；`git diff --check` 通过。
- 样式冻结：CSS/public 零变更，视觉截图无差异。
- 下一步唯一入口：FR-070-07-05-02-03，只迁移 GridShell/table/empty 与紧随其后的 ActionBar 为受控展示块；不改变 selection/editor/resize/action 实现。
## 2026-08-21 FR-070-07-05-02-03 抽离数据表 Grid 与 ActionBar

- 状态：已完成；page 仍持有 rows/columns/selection/editor/resize 与全部 actions。
- 基线提交：`64ef27f`；结果提交：本记录所在提交。
- 迁移内容：GridShell、table head/body/empty/loading/not-found 与紧随其后的 conditional ActionBar 原样迁入受控 `TableDetailGrid`，Fragment 保持 main 直接子级结构。
- 等价性：column width/minWidth inline style、pinned class、sort toggle、menu stopPropagation、resize mouse event、cell editor、row selection、add/duplicate/delete callbacks和条件位置均不变。
- 门禁：TypeScript 通过；API/model/非更新页面视觉与交互 `7 passed`；`git diff --check` 通过。
- 样式冻结：CSS/public 零变更，视觉截图无差异。
- 下一步唯一入口：FR-070-07-05-02-04，只迁移 ColumnConfigDrawer 与 RowDrawer 为受控 sibling 功能块，不移动其 action 实现。
## 2026-08-21 FR-070-07-05-02-04 抽离数据表 Column Config 与 Row Drawer

- 状态：已完成；page 仍持有全部 state/actions。
- 基线提交：`64ef27f`；结果提交：`9f4a20e`。
- 迁移内容：ColumnConfigDrawer（编辑列侧栏）与 RowDrawer（行详情侧栏）原样迁入 `features/tables/components/table-detail-drawers.tsx`；页面以受控 props 组合。
- 等价性：column editor name/type/required/unique setters、save/cancel callbacks、autoFocus、checkbox、busy disabled、DOM/className/文案不变；row drawer 的 textarea onChange/blur、required missing 校验、duplicate/delete callbacks、error role=alert 均不变。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；完整视觉 `14 passed`/3 个历史已知失败；`git diff --check` 通过。
- 样式冻结：相对 `64ef27f` 无 CSS/public 变更。
- 规模：page 从 916 行降至 857 行。
- 回滚方式：`git revert 9f4a20e`。
- 下一步唯一入口：FR-070-07-05-02-05，只迁移 EnrichmentDrawer 为受控功能块；不移动 enrichment state/actions。
## 2026-08-21 FR-070-07-05-02-05 抽离数据表 Enrichment Drawer

- 状态：已完成；page 仍持有全部 enrichment state/actions。
- 基线提交：`9f4a20e`；结果提交：`6cd1339`。
- 迁移内容：EnrichmentOption 类型迁入 feature model；enrichmentOptions 常量与 TableEnrichmentDrawer 迁入 `features/tables/components/table-detail-enrichment.tsx`；页面以受控 props 组合。
- 等价性：header back/close、search filter、option click、config form name/type/inputs、resultFields、create disabled/busy 文案、DOM/className/icon size 不变；清理页面 22 个不再使用的 Lucide icon import。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；style clean；`git diff --check` 通过。
- 样式冻结：CSS/public 零变更。
- 规模：page 从 857 行降至 717 行。
- 回滚方式：`git revert 6cd1339`。
- 下一步唯一入口：FR-070-07-05-02-06，只迁移通用 Dialog overlay 为受控功能块。
## 2026-08-21 FR-070-07-05-02-06 抽离数据表 Dialog

- 状态：已完成；page 仍持有 dialog/dialogValue/dialogBusy state 与 confirmDialogAction。
- 基线提交：`6cd1339`；结果提交：`3dcf4bc`。
- 迁移内容：通用 confirm/input/error Dialog overlay 原样迁入 `features/tables/components/table-detail-dialog.tsx`；页面以受控 props 组合；清理页面全部 lucide-react import。
- 等价性：overlay mouseDown close、dialog stopPropagation、close disabled、icon 条件、input autoFocus/onKeyDown Enter、footer 按钮 disabled/文案/danger class 不变。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；style clean；`git diff --check` 通过。
- 样式冻结：CSS/public 零变更。
- 规模：page 从 717 行降至 689 行；页面不再直接依赖 lucide-react。
- 回滚方式：`git revert 3dcf4bc`。
- 下一步唯一入口：FR-070-07-06-00，审计 page 剩余 state/effects/actions 的闭包与 controller 输入输出。
## 2026-08-21 FR-070-07-06-00 数据表详情 Controller 审计

- 状态：已完成；运行代码零改动。
- 基线提交：`87f2537`；结果提交：本记录所在提交。
- 当前事实：page 689 行，持有 42 useState、1 useRef、2 useEffect、2 useMemo、29 个 actions/callbacks。
- 整体迁移边界：除 params/useParams 与最终 JSX 组合外，所有 state/effect/ref/derived/actions 必须作为单一 `useTableDetailController(tableId)` 原文搬运；禁止分批迁移 effect 闭包或重写状态结构。
- 时序冻结：loadEverything 首载、Ctrl+F/Escape 键盘 effect、loadRowsOnly 查询/排序/limit 1000、persistTable metadata、startResize mousemove/mouseup listener、CSV import finally 清理 input value、布尔 toggle updateRow 均保持。
- 死状态：`renamingColumn` 与 `focusCell` 声明后未被任何 JSX、prop 或 callback 读取；controller 整体迁移时保留声明以保持行为等价，FR-080 可清理。
- controller 输出：页面组合所需全部 state/setters、columns/displayRows/allSelected 派生值、29 个 callbacks；page 只负责 useParams、fileInputRef 与功能块组合。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；CSS/public 与运行代码零变更。
- 下一步唯一入口：FR-070-07-06-01，新增单一 `useTableDetailController` 并整体搬运；页面只等名解构。
## 2026-08-21 FR-070-07-06-01 数据表详情 Controller 整体迁移

- 状态：已完成。
- 基线提交：`beabf44`；结果提交：`52bd30b`。
- 实际修改：新增 660 行 `useTableDetailController(tableId)`，原文搬运 42 state、1 useRef、2 useEffect、2 useMemo、29 actions；page 以 `c.` 前缀组合 6 个 feature 组件，降至 157 行。
- 闭包冻结：loadEverything/键盘 effect/startResize/handleCsvChange finally/persistTable/handleDeleteRows throw 等时序原样复制；新增 onExportCsv/onPageClick 简单 helper 减少页面 lambda。
- 依赖方向：hook 仅依赖 feature API/model，不依赖 view；page 无 useState/useEffect/useRef/useCallback/useMemo 或直接 fetch。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；page state/effect/fetch 扫描为空；style clean；`git diff --check` 通过。
- 回滚方式：`git revert 52bd30b`。
- 下一步唯一入口：FR-070-07-07，复扫 route/feature 所有权、残留 app-local imports。
## 2026-08-21 FR-070-07-07 数据表详情 Route/Feature 所有权

- 状态：已完成。
- 基线提交：`52bd30b`；结果提交：`dd3f6b7`。
- 所有权调整：将 151 行功能组合迁入 `TableDetailPageView`；动态 route 缩为 11 行，只解析 params、挂载 feature view 并保留原 `page.css` import。
- 依赖复扫：controller/API/model/components/view 均归属 `features/tables`；route 不持有业务 state/effect/action；feature view 只依赖 controller/model/components，不反向依赖 app route。
- DOM/逻辑冻结：feature view 直接返回原 `.qtPage` 根，未增加 wrapper；tableId 值、功能块条件和 sibling 顺序不变；CSS/public 零变更。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；legacy import/direct-fetch 扫描 clean；style clean。
- 回滚方式：`git revert dd3f6b7`。
- 下一步唯一入口：FR-070-07-08 阶段收口。
## 2026-08-21 FR-070-07-08 数据表详情阶段收口

- 状态：已完成；运行代码零改动。
- 基线提交：`dd3f6b7`；结果提交：本记录所在提交。
- 职责/所有权：11 行动态 route 仅持有 params/CSS adapter；11 个 tables feature 文件持有 151 行 view、660 行 controller、API/model 和 6 类展示功能块。
- 依赖/API：route 无业务 state/effect/action/fetch；feature 无反向 app import；所有 API 调用仅存在 `features/tables/api/table-detail.ts` 的 12 个 facade。
- 逻辑/视觉：原 1495 行 page 的状态、副作用、请求、动作与 JSX 均按功能块等价迁移；无业务条件、调用时序、DOM、文案、CSS 或 public 资源变化。
- 门禁：TypeScript 通过；API/model/页面 `7 passed`；route/ownership/direct-fetch 扫描 clean；从阶段基线 `d828798` 到 `dd3f6b7` 无生产 CSS/public 变化。
- 回滚方式：按 FR-070-07 各独立子步骤逆序 revert。
- 下一步唯一入口：FR-070-08-01 工作流节点面板审计；先记录 node-panel 职责、state/effect/API/DOM/CSS 与最小迁移顺序，不修改运行代码。
## 2026-08-21 FR-070-08-01 工作流节点面板审计

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`a4fa67c`。
- 结果提交：本记录所在提交。
- 目标：冻结工作流节点面板职责、state/effect/API/DOM/CSS 与最小迁移顺序；本步骤不修改运行代码。
- 文件事实：`frontend/components/workflow/node-panel.tsx` 1651 行；单一导出 `NodePanel`；被 `workflow-right-panel.tsx` 消费（`WorkflowRightPanel` → `WorkflowStudioShell` → `frontend/app/page.tsx`）。
- 职责：schema-driven 节点配置面板——按 block registry 的 subBlocks 定义动态渲染表单、管理数据绑定映射、展示上次运行结果与审批卡片。
- 主组件 state（7 组 useState）：`approvalSubmitting`、`panelTab`（settings/last-run）、`llmModelOptions`、`modelCatalogError`、`dynamicTools`、`dynamicToolsError`、`draftSubBlockValues`。
- 主组件 effect（6 组 useEffect）：① selectedNodeId 变化重置 tab；② lastRun approval 自动切 last-run tab；③ 加载 LLM model catalog（`/model/catalog`）；④ 加载 integration tools（`/agents/tools`）；⑤ subBlockValues JSON 深比较同步 draft。
- 主组件 derived：node/nodeData/blockType/name/subBlockValues/color/config/outputPorts/dataBindings/upstreamNodeIds/bindingSourceNodes（均通过 `useWorkflowStore()` + `getBlock()` + `getNodeControlOutputPorts()` + `getUpstreamNodeIds()` 计算）。
- 主组件 actions（8 个）：handleChange、handleRename、updateDataBindings、updateDataBinding、addDataBinding、formatDuration/formatJson/hasMeaningfulValue/getOutputNumber/getIterationTraces（纯函数）。
- Props 输入（5 个）：lastRun、lastStep、onResolveWorkflowApproval、onRunSelectedNode、isRunningNode。
- Store 依赖：`useWorkflowStore`（nodes、edges、selectedNodeId、updateNodeData）。
- 16 个内部子组件：ConfigField（515–567，条件字段渲染）、IntegrationStringList（636–673）、IntegrationPayloadEditor（675–738）、ToolSelector（788–928，含 3 组内部 state）、MessagesInput（933–1000）、SkillSelector（1005–1076，含 3 组 state + `/agent_registry/skills` API）、KnowledgeBaseSelector（1078–1125，含 2 组 state + `/knowledge-bases` API）、AgentDefinitionSelector（1127–1161，含 2 组 state + `agent-registry` API）、renderField（1163–1337，schema 分发 20+ 字段类型）、IntegrationToolSelector（1339–1376）、VarInput（1382–1619，含 5 组 state + useWorkflowStore + tokenizeVariableReferences）、InfoRow（1626–1633）、PortList（1635–1642）、EmptyState（1644–1650）。
- 11 个纯工具函数（无 React 依赖）：formatDuration、formatJson、hasMeaningfulValue、getOutputNumber、getIterationTraces、validateSubBlock、getUpstreamNodeIds、actionKeyFingerprint、readActionValue、writeActionValue、hasConfiguredActionValue。
- 5 个类型/常量：DataBinding、ToolParamDef、ToolInputSchema、ToolOption、AVAILABLE_TOOLS（740–786，静态工具目录 11 项）。
- API 调用（4 个）：`apiGet('/model/catalog')`（LLM 模型）、`apiGet('/agents/tools')`（集成工具）、`apiGet('/agent_registry/skills')`（SkillSelector 内部）、`apiGet('/knowledge-bases')`（KnowledgeBaseSelector 内部）；`listBuiltinSubAgents()` + `listWorkspaceAgents()`（AgentDefinitionSelector 内部）。
- 外部组件依赖：`ModelCatalogSelect`（components/ui）、`VariableSelector`/`VariableDropdown`/`VariableReference`（./variable-*）、`NodeNextStep`（./node-next-step）、`getNodeControlOutputPorts`/`getNodeDataOutputPorts`（./dynamic-outputs）、`ConditionBuilderEditor`/`EndOutputsEditor`/`IterationConfigEditor`/`KeyValueEditor`/`LoopConfigEditor`/`VariablesEditor` + 类型转换（./editors）、`getBlock`/`SubBlockConfig`（@blocks）。
- CSS 类名依赖（27 个）：nodePanel、nodePanelHeader、nodeTitleInput、nodeEnableToggle、nodePanelRunActions、nodeActionButton、nodePanelTabs、nodePanelSection、nodeForm、nodeField、nodeFieldRequired、nodeFieldError、nodeDataBinding*（6 个）、nodeNextStepSection、nodeNextStepEmpty、nodePanelSectionLastRun、nodeApprovalCard、nodeApprovalActions、nodeLastRun*（5 个）、nodeInfoRow、nodePanelEmpty、integration*（8 个）、switchControl、codeTextarea。
- 明确禁止：修改 CSS/public、修复既有行为、改变 DOM/文案、改变 API 调用行为或参数格式、合并多个迁移步骤或纳入其他工作区修改。
- 最小迁移顺序：08-02 纯工具函数与类型常量；08-03 API hooks（useLlmModels/useIntegrationTools/useSkillList/useKnowledgeBaseOptions/useAgentOptions）；08-04 集成载荷编辑器（IntegrationStringList + IntegrationPayloadEditor + IntegrationToolSelector）；08-05 工具与技能选择器（ToolSelector + SkillSelector + MessagesInput）；08-06 数据获取选择器（KnowledgeBaseSelector + AgentDefinitionSelector）；08-07 VarInput；08-08 配置字段与展示（renderField + ConfigField + InfoRow + PortList + EmptyState）；08-09 主面板分区（NodePanelSettingsTab + NodePanelLastRunTab + NodePanelHeader）；08-10 controller hooks（useSubBlockDraft + useDataBindingActions + useNodePanelData）；08-11 简化 NodePanel 编排；08-12 feature 归属（迁入 features/workflows/components/）；08-13 阶段收口。
- 门禁证据：TypeScript 通过；既有全局视觉/交互 `14 passed`、3 个已知失败；本步骤生产代码零改动。
- 样式冻结门禁：相对 `a4fa67c` 无 frontend 生产差异，CSS/public 检查无输出；`git diff --check` 通过。
- 回滚方式：本步骤仅文档，可 `git revert <FR-070-08-01 结果提交>`。
- 下一步唯一入口：FR-070-08-02，只提取纯工具函数、类型与 AVAILABLE_TOOLS 常量到 `features/workflows/`；禁止修改 DOM、文案、CSS/public 或请求行为。
## 2026-08-21 FR-070-08-02 抽离工作流节点面板纯工具与类型

- 状态：已完成。
- 基线提交：`5a53173`；结果提交：`8f73376`。
- 实际修改：新增 `features/workflows/model/node-panel.ts`（4 类型 + AVAILABLE_TOOLS 常量）和 `features/workflows/utils/node-panel-utils.ts`（11 纯函数）；`node-panel.tsx` 删除原始定义并改为 feature import。
- 提取清单：formatDuration、formatJson、hasMeaningfulValue、getOutputNumber、getIterationTraces、validateSubBlock、getUpstreamNodeIds、actionKeyFingerprint、readActionValue、writeActionValue、hasConfiguredActionValue；DataBinding、ToolParamDef、ToolInputSchema、ToolOption；AVAILABLE_TOOLS（11 项静态工具目录）。
- 行数：node-panel.tsx 1651→1474（-177 行）；feature 新增 129 行 model + 94 行 utils。
- TypeScript：通过。
- 样式冻结：相对 `5a53173`，生产 CSS/public 无差异；`git diff --check` 通过。
- 回滚方式：`git revert 8f73376`。
- 下一步唯一入口：FR-070-08-03，只提取 API hooks（useLlmModels/useIntegrationTools 等）到 features/workflows/hooks/；禁止修改 DOM、文案、CSS/public。
## 2026-08-19 FR-000-02 刷新当前设计视觉基线

- 状态：已完成
- 负责人：Codex
- 基线提交：`8498ce5`
- 结果提交：本记录所在提交
- 原因：原 3 张首页/工作区截图建立后，产品 UI 提交 `7fc27ac`、`a034bbc`、`fa50abc` 已正式合入并修改首页 composer/助手样式及工作区视觉资源；随后仓库将 `apps/web` 原样重命名为 `frontend`。旧截图不再代表当前已接受设计。
- 差异归因：首次完整测试 14/17 通过，3 项仅在 screenshot assertion 失败；相关生产变更可追溯至上述 3 个既有提交，文件页截图与全部交互持续通过。
- 实际修改：只重新生成 `workspace-shell`、`workspace-settings`、`workspace-settings-switcher` 三张 Windows Chromium 基线；`files-page` 未变化。
- 明确未修改：生产 TS/TSX、CSS、public、DOM、className、文案、路由、API 和依赖均零改动。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：files model/API `9 passed`。
- E2E/视觉：刷新后完整视觉/交互 `17 passed`。
- 文件页样式冻结：初始文件页基线 `249c414:apps/web/app/files/page.css` 与当前 `HEAD:frontend/app/files/page.css` blob 均为 `0b7642125c5528c63e746ddde562d7051e8d3358`。
- 回滚方式：`git revert <FR-000-02 结果提交>`；不得回滚已接受产品 UI，只回退测试基线与本记录。
- 下一步唯一入口：FR-070-02-09 文件页阶段收口，只复扫并记录证据，不修改运行代码或样式。

## 当前执行点（2026-08-21）

- 当前远端基线：`a4fa67c`（工作流节点面板审计已完成）。
- 当前 FR-070：工作区设置、文件页、智能体页、模型设置、集成中心、知识库详情与数据表详情均已完成并收口；下一模块为工作流节点面板。
- 下一步唯一入口：FR-070-08-01 工作流节点面板审计；先记录 node-panel 职责、state/effect/API/DOM/CSS 与最小迁移顺序，不修改运行代码。
- 后续按工作流节点面板、工作流编辑器核心、FR-080 顺序继续。
- 本步骤开始时工作区干净；后续继续使用明确路径暂存，禁止 `git add -A`，任何新出现的用户未提交修改均不得覆盖或纳入重构提交。

## 当前工作区提醒

建立本台账时，仓库仍存在不属于前端重构的未提交修改，包括依赖锁文件、后端 Agent Registry、数据库迁移和 `ui/` 设计源文件。开始 FR-000 前必须：

1. 基于最新远端创建独立分支；
2. 不清理、不覆盖他人的工作区修改；
3. 使用显式路径暂存，禁止 `git add -A`；
4. 在台账记录实际起始提交，不能默认使用本地脏工作区作为基线。

## 每步同步模板

每完成一个步骤，复制下面小节并填写；不得删除旧记录。

```markdown
## YYYY-MM-DD FR-XXX-XX 标题

- 状态：已完成 / 已回滚 / 阻塞
- 负责人：
- 基线提交：
- 结果提交：
- 目标：
- 允许修改的文件：
- 实际修改的文件：
- 明确未修改：样式 / 视觉资源 / DOM / 文案 / API 契约
- 行为基线或新增测试：
- TypeScript：
- 定向测试：
- E2E：
- 视觉对比：
- 样式冻结检查：
- 浏览器控制台与网络请求检查：
- 已知风险：
- 回滚方式：`git revert <结果提交>`
- 下一步唯一入口：
- 下一位接手人首先阅读：
```

## 交接检查表

接手人开始工作前必须确认：

- [ ] 阅读主方案和本台账最新记录；
- [ ] `git fetch` 后确认基线提交仍是目标分支最新状态；
- [ ] 查看 `git status --short`，识别不属于自己的修改；
- [ ] 只认领一个未开始步骤；
- [ ] 在编码前把步骤标记为“进行中”；
- [ ] 先运行上一步记录的验证命令；
- [ ] 不修改任何样式或视觉资源；
- [ ] 完成后将证据和结果提交同步回本台账；
- [ ] 明确写出下一步，不依赖口头或聊天上下文。

## 2026-08-15 方案建立

- 交付范围：建立零样式变更的前端重构方案、步骤状态表、同步模板和交接检查表。
- 代码证据：`doc/tech/FRONTEND_REFACTOR_ARCHITECTURE.md`、本台账。
- 验证结果：确认现有前端技术栈、主要大文件、状态层、API 层和当前 E2E 基线。
- 已知风险：FR-000 尚未执行，除工作区成员链路外的视觉和行为基线仍不足。
- 下一步：只执行 FR-000，不移动生产代码。

## 2026-08-15 FR-000 冻结视觉与行为基线

- 状态：已完成
- 负责人：Codex
- 基线提交：`6a218a4`
- 结果提交：本记录所在提交
- 目标：在不修改生产页面和样式的前提下，为首批重构入口建立可重复视觉保护。
- 允许修改的文件：`frontend/e2e/`、`frontend/playwright.config.ts`、本台账。
- 实际修改的文件：新增 `refactor-visual-baseline.spec.ts`、3 张 Windows Chromium 基线截图；Playwright 配置增加可选 `E2E_BROWSER_PATH`；更新本台账。
- 明确未修改：生产 TS/TSX、样式、视觉资源、DOM、文案和 API 契约。
- 行为基线或新增测试：固定用户、工作区、成员、权限和空列表响应；覆盖工作台首页、工作区设置及工作区切换浮层。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：mock API 路径和页面关键元素断言通过。
- E2E：`playwright test e2e/refactor-visual-baseline.spec.ts --workers=1`，`3 passed`。
- 视觉对比：3 张基线首次生成后立即无更新参数回放，`3 passed`；截图已人工检查。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：测试使用确定性 mock API；关键页面成功完成加载和截图，无测试报告错误。
- 已知风险：截图名称包含 `win32`，其他操作系统需要在统一 CI 环境生成对应平台基线；现有完整工作区成员 E2E 仍依赖本地后端数据库。
- 回滚方式：回滚本记录所在提交即可删除新增测试、截图和可选测试浏览器路径。
- 下一步唯一入口：FR-001，只输出模块依赖清单，不移动生产代码。
- 下一位接手人首先阅读：主方案第 5 节、本文“当前工作区提醒”和本记录。

## 2026-08-15 FR-001 建立模块依赖与迁移边界清单

- 状态：已完成
- 负责人：Codex
- 基线提交：`c5f6083`
- 结果提交：本记录所在提交
- 目标：让下一位开发者无需重新通读全部大文件即可安全选择首个迁移单元。
- 允许修改的文件：`doc/tech/FRONTEND_MODULE_DEPENDENCY_INVENTORY.md`、`doc/tech/README.md`、本台账。
- 实际修改的文件：新增模块依赖清单，并更新技术文档索引和本台账。
- 明确未修改：生产 TS/TSX、样式、视觉资源、DOM、文案、API 契约、依赖和配置。
- 分析证据：统计前端 TS/TSX 文件行数；检查主要大文件声明与 import；全局搜索 Store、fetch/API、LocalStorage、Cookie、AbortController、定时器和事件监听；检查结构型 CSS 选择器。
- 结论：首个安全迁移单元是 `app/page.tsx` 顶部纯函数；流式链路、Store 结构、OAuth、Route Handler 和深层 DOM 暂时禁止移动。
- TypeScript：本步骤无生产代码变更；沿用 FR-000 已通过基线，并执行文档 diff 检查。
- 定向测试：不适用，纯文档步骤。
- E2E：不适用，纯文档步骤；未改变 FR-000 基线。
- 视觉对比：不适用，未修改前端运行时代码、样式或资源。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：不适用，未修改运行时。
- 已知风险：部分领域仍直接 `fetch`；工作台样式大量依赖直接子级、邻接关系、`:has()` 和 `:nth-child()`；迁移必须逐单元验证。
- 回滚方式：`git revert <FR-001 结果提交>`。
- 下一步唯一入口：FR-010-01，只迁移首页会话标题、置顶排序和工作流保存 payload 纯函数，并先建立 characterization tests。
- 下一位接手人首先阅读：`doc/tech/FRONTEND_MODULE_DEPENDENCY_INVENTORY.md` 第 8、9 节和本记录。

## 2026-08-15 FR-010-01 抽离首页首批纯函数

- 状态：已完成
- 负责人：Codex
- 基线提交：`2d3954f`
- 结果提交：本记录所在提交
- 目标：在不改变页面行为的前提下，将会话标题清洗、置顶排序和工作流保存 payload 从首页抽到 workspace 纯模型。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/model/workspace-page.ts`、`frontend/e2e/workspace-page-model.spec.ts`、本台账。
- 实际修改的文件：与允许范围一致。
- 明确未修改：JSX、样式、视觉资源、DOM、可见文案、Store、API、hooks、路由和依赖。
- 行为基线或新增测试：覆盖标题 markdown/列表前缀清理与空标题回退；覆盖置顶优先、组内时间倒序和输入数组不变；覆盖保存 payload 排除 `pinned/pinnedAt` 且不修改源对象。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：`playwright test e2e/workspace-page-model.spec.ts --workers=1`，`3 passed`。
- E2E：`playwright test e2e/refactor-visual-baseline.spec.ts --workers=1`，`3 passed`。
- 视觉对比：工作台壳、工作区设置和工作区切换浮层均与 FR-000 基线一致。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：视觉测试页面加载成功，无新增测试错误；本步骤不触及请求实现。
- 已知风险：其余首页纯函数仍留在 `app/page.tsx`；不能在下一步顺带抽离 starter variables。
- 回滚方式：`git revert <FR-010-01 结果提交>`。
- 下一步唯一入口：FR-010-02，只迁移 workflow preview 的合并、ID 提取和变更判断纯函数及其测试。
- 下一位接手人首先阅读：依赖清单第 8、9 节和本记录。

## 2026-08-15 FR-010-04-01 抽离消息基础纯函数

- 状态：已完成
- 负责人：Codex
- 基线提交：`649ceab`
- 结果提交：本记录所在提交
- 目标：原样迁移错误消息提取、服务端会话消息到 Store 消息的映射，以及会话 LocalStorage key 生成。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/model/workspace-page.ts`、`frontend/e2e/workspace-page-model.spec.ts`、本台账。
- 明确禁止：`runOptionalPreGenerationSave`、block type、canvas snapshot、JSX、样式、视觉资源、DOM、Store、API、hooks、路由和依赖。
- 拆分理由：canvas snapshot 依赖 block registry 与 React Flow 映射，单独作为 FR-010-04-02 验证和回滚。
- 实际修改的文件：与允许范围一致。
- 行为基线或新增测试：覆盖 Error/对象 message/fallback；覆盖服务端消息角色过滤、默认字段、固定与回退时间戳；覆盖 `qianzhi_conversationId:<workflowId>` key。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：`playwright test e2e/workspace-page-model.spec.ts --workers=1`，`12 passed`。
- E2E：`playwright test e2e/refactor-visual-baseline.spec.ts --workers=1`，`3 passed`。
- 视觉对比：工作台壳、工作区设置和工作区切换浮层均与 FR-000 基线一致。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：视觉测试页面加载成功；本步骤不触及请求实现。
- 已知风险：消息映射继续接受后端结构并保留运行时角色过滤；不在本步骤收紧 API DTO。
- 回滚方式：`git revert <FR-010-04-01 结果提交>`。
- 下一步唯一入口：FR-010-04-02，只迁移 block type 规范化与 canvas snapshot 映射及其测试。
- 下一位接手人首先阅读：本记录与依赖清单第 8、9 节。

## 2026-08-15 FR-010-06 抽离 Workspace Shell 纯类型与常量

- 状态：已完成
- 负责人：Codex
- 基线提交：`f44d0da`
- 结果提交：本记录所在提交
- 目标：迁移 WorkspaceModule、SidebarConversation、SidebarDeleteTarget 和初始工作流 prompt。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/model/workspace-page.ts`、`frontend/e2e/workspace-page-model.spec.ts`、本台账。
- 明确禁止：PendingWorkflowPreview、PendingWorkflowPublication、JSX、样式、视觉资源、DOM、Store、API、hooks、路由和依赖。
- 实际修改的文件：与允许范围一致。
- 行为基线或新增测试：TypeScript 保护三个导出类型；运行时测试保护空初始工作流 prompt。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：`playwright test e2e/workspace-page-model.spec.ts --workers=1`，`17 passed`。
- E2E：`playwright test e2e/refactor-visual-baseline.spec.ts --workers=1`，`3 passed`。
- 视觉对比：工作台壳、工作区设置和工作区切换浮层均与 FR-000 基线一致。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：视觉测试页面加载成功；本步骤不触及请求实现。
- 已知风险：Pending Workflow 类型继续靠近其 UI 编排；带副作用保存函数和 RunProgressBar 不属于纯代码迁移范围。
- 回滚方式：`git revert <FR-010-06 结果提交>`。
- 下一步唯一入口：FR-020-01，建立 conversations feature API 门面；仍委托现有 `apiGet/apiPost/apiPatch/apiPut/apiDelete`，不改变 URL、body、headers 和错误行为。
- 下一位接手人首先阅读：主方案 FR-020、依赖清单第 5 节和本记录。

## 2026-08-15 FR-020-02-01 建立 Workflows CRUD API 门面

- 状态：已完成
- 负责人：Codex
- 基线提交：`215b43b`
- 结果提交：本记录所在提交
- 目标：迁移 node schemas、列表、详情、state 保存、PATCH 更新和 DELETE 请求到命名门面。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workflows/api/workflows.ts`、对应契约测试、本台账。
- 明确禁止：发布、preview、SSE、`lib/api.ts`、后端、请求契约、JSX、样式、DOM、Store、hooks、路由和依赖。
- 实际修改的文件：与允许范围一致；新增 workflows CRUD 门面和路径契约测试。
- 请求契约：保留 restore detail 的 `encodeURIComponent`，普通 CRUD 保持原始 ID；schema、列表、state、PATCH 和 DELETE 路径及 body 不变。
- TypeScript：首次检查识别 PATCH 返回值在重命名与置顶调用中的可选/必选差异；门面按原契约拆成两个返回类型后通过。
- 定向测试：workflows、conversations API 与 workspace model，`21 passed`。
- E2E：视觉基线 `3 passed`。
- 视觉对比：工作台壳、工作区设置和工作区切换浮层均与 FR-000 基线一致。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：页面 mock 成功命中原 schema/list/detail 请求；请求次数保持一对一。
- 已知风险：发布、preview、SSE 仍使用旧入口，按独立步骤处理；不删除 `lib/workflows` 兼容出口。
- 回滚方式：`git revert <FR-020-02-01 结果提交>`。
- 下一步唯一入口：FR-020-02-02，只迁移 workflow tool publication 的 preview、读取、发布、状态、版本和删除请求。
- 下一位接手人首先阅读：本记录和 workflows API 契约测试。

## 2026-08-15 FR-020-03-01 建立首页 Workspaces API 门面

- 状态：已完成
- 负责人：Codex
- 基线提交：`2f0ded3`
- 结果提交：本记录所在提交
- 目标：将首页 `/auth/workspaces` 请求迁入 workspaces feature API。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspaces/api/workspaces.ts`、对应契约测试、本台账。
- 明确禁止：设置页成员/邀请/角色请求、底层 API、后端、JSX、样式、DOM、Store、hooks、路由和依赖。
- 实际修改的文件：与允许范围一致；新增 workspaces API 门面和契约测试。
- 请求契约：`GET /auth/workspaces` 路径、认证注入、错误传播和调用次数不变。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：三个 feature API 契约文件，`6 passed`。
- E2E：视觉基线 `3 passed`。
- 视觉对比：工作台壳、工作区设置和工作区切换浮层均与 FR-000 基线一致。
- 样式冻结检查：本步骤未修改任何样式或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：首页 mock 成功命中 `/auth/workspaces`，请求次数仍为一次。
- 已知风险：工作区设置页仍包含权限敏感请求，下一步单独迁移并复用现有页面 E2E。
- 回滚方式：`git revert <FR-020-03-01 结果提交>`。
- 下一步唯一入口：FR-020-03-02，盘点并迁移设置页工作区、成员、邀请和角色请求。
- 下一位接手人首先阅读：本记录、workspace members E2E 和 workspaces API 契约测试。

## 2026-08-15 FR-020-03-02 建立 Workspace Settings API 门面

- 状态：已完成
- 负责人：Codex
- 基线提交：`b55a06c`
- 结果提交：本记录所在提交
- 目标：迁移工作区设置页的成员、能力、邀请、所有权、角色、退出和审计请求。
- 允许修改的文件：`frontend/app/settings/workspace/page.tsx`、`frontend/features/workspaces/api/workspaces.ts`、workspaces API 契约测试、本台账。
- 明确禁止：权限判断、请求 URL/body/header/credentials、下载命名、JSX、样式、视觉资源、DOM、Store、路由和依赖。
- 实际修改的文件：与允许范围一致；workspaces 门面新增设置、权限和审计请求及类型。
- 请求契约：所有 URL、query encode、body、HTTP method 不变；审计导出继续使用 CSRF、`X-Workspace-ID`、`credentials: include`。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：workspaces 路径契约 `3 passed`。
- E2E：视觉 `3 passed`；成员生命周期 `2 passed`，邀请重发用例 1 条既有等待不稳定失败。
- 视觉对比：工作台壳、工作区设置和工作区切换浮层均与 FR-000 基线一致。
- 样式冻结检查：本步骤未修改任何样式或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：设置页 mock 加载成功；成员/能力/当前用户/邀请/审计路径保持原值。
- 已知失败：`workspace-members.spec.ts` 重发用例在按钮点击后仅等待已经可见的旧 `invitation-url`，未等待 URL 文本变化即读取，因此连续两次得到旧 token；重构前后异步顺序一致，本步骤不混入测试等待修复。
- 回滚方式：`git revert <FR-020-03-02 结果提交>`。
- 下一步唯一入口：复核 FR-020 调用覆盖并收口；若 conversations/workflows/workspaces 门面均无遗漏，则进入 FR-030-01。
- 下一位接手人首先阅读：本记录、workspaces API 契约测试和成员 E2E 第 45-55 行。

## 2026-08-15 FR-020-04 Feature API 门面收口

- 状态：已完成
- 负责人：Codex
- 基线提交：`c3a875a`
- 结果提交：本记录所在提交
- 目标：证明首页与工作区设置页的 conversations、workflows、workspaces 请求已进入命名门面。
- 实际修改：删除首页已无引用的 `@/lib/api` import，更新台账。
- 审计证据：`rg` 确认两个页面不再直接调用 `apiGet/apiPost/apiPut/apiPatch/apiDelete`，业务请求均从三个 feature API 导入。
- 明确未修改：请求实现、JSX、样式、资源、DOM、Store、hooks、路由和依赖。
- 回滚方式：`git revert <FR-020-04 结果提交>`。
- 下一步唯一入口：FR-030-01，从首页无状态 `RunProgressBar` 开始；原样搬运 JSX、className、元素顺序和内联 style。
- 下一位接手人首先阅读：主方案 FR-030、依赖清单第 7、8 节和本记录。

## 2026-08-15 FR-030-01 抽离 RunProgressBar

- 状态：已完成
- 负责人：Codex
- 基线提交：`f2f5494`
- 结果提交：本记录所在提交
- 目标：把首页无状态运行进度条迁入 workflows feature component。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workflows/components/run-progress-bar.tsx`、本台账。
- 明确禁止：新增 wrapper、修改 JSX/className/顺序/文案/内联 style、CSS、资源、Store、API、hooks、路由和依赖。
- 实际修改：原样移动组件函数，首页改为 import；渲染树未增加任何元素。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- E2E 与视觉：三张冻结基线 `3 passed`。
- DOM 等价：根 `div`、track/fill、文本与百分比 span 顺序、className 和 width style 逐字保留。
- 样式冻结检查：未修改任何样式或 `frontend/public/` 文件。
- 回滚方式：`git revert <FR-030-01 结果提交>`。
- 下一步唯一入口：FR-030-02，审计首页渲染区并抽离下一个只接收 props 的展示叶子组件。
- 下一位接手人首先阅读：主方案 FR-030 和本记录。

## 2026-08-15 FR-030-09 抽离 SidebarConversationRow

- 状态：已完成
- 负责人：Codex
- 基线提交：`fb9e60b`
- 结果提交：本记录所在提交
- 目标：原样搬运单条会话的选择、重命名表单、更多按钮和操作菜单。
- 实际修改的文件：`frontend/app/page.tsx`、`frontend/features/conversations/components/sidebar-conversation-row.tsx`、`frontend/e2e/refactor-visual-baseline.spec.ts`、本台账。
- 明确禁止：迁移状态/API、改变 DOM/className/条件/事件顺序/文案、CSS、资源、路由和依赖。
- 完成结果：所有状态和副作用均通过 props/callback 留在首页；行根节点、重命名表单、选择按钮、更多按钮与菜单的 DOM、className、条件和事件语义保持等价。
- 门禁结果：TypeScript 通过；3 张既有视觉基线与新增的菜单/重命名取消交互门禁均通过，共 `4 passed`；CSS 与 `public` 资源零改动。
- 回滚方式：回滚本记录所在提交即可恢复首页内联实现。
- 下一步唯一入口：FR-030-10，按同样边界抽离 SidebarWorkflowRow；状态、API 与副作用继续留在首页。

## 2026-08-15 FR-030-10 抽离 SidebarWorkflowRow

- 状态：已完成
- 负责人：Codex
- 基线提交：`0ae01b8`
- 结果提交：本记录所在提交
- 目标：原样搬运单条工作流的选择、重命名表单、更多按钮和操作菜单。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workflows/components/sidebar-workflow-row.tsx`、`frontend/e2e/refactor-visual-baseline.spec.ts`、本台账。
- 明确禁止：迁移状态/API、改变 DOM/className/条件/事件顺序/文案、CSS、资源、路由和依赖。
- 完成结果：状态与副作用均通过 props/callback 留在首页；行根节点、重命名表单、选择按钮、更多按钮与菜单的 DOM、className、条件和事件语义保持等价。
- 门禁结果：TypeScript 通过；3 张既有视觉基线、会话行交互和新增工作流行交互均通过，共 `5 passed`；CSS 与 `public` 资源零改动。
- 回滚方式：回滚本记录所在提交即可恢复首页内联实现。
- 下一步唯一入口：从提交结果重新审计首页渲染区，仅选择下一个无状态叶子组件；若无安全叶子则收口 FR-030 并进入 FR-040。

## 2026-08-15 FR-030-11 抽离 SidebarConversationGroup

- 状态：已完成
- 负责人：Codex
- 基线提交：`969a54f`
- 结果提交：本记录所在提交
- 目标：原样搬运对话分组标题、折叠内容、状态区和会话行列表，形成纯 props 展示边界。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/conversations/components/sidebar-conversation-group.tsx`、本台账。
- 明确禁止：迁移状态/API/localStorage、副作用或 ref、改变 DOM/className/条件/顺序/文案、CSS、资源、路由和依赖。
- 完成结果：分组根节点、标题按钮、状态区和会话行列表原样迁移；折叠持久化、状态、API、ref 与副作用继续由首页回调持有。
- 门禁结果：TypeScript 通过；3 张视觉基线和 2 项行交互均通过，共 `5 passed`；CSS 与 `public` 资源零改动。
- 回滚方式：回滚本记录所在提交即可恢复首页内联分组。
- 下一步唯一入口：FR-030-12，对称抽离 SidebarWorkflowGroup，保持工作流状态、副作用和 localStorage 所有权不变。

## 2026-08-15 FR-030-12 抽离 SidebarWorkflowGroup

- 状态：已完成
- 负责人：Codex
- 基线提交：`2f6e3ed`
- 结果提交：本记录所在提交
- 目标：原样搬运工作流分组标题、折叠内容、工作流行列表与空态入口，形成纯 props 展示边界。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workflows/components/sidebar-workflow-group.tsx`、本台账。
- 明确禁止：迁移状态/API/localStorage、副作用或 ref、改变 DOM/className/条件/顺序/文案、CSS、资源、路由和依赖。
- 完成结果：分组根节点、标题按钮、工作流行列表和空态入口原样迁移；折叠持久化、状态、API、ref 与副作用继续由首页回调持有。
- 门禁结果：TypeScript 通过；3 张视觉基线和 2 项行交互均通过，共 `5 passed`；CSS 与 `public` 资源零改动。
- 回滚方式：回滚本记录所在提交即可恢复首页内联分组。
- 下一步唯一入口：审计并收口 FR-030 的展示边界成果，确认无适合继续独立搬运的无状态叶子后进入 FR-040 controller hooks。

## 2026-08-15 FR-030 阶段收口

- 状态：已完成
- 负责人：Codex
- 基线提交：`f2f5494`
- 结果提交：本记录所在提交
- 审计结论：首页侧栏的资源入口、账户区、主导航、Flow Apps、状态/删除弹窗、会话行与分组、工作流行与分组均已形成无状态组件边界；剩余首页 JSX 主要是工作流画布、右面板、运行/发布弹窗和聊天模块编排，不再属于低风险叶子搬运。
- 规模证据：`frontend/app/page.tsx` 当前为 1928 行，相比 FR-001 清单记录的 2382 行减少 454 行；CSS 和 `public` 资源全阶段零改动。
- 稳定性证据：FR-030 最终门禁为 TypeScript 通过、3 张视觉基线与 2 项侧栏行交互共 `5 passed`；每个子步骤均有独立提交和回滚点。
- 结构约束：所有请求、Store、localStorage、ref、流式状态与副作用仍在原所有者，FR-030 未改变状态模型和事件结果。
- 下一步唯一入口：FR-040-01 先抽离 `useWorkspaceLayoutState`；只搬运侧栏折叠、右栏宽度、终端高度与对应监听/持久化，不触碰会话、工作流或流式链路。

## 2026-08-15 FR-040-01 抽离 useWorkspaceLayoutState

- 状态：已完成
- 负责人：Codex
- 基线提交：`0c57f1b`
- 结果提交：本记录所在提交
- 目标：搬运侧栏开关、右侧面板宽度、终端高度及两个指针拖拽 controller，保持尺寸上下限和监听清理完全一致。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/hooks/use-workspace-layout-state.ts`、本台账。
- 明确禁止：迁移模块 hydration、分组 localStorage、会话/工作流状态、改变 CSS/DOM/事件绑定/尺寸常量、资源、路由和依赖。
- 完成结果：三组布局 state 与两个指针拖拽 callback 已整体迁入 hook；首页只消费尺寸、折叠状态、setter 和事件处理器。
- 等价证据：初始值 `420/258/false`、宽高上下限、直接 CSS 变量更新、body cursor/userSelect、window pointermove/pointerup 的注册和清理顺序完全保留。
- 门禁结果：TypeScript 通过；3 张视觉基线和 2 项侧栏行交互均通过，共 `5 passed`；CSS 与 `public` 资源零改动。
- 回滚方式：回滚本记录所在提交即可恢复首页内联布局 controller。
- 下一步唯一入口：FR-040-02 审计并抽离侧栏折叠持久化 controller；必须保持 hydration 读取时机与 localStorage key 不变。

## 2026-08-15 FR-040-02 抽离 useSidebarCollapseState

- 状态：已完成
- 负责人：Codex
- 基线提交：`d47b4e0`
- 结果提交：本记录所在提交
- 目标：搬运会话/工作流分组折叠状态、hydration 恢复函数和两组持久化 toggle。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/hooks/use-sidebar-collapse-state.ts`、`frontend/e2e/refactor-visual-baseline.spec.ts`、本台账。
- 明确禁止：改变 hydration 完成时机、localStorage key/布尔字符串、DOM/样式/文案、会话和工作流 controller。
- 完成结果：两组折叠 state、hydration 恢复函数和持久化 toggle 已整体迁入 hook；首页 hydration effect 的最终 `setHydrated(true)` 时机保持不变。
- 契约证据：localStorage key、`=== 'true'` 恢复规则与 `String(next)` 写入规则保持一致；新增交互覆盖初始恢复和两组点击持久化。
- 门禁结果：TypeScript 通过；3 张视觉基线与 3 项交互共 `6 passed`；CSS 与 `public` 资源零改动。
- 回滚方式：回滚本记录所在提交即可恢复首页内联折叠 controller。
- 下一步唯一入口：FR-040-03 抽离模块导航/hydration controller，保持 URL `module` 优先级、旧模块兼容写回和 activeModule 持久化时序不变。

## 2026-08-15 FR-040-03 抽离 useWorkspaceModuleController

- 状态：已完成
- 负责人：Codex
- 基线提交：`93d06fd`
- 结果提交：本记录所在提交
- 目标：整体搬运 activeModule、hydrated、首次恢复和后续持久化 effect。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/hooks/use-workspace-module-controller.ts`、`frontend/e2e/refactor-visual-baseline.spec.ts`、本台账。
- 明确禁止：改变 URL `module=workflow` 优先级、合法模块集合、旧 agents/integrations 回退写入、折叠恢复调用顺序、DOM/样式/路由。
- 完成结果：activeModule、hydrated、首次恢复 effect 和后续持久化 effect 已整体迁入 hook；折叠恢复作为稳定 callback 在原顺序执行。
- 契约证据：新增交互分别证明 `?module=workflow` 覆盖已保存 logs，以及旧 agents 值回退并写回 chat；合法模块集合与 hydration 后持久化时序不变。
- 门禁结果：TypeScript 通过；3 张视觉基线与 5 项交互共 `8 passed`；CSS 与 `public` 资源零改动。
- 回滚方式：回滚本记录所在提交即可恢复首页内联模块 controller。
- 下一步唯一入口：FR-040-04 抽离会话列表 controller；先圈定加载、菜单外部关闭、重命名/置顶/删除的完整状态与 API 边界，不触碰聊天流式发送。

## 2026-08-15 FR-040-04 抽离 useConversationListController

- 状态：已完成
- 负责人：Codex
- 基线提交：`d88d27c`
- 结果提交：本记录所在提交
- 目标：整体搬运侧栏会话列表加载、菜单监听、选择、重命名、置顶和删除 controller，保留聊天 Store 的上下文隔离语义。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/conversations/hooks/use-conversation-list-controller.ts`、`frontend/e2e/refactor-visual-baseline.spec.ts`、本台账。
- 明确禁止：迁移聊天流式发送/回退、改变 URL/body/请求次数、生成中会话保护、菜单监听、DOM/样式/文案。
- 完成结果：列表状态、加载 effect、菜单外部关闭监听、重命名 ref/状态、选择/置顶/删除及新建会话回填均迁入 controller；首页保留聊天流式发送和共享删除弹窗编排。
- 请求契约：进入 chat 后列表 GET 仍为 1 次；置顶仍向原 detail URL 发送单次 PATCH `{ pinned: true }`；选择会话仍向原 messages URL 请求 1 次。
- Store 契约：选择时仍先设置 conversation context 并捕获目标 contextKey；响应到达后若目标上下文正在生成则不覆盖，异常时保留本地快照；删除当前会话仍调用 Store `clear()`。
- 事件契约：菜单只在打开时注册 document pointerdown，命中 `[data-conversation-menu]` 外部后关闭，并按原依赖清理；Esc 重命名取消仍通过 ref 阻止 blur 提交。
- 门禁结果：TypeScript 通过；首次全量运行期间宿主长时间暂停导致折叠测试超时，随后该用例单独 `1 passed`，立即完整重跑为 3 张视觉基线与 6 项交互共 `9 passed`；CSS 与 `public` 资源零改动。
- 回滚方式：回滚本记录所在提交即可恢复首页内联会话列表 controller。
- 明日唯一入口：FR-040-05 抽离 `useWorkflowListController`；先为列表 GET、重命名 PATCH、置顶 PATCH、删除 DELETE 和当前工作流回退建立契约门禁，不触碰生成、运行、发布和画布 replay。

## 2026-08-16 FR-040-05-01 迁移 createBlankWorkflow

- 状态：已完成
- 负责人：Codex
- 基线提交：`1da4473`
- 结果提交：本记录所在提交
- 目标：先解除工作流列表 controller 对首页内联空白工作流工厂的反向依赖，为 FR-040-05-02 提供纯模型入口。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/model/workspace-page.ts`、`frontend/e2e/workspace-page-model.spec.ts`、本台账。
- 明确禁止：改变 ID/时间生成、默认文案、节点/边配置、调用时机、DOM、CSS、资源、API、Store。
- 完成结果：空白工作流工厂已迁入 workspace 纯模型；首页所有原调用点改为 import，工厂输出结构与调用时机不变。
- 契约证据：新增测试覆盖默认/自定义名称、`wf_${Date.now()}` ID 时间窗、同值 createdAt/updatedAt、开始/结束节点完整配置和固定边。
- 门禁结果：TypeScript 通过；纯模型定向 `18 passed`；首次合并运行时因本地 3000 服务未启动导致视觉组统一 `ERR_CONNECTION_REFUSED`，随后显式启动本地 Next 服务并重跑视觉/交互 `9 passed`；CSS 与 `public` 资源零改动。
- 回滚方式：回滚本记录所在提交即可恢复首页内联工厂。
- 下一步唯一入口：FR-040-05-02 抽离 `useWorkflowListController`，复用该纯工厂；不触碰生成、运行、发布和画布 replay。

## 2026-08-16 FR-040-05-02 抽离 useWorkflowListController

- 状态：已完成
- 负责人：Codex
- 基线提交：`cbb3bbf`
- 结果提交：本记录所在提交
- 目标：整体搬运工作流列表首次加载、菜单监听、新建/选择/复制、重命名、置顶和删除 controller。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workflows/hooks/use-workflow-list-controller.ts`、`frontend/e2e/refactor-visual-baseline.spec.ts`、本台账。
- 明确禁止：改变 Store 结构、URL/body/请求次数、URL/localStorage 恢复优先级、乐观更新/回滚、最后一项空白回退、生成/运行/发布/save/replay、DOM/CSS/资源。
- 完成结果：首次列表加载、URL/localStorage 恢复、菜单外部监听、新建/选择/复制、重命名、置顶和删除已整体迁入 controller；Store 仍由既有 Execution/Workflow Store 持有，首页继续负责生成、运行、发布、保存和 replay。
- 请求契约：列表 GET 仍为 1 次；Esc 取消重命名为 0 次写请求；提交名称仍单次 PATCH `{ name }`；置顶仍单次 PATCH `{ pinned: true }`；确认删除仍单次 DELETE 原 detail URL。
- 状态契约：`workflowId` URL 参数仍高于 localStorage；命中后仍写回同 key；重命名保持乐观更新、成功替换和失败回滚；删除当前/最后一项仍选择首项或使用同一空白工厂回退。
- 事件契约：菜单只在打开时注册 document pointerdown，外部点击关闭并按原依赖清理；复制和删除打开弹窗前仍先关闭菜单。
- 门禁结果：TypeScript 通过；3 张视觉基线与 7 项交互共 `10 passed`；CSS 与 `public` 资源零改动。本地服务仅用于门禁，验证后已停止。
- 回滚方式：回滚本记录所在提交即可恢复首页内联工作流列表 controller。
- 下一步唯一入口：重新审计 FR-040 剩余成组状态/副作用；优先选择不涉及 SSE、生成、运行、发布或 canvas replay 的 controller，若无安全边界则正式收口 FR-040 并进入 FR-050。

## 2026-08-16 FR-040-06 抽离 useSidebarDeleteController

- 状态：已完成
- 负责人：Codex
- 基线提交：`3bc94be`
- 结果提交：本记录所在提交
- 目标：整体搬运共享侧栏删除目标、删除中锁、Escape 监听和会话/工作流删除分派。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/hooks/use-sidebar-delete-controller.ts`、`frontend/e2e/refactor-visual-baseline.spec.ts`、本台账。
- 明确禁止：改变实际 delete API/controller、重复提交保护、成功/失败关闭规则、Overlay DOM/CSS/文案、SSE/生成/运行/发布。
- 完成结果：删除目标、删除中锁、Escape effect、取消/请求/确认及按 kind 分派已整体迁入 controller；会话和工作流的实际删除实现继续由各自列表 controller 持有。
- 交互契约：弹窗打开且非删除中时才注册 window keydown；Escape 关闭且不发 DELETE；再次打开确认后仅发 1 次 DELETE；删除中仍阻止重复确认和 Escape，只有实际删除返回 true 才清空目标。
- 分派契约：conversation/workflow 仍按同一 `SidebarDeleteTarget.kind` 分派，两个列表 controller 的成功回退和错误 toast 未改变。
- 门禁结果：TypeScript 通过；3 张视觉基线与 7 项交互共 `10 passed`；CSS 与 `public` 资源零改动。本地服务验证后已停止。
- 回滚方式：回滚本记录所在提交即可恢复首页内联删除编排。
- 下一步唯一入口：审计 FR-040 完成定义；剩余 controller 若均涉及生成/运行/发布/SSE/replay 高风险链路，则文档化收口 FR-040，并从最新基线进入 FR-050 页面壳。

## 2026-08-16 FR-040-07 补全 useWorkspaceLayoutState 右栏页签

- 状态：已完成
- 负责人：Codex
- 基线提交：`01e1f9b`
- 结果提交：本记录所在提交
- 目标：将遗漏的右侧面板 `copilot/config` 局部布局状态归入既有布局 hook。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/hooks/use-workspace-layout-state.ts`、`frontend/e2e/refactor-visual-baseline.spec.ts`、本台账。
- 明确禁止：改变默认页签、节点选择跳转配置页签、按钮/DOM/CSS/文案、右面板业务内容、API/Store/SSE。
- 完成结果：右侧面板 `rightTab/setRightTab` 已归入布局 hook；首页、节点选择和运行跳转继续使用同一 setter。
- 交互契约：默认仍为 copilot/“助手”；配置和助手双向切换保持 active class；节点选择与跳转配置的既有调用点未改变。
- 门禁结果：TypeScript 通过；3 张视觉基线与 7 项交互共 `10 passed`；CSS 与 `public` 资源零改动。本地服务验证后已停止。
- 回滚方式：回滚本记录所在提交即可恢复首页局部页签 state。
- 下一步唯一入口：完成 FR-040 阶段收口审计与文档提交；FR-050 从最新基线先抽只接收 props/callback 的工作台侧栏壳，再逐步拆内容区壳。

## 2026-08-16 FR-040 阶段收口

- 状态：已完成
- 负责人：Codex
- 基线提交：`d1b0170`
- 结果提交：本记录所在提交
- 完成边界：`useWorkspaceLayoutState`、`useSidebarCollapseState`、`useWorkspaceModuleController`、`useConversationListController`、`useWorkflowListController`、`useSidebarDeleteController` 已建立；空白工作流工厂作为 controller 依赖迁入纯模型。
- 规模证据：`frontend/app/page.tsx` 当前 1571 行；相比 FR-030 收口的 1928 行减少 357 行，相比 FR-001 的 2382 行减少 811 行。
- 行为证据：最终 TypeScript 通过；纯模型定向最高 `18 passed`；视觉/交互门禁扩展到 3 张截图与 7 项关键交互共 `10 passed`；全阶段 CSS 和 `public` 资源零改动。
- 请求/时序证据：会话与工作流列表请求次数、URL/body、URL/localStorage 优先级、菜单 document 监听、Escape、乐观更新/回滚、删除分派与最后一项回退均有测试或等价搬运记录。
- 明确保留：首页剩余 effect 直接涉及 workflow conversation context、生成/预览、运行/审批、发布、canvas replay/sync、auto-save、全局快捷键和 SSE；依赖清单将其列为高风险核心，FR-040 不拆散其生命周期，待 FR-050 页面壳稳定后按 FR-060/070 的 adapter 与专项门禁处理。
- 回滚策略：每个子步骤均为独立提交；阶段收口仅更新文档，不改变运行时代码。
- 下一步唯一入口：FR-050-01 抽离 `WorkspaceSidebarShell`；只组合已稳定的侧栏组件/controllers props，不新增 wrapper、不移动状态/API/Store，不改变 aside/sidebarBody 的 DOM 直接子级。

## 2026-08-16 FR-050-01 抽离 WorkspaceSidebarShell

- 状态：已完成
- 负责人：Codex
- 基线提交：`a3907b8`
- 结果提交：本记录所在提交
- 目标：将已稳定的侧栏组件组合迁入页面壳，首页只组装 props/callbacks。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/components/workspace-sidebar-shell.tsx`、本台账。
- 明确禁止：新增 wrapper、改变 aside/sidebarBody、直接子级顺序、className、条件、回调、状态/API/Store/localStorage、CSS、资源、文案。
- 完成结果：`aside.simSidebar`、`div.sidebarBody` 及其已稳定子组件组合迁入页面壳；首页仅构造原 props/callbacks 对象并保留 fullscreen 条件。
- DOM 契约：没有新增 wrapper；WorkspacePicker、sidebarBody、SidebarAccountFooter 仍是 aside 直接子级；sidebarBody 内主导航、会话组、Flow Apps、资源、工作流组顺序完全不变。
- 状态契约：所有 controller、Store、API、localStorage、logout 和删除目标仍由原所有者提供；组件只展开 props。
- 门禁结果：TypeScript 通过；3 张视觉基线与 7 项交互共 `10 passed`；CSS 与 `public` 资源零改动。本地服务验证后已停止。
- 回滚方式：回滚本记录所在提交即可恢复首页内联侧栏壳。
- 下一步唯一入口：FR-050-02 抽离 `WorkflowStudioShell`；先定义现有 props/callback 边界，原样迁移 workflowStudio/canvasPane/right panel DOM，不迁移状态、Store、API、SSE 或业务函数。

## 2026-08-16 FR-050-02 抽离 WorkflowStudioShell

- 状态：已完成
- 负责人：Codex
- 基线提交：`db7e54b`
- 结果提交：本记录所在提交
- 目标：原样搬运 workflowStudio、canvasPane、canvas section、terminal 和 right panel 的页面骨架，内容以现有 React 节点槽位注入。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workflows/components/workflow-studio-shell.tsx`、本台账。
- 明确禁止：改变 dynamic import/加载时序、增加 wrapper、改变 className/直接子级/顺序/条件/style CSS 变量、状态/Store/API/SSE/业务函数、CSS/资源。
- 完成结果：workflowStudio、canvasPane、workflowMainGrid、canvas section、terminal resize/slot、right resize/slot 骨架迁入 shell；首页继续创建全部 dynamic 内容节点和业务 props。
- DOM 契约：没有新增 wrapper；直接子级、Fragment、fullscreen 条件、两个 separator、CSS 变量 style 与顺序完全保留。
- 加载契约：TerminalPanel、WorkflowCanvas、WorkflowRightPanel 的 dynamic 声明和实例创建仍在首页，未改成静态 import；RunProgressBar 条件仍由首页计算。
- 门禁结果：TypeScript 通过；3 张视觉基线与 7 项交互共 `10 passed`；CSS 与 `public` 资源零改动。本地服务验证后已停止。
- 回滚方式：回滚本记录所在提交即可恢复首页内联工作流内容壳。
- 下一步唯一入口：FR-050-03 抽离 `WorkspaceContentShell`，只组合 workflow/chat/logs 三个已有内容节点和固定条件，不移动 dialogs/toast 或业务状态；保持 chatModule wrapper 与模块互斥规则。

## 2026-08-16 FR-050-03 抽离 WorkspaceContentShell

- 状态：已完成
- 负责人：Codex
- 基线提交：`de595dc`
- 结果提交：本记录所在提交
- 目标：用无 DOM wrapper 的内容壳固定 main 中 workflow、dialogs、chat、logs、delete、toast 的既有条件和 sibling 顺序。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/components/workspace-content-shell.tsx`、本台账。
- 明确禁止：新增 DOM wrapper、改变 main 直接子级顺序、chatModule wrapper、模块条件、dynamic import、节点创建/业务 props、dialog/toast 状态、CSS/资源。
- 完成结果：无 DOM wrapper 的内容壳已固定 workflow、run dialog、publish dialog、chatModule、logs、delete dialog、toast 的原 sibling 顺序；首页继续创建所有节点和业务 props。
- DOM 契约：workflow/chat/logs 条件互斥规则不变；chatModule 是唯一原有 wrapper；dialogs 和 toast 在 main 中的相对顺序不变；Fragment 不产生节点。
- 加载/状态契约：全部 dynamic 声明、Store/API/SSE 函数、dialog open/close、ChatView cancel/select 和 toast 实例仍由首页创建与持有。
- 门禁结果：TypeScript 通过；发现旧 Next 子进程占用 3000 后，精确清理测试 listener，从干净的 3000 对当前代码重跑 3 张视觉基线与 7 项交互共 `10 passed`；CSS 与 `public` 资源零改动，最终无测试 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复首页内联顶层内容排序。
- 下一步唯一入口：审计并收口 FR-050；若路由页已只负责 controller/业务节点创建与壳 props 组装，则更新依赖清单后进入 FR-060 Store adapter，禁止为了减少行数继续拆散高风险业务函数。

## 2026-08-16 FR-050-04 抽离 ChatWorkspace

- 状态：已完成
- 负责人：Codex
- 基线提交：`c93e05e`
- 结果提交：本记录所在提交
- 目标：按主方案补齐 ChatWorkspace，将 chatModule wrapper 与 ChatView 组合迁入会话 feature。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/conversations/components/chat-workspace.tsx`、`frontend/features/workspace/components/workspace-content-shell.tsx`、本台账。
- 明确禁止：改变 chatModule DOM/className、ChatView props/callback、模块条件、聊天 Store/API/SSE、dynamic 行为、CSS/资源/文案。
- 完成结果：新增 `ChatWorkspace`，由会话 feature 原样持有唯一的 `div.chatModule` wrapper 与 `ChatView`；`WorkspaceContentShell` 只保留 chat 模块条件，不再拥有聊天 DOM。
- DOM/样式契约：`chatModule` className、wrapper 层级、ChatView 在 wrapper 内的位置及 main sibling 顺序均不变；未修改 CSS、公共资源或文案。
- 状态/行为契约：ChatView 的全部 props、取消生成、选择工作流、审批模式和回退回调仍由首页原样创建，未迁移聊天 Store、API 或 SSE 所有权。
- 门禁结果：TypeScript 通过；从干净的 3000 端口执行 3 张视觉基线与 7 项交互共 `10 passed`；测试结束后 3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复 `WorkspaceContentShell` 内联 chatModule wrapper。
- 下一步唯一入口：执行 FR-050-05，抽离只负责 hydration、`simShell` className 与顶层 slots 的 `WorkspaceShell`；不得迁移业务状态或新增 DOM。

## 2026-08-16 FR-050-05 抽离 WorkspaceShell

- 状态：已完成
- 负责人：Codex
- 基线提交：`e795a31`
- 结果提交：本记录所在提交
- 目标：抽离顶层 `WorkspaceShell`，原样持有 hydration 空壳、`main.simShell` 动态 className、sidebar/content 两个 slots。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/components/workspace-shell.tsx`、本台账。
- 明确禁止：新增 DOM wrapper、改变 main/sidebar/content 层级或顺序、fullscreen/collapse/hydration 条件、业务节点创建与 props、状态所有权、CSS/资源/文案。
- 完成结果：新增 `WorkspaceShell`，原样持有 hydration 空壳、`main.simShell` 的折叠/全屏 className，以及 sidebar/content 两个 slots；首页继续创建全部业务节点与 props。
- DOM/样式契约：hydration 未完成时仍只渲染空 `main.simShell`；完成后 main、sidebar、content 的节点层级和顺序不变，未新增 wrapper；未修改 CSS、公共资源或文案。
- 状态/行为契约：`hydrated`、`isFullscreen`、`isSidebarCollapsed` 及其控制器仍由首页持有；fullscreen 下隐藏 sidebar 的条件原样保留。
- 门禁结果：TypeScript 通过；从干净的 3000 端口执行 3 张视觉基线与 7 项交互共 `10 passed`；精确清理测试产生的 node listener 后，3000/3001 无残留。
- 回滚方式：回滚本记录所在提交即可恢复首页内联 hydration 与顶层 main。
- 下一步唯一入口：独立提交 FR-050 阶段收口文档，核对首页职责和依赖清单后进入 FR-060；不得在收口提交中夹带代码。

## 2026-08-16 FR-050 阶段收口

- 状态：已完成
- 负责人：Codex
- 基线提交：`87b6fa9`
- 结果提交：本记录所在提交
- 阶段范围：依次建立 `WorkspaceSidebarShell`、`WorkflowStudioShell`、`WorkspaceContentShell`、`ChatWorkspace`、`WorkspaceShell` 五个稳定壳层边界；FR-030 已完成的侧栏叶子/分组组件继续复用。
- 完成定义核对：首页的可见顶层 DOM 与条件已由壳层固定，`app/page.tsx` 负责页面组合、业务节点 props 与尚未迁移的高风险流程；每个壳步骤均独立提交并推送。
- 规模证据：`frontend/app/page.tsx` 当前 1493 行；相比 FR-040 收口 1571 行减少 78 行，相比 FR-001 的 2382 行减少 889 行。阶段内 CSS、`frontend/public/` 与可见文案零改动。
- 门禁证据：五个步骤均通过 TypeScript；每步从干净端口执行 3 张视觉基线与 7 项交互，均为 `10 passed`；最终无 3000/3001 测试 listener 残留。
- 仍保留的高风险职责：workflow/conversation context、生成与预览、运行与审批、发布、canvas replay/sync、auto-save、全局快捷键、AbortController 和 SSE 生命周期。它们未因壳层拆分而改变所有权或时序。
- FR-060 安全入口：先审计 `workflow`、`execution`、`conversation`、`canvas`、`undo-redo` 的状态字段和消费者；首个代码步骤只能新增兼容 adapter/selector 并迁移一个低风险调用方，禁止一次性重命名、拆分或互相调用 Store。
- 回滚方式：本提交只有文档；代码回滚按 FR-050-01 至 FR-050-05 的独立提交逆序执行。
- 下一步唯一入口：FR-060-01 形成 Store 职责/消费者审计与最小迁移顺序，确认首个 adapter 的冻结契约后再写代码。

## 2026-08-16 FR-060-01 Store 职责与消费者审计

- 状态：已完成
- 负责人：Codex
- 基线提交：`36277a8`
- 结果提交：本记录所在提交
- 目标：在修改 Store 或调用方之前，记录五个核心 Store 的字段职责、直接消费者、跨 Store 耦合、冻结契约和低风险迁移顺序。
- 允许修改的文件：`doc/tech/FRONTEND_STORE_RESPONSIBILITY_INVENTORY.md`、`doc/tech/FRONTEND_MODULE_DEPENDENCY_INVENTORY.md`、本台账。
- 明确禁止：修改任何 TS/TSX、Store、API、hook、组件、CSS、资源、依赖或运行行为。
- 完成结果：新增 Store 职责清单，覆盖 canvas/workspace shell、workflow editor、undo/redo、execution 和 conversation 的字段/动作、直接消费者、既有跨 Store 耦合与冻结契约。
- 审计证据：逐文件读取五个 Store 接口与实现；全局扫描 hook、组件、controller、stream 和 lib 对 Store hook、`getState`、`setState` 的直接调用；确认 `workflow -> undo-redo` 与 `execution -> toast` 两条既有 Store 依赖。
- 安全结论：首个代码步骤选择首页 fullscreen 只读 selector，风险低于画布 mode/instance、workflow 写动作、execution SSE 和 conversation context 写入；adapter 内继续委托 `useCanvasStore`。
- 样式/运行冻结：本步骤只修改 3 份文档，未修改 TS/TSX、CSS、公共资源、依赖或运行行为。
- 回滚方式：回滚本记录所在提交仅移除 FR-060 审计文档，不影响应用代码。
- 下一步唯一入口：FR-060-02 新增 workspace shell Store adapter，只迁移 `app/page.tsx` 的 fullscreen 读取并增加定向契约测试；不得修改 Store 文件、Toolbar 或 WorkflowCanvas。

## 2026-08-16 FR-060-02 Workspace shell fullscreen adapter

- 状态：已完成
- 负责人：Codex
- 基线提交：`e02aa54`
- 结果提交：本记录所在提交
- 目标：新增 workspace feature Store adapter，用命名 selector/hook 隔离首页对 `CanvasStore.isFullscreen` 的直接读取。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/store/use-workspace-shell-store-adapter.ts`、`frontend/e2e/workspace-shell-store-adapter.spec.ts`、Store 职责清单、本台账。
- 明确禁止：修改 `stores/canvas.ts`、CanvasToolbar、WorkflowCanvas、fullscreen 默认值/更新动作、DOM、CSS、资源、文案、其他 Store/API/SSE。
- 完成结果：新增 `selectWorkspaceShellFullscreen` 与 `useWorkspaceShellStoreAdapter`；首页 fullscreen 响应式读取改由 feature adapter 提供，adapter 仍委托原 `useCanvasStore`。
- 边界核对：首页键盘流程中的 `useCanvasStore.getState()` 未迁移；CanvasToolbar、WorkflowCanvas、`stores/canvas.ts` 与其他 Store 均未修改。
- 契约门禁：TypeScript 通过；纯 selector 对 false/true 的透传定向测试 `1 passed`；从干净的 3000 端口执行 3 张视觉基线与 7 项交互共 `10 passed`。
- 样式/资源冻结：CSS 与 `frontend/public/` 零改动；测试结束后精确清理 node listener，3000/3001 无残留。
- 回滚方式：回滚本记录所在提交即可恢复首页直接 fullscreen selector，并移除 adapter 与定向测试。
- 下一步唯一入口：FR-060-03 适配 `WorkflowCanvas` 的 mode 与 ReactFlow instance 读写；先补 selector/action 委托测试，不迁移 CanvasToolbar 或改变实例生命周期。

## 2026-08-16 FR-060-03 Workflow canvas interaction adapter

- 状态：已完成
- 负责人：Codex
- 基线提交：`16386df`
- 结果提交：本记录所在提交
- 目标：新增 workflows feature 画布 adapter，隔离 `WorkflowCanvas` 对 Canvas Store 的 mode、setMode、ReactFlow instance 注册与 drop 时实例读取。
- 允许修改的文件：`frontend/components/workflow/workflow-canvas.tsx`、`frontend/features/workflows/store/use-workflow-canvas-store-adapter.ts`、`frontend/e2e/workflow-canvas-store-adapter.spec.ts`、Store 职责清单、本台账。
- 明确禁止：修改 `stores/canvas.ts`、CanvasToolbar、Workflow Store、ReactFlow props/DOM/style、键盘事件、drop 坐标换算、CSS/资源/文案。
- 完成结果：新增 `useWorkflowCanvasStoreAdapter`，WorkflowCanvas 的 mode、setMode、ReactFlow instance 注册与 drop 时最新 instance 读取均改经 workflows feature adapter；adapter 继续委托旧 Canvas Store。
- 行为契约：H/V 键盘切换、cursor/pan/selection ReactFlow props、onInit 注册、drop 发生时读取最新 instance 及 screenToFlowPosition 时序不变；action 引用未包装。
- 边界核对：CanvasToolbar、Workflow Store、`stores/canvas.ts`、ReactFlow DOM/props/style 与 CSS 均未修改。
- 契约门禁：TypeScript 通过；mode 和 action 引用透传定向测试 `1 passed`；从干净的 3000 端口执行视觉/交互 `10 passed`。
- 资源/环境：CSS 与 `frontend/public/` 零改动；测试结束后精确清理 node listener，3000/3001 无残留。
- 回滚方式：回滚本记录所在提交即可恢复 WorkflowCanvas 对 Canvas Store 的直接调用。
- 下一步唯一入口：FR-060-04 为 CanvasToolbar 增加 canvas/undo 适配边界；先审计 toolbar 的响应式 selector 与 imperative getState，保持按钮、快捷键和自动布局完全不变。

## 2026-08-16 FR-060-04 CanvasToolbar canvas/undo adapter

- 状态：已完成
- 负责人：Codex
- 基线提交：`a27d5cf`
- 结果提交：本记录所在提交
- 目标：新增 workflows feature toolbar adapter，隔离 CanvasToolbar 对 Canvas Store 的 mode/fullscreen/instance 和 UndoRedo Store 的 canUndo/canRedo 读取。
- 允许修改的文件：`frontend/components/workflow/canvas-toolbar.tsx`、`frontend/features/workflows/store/use-workflow-toolbar-store-adapter.ts`、`frontend/e2e/workflow-toolbar-store-adapter.spec.ts`、Store 职责清单、本台账。
- 明确禁止：修改任一 Store、Workflow Store undo/redo 门面、节点读取/自动布局/addBlock、按钮 DOM/className/disabled/title/顺序、键盘行为、CSS/资源/文案。
- 完成结果：新增 `useWorkflowToolbarStoreAdapter`，CanvasToolbar 的 mode/setMode、fullscreen/toggle、最新 instance 读取及 UndoRedo 栈可用态均经 workflows feature adapter 委托旧 Store。
- 行为契约：Canvas action 引用未包装；canUndo/canRedo 仍严格按旧栈长度派生；缩放、fitView 与自动布局仍在执行时读取最新 instance。
- 边界核对：Workflow Store 的 undo/redo、nodes/edges/setNodes/addBlock 与自动布局算法保持原入口；任一 Store、按钮 DOM/className/disabled/title/顺序均未修改。
- 契约门禁：TypeScript 通过；Canvas 值/action 与 UndoRedo 可用态定向测试 `2 passed`；视觉/交互 `10 passed`。
- 样式/环境：CSS 与 `frontend/public/` 零改动；测试结束后精确清理 node listener，3000/3001 无残留。
- 回滚方式：回滚本记录所在提交即可恢复 CanvasToolbar 对 Canvas/UndoRedo Store 的直接访问。
- 下一步唯一入口：FR-060-05 从只读取 `selectedNodeId` 的 workflow 叶子编辑器开始建立 editor selector adapter；先逐一核对消费者，禁止迁移 nodes/edges 写动作或合并大组件。

## 2026-08-16 FR-060-05 Workflow editor selected-node adapter

- 状态：已完成
- 负责人：Codex
- 基线提交：`a5b24f3`
- 结果提交：本记录所在提交
- 目标：新增 workflow editor 只读 selector adapter，迁移 VariablesEditor、EndOutputsEditor、ConditionBuilderEditor 对 `selectedNodeId` 的直接读取。
- 允许修改的文件：上述 3 个 editor、`frontend/features/workflows/store/use-workflow-editor-store-adapter.ts`、`frontend/e2e/workflow-editor-store-adapter.spec.ts`、Store 职责清单、本台账。
- 明确禁止：修改 Workflow Store、nodes/edges、updateNodeData、editor 本地 draft/effect 依赖、DOM/className/文案、CSS/资源或其他消费者。
- 完成结果：新增 `selectWorkflowEditorSelectedNodeId` 与 `useWorkflowEditorSelectedNodeId`，三个叶子 editor 的 selectedNodeId 读取改经 workflows feature adapter。
- 行为契约：null/string 值原样透传；三个 editor 的本地 draft、commit、onChange 与 useEffect 依赖保持原样，切换节点时的同步时机不变。
- 边界核对：Workflow Store、nodes/edges、updateNodeData、其他 workflow 消费者、DOM/className/文案均未修改。
- 契约门禁：TypeScript 通过；selectedNodeId null/string 定向测试 `1 passed`；视觉/交互 `10 passed`。
- 样式/环境：CSS 与 `frontend/public/` 零改动；测试结束后 3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复三个 editor 的直接 selector。
- 下一步唯一入口：FR-060-06 建立 conversation view adapter，先迁移 ChatView 的消息/生成态读取与 edit action；CopilotPanel 必须作为后续独立小批，保持 contextKey 和 stream 写入冻结。

## 2026-08-16 FR-060-06-01 ChatView conversation adapter

- 状态：已完成
- 负责人：Codex
- 基线提交：`e639010`
- 结果提交：本记录所在提交
- 目标：新增 conversations feature 只读/单动作 adapter，迁移 ChatView 的 messages、isGenerating、generationSteps、generationActivities 与 editUserMessage。
- 允许修改的文件：`frontend/components/workspace/chat-view.tsx`、`frontend/features/conversations/store/use-conversation-view-store-adapter.ts`、`frontend/e2e/conversation-view-store-adapter.spec.ts`、Store 职责清单、本台账。
- 明确禁止：修改 Conversation Store、contextKey/snapshot/localStorage、任何 stream hook、CopilotPanel、消息排序/滚动/编辑行为、DOM/CSS/资源/文案。
- 完成结果：新增 `useConversationViewStoreAdapter`，ChatView 的 messages、isGenerating、generationSteps、generationActivities 与 editUserMessage 改经 conversations feature adapter。
- 行为契约：四组数据与 edit action 引用原样透传；消息复制排序、生成态派生、滚动 effect、编辑/回退调用时机均不变。
- 边界核对：Conversation Store、contextKey/snapshot/localStorage、两个 stream hook、CopilotPanel、DOM/CSS/文案均未修改。
- 契约门禁：TypeScript 通过；集合/生成态/action 引用定向测试 `1 passed`；含会话选择与消息映射的视觉/交互 `10 passed`。
- 样式/环境：CSS 与 `frontend/public/` 零改动；测试结束后 3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复 ChatView 的五个直接 selector。
- 下一步唯一入口：FR-060-06-02 复用 conversation view adapter 迁移 CopilotPanel；不得扩大到 stream 写入、context controller 或首页 imperative getState。

## 2026-08-16 FR-060-06-02 CopilotPanel conversation adapter

- 状态：已完成
- 负责人：Codex
- 基线提交：`6093f68`
- 结果提交：本记录所在提交
- 目标：在既有 conversation view adapter 中增加 Copilot 专用组合 hook，迁移 messages、generationSteps、generationActivities 与 editUserMessage 四个既有订阅。
- 允许修改的文件：`frontend/components/workspace/copilot-panel.tsx`、既有 conversation view adapter/定向测试、Store 职责清单、本台账。
- 明确禁止：新增 isGenerating 订阅、修改 Conversation Store、workflow 生成状态、stream/context、排序/滚动/编辑、DOM/CSS/资源/文案。
- 完成结果：在既有 adapter 中新增 `useConversationCopilotStoreAdapter`，CopilotPanel 的 messages、generationSteps、generationActivities 与 editUserMessage 已迁移。
- 订阅契约：专用组合 hook 只调用原四个 selector，没有订阅 ChatView 使用的 isGenerating；数组与 action 引用保持原样。
- 边界核对：workflow 生成状态仍来自原 props；Conversation Store、stream/context、排序/滚动/编辑、DOM/CSS/文案均未修改。
- 契约门禁：TypeScript 通过；共用 selector 引用定向测试 `1 passed`；视觉/交互 `10 passed`。
- 样式/环境：CSS 与 `frontend/public/` 零改动；测试结束后 3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复 CopilotPanel 的四个直接 selector。
- 下一步唯一入口：FR-060-07 审计 execution list/read adapter 的最小调用方，优先 workflow list controller；不得迁移 `use-workflow-stream` 的 getState/setState 或 Store 内 API。

## 2026-08-16 FR-060-07-01 Workflow list execution read adapter

- 状态：已完成
- 负责人：Codex
- 基线提交：`eb87c87`
- 结果提交：本记录所在提交
- 目标：新增 workflows feature execution 只读 adapter，隔离 `useWorkflowListController` 对当前 execution workflow ID 的四处 imperative 读取。
- 允许修改的文件：`frontend/features/workflows/hooks/use-workflow-list-controller.ts`、`frontend/features/workflows/store/workflow-execution-store-adapter.ts`、`frontend/e2e/workflow-execution-store-adapter.spec.ts`、Store 职责清单、本台账。
- 明确禁止：修改 Execution Store、Store 内 API、`use-workflow-stream`、setWorkflow 注入、重命名/置顶/删除请求与乐观回滚时序、CSS/资源/DOM/文案。
- 完成结果：新增 `selectExecutionWorkflowId` 与 `getActiveExecutionWorkflowId`，workflow list controller 的四处当前 workflow ID 读取改经 workflows feature adapter。
- 时序契约：重命名成功、重命名回滚、置顶成功与删除成功仍分别在异步结果到达时读取最新 Store state；null 与 ID 语义不变。
- 边界核对：Execution Store、Store 内 API、`use-workflow-stream`、setWorkflow 注入、HTTP 请求、乐观更新/回滚、Toast、DOM/CSS/文案均未修改。
- 契约门禁：TypeScript 通过；adapter null/id 与 workflows API 定向测试 `4 passed`；视觉/交互 `10 passed`。
- 样式/环境：CSS 与 `frontend/public/` 零改动；测试结束后 3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复 controller 对 Execution Store 的四处直接读取。
- 下一步唯一入口：审计 FR-060-07 是否还有不涉及 API/SSE 写入的 execution 只读调用方；若首页响应式运行视图可独立适配，则拆为 FR-060-07-02，否则进入 FR-060-08 阶段审计。

## 2026-08-16 FR-060-07-02 Workflow execution page adapter

- 状态：已完成
- 负责人：Codex
- 基线提交：`31a9854`
- 结果提交：本记录所在提交
- 目标：新增 workflows feature page adapter，隔离首页对 Execution Store 响应式 state/actions 的整组直接解构，同时保持旧 whole-store 订阅范围。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workflows/store/use-workflow-execution-page-store-adapter.ts`、`frontend/e2e/workflow-execution-page-store-adapter.spec.ts`、Store 职责清单、本台账。
- 明确禁止：改为细粒度 selector、修改 Store/state/action、首页 approval imperative `getState`、Store API/SSE、effect 依赖与调用时序、DOM/CSS/资源/文案。
- 完成结果：新增 `useWorkflowExecutionPageStoreAdapter`，首页原有 19 个 Execution state/action 字段改经 workflows feature adapter 映射。
- 订阅/引用契约：adapter 内仍无 selector 调用 `useExecutionStore()`，保留旧 whole-store 订阅；返回字段和 action 均为原引用，没有包装或缓存。
- 边界核对：首页 approval 的 imperative getState/setWorkflowRun/loadWorkflowRuns、Execution Store 内 API、`use-workflow-stream`、所有 effect 依赖与调用时序未修改。
- 契约门禁：TypeScript 通过；代表性 state/action 引用映射定向测试 `1 passed`；视觉/交互 `10 passed`。
- 样式/环境：CSS 与 `frontend/public/` 零改动；测试结束后 3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复首页直接 `useExecutionStore()` 解构。
- 下一步唯一入口：FR-060-08 阶段审计，核对剩余直接 Store 调用均属于明确冻结的 workflow 写操作、conversation context/stream、execution approval/SSE/API 或既有跨 Store 协作；仅文档收口后进入 FR-070。

## 2026-08-16 FR-060-06-03 Conversation context ID read adapter

- 状态：已完成
- 负责人：Codex
- 基线提交：`f066957`
- 结果提交：本记录所在提交
- 目标：补齐审计发现的首页 `conversationId` 单字段响应式读取，通过 conversations feature context adapter 隔离直接 selector。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/conversations/store/use-conversation-context-store-adapter.ts`、`frontend/e2e/conversation-context-store-adapter.spec.ts`、Store 职责清单、本台账。
- 明确禁止：修改 Conversation Store、首页任何 imperative getState、contextKey/snapshot/promote/stream、消息发送参数、DOM/CSS/资源/文案。
- 完成结果：新增 `selectCurrentConversationId` 与 `useCurrentConversationId`，首页唯一的 conversationId 响应式读取改经 conversations feature adapter。
- 行为契约：null/string 值原样透传；聊天发送的 conversationId 参数与侧栏 currentConversationId props 仍使用同一响应式值。
- 边界核对：Conversation Store、首页所有 imperative getState、contextKey/snapshot/promote/stream、DOM/CSS/文案均未修改。
- 契约门禁：TypeScript 通过；context adapter 与 conversations API 定向测试 `3 passed`；视觉/交互 `10 passed`。
- 样式/环境：CSS 与 `frontend/public/` 零改动；测试结束后 3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复首页 direct conversationId selector。
- 下一步唯一入口：FR-060-05-02 迁移首页 undo/redo 可用态只读 selector；不得迁移 workflow undo/redo 动作、快捷键、snapshot 或 Store 跨调用。

## 2026-08-16 FR-060-05-02 Workflow history availability adapter

- 状态：已完成
- 负责人：Codex
- 基线提交：`efd82b1`
- 结果提交：本记录所在提交
- 目标：新增 workflow history 只读 adapter，将首页对 undoStack/redoStack 的直接订阅收敛为 canUndo/canRedo。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workflows/store/use-workflow-history-store-adapter.ts`、`frontend/e2e/workflow-history-store-adapter.spec.ts`、Store 职责清单、本台账。
- 明确禁止：修改 UndoRedo/Workflow Store、栈内容/深拷贝/最大长度、undo/redo action、快捷键与 snapshot 时序、CanvasToolbar、DOM/CSS/资源/文案。
- 完成结果：新增 `selectWorkflowCanUndo`、`selectWorkflowCanRedo` 与 `useWorkflowHistoryAvailability`，首页不再直接订阅两个完整快照栈。
- 行为契约：canUndo/canRedo 仍严格由对应旧栈 length 是否大于零派生；空/非空四种结果与旧实现一致。
- 边界核对：UndoRedo/Workflow Store、栈内容与深拷贝、undo/redo action、快捷键、snapshot 时序、CanvasToolbar、DOM/CSS/文案均未修改。
- 契约门禁：TypeScript 通过；空/非空派生定向测试 `1 passed`；视觉/交互 `10 passed`。
- 样式/环境：CSS 与 `frontend/public/` 零改动；测试结束后 3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复首页对 undoStack/redoStack 的直接订阅。
- 下一步唯一入口：FR-060-08 重新扫描 Store 直连并按风险分类，独立文档收口；不得在审计提交中夹带代码。

## 2026-08-16 FR-060-08 Store adapter 阶段收口

- 状态：已完成
- 负责人：Codex
- 基线提交：`18a407a`
- 结果提交：本记录所在提交
- 审计范围：重新全局扫描 Workflow、Execution、Conversation、Canvas、UndoRedo Store 的 hook/import/getState/setState；核对所有 adapter 文件、调用方和既有跨 Store 依赖。
- 完成结果：架构指定的 workflow-editor、workflow-run、conversation、workspace-shell 四个责任域均已有 feature adapter；低风险视图/selector/action 引用已渐进迁移。
- 剩余直连：仅保留 workflow/ReactFlow 写操作与 snapshot/replay、conversation context/后台快照/stream、execution approval/SSE/API，以及既有 workflow→undo-redo、execution→toast 协作；均已写入 Store 清单并分配到高风险专项。
- 阶段门禁：所有代码步骤分别通过 TypeScript、定向测试和视觉/交互 `10 passed`；本收口提交只修改文档；FR-060 全阶段 CSS、`frontend/public/`、DOM 与文案零改动。
- 安全结论：禁止在 FR-070 的低风险页面拆分中顺带修改上述 Store/SSE/context 核心；工作流节点面板与编辑器核心到其风险顺序时单独建立门禁。
- 回滚方式：本提交仅文档；各 adapter 可按进度表独立逆序回滚。
- 下一步唯一入口：FR-070-01 工作区设置页；先审计 415 行页面的状态/API/DOM 边界，优先抽纯 model 或无状态展示块，保持现有设计稿样式完全不变。

## 2026-08-16 FR-070-01-01 工作区设置页审计

- 状态：已完成
- 负责人：Codex
- 基线提交：`db7e7de`
- 结果提交：本记录所在提交
- 审计范围：完整读取约 415 行设置页、workspace API 门面、成员生命周期 E2E、两张设置页视觉基线、三份页面 CSS 与 workspace-ui 图片资源清单。
- 完成结果：新增工作区设置专项清单，固定视觉/DOM、权限、加载、切换、邀请、成员、审计导出和确认弹窗契约，并给出九个独立步骤。
- 设计稿保护：明确记录 icon 必须缩小嵌入方框、工作区下拉必须保持当前向下偏移和层级；三份 CSS 与 `public/workspace-ui/**` 全阶段冻结。
- 安全结论：首个代码步骤只迁 roles/labels/time/download/search/filter 等纯 model；state/effect/API/JSX 全部留在原页。
- 运行门禁：本步骤只修改文档，不运行应用代码测试；CSS、资源、TS/TSX 零改动。
- 回滚方式：回滚本记录所在提交只移除专项清单与台账，不影响页面。
- 下一步唯一入口：FR-070-01-02 迁移纯 model 并补定向测试；不得移动 JSX、state、effect、API 或修改样式。

## 2026-08-16 FR-070-01-02 工作区设置纯 model

- 状态：已完成
- 负责人：Codex
- 基线提交：`a7e4f8f`
- 结果提交：本记录所在提交
- 目标：迁移角色/审计标签、时间/下载名、审计 query、成员过滤与待处理邀请等纯逻辑到 workspaces feature model。
- 允许修改的文件：`frontend/app/settings/workspace/page.tsx`、`frontend/features/workspaces/model/workspace-settings.ts`、`frontend/e2e/workspace-settings-model.spec.ts`、专项清单、本台账。
- 明确禁止：移动或修改 JSX、state、effect、API/controller、权限条件、DOM/className/文案、CSS、workspace-ui 资源和依赖。
- 完成结果：新增 workspace settings 纯 model，迁移完整角色/审计映射、时间、下载文件名、审计 query、成员检索和待处理邀请派生；页面改为调用命名函数。
- 等价契约：角色和未知 action/resource fallback、URLSearchParams 字段/编码、成员空查询原数组引用、待处理判定、非法时间 fallback、文件名非法字符与 60 字符截断均有定向测试。
- 页面边界：22 组 state、load/switch/invite/member/audit controller、全部 JSX/权限条件和 API 调用未移动；重复 invitation filter 仅替换为同一 useMemo 派生数组。
- 门禁结果：TypeScript 通过；model 与 workspace API `7 passed`；三张视觉基线与七项交互 `10 passed`，两张设置页截图零差异。
- 样式/资源冻结：三份设置页 CSS 与 `frontend/public/workspace-ui/**` 零改动；icon 方框比例和下拉位置保持；3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复页面内联纯函数与重复邀请过滤。
- 下一步唯一入口：FR-070-01-03 抽离 ConfirmationDialog，只搬运原 modal DOM 与 props/callback；不得修改 overlay/stopPropagation/disabled/className/文案或 confirmation controller。

## 2026-08-16 FR-070-01-03 抽离 WorkspaceConfirmationDialog

- 状态：已完成
- 负责人：Codex
- 基线提交：`5c7d4de`
- 结果提交：本记录所在提交
- 目标：将设置页确认弹窗原样迁入 workspaces feature component，页面继续持有 confirmation/confirming 与执行 controller。
- 允许修改的文件：设置页、`frontend/features/workspaces/components/workspace-confirmation-dialog.tsx`、视觉/交互基线 spec、专项清单、本台账。
- 明确禁止：改变 overlay/dialog DOM、stopPropagation、overlay/关闭/取消/确认事件、disabled、className、aria、图标、文案、confirmation 闭包与错误处理、CSS/资源。
- 完成结果：新增 `WorkspaceConfirmationDialog` 与导出的 confirmation 类型，原样持有 overlay、dialog、关闭按钮、警告图标、标题/描述和 footer；页面只传 state 与 controller callbacks。
- DOM/事件契约：根元素、直接子级、className、role/aria、stopPropagation、overlay/关闭/取消/确认事件、confirming 文案与 disabled 均保持。
- controller 边界：confirmation 闭包、executeConfirmation、错误 notice、setConfirming 和 setConfirmation 仍由页面持有，未迁移任何 API。
- 门禁增强：新增真实设置页 pending invitation mock，验证 dialog 内点击不关闭、overlay 与取消按钮关闭；TypeScript 通过，三张视觉基线与八项交互共 `11 passed`。
- 样式/资源冻结：三份 CSS 与 workspace-ui 资源零改动，icon 比例、下拉位置和关闭弹窗视觉不变；3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复页面内联 modal，并移除新增交互用例。
- 下一步唯一入口：FR-070-01-04 抽离 InvitationsSection；只接收 props/callbacks，必须原样保留邀请 icon 方框、两列 DOM、form/testid、token box 和 pending list 条件。

## 2026-08-16 FR-070-01-04 抽离 WorkspaceInvitationsSection

- 状态：已完成
- 负责人：Codex
- 基线提交：`61a56d8`
- 结果提交：本记录所在提交
- 目标：将邀请成员与待处理两张卡原样迁入 workspaces feature component，页面继续持有 API/state/confirmation/browser side effects。
- 允许修改的文件：设置页、`frontend/features/workspaces/components/workspace-invitations-section.tsx`、专项清单、本台账。
- 明确禁止：改变 settingsGrid/两卡 DOM、cardIcon 方框与图片、form 字段/默认值/testid、token 条件、pending empty/row/actions、button 属性/文案、CSS/资源/API/state。
- 完成结果：新增 `WorkspaceInvitationsSection`，原样持有 settingsGrid、邀请卡、待处理卡、form、token box、empty 和 invitation rows；页面按原条件渲染并注入数据/callbacks。
- 设计稿契约：invite/inbox 小 icon 继续嵌入 `cardIcon` 方框，图片路径与 DOM 层级不变；两列布局、下拉位置和全页视觉无差异。
- 行为契约：form/testid/defaultValue/required、token 来源工作区条件、复制/打开、重发/撤销按钮与 pending 判定不变；页面继续持有 invite/resend/revoke/load、confirmation、clipboard/window。
- 门禁结果：TypeScript 通过；包含设置页两张截图与确认弹窗行为的完整视觉/交互 `11 passed`。
- 样式/资源冻结：三份 CSS 与 workspace-ui 资源零改动；3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复页面内联两张邀请卡。
- 下一步唯一入口：FR-070-01-05 抽离 MembersSection；页面继续持有 member query/state、角色变更、移交/移除 confirmation 与 API，严格保持成员 icon 方框、权限 disabled 和表格 DOM。

## 2026-08-16 FR-070-01-05 抽离 WorkspaceMembersSection

- 状态：已完成
- 负责人：Codex
- 基线提交：`7f85282`
- 结果提交：本记录所在提交
- 目标：原样迁移成员标题/搜索/表格/角色/actions，并把既有 disabled 表达式抽成可测试的纯权限谓词。
- 允许修改的文件：设置页、workspace settings model/测试、`frontend/features/workspaces/components/workspace-members-section.tsx`、专项清单、本台账。
- 明确禁止：改变成员 icon 方框、表格/row DOM、select options/value/testid、权限结果、移交/移除展示、query/state、API/confirmation、CSS/资源/文案。
- 完成结果：新增 `WorkspaceMembersSection`，原样持有成员 cardHeading、搜索、表头、rows、role select 与 actions；页面按 members section 条件渲染并注入 state/callbacks。
- 权限契约：既有 disabled 表达式提炼为 `isWorkspaceMemberRoleDisabled`；不可管理、owner、admin 自身、admin 对 admin、admin 对普通成员与 owner 管理普通成员均有定向断言。
- 设计稿/DOM：members 小 icon 继续嵌入 cardIcon 方框；表格直接子级、option 顺序、testid、owner note、transfer/remove 条件与文案不变。
- controller 边界：memberQuery、changeMemberRole、transfer、remove confirmation/load/API 仍由页面持有。
- 门禁结果：TypeScript 通过；workspace model `5 passed`；完整视觉/交互 `11 passed`。
- 样式/资源冻结：三份 CSS 与 workspace-ui 资源零改动；3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复内联成员卡和权限表达式。
- 下一步唯一入口：FR-070-01-06 抽离 AuditSection；只接收 filters/logs 与 callbacks，保持 select options/query 字段、清除条件、导出按钮、日志 DOM 和权限条件。

## 2026-08-16 FR-070-01-06 抽离 WorkspaceAuditSection

- 状态：已完成
- 负责人：Codex
- 基线提交：`6d2ee27`
- 结果提交：本记录所在提交
- 目标：原样迁移安全审计标题、导出按钮、两项筛选、清除按钮和日志列表，并增加筛选/清除交互门禁。
- 允许修改的文件：设置页、`frontend/features/workspaces/components/workspace-audit-section.tsx`、视觉/交互 baseline、专项清单、本台账。
- 明确禁止：改变 section/card DOM、select options/value/testid、清除条件、日志 label/time、导出行为/query/API/Blob、权限条件、CSS/资源/文案。
- 完成结果：新增 `WorkspaceAuditSection`，原样持有 cardHeading、导出按钮、action/resource filters、清除按钮、empty 与 log rows；页面按 security/canReadAudit 条件渲染并注入 callbacks。
- DOM/数据契约：select testid/value/options/顺序、清除显示条件、日志 action/resource/time label、列表 DOM 与文案不变。
- controller 边界：audit state、section/load effect、buildWorkspaceAuditSearch、getWorkspaceAuditLogs、export POST/CSRF/header/Blob URL/文件名均留在页面/API 门面。
- 门禁增强：新增 security tab 交互，验证两项筛选选择与清除复位；TypeScript 通过，三张视觉基线与九项交互共 `12 passed`。
- 样式/资源冻结：三份 CSS 与 workspace-ui 资源零改动；3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复页面内联 audit card 和移除新增交互测试。
- 下一步唯一入口：FR-070-01-07 抽离 WorkspaceSettingsShell；必须保留 settingsLayout/settingsContent、返回按钮、标题/tab icon 方框、工作区下拉位置/层级、notice、summary 和 leave 条件，页面持有 router/menu/section/switch/leave。

## 2026-08-16 FR-070-01-07 抽离 WorkspaceSettingsShell

- 状态：已完成
- 负责人：Codex
- 基线提交：`7c9e602`
- 结果提交：本记录所在提交
- 目标：原样迁移 settingsLayout/settingsContent 顶层壳、返回、标题、tabs、heading/工作区下拉、notice 和 summary，以 children 接收已拆三块内容。
- 允许修改的文件：设置页、`frontend/features/workspaces/components/workspace-settings-shell.tsx`、专项清单、本台账。
- 明确禁止：新增 wrapper、改变父子层级/顺序、title/tab icon 方框、dropdown DOM/位置/z-index、aria/disabled、notice/summary/leave 条件、router/menu/section/switch/leave 状态与时序、CSS/资源/文案。
- 完成结果：新增 `WorkspaceSettingsShell`，原样持有 settingsLayout/settingsContent、返回按钮、标题、tabs、settingsHeading/工作区下拉、notice 与 summary；三个已拆内容区作为 children 仍位于 summary 后。
- DOM/设计稿契约：未新增 wrapper；父子层级/顺序、title/tab icon 方框、图片路径、aria/disabled、下拉 options DOM 和 summary/leave 条件不变。
- controller 边界：router.push、section、workspaceMenuOpen、switchTo、leaveWorkspace 与全部数据仍由页面持有并通过 callbacks 注入。
- 门禁结果：TypeScript 通过；设置页/下拉两张截图、security filter 和完整交互共 `12 passed`，下拉向下偏移和层级零差异。
- 样式/资源冻结：三份 CSS 与 workspace-ui 资源零改动；3000/3001 无 listener 残留。
- 回滚方式：回滚本记录所在提交即可恢复页面内联顶层设置壳。
- 下一步唯一入口：FR-070-01-08 重新审计剩余约束与 controller；只有 load/switch/invite/member/audit/confirmation 能作为单一 hook 保持闭包和 effect 时序时才迁移，否则记录保留并直接阶段收口。

## 2026-08-16 FR-070-01-08-00 工作区设置 controller 审计

- 状态：已完成
- 负责人：Codex
- 基线提交：`57cca7a`
- 结果提交：本记录所在提交
- 审计证据：设置页现为约 259 行；逐一映射 17 组 state、7 项派生、load/effect/switch、邀请、成员、审计、confirmation 之间的闭包依赖。
- 结论：拆成多个 hook 会暴露并交叉传递 load/setNotice/setConfirmation/workspaceId；选择单一 controller 整体搬运连续逻辑，能保持调用顺序并避免新增跨 hook 编排。
- 页面保留：useRouter、返回工作台、clipboard、window.open 和四个组件的 JSX props 组装。
- hook 输入：仅 `onLeaveWorkspace`；hook 输出为现有组件所需 state/derived/setters/actions，不新增业务抽象。
- 明确禁止：controller 迁移时重排/合并请求、优化 effect dependencies、改变错误处理、拆 confirmation 闭包、修改 JSX/CSS/资源。
- 运行门禁：本步骤只修改文档，TS/TSX/CSS/public 零改动。
- 下一步唯一入口：FR-070-01-08-01 新增 `useWorkspaceSettingsController` 并整体搬运；补 mocked controller 关键行为后运行 API、视觉/交互门禁。

## 2026-08-16 FR-070-01-08-01 抽离 useWorkspaceSettingsController

- 状态：已完成
- 负责人：Codex
- 基线提交：`e8fc837`
- 结果提交：本记录所在提交
- 目标：整体搬运连续的 state/derived/load/effect/actions 到单一 workspaces feature hook，页面只保留 router、clipboard/window 与组件 props 组合。
- 允许修改的文件：设置页、`frontend/features/workspaces/hooks/use-workspace-settings-controller.ts`、视觉/交互 baseline、专项清单、本台账。
- 明确禁止：重排 state/Promise.all/条件请求、优化 effect dependencies、改变 localStorage/token/URL/Blob、请求/API/错误文案、confirmation onConfirm/confirming、组件 DOM/CSS/资源。
- 实际修改：新增单一 `useWorkspaceSettingsController`，整体接管原 17 组 state、派生、load/effect 和全部数据 actions；设置页由约 259 行降至 122 行，只保留 router、clipboard/window 与四个组件的 props 组合。
- 行为等价：state 声明、Promise.all/条件加载、effect dependencies、localStorage/token/URL/Blob、错误文案与 confirmation onConfirm 闭包保持原顺序；邀请撤销与成员移除的 confirmation 创建也进入同一闭包边界。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：workspace settings model/API `8 passed`，请求路径、audit query、筛选/权限纯函数保持。
- E2E 与视觉：完整视觉/交互套件 `12 passed`；三张冻结截图一致，并覆盖工作区下拉、审计筛选、确认框 overlay/cancel，以及真实 mock DELETE 后重新加载邀请列表。
- 样式冻结检查：相对 `e8fc837` 未修改任何 `frontend/**/*.css` 或 `frontend/public/**` 文件。
- 浏览器/运行检查：Next 页面编译成功，设置页和首页测试路由正常；测试结束后开发服务器与临时结果已清理。
- 已知风险：controller 仍按冻结基线保留 effect 的现有闭包依赖；本阶段不做依赖优化，避免改变请求次数/时序。
- 回滚方式：`git revert <FR-070-01-08-01 结果提交>`。
- 下一步唯一入口：FR-070-01-09 只做职责、行数、API 直连、CSS/public 和全量门禁复扫，以独立文档提交关闭工作区设置阶段。

## 2026-08-16 FR-070-01-09 工作区设置阶段收口

- 状态：已完成
- 负责人：Codex
- 基线提交：`3fc0c84`
- 结果提交：本记录所在提交
- 修改范围：仅专项清单、模块依赖清单和本台账；运行代码、测试、CSS 与 public 零改动。
- 职责复扫：入口由初始约 415 行降至 122 行，只导入 feature components/controller，并保留 router、clipboard、window.open 与 props 组合；无 React state/effect、直接 API 或 model 业务调用。
- feature 边界：5 个展示组件、1 个纯 model、1 个 API 门面和 1 个单一 controller 均位于 `features/workspaces`；controller 独占连续的数据/副作用闭包，页面不再编排 load/confirmation。
- 门禁证据：代码基线 `3fc0c84` 已通过 TypeScript、model/API `8 passed`、完整视觉/交互 `12 passed`；三张冻结截图一致，mock DELETE/reload 与 audit filters 通过。
- 样式冻结：`git diff --name-only e8fc837 -- 'frontend/**/*.css' 'frontend/public/**'` 无输出；FR-070-01 全阶段未修改 `workspace.css`、`actions.css`、`workspace-ratio.css` 或 workspace UI 资源。
- 请求与副作用：页面无直接数据请求；API 路径/audit query 契约由定向测试覆盖，controller 保持 localStorage、token URL、Blob URL 与确认闭包时序。
- 遗留风险：现有 effect dependencies 作为行为基线保留；若未来修正请求竞争或闭包依赖，必须作为功能改造另立步骤，不并入无样式重构。
- 回滚方式：文档提交可单独 `git revert <FR-070-01-09 结果提交>`；代码回滚点为 `3fc0c84`。
- 下一步唯一入口：FR-070-02-01 文件页审计；先冻结 496 行页面的上传、搜索、菜单、删除与预览行为，以及 758 行 `page.css` 依赖，再决定最小拆分顺序，禁止先改代码。

## 2026-08-16 FR-070-02-01 文件页审计

- 状态：已完成
- 负责人：Codex
- 基线提交：`249c414`
- 结果提交：本记录所在提交
- 修改范围：新增 `doc/tech/FRONTEND_FILES_INVENTORY.md`，同步模块依赖清单与本台账；运行代码、测试、CSS/public 零改动。
- 页面证据：`app/files/page.tsx` 496 行，包含 DTO/model helpers、22 组 state、1 个 file input ref、load/防抖/过滤排序统计、8 类请求/下载入口、文件夹导航和全部 JSX。
- 样式证据：`page.css` 758 行；文件行通过七列 grid、`display: contents`、footer `nth-child` 和 hover/focus 后代选择器绑定 DOM，overlay z-index 与响应式 grid 也必须冻结。
- 测试缺口：现有完整视觉/交互套件没有 `/files`；代码迁移前必须先新增文件页 mock、桌面截图和关键交互/请求门禁。
- 请求冻结：完整记录 list/upload/create/folder/delete/content/download 的路径、method、query/body/header、reload 与错误时序。
- 迁移结论：采用 baseline → pure model/types → API 门面 → Header/Stats/Controls → FileList → Dialogs → controller audit/code → close 九步顺序；禁止先整体搬页或改 CSS。
- 运行门禁：本步骤只改文档，TS/TSX/CSS/public 零改动；`git diff --check` 必须通过。
- 回滚方式：`git revert <FR-070-02-01 结果提交>`。
- 下一步唯一入口：FR-070-02-02 文件页冻结基线；只允许新增/更新测试和截图，不改生产代码或样式。

## 2026-08-16 FR-070-02-02 文件页冻结基线

- 状态：已完成
- 负责人：Codex
- 基线提交：`2405fcc`
- 结果提交：本记录所在提交
- 目标：在任何文件页生产代码迁移前，冻结桌面视觉、DOM 与关键请求/交互语义。
- 允许修改：`frontend/e2e/refactor-visual-baseline.spec.ts`、对应新截图、文件页专项清单与本台账。
- 明确禁止：修改 `app/files/page.tsx`、`page.css`、其他生产代码、依赖、可见文案或现有截图。
- 实际修改：为完整视觉/交互套件增加稳定文件夹/文本文件 mock、`files-page.png` 桌面截图和 4 个文件页用例；生产代码零改动。
- 覆盖结果：验证下载 href、250ms trim 搜索 query、类型/归属过滤、排序方向、Enter 文件夹导航/根返回、文件/文件夹创建路径与 body、multipart 上传、内容 GET/PUT、删除 overlay cancel/DELETE/reload。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向门禁：文件页 `4 passed`；扩展后的完整视觉/交互套件由 `12` 提升为 `16 passed`，原三张截图继续一致。
- 视觉人工核对：1440×900 文件页截图中的 header、统计、controls、七列列表、文件夹/文件图标与 action 位置符合当前实现，作为后续冻结基线。
- 样式冻结：相对 `2405fcc` 未修改任何生产代码、CSS 或 public 资源；仅新增测试与测试截图。
- 可访问性记录：现有 create/delete section 虽有 dialog role 但无 accessible name；测试按冻结 class 容器与内部 heading 定位，本步骤不顺带修行为/DOM。
- 浏览器检查：Next `/files` 编译并加载成功，所有 mock 请求命中预期方法/路径；测试服务器与临时结果已清理。
- 回滚方式：`git revert <FR-070-02-02 结果提交>`。
- 下一步唯一入口：FR-070-02-03 只迁移 DTO、filters 与确定性 size/kind/type/editable/filter-sort-stats 纯 model 并补测试；不得移动 JSX、state、effect、API 或修改样式。

## 2026-08-16 FR-070-02-03 文件页纯 model/types

- 状态：已完成
- 负责人：Codex
- 基线提交：`c6136da`
- 结果提交：本记录所在提交
- 目标：迁移 DTO、筛选项和确定性 size/kind/type/editable/filter-sort-stats 逻辑，建立无 React/DOM/API 副作用的 files model。
- 允许修改：文件页、`features/files/model/files.ts`、纯函数测试、专项清单和本台账。
- 明确禁止：移动或修改 JSX、22 组 state、ref、effect、load/actions/fetch、DOM/className/文案、CSS/public、依赖。
- 实际修改：新增 116 行 files 纯 model，迁移 DTO、scope/sort types、type filters、size/extension/folder/kind/type/editable、filter-sort 和 stats；页面仅替换 import 与两个 useMemo 调用，降至 410 行。
- 纯函数等价：保留 MIME/扩展名判断优先级、PDF 标签颜色、editable allowlist、缺省 team、chat source、文件夹优先、中文 locale、时间/方向排序及非突变语义。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：`files-model.spec.ts` `6 passed`，覆盖单位边界、扩展名、kind/type、editable、筛选排序/不突变和统计。
- E2E/视觉：完整 `refactor-visual-baseline.spec.ts` `16 passed`，文件页与原三张冻结截图均零差异，CRUD/query/导航交互继续通过。
- 样式冻结：相对 `c6136da` 未修改任何 CSS 或 public 资源；页面 JSX、state/effect/fetch 零改动。
- 浏览器检查：复用现有本地 Next 服务，页面编译/请求正常；仅清理本轮测试结果，不干预外部运行进程。
- 回滚方式：`git revert <FR-070-02-03 结果提交>`。
- 下一步唯一入口：FR-070-02-04 建立 files API 门面并迁移页面等价调用；先固定 path/query/body/header 响应契约，不移动 state/effect/actions/JSX 或修改样式。

## 2026-08-16 FR-070-02-04 文件页 API 门面

- 状态：已完成
- 负责人：Codex
- 基线提交：`685dd49`
- 结果提交：本记录所在提交
- 目标：把文件页直接 fetch 与路径构建迁入 `features/files/api/files.ts`，页面 action/error/reload 时序保持原样。
- 允许修改：文件页、files API 门面、API 契约测试、专项清单和本台账。
- 明确禁止：移动/合并 state/effect/actions、改变 URL/query 顺序、method/header/body/response parsing、错误文案、JSX/DOM/CSS/public、依赖。
- 实际修改：新增 68 行 files API 门面和 3 项 path 契约测试；页面 8 类请求/下载入口改用门面，降至 400 行且无直接 `fetch`、CSRF 或硬编码 files API 路径。
- 协议等价：list 固定 `limit=300` 后按 folder/search 顺序编码；upload 可选 folder query/FormData；create/folder JSON；delete/content/download path、method、cache、headers/body 与 Response 处理保持。
- 页面时序：loading/uploading/creating/editorSaving、res.ok/json/detail、alert、reload、input reset、overlay 状态仍由原 action 原顺序持有，未进入 API 层。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：files model/API `9 passed`；API 覆盖 list/upload 可选 query 及 create/folder/item/content/download 路径。
- E2E/视觉：完整视觉/交互 `16 passed`；mock 再次验证搜索 query、两种 create body、multipart upload、content GET/PUT、DELETE/reload 和 download href。
- 样式冻结：相对 `685dd49` 未修改 CSS/public；JSX、state/effect 和可见文案零改动。
- 回滚方式：`git revert <FR-070-02-04 结果提交>`。
- 下一步唯一入口：FR-070-02-05 抽 Header/Stats/Controls 展示边界；先逐段保持根 DOM/直接子级/className 与 file input ref，所有 state/actions 继续由页面 props/callbacks 注入。

## 2026-08-16 FR-070-02-05 抽离 FilesPageHeader / FilesOptions

- 状态：已完成
- 负责人：Codex
- 基线提交：`af7248a`
- 结果提交：本记录所在提交
- 目标：原样搬运顶部 breadcrumb/header/actions/stats 和 panel options/breadcrumb/controls，形成无状态展示组件。
- 允许修改：文件页、两个 files components、专项清单和本台账。
- 明确禁止：新增 DOM wrapper、改变直接子级/className/文案/图标/属性、file input ref、state/effect/actions/API、CSS/public、依赖。
- 实际修改：新增 61 行 `FilesPageHeader` 与 86 行 `FilesOptions`；页面降至 347 行，所有 state/ref/actions 仍由页面持有并通过 props 注入。
- DOM 等价：header 组件以 Fragment 返回，top breadcrumb/header/stats 仍是 `.filesShell` 直接子级；options 保留单一 `.filesOptions` 根并仍是 `.filesPanel` 直接子级，未新增浏览器节点。
- 事件等价：file input/ref、new file/folder、upload、breadcrumb、search、type/scope/sort 与 toggle callbacks 保持原属性和调用顺序。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：files model/API `9 passed`。
- E2E/视觉：完整视觉/交互 `16 passed`，文件页截图、upload/create、搜索筛选排序和键盘文件夹导航均通过。
- 样式冻结：相对 `af7248a` 未修改 CSS/public；className、文案、图标尺寸和响应式 DOM 零变化。
- 回滚方式：`git revert <FR-070-02-05 结果提交>`。
- 下一步唯一入口：FR-070-02-06 抽离 FileList（loading/empty/header/items）；必须保持 `.filesCards.filesList > .filesListHeader/.filesCard`、display:contents 后代、footer span 顺序和 folder/actions 键盘/冒泡语义。

## 2026-08-16 FR-070-02-06 抽离 FilesList

- 状态：已完成
- 负责人：Codex
- 基线提交：`4ff0a50`
- 结果提交：本记录所在提交
- 目标：原样搬运 loading、empty、list header/items 三个互斥分支为单一无状态 FilesList。
- 允许修改：文件页、`features/files/components/files-list.tsx`、专项清单和本台账。
- 明确禁止：新增 wrapper、改变 `.filesCards.filesList` 直接子级、display:contents 后代/footer span 顺序、folder role/tabIndex/keyboard、actions stopPropagation、下载/edit/delete 条件、state/actions/API、CSS/public。
- 实际修改：新增 135 行无状态 `FilesList`，三个互斥分支各自直接返回原 `.filesLoader`、`.filesEmpty` 或 `.filesCards.filesList` 根；页面降至 262 行。
- DOM 等价：list header 与每个 card 仍是 filesList 直接子级；cardTop/cardFooter、meta、actions 和 footer 三个 span 顺序不变，CSS grid/display:contents/nth-child 契约保持。
- 事件等价：folder click/Enter/Space、preventDefault、role/tabIndex、actions stopPropagation、download href、editable 条件与 delete callback 保持。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：files model/API `9 passed`。
- E2E/视觉：完整视觉/交互 `16 passed`，文件页截图、键盘导航、download/edit/delete 和 reload 均通过。
- 样式冻结：相对 `4ff0a50` 未修改 CSS/public；无新增浏览器 wrapper 或可见变化。
- 回滚方式：`git revert <FR-070-02-06 结果提交>`。
- 下一步唯一入口：FR-070-02-07 抽离 editor/create/delete 三个 Dialog；只接收 state/value/callback props，必须保持 overlay mouse/click 事件、stopPropagation、disabled、role 和所有 DOM/className。

## 2026-08-16 FR-070-02-07 抽离文件页 Dialogs

- 状态：已完成
- 负责人：Codex
- 基线提交：`4560dac`
- 结果提交：本记录所在提交
- 目标：分别原样搬运 editor/create/delete overlay/modal DOM 为无状态组件，页面继续持有 state/actions。
- 允许修改：文件页、三个 files dialog components、专项清单和本台账。
- 明确禁止：新增 wrapper、改变 overlay 作为 filesPage 直接子级、click/mousedown/stopPropagation、disabled、role/aria、字段/文案/图标、state/actions/API、CSS/public。
- 实际修改：新增 41 行 editor、43 行 create、22 行 delete 三个无状态 dialog；页面保留全部 editor/create/delete state 与 submit/delete/save actions，页面仍为 262 行。
- DOM 等价：三个组件按原条件返回 null 或原 overlay 根，overlay 仍是 `.filesPage` 直接子级；modal 内 header/fields/scope/actions 顺序、className、role/aria 和图标不变。
- 事件等价：editor click close/modal stopPropagation，create/delete mousedown close/modal stopPropagation，creating 禁止背景/按钮关闭、save/create disabled 与回调时序保持。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：files model/API `9 passed`。
- E2E/视觉：完整视觉/交互 `16 passed`，create 两种请求、editor GET/PUT、delete overlay cancel/DELETE/reload 和文件页截图均通过。
- 样式冻结：相对 `4560dac` 未修改 CSS/public；无新增 DOM wrapper、文案或可见变化。
- 回滚方式：`git revert <FR-070-02-07 结果提交>`。
- 下一步唯一入口：FR-070-02-08-00 只审计剩余 22 组 state、load/search effect、folder/editor/create/delete/upload 闭包与 ref 边界，决定单一 files controller 输入输出；不得先移动代码。

## 2026-08-16 FR-070-02-08-00 Files Controller 审计

- 状态：已完成
- 负责人：Codex
- 基线提交：`af54f1e`
- 结果提交：本记录所在提交
- 修改范围：仅文件页专项清单与本台账；TS/TSX、测试、CSS/public 零改动。
- 当前证据：页面 262 行，仍连续持有 22 组 state、1 个 file input ref、`loadFiles`、两个 effect、两个 memo 和上传/创建/删除/导航/编辑 actions。
- 耦合结论：upload/create/delete/save 共用 `loadFiles`；load 依赖 folder/debounced search；folder/breadcrumb 同时更新 stack/id/name/search；upload 还需 ref reset。拆成多个 hook 会暴露 load/setters/ref 并产生跨 hook 编排。
- 选择边界：采用唯一 `useFilesController()`，无外部输入；整体接管 22 组 state、ref、load/effects/memos/actions，返回现有六个组件所需 values/ref/callbacks。alert/timer/file input reset 属于该闭包，不留在页面。
- 页面保留：仅 `FilesPageHeader`、`FilesOptions`、`FilesList`、三个 Dialog 的 props 组合和 `page.css` import；不直接依赖 API/model/React state/effect。
- 冻结时序：state 声明顺序，load callback dependencies，load effect，250ms timer cleanup，upload finally/ref reset，create/delete/save 的 reload/close 顺序，folder/breadcrumb setter 顺序与所有 error/alert 文案逐项保持。
- 明确不做：不引入 AbortController、不修 stale response、不合并 state/reducer、不优化 async/错误策略、不调整 dialog 可访问性；这些均可能改变行为，须另立功能项目。
- 迁移门禁增强：在现有 auth `4 passed`、files model/API `9 passed`、完整视觉/交互 `17 passed` 基础上，controller 代码步骤补充文件夹内 create/upload 的 `folder_id` 与 input reset 断言，保护闭包来源。
- 回滚方式：`git revert <FR-070-02-08-00 结果提交>`。
- 下一步唯一入口：FR-070-02-08-01 新增单一 `useFilesController` 并整体搬运；页面只解构返回值和组合 props，禁止分批移动闭包、改 JSX/CSS 或顺带修行为。

## 2026-08-16 FR-070-02-08-01 抽离 useFilesController

- 状态：已完成
- 负责人：Codex
- 基线提交：`d7099de`
- 结果提交：本记录所在提交
- 修改范围：新增 `features/files/hooks/use-files-controller.ts`，迁移 `app/files/page.tsx` 的逻辑闭包，增强既有文件页请求测试，并同步专项清单与本台账。
- 实际边界：唯一无入参 controller 原顺序接管 22 组 state、file input ref、load/debounce effects、display/stats memo 与全部上传/创建/删除/导航/编辑 actions；未拆分跨 hook 编排。
- 页面结果：`app/files/page.tsx` 从 262 行降至 97 行，只 import 六个展示组件、`useFilesController` 与既有 CSS；不再直接依赖 React state/effect、files API 或 files model。
- 行为等价：load dependencies、250ms debounce cleanup、folder/breadcrumb setter 顺序、create/delete/save reload/close 顺序、upload finally/input reset 与错误文案保持。
- 增强门禁：既有 create/upload 测试新增文件夹内创建 body `folder_id`、上传 URL `folder_id` 及根目录/文件夹内两次 upload input reset 断言。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：files model/API `9 passed`。
- E2E/视觉：完整视觉/交互 `17 passed`；四张截图继续与基线一致。
- 样式冻结：相对 `d7099de` 未修改 CSS/public；JSX 结构、className、文案与可见布局未改。
- 明确未做：未加入 AbortController、reducer、请求竞争修复、错误策略或可访问性调整。
- 回滚方式：`git revert <FR-070-02-08-01 结果提交>`。
- 下一步唯一入口：FR-070-02-09 仅复扫文件页最终职责/所有权/依赖/行数/API、CSS/public 和门禁证据，完成文件页阶段收口。

## 2026-08-19 FR-070-02-09 文件页阶段收口

- 状态：已完成
- 负责人：Codex
- 基线提交：`805a2df`
- 结果提交：本记录所在提交
- 修改范围：仅文件页专项清单与本台账；运行代码、测试、CSS/public 零改动。
- 最终职责：`frontend/app/files/page.tsx` 为 97 行纯组合页，只 import 六个展示组件、`useFilesController` 和既有 CSS；无 React state/effect、files API/model 或直接 fetch。
- 所有权：`features/files/model/files.ts` 持有 DTO 与确定性规则；`api/files.ts` 独占现有 `/api/v1/files/workspace/**` 请求；六个 components 持有原 DOM；198 行 `use-files-controller.ts` 持有完整状态/副作用/actions 闭包。
- 依赖方向：page → components/hook；hook → API/model；components → props 与 model types/helpers。未发现反向依赖或页面绕过 feature 边界。
- API 复扫：页面没有 fetch/硬编码 files path；API 门面仍保持 list/upload/create/folder/delete/content/download 的原 method、query、body、CSRF 与 cache 语义。
- 门禁：当前 `frontend` 新路径 TypeScript 通过，files model/API `9 passed`，当前设计基线下完整视觉/交互 `17 passed`。
- 样式冻结：文件页初始 `249c414:apps/web/app/files/page.css` 与当前 `805a2df:frontend/app/files/page.css` blob 同为 `0b7642125c5528c63e746ddde562d7051e8d3358`；文件页 screenshot 在 FR-000-02 未发生变化。
- 最终结论：FR-070-02 十步全部完成，达到既定 feature 所有权目标；不再为减行拆散 controller，也不在本阶段清理兼容出口。
- 回滚方式：本步骤仅文档，可 `git revert <FR-070-02-09 结果提交>`；代码回滚按各独立步骤提交执行。
- 下一步唯一入口：FR-070-03-01 智能体页审计；只冻结职责/API/DOM/CSS/资源和最小迁移顺序，不修改生产代码或样式。

## 2026-08-19 FR-070-03-01 智能体页审计

- 状态：已完成
- 负责人：Codex
- 基线提交：`bfd2488`
- 结果提交：本记录所在提交
- 修改范围：新增 `doc/tech/FRONTEND_AGENTS_INVENTORY.md` 并同步本台账；生产代码、测试、CSS/public 零改动。
- 当前体量：`frontend/app/agents/page.tsx` 477 行、`page.css` 427 行；无 `features/agents`，也无智能体页专属截图/交互测试。
- 职责证据：19 组 state、1 个三请求 mount effect、2 个搜索 memo、7 组 actions，连续承担 builtin/workspace/bindings、草稿生成/保存、状态/绑定、trial/published run 与 approval resume。
- API 证据：页面直接使用综合 `lib/agent-registry.ts` 的 4 类 DTO 与 11 个智能体函数；node panel 也使用两个 list 函数，因此 feature 迁移必须暂留兼容 re-export，FR-080 才能删除无调用出口。
- 高风险时序：builtin/workspace/bindings 三请求的 cancelled guard、catch/finally 归属当前并不对称；本重构只先 characterization 并等价迁移，不顺带修复失败/卸载语义。
- DOM/CSS 冻结：记录 page/shell/section/grid/card/form/runner/scenario 的直接子级、fragment、disabled、role/id、响应式与 427 行 CSS；当前 CSS blob 为 `8f08b410f64731facc67eccea6538546e369ba61`。
- 最小顺序：基线 → model/types → API → header/builtin → draft form → workspace grid → runner → scenario → controller 审计/迁移 → 收口，共十二步。
- 回滚方式：`git revert <FR-070-03-01 结果提交>`。
- 下一步唯一入口：FR-070-03-02 只建立智能体页 mock、桌面截图和关键交互/API characterization；禁止修改生产 TS/TSX、CSS/public 或夹带用户并行的首页修改。

## 2026-08-19 FR-070-03-02 智能体页冻结基线

- 状态：已完成
- 负责人：Codex
- 基线提交：`6b138e6`
- 结果提交：本记录所在提交
- 修改范围：新增 `frontend/e2e/agents-baseline.spec.ts`、Windows Chromium `agents-page` 截图，并同步专项清单与本台账；生产代码、CSS/public 零改动。
- 稳定 mock：固定 auth user/workspace、1 个 builtin、draft/published/disabled 三个 workspace agent 与 binding，拦截现有 `/api/v1/agents/registry/**`。
- 视觉门禁：1440×900 全页截图覆盖 breadcrumb/header/search、builtin、三状态 workspace cards 与六类 scenario；等待关键列表内容后截图。
- 搜索门禁：同一 search 同时过滤 builtin 与 scenario，覆盖 builtin 命中、scenario 命中和互斥空结果。
- 草稿门禁：覆盖 AI generate 首轮 body、生成 history/字段回填，以及 save 时 tool/workflow comma trim/filter 和完整 payload。
- 状态门禁：覆盖 publish `{}`、disable `{ reason: '' }`、restore `{}`、binding `{ enabled: true }` 的 endpoint/body。
- 运行门禁：覆盖 draft `/trial-run`、approval resume 的 prompt/conversation/key/snapshot，以及 published `/run` payload 和 transcript 结果。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- E2E/视觉：智能体专项 `5 passed`；与原完整基线联合运行 `22 passed`。
- 样式冻结：相对 `6b138e6` 未修改生产 CSS/public、TS/TSX、DOM/className/文案；agents CSS blob 保留 `8f08b410f64731facc67eccea6538546e369ba61`。
- 回滚方式：`git revert <FR-070-03-02 结果提交>`。
- 下一步唯一入口：FR-070-03-03 只抽纯 model/types 并补定向测试；禁止移动 JSX/state/effect/API 或修改样式。

## 2026-08-19 FR-070-03-03 抽离智能体纯 Model/Types

- 状态：已完成
- 负责人：Codex
- 基线提交：`c9cb078`
- 结果提交：本记录所在提交
- 修改范围：新增 `features/agents/model/agents.ts`、纯函数测试，页面改为等价调用；`lib/agent-registry.ts` 仅改为兼容 type re-export；同步专项清单与本台账。
- 类型所有权：BuiltinSubAgent、WorkspaceAgent、DraftInput、Binding、RunResult 移入 agents model；综合 lib 继续 re-export，node panel 等旧调用方无需改动。
- 纯规则：空草稿 fresh factory、comma trim/filter 序列化、workspace/generated draft 映射、生成字段差异 label 顺序、最近 10 轮 history、搜索规范化与 builtin/scenario filter、run prompt fallback 与 approval payload。
- 场景元数据：六类场景移为无 UI 依赖的 `iconKey` 数据；页面仅用原 Lucide 映射恢复相同 icon/size，JSX 结构不变。
- 页面结果：477 行降至 407 行；仍保留全部 19 state、mount effect、2 memo、7 actions 和 API 调用，只删除已迁出的类型/常量/确定性实现。
- 定向测试：agents model `6 passed`，覆盖 fresh object、默认值、数组序列化/映射、label/history 顺序、搜索字段、run prompt 与 resume payload。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- E2E/视觉：智能体基线与原完整基线联合 `22 passed`。
- 样式冻结：相对 `c9cb078` 未修改 CSS/public、DOM/className/文案/响应式；agents CSS blob 不变。
- 明确未做：未移动请求、state/effect/actions/JSX，未修 mount error/cancel 时序，未删除综合 lib 兼容出口。
- 回滚方式：`git revert <FR-070-03-03 结果提交>`。
- 下一步唯一入口：FR-070-03-04 只建立 agents API 门面并迁移等价调用，补 path/body 契约测试；禁止移动状态/副作用/展示或修改样式。

## 2026-08-19 FR-070-03-04 建立 Agents API 门面

- 状态：已完成
- 负责人：Codex
- 基线提交：`51d6c96`
- 结果提交：本记录所在提交
- 修改范围：新增 `features/agents/api/agents.ts` 与 API 契约测试，页面改从 feature API import；综合 `lib/agent-registry.ts` 改为函数兼容 re-export；同步专项清单与本台账。
- path 所有权：builtin/workspace/generate/bindings 4 个集合路径与 publish/disable/restore/binding/run/trial-run 6 个编码动态路径集中到 `agentPaths`。
- 请求等价：11 个现有函数继续委托 `apiGet/apiPost`，保持 POST 空对象、disable 默认 reason、binding enabled、generation undefined/history default 与 run payload 原样透传。
- 兼容边界：node panel 继续从综合 lib 使用两个 list 函数，lib 仅 re-export agents API；skills/MCP 的类型与请求仍留在 lib，未跨阶段迁移。
- 页面结果：只切换 import source；19 state、effect/memo/actions、JSX/DOM 和错误/请求时序零改动。
- 定向测试：agents model/API `10 passed`，新增集合 path、动态 id 编码、run/trial 分离与 generation payload 默认值覆盖。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- E2E/视觉：智能体基线与原完整基线联合 `22 passed`。
- 样式冻结：相对 `51d6c96` 未修改 CSS/public、DOM/className/文案/响应式；agents CSS blob不变。
- 回滚方式：`git revert <FR-070-03-04 结果提交>`。
- 下一步唯一入口：FR-070-03-05 只搬运 breadcrumb/header/search 与 builtin loading/error/grid/empty 展示，props/callback 注入；禁止移动状态、请求、副作用、用户智能体或 scenario。

## 2026-08-19 FR-070-03-05 抽离 Header/Search/Builtin Section

- 状态：已完成
- 负责人：Codex
- 基线提交：`8655865`
- 结果提交：本记录所在提交
- 修改范围：新增 `features/agents/components/agents-header-builtin-section.tsx`，页面改为 props 组合，并同步专项清单与本台账。
- DOM 等价：组件用 Fragment 返回 breadcrumb、header、search、builtin section 四个原直接子级；未新增浏览器 wrapper，元素/className/aria/id/文案顺序不变。
- builtin 分支：loading/error/grid/empty 条件、count 使用未过滤总数、iconKey fallback、card `id=builtin-*`、meta/footer 与 icon size 全部保持。
- 状态边界：search、builtin list/loading/error 与过滤结果仍由页面拥有；组件只接收值和 `onSearchChange`，无 effect/API/action。
- 页面结果：407 行降至 334 行；新增无状态组件 98 行，用户智能体、draft、runner、scenario 与所有 19 state/effect/actions 未动。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：agents model/API `10 passed`。
- E2E/视觉：智能体基线与原完整基线联合 `22 passed`，截图/搜索分支一致。
- 样式冻结：相对 `8655865` 未修改 CSS/public、可见 DOM/className/文案/响应式；agents CSS blob 不变。
- 回滚方式：`git revert <FR-070-03-05 结果提交>`。
- 下一步唯一入口：FR-070-03-06 只搬运 `agentDraftForm` 原 DOM 为无状态组件；必须保持 grid/.wide、generate/history/actions 顺序、disabled 与 inline reset callbacks，不移动 state/API。

## 2026-08-19 FR-070-03-06 抽离 AgentDraftForm

- 状态：已完成
- 负责人：Codex
- 基线提交：`2318810`
- 结果提交：本记录所在提交
- 修改范围：新增 `features/agents/components/agent-draft-form.tsx`，页面改为受控 props/callback 组合，并同步专项清单与本台账。
- DOM 等价：show=false 返回 null；show=true 直接返回原 `.agentDraftForm`，generate bar、trace、七个字段/label 与 actions 顺序、`.wide` class 和 input 属性不变。
- 交互等价：placeholder 分支、generate/save 文案、trim-based disabled、maxSteps Number 转换、history reset 与 cancel 时 draft reset 的页面 callback 顺序保持。
- 状态边界：draft、generationRequirement/history/changes、generating/saving 与 generate/save/cancel actions 仍由页面持有；组件无 state/effect/API。
- 页面结果：334 行降至 326 行；新增 60 行无状态组件，workspace grid/runner/scenario 与 mount effect/actions 未动。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：agents model/API `10 passed`。
- E2E/视觉：智能体基线与原完整基线联合 `22 passed`，generate/save payload 与截图一致。
- 样式冻结：相对 `2318810` 未修改 CSS/public、可见 DOM/className/文案/响应式；agents CSS blob 不变。
- 回滚方式：`git revert <FR-070-03-06 结果提交>`。
- 下一步唯一入口：FR-070-03-07 只搬运 workspace agent grid/card/status/actions 展示；必须保持状态条件、fragment 按钮顺序与 callbacks，不移动 agents/bindings state 或 API。

## 2026-08-19 FR-070-03-07 抽离 WorkspaceAgentGrid

- 状态：已完成
- 负责人：Codex
- 基线提交：`035813a`
- 结果提交：本记录所在提交
- 修改范围：新增 `features/agents/components/workspace-agent-grid.tsx`，页面改为以 agents/bindings/error 和四类 callbacks 组合该无状态组件，并同步专项清单与本台账。
- DOM 等价：组件以 Fragment 返回原 error 与 grid/empty 分支，不新增浏览器 wrapper；`.builtinAgentsGrid`、article/card top/status/meta/actions 的直接子级、className、文案与 icon/size 不变。
- 交互等价：draft 的编辑/试运行/发布、published 的编辑/对话测试/binding/停用、disabled 的恢复条件及 Fragment 按钮顺序保持；打开 Runner 仍按原顺序重置 result/messages/prompt。
- 状态边界：workspaceAgents、bindings、workspaceError、runningAgent 及 edit/transition/toggle/run-open actions 仍由页面持有；组件无 state/effect/API。
- 页面结果：326 行降至 303 行；新增 46 行无状态组件，runner/scenario、19 组 state、mount effect 与 actions 未动。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：agents model/API `10 passed`。
- E2E/视觉：智能体基线与原完整基线联合 `22 passed`，状态迁移、binding、trial/published run 与截图一致。
- 样式冻结：相对 `035813a` 未修改 CSS/public、可见 DOM/className/文案/响应式；agents CSS blob 保持 `8f08b410f64731facc67eccea6538546e369ba61`。
- 回滚方式：`git revert <FR-070-03-07 结果提交>`。
- 下一步唯一入口：FR-070-03-08 只搬运 Runner transcript/approval/composer 为无状态展示；必须保持消息 role class、approval key/disabled、textarea 与 button disabled，不移动 run state/API/actions。

## 2026-08-19 FR-070-03-08 抽离 WorkspaceAgentRunner

- 状态：已完成
- 负责人：Codex
- 基线提交：`6d8313a`
- 结果提交：本记录所在提交
- 修改范围：新增 `features/agents/components/workspace-agent-runner.tsx`，页面以 agent/loading/messages/prompt/result 和 close/change/submit/approve callbacks 组合该无状态组件，并同步专项清单与本台账。
- DOM 等价：agent=null 返回 null；存在 agent 时直接返回原 `.workspaceAgentRunner`，header/transcript/approval/composer 的层级、直接子级、className、文案和顺序不变。
- 交互等价：published/draft 修订文案、message key/role/署名、空态、approval request key 与 disabled、textarea 和发送按钮 disabled/loading 文案均保持；approval key 继续允许 DTO 的可选类型，不收紧原回调契约。
- 状态边界：runningAgent、runLoading、runMessages、runPrompt、runResult 与 submitAgentRun 仍由页面持有；组件无 state/effect/API。
- 页面结果：303 行降至 296 行；新增 37 行无状态组件，scenario、19 组 state、mount effect 与 run actions 未动。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：agents model/API `10 passed`。
- E2E/视觉：智能体基线与原完整基线联合 `22 passed`，trial/run/approval resume payload、disabled 与截图一致。
- 样式冻结：相对 `6d8313a` 未修改 CSS/public、可见 DOM/className/文案/响应式；agents CSS blob保持 `8f08b410f64731facc67eccea6538546e369ba61`。
- 回滚方式：`git revert <FR-070-03-08 结果提交>`。
- 下一步唯一入口：FR-070-03-09 只搬运 Scenario 常量/icon 映射与过滤结果展示；必须保持 section/grid/card/footer 层级、icon size、搜索空态，不移动 search state 或 memo。

## 2026-08-19 FR-070-03-09 抽离 AgentsScenarioSection

- 状态：已完成
- 负责人：Codex
- 基线提交：`5858195`
- 结果提交：本记录所在提交
- 修改范围：新增 `features/agents/components/agents-scenario-section.tsx`，把 Scenario icon 映射和原 section/grid/empty 展示整体迁入，页面只注入过滤结果，并同步专项清单与本台账。
- DOM 等价：组件直接返回原 `.scenarioSection`，heading、eyebrow/count、grid/card top/examples/footer 与 empty 分支的层级、直接子级、className、文案和顺序不变。
- 展示等价：六类 `ScenarioIconKey` 到 Lucide icon 的映射、13/19 icon size、category/example keys、0 个已发布智能体和场景预留 footer 保持。
- 状态边界：search、keyword 与 filteredScenarioCategories memo 仍由页面持有；组件只接收 categories，无 state/effect/API。
- 页面结果：296 行降至 243 行；新增 58 行无状态组件，19 组 state、mount effect、两个 memo 与所有 actions 未动。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：agents model/API `10 passed`。
- E2E/视觉：智能体基线与原完整基线联合 `22 passed`，builtin/scenario 搜索与截图一致。
- 样式冻结：相对 `5858195` 未修改 CSS/public、可见 DOM/className/文案/响应式；agents CSS blob 保持 `8f08b410f64731facc67eccea6538546e369ba61`。
- 回滚方式：`git revert <FR-070-03-09 结果提交>`。
- 下一步唯一入口：FR-070-03-10-00 只审计剩余 19 组 state、mount effect、两个 memo 与 actions 的闭包/输入输出，确认单一 controller 可整体等价搬运；不得先移动运行代码。

## 2026-08-19 FR-070-03-10-00 Agents Controller 审计

- 状态：已完成
- 负责人：Codex
- 基线提交：`099fea1`
- 结果提交：本记录所在提交
- 修改范围：只更新本台账与 `FRONTEND_AGENTS_INVENTORY.md`，运行代码、测试、CSS/public 零改动。
- 状态闭包：确认页面实际拥有 19 组 state，分为搜索/builtin 4、workspace/binding/error 3、draft/generation 7、runner 5；`emptyDraft` 是每次 render 创建的普通值，不是第 20 组 state，迁移时必须与 state/action 位于同一 hook 闭包。
- 副作用闭包：唯一 mount effect 同时启动 builtin、workspace agents、bindings 三条请求；仅 builtin success、builtinError 分支和 loading finally 检查 cancelled，workspace/bindings setter 不检查；bindings 的首个 catch 吞错使后续 builtinError catch 通常不可达。controller 必须整段原样搬运，不修复、不 abort、不改请求顺序。
- 派生闭包：keyword 由 search 规范化；两个 memo 分别依赖 `[builtinAgents, keyword]` 与 `[keyword]`，继续使用纯 model 的 builtin/scenario filter，不合并 memo 或改变依赖。
- 动作闭包：refresh、save、generate、edit、publish/disable/restore、binding、run/approval 及四类 UI reset/toggle callbacks 必须整体进入 hook；upsert/map 顺序、error/loading finally、生成 history、run prompt/result/messages 与 approval resume 语义保持。
- controller 输入：无外部业务输入；只依赖 agents API facade 和纯 model。输出为五个展示组件需要的值、React setters/callbacks，不向页面暴露 API 或内部 refresh。
- 页面目标：仅保留 `Bot`/`Plus` 的 workspace section heading，以及四个 feature 组件的 props 组合；不新增 DOM wrapper，不把 heading 作为本步骤顺带抽离。
- 风险判断：现有 characterization 覆盖搜索、generate/save、三类状态迁移、binding、trial/published run 和 approval resume，足以保护整体等价搬运；允许进入单一 controller 步骤。
- 验证证据：文档审计；`git diff --name-only` 应仅包含两份文档，复用基线 `099fea1` 已通过的 TypeScript、model/API `10 passed`、联合视觉/交互 `22 passed`。
- 回滚方式：本步骤仅文档，可 `git revert <FR-070-03-10-00 结果提交>`。
- 下一步唯一入口：FR-070-03-10-01 新增单一 `features/agents/hooks/use-agents-controller.ts` 并整体搬运；保持 effect 与所有闭包原样，页面只解构并组合 props，运行完整门禁后独立提交。

## 2026-08-19 FR-070-03-10-01 抽离 useAgentsController

- 状态：已完成
- 负责人：Codex
- 基线提交：`e24ea6d`
- 结果提交：本记录所在提交
- 修改范围：新增 `features/agents/hooks/use-agents-controller.ts`，把审计确认的 19 组 state、mount effect、两个 memo、refresh/CRUD/generate/binding/run/approval actions 整体搬运；页面只解构输出并组合既有展示组件。
- 副作用等价：builtin、workspace agents、bindings 三条 mount 请求的启动顺序、cancelled guard 范围、吞错 catch、finally 与 cleanup 均原样保留；未引入 callback/memo/abort 或修复既有可达性。
- 状态/action 等价：`emptyDraft` 仍随 hook render 创建；save/generate 的 upsert/history/reset、status map、binding upsert、trial/published execute 选择、approval resume 与 messages/result/loading/error 顺序不变。
- 页面结果：243 行降至 90 行；controller 208 行并只依赖 agents API/model。页面不再包含 useState/useEffect/useMemo、API 直连或业务 action，只保留 workspace section heading 与四个展示组件组合。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：agents model/API `10 passed`。
- E2E/视觉：智能体基线与原完整基线联合 `22 passed`，搜索、generate/save、状态迁移、binding、trial/published run、approval resume 与截图一致。
- 样式冻结：相对 `e24ea6d` 未修改 CSS/public、DOM/className/文案/响应式；agents CSS blob 保持 `8f08b410f64731facc67eccea6538546e369ba61`。
- 回滚方式：`git revert <FR-070-03-10-01 结果提交>`。
- 下一步唯一入口：FR-070-03-11 仅复扫智能体页最终职责/所有权/依赖/行数/API、CSS/public 和门禁证据，完成阶段收口；不得顺带修改运行代码。

## 2026-08-19 FR-070-03-11 智能体页阶段收口

- 状态：已完成
- 负责人：Codex
- 基线提交：`803be7c`
- 结果提交：本记录所在提交
- 修改范围：只更新本台账与 `FRONTEND_AGENTS_INVENTORY.md`；运行代码、测试、CSS/public 零改动。
- 最终职责：`app/agents/page.tsx` 为 90 行路由组合层，只保留 workspace section heading 和五个 feature 展示组件组合；搜索、19 组 state、mount effect、两个 memo、11 个 API 调用与全部 CRUD/generate/binding/run actions 由单一 controller 持有。
- feature 所有权：`features/agents` 包含 207 行纯 model、90 行 API facade、5 个无状态展示组件和 208 行 controller；依赖保持 page → components/hook → API/model，API → `lib/api`，未形成反向或跨 feature 依赖。
- 兼容边界：`lib/agent-registry.ts` 继续保留 agents type/API re-export 以服务尚未进入 FR-070-08 的 node panel，并继续拥有 skills/MCP；只能在 FR-080 无调用复扫后删除。
- API 复扫：页面无 `features/agents/api`、`lib/agent-registry`、`apiGet/apiPost` 或具体请求函数直连；11 个 agents 请求均收敛在 facade/controller，path/body 契约测试 `10 passed`。
- 行数证据：页面由初始 477 行降至 90 行；controller 208 行。未为减行继续拆分 workspace section heading，也未混入 node panel/chat hooks。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 在代码基线 `803be7c` 前通过。
- 定向测试：agents model/API `10 passed`。
- E2E/视觉：智能体 characterization 与原完整基线联合 `22 passed`，覆盖截图、搜索、generate/save、status/binding、trial/published run 与 approval resume。
- 样式冻结：阶段起点 `bfd2488` 与 `803be7c` 的 `frontend/app/agents/page.css` blob 均为 `8f08b410f64731facc67eccea6538546e369ba61`；全阶段 CSS/public diff 无输出。
- 最终结论：FR-070-03 十二步全部完成，达到 route composition → feature components/controller → API/model 的既定所有权目标；已知 mount error/cancel 语义按冻结契约保留，不在无样式重构中修正。
- 回滚方式：本步骤仅文档，可 `git revert <FR-070-03-11 结果提交>`；代码按 FR-070-03 各独立结果提交逆序回滚。
- 下一步唯一入口：FR-070-04-01 模型设置页审计；先定位并冻结职责/state/effect/API/DOM/CSS/public、既有测试和最小迁移顺序，禁止先移动运行代码。

## 2026-08-19 FR-070-04-01 模型设置页审计

- 状态：已完成
- 负责人：Codex
- 基线提交：`78f3bb6`
- 结果提交：本记录所在提交
- 修改范围：新增 `FRONTEND_MODEL_SETTINGS_INVENTORY.md` 并更新本台账；运行代码、测试、CSS/public 零改动。
- 代码边界：路由 24 行；主组件 820 行；既有 ProviderCard/DefaultModelSelect/ProviderIcon 共 254 行，provider-modals 574 行，CSS 425 行。
- 状态/副作用：13 组 state、pendingAutoTests ref、load mount effect、autoTestTrigger 顺序队列 effect、4 个 memo；队列 cancel/shift/test/result/thinking toast 时序列为最高风险闭包。
- API 边界：8 个调用点覆盖 GET/PUT catalog、POST provider test、PUT default、PATCH enabled；payload、credential mask/fullUrl 三态、silent test 与成功后排队语义全部冻结。
- DOM/资源：冻结 route Script/back link、notices、两列 workspace、default/configured/catalog、provider card、四类 modal 及 iconfont/SVG/img fallback；`page.css` blob 为 `e05e793e3253d42fd28d7cf3fd4453833831c770`。
- 测试缺口：现有完整基线未覆盖 `/settings/models`，也没有 model settings API/交互测试；因此下一步必须先补 mock、截图和关键交互 characterization。
- 迁移顺序：基线 → 纯 model → API facade → 叶子组件归属 → modals 归属 → 无状态展示壳 → controller 审计/整体搬运 → route/所有权复扫 → 收口，共十一步。
- 回滚方式：`git revert <FR-070-04-01 结果提交>`。
- 下一步唯一入口：FR-070-04-02 只新增稳定 auth/model API mock、桌面截图和搜索/筛选/CRUD/default/toggle/test/modal 交互门禁；禁止修改生产 TS/TSX、CSS/public。

## 2026-08-19 FR-070-04-02 模型设置页冻结基线

- 状态：已完成
- 负责人：Codex
- 基线提交：`a961a93`
- 结果提交：本记录所在提交
- 修改范围：仅新增 `e2e/model-settings-baseline.spec.ts`、Windows Chromium 桌面截图与文档；生产 TS/TSX、CSS/public 零改动。
- mock 边界：固定 auth/workspace 与三供应商/五模型 catalog；捕获 method/path/body，稳定响应整体 catalog、provider test、default 与 enabled 请求。
- 视觉门禁：1440×900、fullPage、animations disabled 的 `model-settings-page`，覆盖 route/top bar、default/configured/catalog 两列、icon/select/card 与当前响应式布局。
- 交互/API：5 项测试覆盖 provider 搜索、type filter、添加 modal overlay 取消、模型创建 PUT 与保存后自动 POST、手动测试、silent default 前置测试、默认 PUT、enabled PATCH、credential PUT/两模型顺序自动测试、删除确认 PUT。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 模型设置专项：`5 passed`。
- 联合 E2E/视觉：模型设置、智能体与原完整基线共 `27 passed`。
- 样式冻结：相对 `a961a93` 未修改生产代码、CSS/public；模型设置 CSS blob 保持 `e05e793e3253d42fd28d7cf3fd4453833831c770`。
- 回滚方式：`git revert <FR-070-04-02 结果提交>`；只回退测试、截图和记录。
- 下一步唯一入口：FR-070-04-03 只抽确定性纯 model/types 并补测试；禁止移动 JSX、13 state、ref、effect、API 或修改样式。

## 2026-08-19 FR-070-04-03 抽离模型设置纯 Model/Types

- 状态：已完成
- 负责人：Codex
- 基线提交：`1318abc`
- 结果提交：本记录所在提交
- 修改范围：新增 `features/model-settings/model/model-settings.ts` 与纯函数测试；主组件切换等价调用；provider-modals 的三类 form state 改为 type import + compatibility re-export。
- 纯 model：迁移 provider configured、catalog provider immutable update、model owner lookup、create/edit/credential form mapping、provider/model 字段搜索、type filter/count、enabled count、enabled default map 与 type options，共 12 个确定性出口。
- 类型所有权：ModelFormState、CredentialFormState、ProviderFormState、PendingModelDelete 归入 feature model；app-local modals 暂保前三类 type re-export，避免提前破坏消费者，待组件归属步骤统一迁移。
- 行为等价：保留 provider/type/model 搜索字段与 normalization、provider order、enabled/default 条件、baseUrl/fullUrl fallback、form 默认参数和 immutable reference 行为；createModelId/createdAt、state/effect/API/JSX 未动。
- 页面结果：主组件 820 行降至 768 行；新增 126 行纯 model。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：纯 model `6 passed`，与模型设置页面合计 `11 passed`。
- 联合 E2E/视觉：模型设置、智能体与原完整基线 `27 passed`。
- 样式冻结：相对 `1318abc` 未修改 CSS/public、DOM/className/文案/响应式；模型设置 CSS blob 不变。
- 回滚方式：`git revert <FR-070-04-03 结果提交>`。
- 下一步唯一入口：FR-070-04-04 只建立 typed API facade 并迁移 GET/PUT catalog、POST test、PUT default、PATCH enabled 的 8 个等价调用点；不得移动状态、副作用、展示或修改样式。

## 2026-08-19 FR-070-04-04 建立 Model Settings API 门面

- 状态：已完成
- 负责人：Codex
- 基线提交：`280278f`
- 结果提交：本记录所在提交
- 修改范围：新增 `features/model-settings/api/model-settings.ts` 与 API 契约测试；主组件的 8 个请求调用点切换为 facade 函数。
- 路径/方法：GET/PUT `/model/catalog`、POST `/model/providers/test`、PUT `/model/catalog/default`、PATCH `/model/catalog/models/${modelId}/enabled` 原样保留；dynamic modelId 继续直接插值，不擅自编码。
- body/response：test 的八字段 typed payload、default `{ modelId, modelType }`、enabled `{ enabled }` 与所有 optional response 字段保持；响应判定、错误文案、silent test、队列和 state 写入仍在主组件。
- 依赖结果：主组件不再 import `lib/api` 或直接调用 apiGet/apiPost/apiPut/apiPatch；48 行 facade 只依赖通用 API 与 catalog types。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：model `6` + API `3` + 页面 `5`，合计 `14 passed`。
- 联合 E2E/视觉：模型设置、智能体与原完整基线 `27 passed`。
- 样式冻结：相对 `280278f` 未修改 CSS/public、DOM/className/文案/响应式；模型设置 CSS blob 不变。
- 回滚方式：`git revert <FR-070-04-04 结果提交>`。
- 下一步唯一入口：FR-070-04-05 只把 ProviderIcon、DefaultModelSelect、ProviderCard 原文件内容迁入 `features/model-settings/components` 并更新 imports；不得编辑其 JSX、state、props 或 CSS。

## 2026-08-19 FR-070-04-05 模型设置叶子组件归属迁移

- 状态：已完成
- 负责人：Codex
- 基线提交：`c0b6519`
- 结果提交：本记录所在提交
- 修改范围：ProviderIcon 78 行、DefaultModelSelect 39 行、ProviderCard 137 行原样迁入 `features/model-settings/components`；仅更新主组件、ProviderCard 与共享 ModelCatalogSelect 的 import 路径。
- 等价边界：ProviderIcon 的 ragflow SVG/img fallback、DefaultModelSelect props 委托、ProviderCard 内部 modelsExpanded state、visible filter、card DOM/actions/aria/icon size 均未改。
- 消费者复扫：app-local 三个旧路径已删除；主组件和共享 `components/ui/model-catalog-select.tsx` 均指向 feature ProviderIcon，未保留反向 app import。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：model/API/页面 `14 passed`。
- 联合 E2E/视觉：模型设置、智能体与原完整基线 `27 passed`。
- 样式冻结：相对 `c0b6519` 未修改 CSS/public、DOM/className/文案/响应式；模型设置 CSS blob 不变。
- 回滚方式：`git revert <FR-070-04-05 结果提交>`。
- 下一步唯一入口：FR-070-04-06 只原样迁移完整 provider-modals 到 feature，并更新 import；四类 form exports、CustomProviderModal、preset effect、overlay/role/disabled 全部保留。

## 2026-08-19 FR-070-04-06 模型设置弹窗归属迁移

- 状态：已完成
- 负责人：Codex
- 基线提交：`5343594`
- 结果提交：本记录所在提交
- 修改范围：完成类型归属后剩余的 546 行 `provider-modals.tsx` 原样迁入 `features/model-settings/components`，主组件只更新 import 路径；初始审计时的 574 行差额为 FR-070-04-03 已迁出的 form types。
- 导出冻结：DeleteModelConfirmModal、DeleteProviderConfirmModal、CustomProviderModal、ModelConfigModal、CredentialConfigModal 及 Model/Credential/ProviderFormState compatibility type re-export 全部保留。
- 行为冻结：RagflowPresetPicker 的 local state/ref/effect、preset 去重/选择、overlay click/Escape、dialog/alertdialog role、字段/参数/disabled/actions 与 URL guide 未改；未删除当前主页面未调用的 custom provider 能力。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：model/API/页面 `14 passed`。
- 联合 E2E/视觉：模型设置、智能体与原完整基线 `27 passed`。
- 样式冻结：相对 `5343594` 未修改 CSS/public、DOM/className/文案/响应式；模型设置 CSS blob 不变。
- 回滚方式：`git revert <FR-070-04-06 结果提交>`。
- 下一步唯一入口：FR-070-04-07 抽 notices/default/configured/catalog 和 modal composition 为单一无状态 view；必须用 Fragment 保持原直接子级，state/ref/effect/memo/actions 继续留在主组件。

## 2026-08-19 FR-070-04-07 抽离 ModelSettingsView

- 状态：已完成
- 负责人：Codex
- 基线提交：`8420aed`
- 结果提交：本记录所在提交
- 修改范围：新增 185 行 `features/model-settings/components/model-settings-view.tsx`，主组件改为注入 catalog/派生值/forms 与 callbacks。
- DOM 等价：view 用 Fragment 返回原 loading/error notices、`.providerWorkspace` 与四类条件 modal，不新增浏览器 wrapper；default/configured/catalog 层级、直接子级、className、文案、icons/size 与 modal 顺序保持。
- 交互等价：default select、ProviderCard actions、search/type filter、catalog article Enter/Space、link/add stopPropagation、modal close/save/delete callbacks 与 saving guards 保持；所有 void async wrapper 仍由主组件注入。
- 状态边界：13 state、pendingAutoTests ref、两个 effect、四个 memo、API 和全部 actions 仍由主组件持有；view 无 state/effect/API。
- 页面结果：主组件 768 行降至 626 行；新增 185 行无状态 view。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：model/API/页面 `14 passed`。
- 联合 E2E/视觉：模型设置、智能体与原完整基线 `27 passed`。
- 样式冻结：相对 `8420aed` 未修改 CSS/public、可见 DOM/className/文案/响应式；模型设置 CSS blob不变。
- 回滚方式：`git revert <FR-070-04-07 结果提交>`。
- 下一步唯一入口：FR-070-04-08-00 只审计剩余 13 state、ref、两个 effect、四个 memo 与 actions 的完整闭包，确认单一 controller 可整体等价搬运；不得先改运行代码。

## 2026-08-19 FR-070-04-08-00 Model Settings Controller 审计

- 状态：已完成
- 负责人：Codex
- 基线提交：`5c0ed01`
- 结果提交：本记录所在提交
- 修改范围：只更新本台账与 `FRONTEND_MODEL_SETTINGS_INVENTORY.md`；运行代码、测试、CSS/public 零改动。
- 状态闭包：13 组 state 分为 catalog/load/save/error 4、search/filter 2、model/credential/delete forms 4、testing/results/trigger 3；pendingAutoTests ref 与 autoTestTrigger 不可拆分。
- mount effect：无依赖调用 loadCatalog，保留 loading/error/catalog/finally 顺序；不增加 cancelled/abort，也不改变首次 default catalog 展示。
- queue effect：仅依赖 autoTestTrigger，trigger=0 或空队列直接返回；while 逐个 shift，逐项 testing/error/test/result，thinkingDisabled 时 immutable catalog 写入与 toast，finally 清 testing；cleanup 只设置 cancelled。不得并行化、清空 ref、合并手动 test 或改变成功消息前缀。
- 动作闭包：load/persist、catalog provider update/owner lookup、silent/manual test、provider delete、open forms、credential save/queue、model create/edit/save/queue、model delete/results cleanup、default set/clear、enable pretest/toggle 共 15 组必须整体迁入。
- 非纯时序：createModelId 的 Date.now/Math.random 与 createdAt 的 new Date 必须继续只在 saveModel create 分支执行；credential/model mask、endpoint inheritance、fullUrl null/boolean 与保存成功后关 modal/排队顺序保持。
- 派生闭包：四个 memo 的依赖保持 `[catalog.providers, query]`、`[modelTypeFilter, searchedProviders]`、`[searchedProviders]`、`[catalog.providers]`；configured/enabled/modelsForType 继续由纯 model 派生。
- controller 输入/输出：hook 无业务参数，只依赖 model settings API/model、model catalog defaults 与 toast store；输出 ModelSettingsView 所需全部值/setters/actions，不向适配器暴露通用 api 或 queue ref。
- 风险判断：现有 5 项 characterization 覆盖 create/persist/auto queue、manual/silent test、default/toggle、credential multi-test 与 delete，允许单一 hook 整体搬运；不在迁移中补行为修复。
- 验证证据：文档审计；运行代码零改动，复用 `5c0ed01` 的 TypeScript、定向 `14 passed`、联合 `27 passed`。
- 回滚方式：本步骤仅文档，可 `git revert <FR-070-04-08-00 结果提交>`。
- 下一步唯一入口：FR-070-04-08-01 新增 `features/model-settings/hooks/use-model-settings-controller.ts` 并整体搬运；适配器只解构并组合 ModelSettingsView，完整门禁后独立提交。

## 2026-08-19 FR-070-04-08-01 抽离 useModelSettingsController

- 状态：已完成
- 负责人：Codex
- 基线提交：`f5f0319`
- 结果提交：本记录所在提交
- 修改范围：原 626 行 app-local 主组件整体迁入 `features/model-settings/hooks/use-model-settings-controller.ts`，末尾 JSX 适配改为返回 ModelSettingsView props；原路径重建为 8 行 client 适配器。
- 闭包等价：13 state、pendingAutoTests ref、mount/queue 两个 effect、四个 memo、createModelId/createdAt 与 15 组 actions 原文整体保留；未引入 useCallback、并行队列、abort 或错误行为修正。
- 输出边界：hook 直接返回 view 所需 catalog/派生/forms 与命名 callbacks；saving guard、void async wrapper 和 React setters 位于同一 hook 闭包，不暴露 queue ref或通用 API。
- 代码结果：适配器 8 行且无 state/effect/ref/memo/API；controller 625 行，只依赖 feature API/model、model catalog defaults 与 toast store。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：model/API/页面 `14 passed`。
- 联合 E2E/视觉：模型设置、智能体与原完整基线 `27 passed`。
- 样式冻结：相对 `f5f0319` 未修改 CSS/public、DOM/className/文案/响应式；模型设置 CSS blob 不变。
- 回滚方式：`git revert <FR-070-04-08-01 结果提交>`。
- 下一步唯一入口：FR-070-04-09 把 8 行适配器迁入 feature components，route 直接 import feature；删除空 app-local components 边界并复扫依赖，禁止修改 route DOM/Script/CSS 或兼容 catalog 出口。

## 2026-08-19 FR-070-04-09 模型设置路由与 Feature 所有权复扫

- 状态：已完成
- 负责人：Codex
- 基线提交：`6a6c985`
- 结果提交：本记录所在提交
- 修改范围：8 行 ModelProviderSettings 适配器迁入 `features/model-settings/components`；route 改为 absolute feature import；删除最后一个 app-local components 文件。
- 路由冻结：`app/settings/models/page.tsx` 保持 24 行，`'use client'`、Link/Script/ArrowLeft、main/section/topbar/back link DOM、`/ragflow/iconfont.js` 与 afterInteractive 策略均未改。
- 所有权结果：app route 目录只剩 page.tsx/page.css；feature 包含 API、model、hook 与 6 个 component 文件；全前端无 `@/app/settings/models`、旧 app components 或反向 app import。
- 依赖方向：route → feature adapter → view/hook → API/model；共享 ModelCatalogSelect → feature ProviderIcon；API → lib/api/catalog types。`lib/model-catalog.ts` 继续服务其他模块，不提前搬移或删出口。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：model/API/页面 `14 passed`。
- 联合 E2E/视觉：模型设置、智能体与原完整基线 `27 passed`。
- 样式冻结：相对 `6a6c985` 未修改 CSS/public、DOM/className/文案/响应式；模型设置 CSS blob 不变。
- 回滚方式：`git revert <FR-070-04-09 结果提交>`。
- 下一步唯一入口：FR-070-04-10 仅复扫最终 route/feature 职责、依赖/API、行数、兼容出口、CSS/public 和门禁，独立文档收口；不得修改运行代码。

## 2026-08-19 FR-070-04-10 模型设置阶段收口

- 状态：已完成
- 负责人：Codex
- 基线提交：`5a306ba`
- 结果提交：本记录所在提交
- 修改范围：只更新本台账与 `FRONTEND_MODEL_SETTINGS_INVENTORY.md`；运行代码、测试、CSS/public 零改动。
- 最终职责：24 行 route 只组合 Link/Script/back link 和 8 行 feature adapter；185 行 view 负责展示，625 行单一 controller 负责 13 state/ref/effects/memo/actions，48 行 API facade 负责四类请求，126 行纯 model 负责确定性转换。
- feature 所有权：`features/model-settings` 包含 API、model、hook、adapter/view/icon/select/card/modals；app route 目录只剩 page.tsx/page.css，前端无 feature→app 反向 import。
- API 复扫：route/view/adapter 无 `lib/api` 或具体请求直连；通用 API 仅由 facade 的 5 个函数调用，原 8 个业务调用点经 controller 委托；method/path/body 契约测试持续通过。
- 兼容边界：`lib/model-catalog.ts` 继续被 workflow/knowledge/shared select 等消费者使用；provider-modals 保留 CustomProviderModal 与三类 type re-export。无调用出口只能在 FR-080 全局复扫后删除。
- 行数证据：route 24、adapter 8、view 185、controller 625、API 48、model 126、leaf components 254、modals 546；不为减行拆散 queue/controller。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 在代码基线 `5a306ba` 前通过。
- 定向测试：model `6` + API `3` + 页面 `5`，共 `14 passed`。
- 联合 E2E/视觉：模型设置、智能体与原完整基线共 `27 passed`。
- 样式冻结：阶段起点 `78f3bb6` 与代码基线 `5a306ba` 的 `frontend/app/settings/models/page.css` blob 均为 `e05e793e3253d42fd28d7cf3fd4453833831c770`；全阶段 CSS/public diff 无输出。
- 最终结论：FR-070-04 十一步全部完成，达到 route → feature adapter/view/controller → API/model 的既定所有权；自动测试队列、credential mask、fullUrl 三态与既有错误行为按冻结契约保留。
- 回滚方式：本步骤仅文档，可 `git revert <FR-070-04-10 结果提交>`；代码按 FR-070-04 各独立结果提交逆序回滚。
- 下一步唯一入口：FR-070-05-01 集成中心审计；先定位 route/consumer 并冻结 `IntegrationsHub` 的职责/state/ref/effect/API、DOM/CSS/public、测试缺口与最小迁移顺序，禁止先移动代码。

## 2026-08-16 FR-ROUTE-01 登录默认进入新对话子路由

- 状态：已完成
- 负责人：Codex
- 基线提交：`6fc22f0`
- 结果提交：本记录所在提交
- 用户目标：登录成功后默认进入“新对话”主页面，并为该页面建立明确子路由。
- 路由决策：使用 `/chat/new`；复用现有主工作台组件，不复制/移动 `app/page.tsx`，不修改可见样式。
- 兼容规则：无 next 或 `next=/` 进入 `/chat/new`；合法非根深链继续返回原路径；外部、`//` 与 `/login` next 继续拒绝。
- 新对话规则：`/chat/new` 必须覆盖历史 `qianzhi_activeModule=workflow/logs` 为 chat，避免 URL 名为新对话却显示旧模块。
- 允许修改：auth 路径 helper、`app/chat/new/page.tsx`、workspace module controller、路由/交互测试、依赖/进度文档。
- 明确禁止：复制主页面、修改登录/首页 DOM/CSS/文案、改认证 API/cookie/workspace key、破坏合法 next 深链或夹带用户现有修改。
- 实际实现：新增 `app/chat/new/page.tsx` 直接复用现有主页面；默认 authenticated path 改为 `/chat/new`，`next=/` 也 canonicalize 到该路径；workspace module controller 在该 pathname 下优先选择 chat。
- 深链兼容：`/files`、`/?workflowId=...` 等合法非根 next 原样保留；外部 URL、protocol-relative 和 `/login` 循环继续回退，显式 caller fallback 仍可用。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：auth landing path `4 passed`，覆盖缺省/root、安全深链、恶意 next 与显式 fallback。
- 登录交互：真实 mock 401 检查态、表单 POST `/auth/login`、Set-Cookie、full navigation 后到 `/chat/new`；即使 localStorage 保存 workflow，也验证 chat 可见且持久化为 chat。
- E2E/视觉：完整套件提升至 `17 passed`；原工作台、工作区设置/下拉、文件页四张截图继续一致。
- 样式冻结：未修改任何 CSS/public、登录或首页 DOM/文案；主页面代码没有复制。
- 回滚方式：`git revert <FR-ROUTE-01 结果提交>`。
- 后续规则：新登录默认入口使用 `/chat/new`；根 `/` 暂作兼容入口，不在本次需求中强制重定向，避免破坏带 workflow query 的旧链接。

## 2026-08-16 阶段交接与剩余重构进度（已由 2026-08-19 执行点接续）

- 当前状态：登录新对话子路由已完成；文件页现已完成全部十步并收口。
- 已完成基础阶段：FR-000、FR-001、FR-010、FR-020、FR-030、FR-040、FR-050、FR-060 全部完成。
- 已完成其他模块：FR-070-01 工作区设置九步全部完成并收口；登录默认落点 FR-ROUTE-01 完成。
- 当前模块进度：FR-070-02 文件页 01 至 09（含 08-00/08-01）十步全部完成，最终结果见 2026-08-19 FR-070-02-09 记录。
- 文件页剩余 0 步；后续不得为了减行继续拆散单一 controller。
- FR-070 后续大模块（按既定风险顺序）：03 智能体页已完成审计，下一步补基线；之后为 04 模型设置、05 集成中心、06 知识库详情、07 数据表详情、08 工作流节点面板、09 工作流编辑器核心。每个模块均须先审计/补基线，再按纯 model/API/展示/controller 的最小闭环执行，不能跨模块混合。
- FR-080 尚未开始：删除无调用兼容出口、更新最终架构/feature 所有权、循环依赖检查、完整 TypeScript/E2E/build、全局 CSS/public 冻结与完成审计。
- 进度表达：FR-070 的 9 个大模块中，工作区设置与文件页 2 个已收口，其余 7 个大模块未启动。不同模块风险/工作量差异很大，不用虚假总百分比代替上述可核验证据。
- 下一步唯一入口：FR-070-03-02 智能体页冻结基线；只新增 mock、截图与 characterization tests，禁止改生产代码、CSS/public 或夹带用户并行修改。

## 2026-08-15 FR-030-08 抽离 SidebarDeleteDialog

- 状态：已完成
- 负责人：Codex
- 基线提交：`5723173`
- 结果提交：本记录所在提交
- 目标：原样搬运侧栏删除确认 overlay/dialog。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/components/sidebar-delete-dialog.tsx`、本台账。
- 明确禁止：改变 overlay/dialog DOM、事件传播、disabled、className、文案、CSS、资源、删除逻辑、API 或状态。
- TypeScript：通过。
- E2E 与视觉：三张冻结基线 `3 passed`。
- DOM 与事件等价：overlay/section/footer 层级、stopPropagation、禁用态、关闭与确认回调、图标和文案保持。
- 样式冻结检查：未修改任何样式或 `frontend/public/` 文件。
- 回滚方式：`git revert <FR-030-08 结果提交>`。
- 下一步唯一入口：FR-030-09，抽离 SidebarConversationRow；以 props/callbacks 搬运行、重命名表单和菜单，不迁移状态所有权。
- 下一位接手人首先阅读：主方案 FR-030 和本记录。

## 2026-08-15 FR-030-07 抽离 SidebarConversationStatus

- 状态：已完成
- 负责人：Codex
- 基线提交：`d498312`
- 结果提交：本记录所在提交
- 目标：原样搬运对话列表加载、错误、重试和空状态分支。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/conversations/components/sidebar-conversation-status.tsx`、本台账。
- 明确禁止：新增 DOM wrapper、改变分支条件/className/文案/按钮属性、CSS、资源、API、状态或路由。
- TypeScript：通过。
- E2E 与视觉：三张冻结基线 `3 passed`。
- DOM 等价：Fragment 不产生节点；loading p、error div/button 和 empty p 仍是列表直接子级，条件与属性保持。
- 样式冻结检查：未修改任何样式或 `frontend/public/` 文件。
- 回滚方式：`git revert <FR-030-07 结果提交>`。
- 下一步唯一入口：FR-030-08，抽离 SidebarDeleteDialog；只接收 target/loading/cancel/confirm props。
- 下一位接手人首先阅读：主方案 FR-030 和本记录。

## 2026-08-15 FR-030-06 抽离 SidebarFlowAppsLink

- 状态：已完成
- 负责人：Codex
- 基线提交：`f3383d8`
- 结果提交：本记录所在提交
- 目标：原样搬运流程应用侧栏入口。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/components/sidebar-flow-apps-link.tsx`、本台账。
- 明确禁止：改变 DOM/className/href/图标/文案、CSS、资源、状态、API、路由和依赖。
- TypeScript：通过。
- E2E 与视觉：三张冻结基线 `3 passed`。
- DOM 等价：根 div、Link、img、span、className、href、title、图标和文案保持。
- 样式冻结检查：未修改任何样式或 `frontend/public/` 文件。
- 回滚方式：`git revert <FR-030-06 结果提交>`。
- 下一步唯一入口：FR-030-07，抽离 SidebarConversationStatus（加载、错误、空状态）展示分支，不迁移列表行。
- 下一位接手人首先阅读：主方案 FR-030 和本记录。

## 2026-08-15 FR-030-05 抽离 SidebarPrimaryNav

- 状态：已完成
- 负责人：Codex
- 基线提交：`b2cd7d2`
- 结果提交：本记录所在提交
- 目标：原样搬运新对话与智能体两个主导航入口。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/components/sidebar-primary-nav.tsx`、本台账。
- 明确禁止：改变 DOM/className/顺序/文案/事件、CSS、资源、状态、API、路由和依赖。
- TypeScript：通过。
- E2E 与视觉：三张冻结基线 `3 passed`。
- DOM 等价：nav、button、Link、图标和 span 的结构、顺序、className、href、title 与文案保持。
- 样式冻结检查：未修改任何样式或 `frontend/public/` 文件。
- 回滚方式：`git revert <FR-030-05 结果提交>`。
- 下一步唯一入口：FR-030-06，抽离 SidebarFlowAppsLink 单一展示入口。
- 下一位接手人首先阅读：主方案 FR-030 和本记录。

## 2026-08-15 FR-030-04 抽离 WorkspacePicker

- 状态：已完成
- 负责人：Codex
- 基线提交：`4171af4`
- 结果提交：本记录所在提交
- 目标：原样搬运侧栏工作区入口和折叠按钮。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/components/workspace-picker.tsx`、本台账。
- 明确禁止：改变 DOM/className/图标/文案/事件、CSS、资源、状态所有权、API、路由和依赖。
- 实际修改：原样搬运 workspacePicker 根 div、Link、三张图片/文本和折叠 button；状态更新 callback 仍由首页持有。
- TypeScript：通过。
- E2E 与视觉：三张冻结基线 `3 passed`。
- DOM 等价：元素类型、直接子级、顺序、className、href、title 和图片路径保持。
- 样式冻结检查：未修改任何样式或 `frontend/public/` 文件。
- 回滚方式：`git revert <FR-030-04 结果提交>`。
- 下一步唯一入口：FR-030-05，抽离 SidebarPrimaryNav（新对话与智能体入口），回调由首页注入。
- 下一位接手人首先阅读：主方案 FR-030 和本记录。

## 2026-08-15 FR-030-03 抽离 SidebarAccountFooter

- 状态：已完成
- 负责人：Codex
- 基线提交：`5986241`
- 结果提交：本记录所在提交
- 目标：原样搬运账户入口、退出和帮助 footer；认证副作用通过 callback 注入。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/components/sidebar-account-footer.tsx`、本台账。
- 明确禁止：改变 logout 时序、DOM/className/元素顺序/文案、CSS、资源、认证、API、Store、路由和依赖。
- 实际修改：原样搬运 footer DOM；首页注入原 `await logout(); window.location.replace('/login')` callback。
- TypeScript：通过。
- E2E 与视觉：三张冻结基线 `3 passed`。
- DOM 等价：账户 Link、avatar、meta、actions、两个 button 的结构、顺序、className、图片和文案保持。
- 样式冻结检查：未修改任何样式或 `frontend/public/` 文件。
- 回滚方式：`git revert <FR-030-03 结果提交>`。
- 下一步唯一入口：FR-030-04，抽离侧栏顶部 WorkspacePicker 展示与折叠按钮，折叠回调由首页注入。
- 下一位接手人首先阅读：主方案 FR-030 和本记录。

## 2026-08-15 FR-030-02 抽离 SidebarResourceLinks

- 状态：已完成
- 负责人：Codex
- 基线提交：`dda0015`
- 结果提交：本记录所在提交
- 目标：原样搬运侧栏资源链接与运行日志入口。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/components/sidebar-resource-links.tsx`、本台账。
- 明确禁止：改变根元素、链接/按钮顺序、className、图标、文案、事件语义、CSS、资源、Store、API、路由和依赖。
- 实际修改：原样移动资源组根 div、标题、5 个 Link 和日志 button；首页只传入 activeModule 与原 setState 回调。
- TypeScript：通过。
- E2E 与视觉：三张冻结基线 `3 passed`。
- DOM 等价：根元素、直接子级数量、类型、顺序、className、图标、文案和 href 全部保持。
- 样式冻结检查：未修改任何样式或 `frontend/public/` 文件。
- 回滚方式：`git revert <FR-030-02 结果提交>`。
- 下一步唯一入口：FR-030-03，抽离侧栏账户展示与 footer actions，logout 作为 callback 注入且保持原异步顺序。
- 下一位接手人首先阅读：主方案 FR-030 和本记录。

## 2026-08-15 FR-020-02-02 建立 Workflow Publication API 门面

- 状态：已完成
- 负责人：Codex
- 基线提交：`758cbf2`
- 结果提交：本记录所在提交
- 目标：迁移 tool-publications 的 preview、读取、发布、启停、版本激活和删除请求。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workflows/api/workflows.ts`、workflows API 契约测试、本台账。
- 明确禁止：Copilot preview、SSE、底层 API、后端、请求语义、JSX、样式、DOM、Store、hooks、路由和依赖。
- 实际修改的文件：与允许范围一致；扩展 workflows 门面和路径契约测试。
- 请求契约：publication preview/GET/POST/PATCH/DELETE 路径不变；revision ID 继续编码；所有空 body 与发布字段逐字保留。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：workflows、conversations API 与 workspace model，`22 passed`。
- E2E：视觉基线 `3 passed`。
- 视觉对比：工作台壳、工作区设置和工作区切换浮层均与 FR-000 基线一致。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：关键页面加载成功；本步骤请求仍为原调用点一对一委托。
- 已知风险：Copilot preview 与 SSE 继续保留在既有 `lib/workflows`/hooks；不在 API 门面阶段重写流式协议。
- 回滚方式：`git revert <FR-020-02-02 结果提交>`。
- 下一步唯一入口：FR-020-03，建立 workspaces API 门面，先覆盖首页当前工作区列表，再覆盖设置页工作区/成员/邀请请求。
- 下一位接手人首先阅读：本记录和 workflows API 契约测试。

## 2026-08-15 FR-020-01 建立 Conversations API 门面

- 状态：已完成
- 负责人：Codex
- 基线提交：`61cd75f`
- 结果提交：本记录所在提交
- 目标：用命名函数替代首页会话 URL 字符串，仍委托现有 API helper 与 `lib/workflows` 兼容实现。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/conversations/api/conversations.ts`、对应 API 契约测试、本台账。
- 明确禁止：`lib/api.ts`、后端、URL/body/header/error 语义、JSX、样式、视觉资源、DOM、Store、hooks、路由和依赖。
- 实际修改的文件：与允许范围一致；新增 `features/conversations/api/conversations.ts` 和路径契约测试。
- 请求契约：列表、创建、详情、消息和 tail URL 保持逐字一致；PATCH/PUT/POST body 原样透传；底层 API helper 未修改。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：conversations API 与 workspace model，`19 passed`。
- E2E：视觉基线 `3 passed`，首页 mock 请求成功命中新门面后的原路径。
- 视觉对比：工作台壳、工作区设置和工作区切换浮层均与 FR-000 基线一致。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：关键页面加载成功，无路径缺失；请求次数与原调用点保持一对一。
- 已知风险：`lib/workflows` 仍保留工作流会话历史兼容函数，待所有调用迁移后再清理；本步骤不删除旧出口。
- 回滚方式：`git revert <FR-020-01 结果提交>`。
- 下一步唯一入口：FR-020-02，建立 workflows feature API 门面，优先迁移首页直接的 workflow CRUD 和发布请求，不改 SSE/preview 协议实现。
- 下一位接手人首先阅读：主方案 FR-020、依赖清单第 5 节和本记录。

## 2026-08-15 FR-010-05 收口首页确定性 Helpers

- 状态：已完成
- 负责人：Codex
- 基线提交：`cb0e660`
- 结果提交：本记录所在提交
- 目标：抽离发布 surface 默认值与节点运行变量映射，不让 feature model 反向依赖 UI 组件类型。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/model/workspace-page.ts`、`frontend/e2e/workspace-page-model.spec.ts`、本台账。
- 明确禁止：迁移 UI 组件类型、JSX、样式、视觉资源、DOM、Store、API、hooks、路由和依赖。
- 实际修改的文件：与允许范围一致。
- 行为基线或新增测试：覆盖无发布记录时的四项默认值、已有发布记录值与空欢迎语；覆盖 runtimeInputs 优先于 inputs 和节点运行变量映射。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：`playwright test e2e/workspace-page-model.spec.ts --workers=1`，`16 passed`。
- E2E：`playwright test e2e/refactor-visual-baseline.spec.ts --workers=1`，`3 passed`。
- 视觉对比：工作台壳、工作区设置和工作区切换浮层均与 FR-000 基线一致。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：视觉测试页面加载成功；本步骤不触及请求实现。
- 已知风险：发布 surface 使用结构化输入避免 feature model 反向依赖 UI 类型；若组件契约扩展需同步测试。
- 回滚方式：`git revert <FR-010-05 结果提交>`。
- 下一步唯一入口：FR-010-06，只迁移 `WorkspaceModule`、侧栏会话与删除目标等纯 shell 类型及常量；pending workflow UI 类型暂留页面。
- 下一位接手人首先阅读：本记录与依赖清单第 8、9 节。

## 2026-08-15 FR-010-04-02 抽离 Canvas Snapshot 映射

- 状态：已完成
- 负责人：Codex
- 基线提交：`a7df268`
- 结果提交：本记录所在提交
- 目标：原样迁移旧 block type 兼容和 WorkflowDefinition 到 React Flow snapshot 的映射。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/model/workspace-page.ts`、`frontend/e2e/workspace-page-model.spec.ts`、本台账。
- 明确禁止：block registry 内容、Store、JSX、样式、视觉资源、DOM、API、hooks、路由和依赖。
- 实际修改的文件：与允许范围一致。
- 行为基线或新增测试：覆盖 legacy `input` 到 `start`；覆盖节点位置、名称、config、registry 颜色/图标、未知节点 fallback，以及边 handle 的 null 到 undefined 兼容。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：`playwright test e2e/workspace-page-model.spec.ts --workers=1`，`14 passed`。
- E2E：`playwright test e2e/refactor-visual-baseline.spec.ts --workers=1`，`3 passed`。
- 视觉对比：工作台壳、工作区设置和工作区切换浮层均与 FR-000 基线一致。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：视觉测试页面加载成功；本步骤不触及请求实现。
- 已知风险：映射仍读取现有 block registry；registry 的 ID、颜色和图标继续视为兼容契约。
- 回滚方式：`git revert <FR-010-04-02 结果提交>`。
- 下一步唯一入口：FR-010-05，只迁移发布默认值和节点运行变量两个剩余确定性 helper，完成后复核 FR-010 收口。
- 下一位接手人首先阅读：本记录与依赖清单第 8、9 节。

## 2026-08-15 FR-010-03 抽离 Starter Variables 纯函数

- 状态：已完成
- 负责人：Codex
- 基线提交：`25f14d9`
- 结果提交：本记录所在提交
- 目标：原样迁移 starter variables 的规范化、工作流/画布读取、输入序列化和输入同步函数。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/model/workspace-page.ts`、`frontend/e2e/workspace-page-model.spec.ts`、本台账。
- 明确禁止：消息映射、canvas snapshot、JSX、样式、视觉资源、DOM、Store、API、hooks、路由和依赖。
- 实际修改的文件：与允许范围一致。
- 行为基线或新增测试：覆盖无效变量过滤、默认 required/options/defaultValue、工作流与画布 start/webhook 节点读取、输入去空格序列化、文件默认值优先和旧输入同步。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：`playwright test e2e/workspace-page-model.spec.ts --workers=1`，`9 passed`。
- E2E：`playwright test e2e/refactor-visual-baseline.spec.ts --workers=1`，`3 passed`。
- 视觉对比：工作台壳、工作区设置和工作区切换浮层均与 FR-000 基线一致。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：视觉测试页面加载成功；本步骤不触及请求实现。
- 已知风险：`getNodeRunVariables` 依赖 block registry，本步骤按范围继续留在首页；不在纯函数迁移中改动变量优先级规则。
- 回滚方式：`git revert <FR-010-03 结果提交>`。
- 下一步唯一入口：FR-010-04；先进一步拆分消息映射与 canvas snapshot，避免在单个提交中同时引入过多类型依赖。
- 下一位接手人首先阅读：依赖清单第 8、9 节和本记录。

## 2026-08-15 FR-010-02 抽离 Workflow Preview 纯函数

- 状态：已完成
- 负责人：Codex
- 基线提交：`7526576`
- 结果提交：本记录所在提交
- 目标：原样迁移 preview metadata 合并、preview ID 提取和工作流内容变更判断。
- 允许修改的文件：`frontend/app/page.tsx`、`frontend/features/workspace/model/workspace-page.ts`、`frontend/e2e/workspace-page-model.spec.ts`、本台账。
- 实际修改的文件：与允许范围一致。
- 明确未修改：JSX、样式、视觉资源、DOM、文案、Store、API、hooks、路由和依赖。
- 行为基线或新增测试：覆盖忽略 null/undefined 的非突变合并、显式与嵌套 preview ID 优先级、忽略侧栏元数据并识别工作流内容变化。
- TypeScript：`tsc --noEmit --incremental false -p tsconfig.check.json` 通过。
- 定向测试：`playwright test e2e/workspace-page-model.spec.ts --workers=1`，`6 passed`。
- E2E：`playwright test e2e/refactor-visual-baseline.spec.ts --workers=1`，`3 passed`。
- 视觉对比：工作台壳、工作区设置和工作区切换浮层均与 FR-000 基线一致。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 浏览器控制台与网络请求检查：视觉测试页面加载成功；本步骤不触及请求实现。
- 已知风险：变更判断继续使用 JSON 序列化并保持原有顺序敏感语义；本步骤不做算法优化。
- 回滚方式：`git revert <FR-010-02 结果提交>`。
- 下一步唯一入口：FR-010-03，只迁移 starter variables 的规范化、读取、序列化和同步纯函数及其测试。
- 下一位接手人首先阅读：依赖清单第 8、9 节和本记录。

## 2026-08-19 FR-070-08-04 提取 VarInput 组件

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`369f9cb`。
- 结果提交：`a0491c0`。
- 目标：将 VarInput（支持 `/` 触发变量选择的输入框）从 node-panel.tsx 迁入 features/workflows/components。
- 允许修改的文件：`frontend/components/workflow/node-panel.tsx`、`frontend/features/workflows/components/node-panel-var-input.tsx`（新增）。
- 实际修改的文件：与允许范围一致。
- 明确未修改：JSX、样式、视觉资源、DOM、文案、Store、API、hooks、路由和依赖。
- 行为基线或新增测试：VarInput 245 行原段迁入，使用 useWorkflowStore 获取 nodes，tokenizeVariableReferences 渲染 display segments。
- TypeScript：`tsc --noEmit` 通过。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 回滚方式：`git revert a0491c0`。
- 下一步唯一入口：FR-070-08-05，提取集成组件。

## 2026-08-19 FR-070-08-05 提取集成载荷组件

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`a0491c0`。
- 结果提交：`6eccfc6`。
- 目标：将 IntegrationStringList、IntegrationPayloadEditor、IntegrationToolSelector 从 node-panel.tsx 迁入 features/workflows/components。
- 允许修改的文件：`frontend/components/workflow/node-panel.tsx`、`frontend/features/workflows/components/node-panel-integration.tsx`（新增）。
- 实际修改的文件：与允许范围一致。
- 明确未修改：JSX、样式、视觉资源、DOM、文案、Store、API、hooks、路由和依赖。
- 行为基线或新增测试：三个组件 151 行原段迁入，依赖 VarInput、KeyValueEditor、action value 工具函数。
- TypeScript：`tsc --noEmit` 通过。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 回滚方式：`git revert 6eccfc6`。
- 下一步唯一入口：FR-070-08-06，提取字段渲染组件。

## 2026-08-19 FR-070-08-06 提取字段渲染组件

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`6eccfc6`。
- 结果提交：`b4a9822`。
- 目标：将 ConfigField、ToolSelector、MessagesInput、SkillSelector、KnowledgeBaseSelector、AgentDefinitionSelector、renderField、InfoRow、PortList、EmptyState 共 10 个组件/函数迁入 node-panel-fields.tsx，清理 node-panel.tsx 废弃 imports。
- 允许修改的文件：`frontend/components/workflow/node-panel.tsx`、`frontend/features/workflows/components/node-panel-fields.tsx`（新增）。
- 实际修改的文件：与允许范围一致。
- 明确未修改：JSX、样式、视觉资源、DOM、文案、Store、API、hooks、路由和依赖。
- 行为基线或新增测试：645 行 feature 文件；node-panel.tsx 从 1651 行缩减至 373 行，仅保留 NodePanel 组件与受控 imports。
- TypeScript：`tsc --noEmit` 通过。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 回滚方式：`git revert b4a9822`。
- 下一步唯一入口：FR-070-08-07，controller hooks 提取。

## 2026-08-20 FR-070-08-07 添加 NodePanel controller hook

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`b4a9822`。
- 结果提交：`38d35d8`。
- 目标：创建 useNodePanelController，将 NodePanel 的 3 state/3 effect/2 ref/12 derived/7 actions 迁入 features/workflows/hooks。
- 允许修改的文件：`frontend/features/workflows/hooks/use-node-panel-controller.ts`（新增）。
- 实际修改的文件：与允许范围一致。
- 明确未修改：JSX、样式、视觉资源、DOM、文案、Store、API、路由和依赖。
- TypeScript：`tsc --noEmit` 通过。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 回滚方式：`git revert 38d35d8`。
- 下一步唯一入口：FR-070-08-08，视图简化。

## 2026-08-20 FR-070-08-08 NodePanel 视图简化

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`38d35d8`。
- 结果提交：`288d7e5`。
- 目标：NodePanel 去除内联 state/effect/ref，仅保留 JSX 渲染逻辑。
- 允许修改的文件：`frontend/components/workflow/node-panel.tsx`、`frontend/features/workflows/hooks/use-node-panel-controller.ts`。
- 实际修改的文件：与允许范围一致。
- 明确未修改：样式、视觉资源、DOM 结构、文案、Store、API、路由和依赖。
- 行为基线：NodePanel 373→271 行；零 state、零 effect、零 ref；所有逻辑通过 controller 管理。
- TypeScript：`tsc --noEmit` 通过。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 回滚方式：`git revert 288d7e5`。
- 下一步唯一入口：FR-070-08-09，feature 归属迁移。

## 2026-08-20 FR-070-08-09 feature 归属迁移

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`288d7e5`。
- 结果提交：`4884381`。
- 目标：NodePanel 迁入 features/workflows/components，原位置保留 compat re-export。
- 允许修改的文件：`frontend/components/workflow/node-panel.tsx`、`frontend/features/workflows/components/node-panel.tsx`（新增）。
- 实际修改的文件：与允许范围一致。
- 明确未修改：JSX、样式、视觉资源、DOM、文案、Store、API、hooks、路由和依赖。
- TypeScript：`tsc --noEmit` 通过。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 回滚方式：`git revert 4884381`。
- 下一步唯一入口：FR-070-08-10，消费者直连 feature import。

## 2026-08-20 FR-070-08-10 消费者迁移与 compat 删除

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`4884381`。
- 结果提交：`08038bc`。
- 目标：workflow-right-panel 直连 feature import，删除 compat re-export stub。
- 允许修改的文件：`frontend/components/workflow/node-panel.tsx`（删除）、`frontend/components/workflow/workflow-right-panel.tsx`。
- 实际修改的文件：与允许范围一致。
- 明确未修改：JSX、样式、视觉资源、DOM、文案、Store、API、hooks、路由和依赖。
- TypeScript：`tsc --noEmit` 通过。
- 样式冻结检查：本步骤未修改任何 `.css/.scss/.sass/.less` 或 `frontend/public/` 文件。
- 回滚方式：`git revert 08038bc`。
- 下一步唯一入口：FR-070-08-11，阶段收口。

## 2026-08-20 FR-070-08-11 节点面板阶段收口

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`a4fa67c`。
- 目标：复扫节点面板职责、所有权、依赖、行数、CSS/public 与门禁。
- 结果：8 个 feature files，1747 行总计（原 1651 行单文件拆分为模块化结构）。
- 文件清单：
  - `features/workflows/components/node-panel.tsx` — 271 行（视图壳层）
  - `features/workflows/components/node-panel-fields.tsx` — 645 行（字段渲染组件）
  - `features/workflows/components/node-panel-var-input.tsx` — 245 行（变量输入）
  - `features/workflows/components/node-panel-integration.tsx` — 151 行（集成组件）
  - `features/workflows/model/node-panel.ts` — 81 行（类型与常量）
  - `features/workflows/utils/node-panel-utils.ts` — 108 行（纯工具函数）
  - `features/workflows/hooks/use-node-panel-api.ts` — 85 行（API hooks）
  - `features/workflows/hooks/use-node-panel-controller.ts` — 161 行（controller hook）
- CSS/public 变更：零。
- TypeScript：`tsc --noEmit` 通过。
- 样式冻结检查：`git diff a4fa67c...HEAD -- frontend` 无 `.css/.scss/.sass/.less` 或 `public/` 变更。
- 已知遗留：`components/workflow/dynamic-outputs.ts` 和 `components/workflow/node-next-step.ts` 仍为共享组件，待 FR-070-09 工作流编辑器核心重构时一并处理。
- 回滚方式：逐步骤 revert（FR-070-08-02 至 FR-070-08-10）。
- 下一步唯一入口：FR-070-09-01 工作流编辑器核心审计。

## 2026-08-20 FR-070-09-07 编辑器核心阶段收口

- 状态：已完成。
- 负责人：Codex。
- 基线提交：`45c2b8a`。
- 目标：复扫编辑器核心职责、所有权、依赖、行数、CSS/public 与门禁。
- 结果：7 个新增 feature files，1491 行总计。
- 文件清单：
  - `features/workflows/components/canvas-toolbar.tsx` — 229 行（工具栏视图壳层）
  - `features/workflows/components/floating-block-palette.tsx` — 120 行（浮动面板视图壳层）
  - `features/workflows/components/workflow-publish-dialog.tsx` — 386 行（发布对话框）
  - `features/workflows/components/workflow-run-dialog.tsx` — 341 行（运行对话框）
  - `features/workflows/model/canvas-editor.ts` — 117 行（常量/类型/工具函数）
  - `features/workflows/hooks/use-canvas-toolbar-controller.ts` — 166 行（toolbar controller）
  - `features/workflows/hooks/use-floating-palette-controller.ts` — 132 行（palette controller）
- CSS/public 变更：零。
- TypeScript：`tsc --noEmit` 通过。
- 样式冻结检查：`git diff 45c2b8a...HEAD -- frontend` 无 `.css/.scss/.sass/.less` 或 `public/` 变更。
- 剩余 components/workflow/ 文件（1706 行）：workflow-canvas、workflow-right-panel、workflow-block、node-quick-add、node-next-step、variable-dropdown、variable-selector、variable-reference、dynamic-outputs、block-icon、editors/ 等——均为 React Flow 集成或小型共享组件，暂不迁移。
- 回滚方式：逐步骤 revert（FR-070-09-02 至 FR-070-09-06）。
- 下一步唯一入口：FR-080 收尾治理。
