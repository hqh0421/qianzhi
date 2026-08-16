# 工作区设置页重构清单

更新时间：2026-08-16
适用阶段：FR-070-01
基线提交：`db7e7de`

## 1. 当前边界

入口 `apps/web/app/settings/workspace/page.tsx` 当前约 415 行，同时承担：

- 角色、审计动作、审计资源的中文映射；
- 时间、下载文件名、审计查询、成员检索和待处理邀请派生；
- 工作区/成员/邀请/权限/当前用户/审计日志加载；
- 工作区切换、邀请创建/重发/撤销、角色变更、移交、移除、退出、审计导出；
- 顶部导航、工作区下拉、摘要、邀请卡片、成员表、审计卡片和确认弹窗；
- 22 组页面 state，以及 localStorage、clipboard、window.open、Blob URL 和 Router 副作用。

已有数据边界为 `features/workspaces/api/workspaces.ts`。FR-020 已把设置页请求迁入该门面，FR-070-01 不重写底层 HTTP。

## 2. 视觉与 DOM 冻结

以下内容来自已经确认的设计稿实现，整个 FR-070-01 禁止变化：

- `workspaceSettingsPage > settingsLayout > settingsContent` 层级；
- 返回按钮、标题 icon 方框、两项 tab、工作区下拉及其向下偏移和 z-index；
- 邀请、待处理、成员管理三处 icon 均为“小 icon 嵌入带边框方框”，不能铺满容器；
- 邀请/待处理两列、成员表、审计卡片、确认弹窗的 className、直接子级、顺序与条件；
- 所有 `data-testid`、aria、button/select/input 属性、文案和图片路径；
- `workspace.css`、`actions.css`、`workspace-ratio.css` 和 `public/workspace-ui/**` 全部冻结。

视觉基线：`workspace-settings.png` 与 `workspace-settings-switcher.png`；每个代码步骤仍需连同工作台基线和 7 项交互运行完整 `10 passed`。

## 3. 数据与行为冻结

- 首次加载默认使用 `qianzhi_workspace_id`，否则回退列表第一项；请求成员、权限、当前用户必须并行。
- 只有 `workspace.member.manage` 才加载邀请；只有 security section 且具备 `audit.read` 才加载审计。
- 工作区切换前必须清除 invitation token/url/source workspace，切换 API 与 localStorage 更新后再按目标 ID 重新加载。
- 邀请链接继续使用当前 origin 和 encodeURIComponent token；重发后旧链接失效的后端语义不变。
- 角色变更保持错误捕获和 reload；所有者移交、撤销邀请、移除成员与退出继续经确认弹窗。
- 管理员不能修改自己或其他管理员，所有者角色不可编辑；只有当前 owner 可移除成员。
- 审计查询字段仍为 `limit`、`action`、`resource_type`；导出保持 POST、CSRF/workspace header、Blob URL 生命周期和 CSV 命名。
- confirmation 的 onConfirm 继续是原闭包；overlay 点击关闭、dialog stopPropagation、confirming 禁用态和错误回写不变。

## 4. 分步顺序

| 顺序 | 迁移单元 | 允许内容 | 主要门禁 |
| :--- | :--- | :--- | :--- |
| FR-070-01-01 | 页面审计 | 本清单、依赖台账、进度台账 | 只改文档 |
| FR-070-01-02 | 纯 model | roles/labels/time/download/search/member filter/pending invitations；补纯函数测试 | TypeScript、model/API、视觉/交互 |
| FR-070-01-03 | ConfirmationDialog | 原样搬运 modal DOM 与 callbacks | TypeScript、overlay/confirm 交互、视觉 |
| FR-070-01-04 | InvitationsSection | 邀请与待处理两卡，全部数据/回调由 props 注入 | TypeScript、邀请表单/菜单 mock、视觉 |
| FR-070-01-05 | MembersSection | 成员检索、表格、权限 disabled 与 actions 展示 | TypeScript、权限矩阵 mock、视觉 |
| FR-070-01-06 | AuditSection | filters、清除、导出和日志列表展示 | TypeScript、筛选 query/API、视觉 |
| FR-070-01-07 | WorkspaceSettingsHeader | 返回、标题、tabs、下拉、notice、summary | TypeScript、下拉视觉/交互 |
| FR-070-01-08-00 | data controller 审计 | 核对 state/闭包依赖并固定单一 hook 边界 | 只改文档 |
| FR-070-01-08-01 | settings controller | 整体搬运连续的 state/derived/load/effect/actions；页面只组合 props | API 契约、mock controller 交互、视觉/交互 |
| FR-070-01-09 | 阶段收口 | 复扫职责、行数、CSS/public、剩余风险 | 全量门禁、纯文档提交 |

任何步骤若需要改 CSS 才能保持视觉，立即回退该步骤并重新选择组件边界，禁止以“像素修复”掩盖 DOM 不等价。

## 5. 首个代码步骤

FR-070-01-02 只新增 `features/workspaces/model/workspace-settings.ts`，迁移纯常量/函数并保留页面调用结果：

- `workspaceRoles`；
- `workspaceAuditActionLabel` / `workspaceAuditResourceLabel`；
- `formatWorkspaceAuditTime`；
- `safeWorkspaceDownloadName`；
- `buildWorkspaceAuditSearch`；
- `filterWorkspaceMembers`；
- `getPendingWorkspaceInvitations`。

该步骤不移动 state、effect、API、JSX 或样式。

## 6. 迁移记录

- FR-070-01-02：角色/审计标签、时间、下载名、audit query、成员过滤和待处理邀请已迁入纯 model；页面 JSX/state/effect/API 不变。TypeScript、model/API `7 passed`、视觉/交互 `10 passed`，CSS/public 零改动。
- FR-070-01-03：确认弹窗 DOM 已原样迁入 `WorkspaceConfirmationDialog`，页面继续持有 confirmation controller；新增 dialog/overlay/cancel 行为门禁后完整视觉/交互套件提升为 `11 passed`，CSS/public 零改动。
- FR-070-01-04：邀请成员与待处理两卡已原样迁入 `WorkspaceInvitationsSection`；API、token state、confirmation 与 clipboard/window 副作用仍由页面 callbacks 持有。TypeScript、视觉/交互 `11 passed`，CSS/public 零改动。
- FR-070-01-05：成员标题/搜索/表格/actions 已原样迁入 `WorkspaceMembersSection`，disabled 条件提炼为纯权限谓词并覆盖 owner/admin/self 矩阵；页面继续持有 query、API 与 confirmation。TypeScript、model `5 passed`、视觉/交互 `11 passed`。
- FR-070-01-06：审计标题、导出、filters、清除与日志列表已原样迁入 `WorkspaceAuditSection`；query/load/Blob 导出仍由页面持有。新增 security filter 交互后完整套件为 `12 passed`，CSS/public 零改动。
- FR-070-01-07：settingsLayout/settingsContent、返回、标题/tabs、工作区下拉、notice 与 summary 已原样迁入 `WorkspaceSettingsShell`，三个内容区通过 children 保持原位置。TypeScript、视觉/交互 `12 passed`，CSS/public 零改动。
- FR-070-01-08-01：连续的数据闭包已整体迁入单一 `useWorkspaceSettingsController`；设置页降至 122 行纯组合层，仍保留 router、clipboard/window 边界。TypeScript、model/API `8 passed`、视觉/交互 `12 passed`，并验证确认撤销真实 mock DELETE 与 reload；CSS/public 零改动。

## 7. Controller 审计结论

展示边界稳定后，设置页剩余约 259 行，其中 state/derived/load/effect/actions 是一段连续且高度共享的闭包：邀请、成员、审计和 confirmation 都依赖同一个 `workspaceId`、`load`、`setNotice` 与 `setConfirmation`。

禁止拆成多个相互调用的 hook。FR-070-01-08-01 采用单一 `useWorkspaceSettingsController`，整体搬运：

- 17 组页面 state 与 current/capabilities/visibleMembers/pendingInvitations 派生；
- auditSearch、load、section/filter effect、switchTo；
- invite/resend、transfer/role/leave、audit export、executeConfirmation；
- revoke invitation 与 remove member 的 confirmation 创建闭包。

hook 唯一外部输入是退出工作区成功后的路由 callback；返回值只供现有四个组件组装 props。clipboard.writeText、window.open 和返回工作台 router.push 仍留在页面，因为它们是组件事件边界，不与数据 controller 共享状态。

冻结要求：原 state 声明顺序、load 内 Promise.all 和条件请求、effect dependencies、每个 async action 的 try/catch/finally、localStorage/Blob URL 以及 confirmation onConfirm 闭包必须整体等价。

## 8. FR-070-01 完成结论

FR-070-01 已完成。入口由初始约 415 行降至 122 行，并成为只负责路由/浏览器事件边界与 feature 组件组合的薄页面：

- 页面不再持有 React state/effect，不再直接依赖 workspace API 或业务 model；
- `features/workspaces` 形成 API、纯 model、单一 controller 与 5 个展示组件的明确边界；
- controller 保留原 state、请求、effect、localStorage、token/URL、Blob 和 confirmation 闭包时序；
- TypeScript、model/API `8 passed`、完整视觉/交互 `12 passed`；
- 相对 controller 基线 `e8fc837`，CSS/public 冻结检查无输出；整个阶段未修改设置页样式与视觉资源。

后续若修改 effect dependencies、请求竞争或错误策略，应视为行为改造另立项目；不得回填到本次无样式重构。FR-070 的下一入口为文件页专项审计。
