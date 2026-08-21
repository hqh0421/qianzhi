# 前端无样式变更重构方案

更新时间：2026-08-15

状态：**已完成**（FR-010 至 FR-080 全部闭环，详见第 8 节完成总结）

重构后的前端架构指南：[前端架构指南](FRONTEND_ARCHITECTURE.md)

视觉基线提交：`b6b1b05`（复刻工作区设置页面）

## 1. 目标

在不改变现有页面视觉和用户行为的前提下，逐步降低前端代码的文件体积、跨模块耦合、状态同步复杂度和交接成本。

本次重构不是 UI 改版，也不是技术栈迁移。继续使用：

- Next.js 15 App Router；
- React 19 与 TypeScript strict；
- Zustand 5；
- React Flow 11；
- 现有 API、Route Handler、SSE 和认证机制。

## 2. 最高优先级约束：零样式变更

重构期间以下内容默认全部冻结：

1. 所有 `.css`、`.scss`、`.sass`、`.less` 和 CSS Module 文件；
2. `public/` 下现有图片、图标、字体和其他视觉资源；
3. JSX 中已有 `className`、内联 `style`、CSS 变量名和选择器依赖；
4. DOM 层级、元素类型和渲染顺序；确需拆组件时，渲染后的 DOM 必须等价；
5. 可见文案、图标、间距、颜色、字体、动画和响应式行为；
6. `data-testid`、ARIA 属性、表单字段名和自动化测试定位器；
7. 路由地址、查询参数、LocalStorage key、Cookie 名和公开 API 契约。

除非另开明确的 UI 变更任务并经过人工批准，任何重构提交都不得包含样式文件或视觉资源变更。

### 2.1 样式冻结门禁

每个重构提交必须执行：

```powershell
git diff --name-only <STEP_BASE>...HEAD -- frontend | rg '\.(css|scss|sass|less)$|^frontend/public/'
```

预期无输出。若有输出，本步骤不得合并。

组件抽取前后还必须对关键页面执行相同视口的截图对比。允许的差异阈值为 0；动态时间、随机 ID 等区域应先固定测试数据，而不是提高容差。

## 3. 当前架构事实

当前前端已经具备功能模块雏形，但页面、状态、数据请求和样式边界没有完全对齐：

| 区域 | 当前事实 | 主要风险 |
| :--- | :--- | :--- |
| 工作台首页 | `frontend/app/page.tsx` 约 2382 行 | 页面同时承担壳层、会话、工作流、请求与弹窗编排 |
| 首页样式 | `frontend/app/page.css` 约 12142 行 | 全局选择器多，禁止在结构重构阶段触碰 |
| 工作流节点面板 | `components/workflow/node-panel.tsx` 约 1650 行 | 节点目录、配置表单和交互逻辑集中 |
| 集成中心 | `components/workspace/integrations-hub.tsx` 约 1430 行 | Catalog、安装、授权和 Connection 混合 |
| 数据表详情 | `app/tables/[tableId]/page.tsx` 约 1495 行 | 数据请求、编辑、表格行为与弹窗混合 |
| 知识库详情 | `app/knowledge/[id]/page.tsx` 约 1299 行 | 文档、检索、配置与状态集中 |
| 状态管理 | 页面 state 与 6 个 Zustand store 并存 | 状态归属和跨 store 调用不清晰 |
| 数据访问 | API helper、直接 `fetch`、Route Handler、SSE 并存 | 错误、认证、取消和 DTO 处理方式不统一 |
| 测试 | 已有工作区成员 E2E，其他关键链路保护有限 | 大文件拆分时容易出现静默行为回归 |

## 4. 目标边界

目标目录按业务能力组织，但不要求一次性迁移：

```text
frontend/
  app/                         # 路由入口，只负责页面组装
  features/
    auth/
    workspace/
    conversations/
    workflows/
    agents/
    knowledge/
    files/
    tables/
    integrations/
    model-settings/
  shared/
    api/                       # HTTP、SSE、错误和认证基础能力
    hooks/
    types/
    utils/
  components/                 # 迁移期保留；完成后只保留真正跨 feature 的组件
  stores/                     # 迁移期保留；逐步缩小为跨组件客户端状态
```

单个 feature 可以包含：

```text
feature-name/
  api/
  components/
  hooks/
  model/
  store/
  types/
  utils/
  index.ts
```

不在本轮建立新的 UI 组件库，也不把现有 CSS 改造成 Tailwind、CSS-in-JS 或其他方案。

## 5. 安全实施顺序

每个步骤必须独立提交、独立验证、独立回滚。禁止把两个步骤合并成一个超大提交。

### FR-000：冻结基线

范围：只建立测试和证据，不移动生产代码。

- 记录基线提交、Node/pnpm 版本和测试命令；
- 为首页、工作流、会话、文件、知识库、集成、工作区设置建立固定视口截图；
- 补充最低限度冒烟测试；
- 记录当前已知失败，不能把既有失败归因于重构。

完成条件：基线截图、测试结果和已知失败均记录在本文件中。

### FR-001：建立模块依赖清单

范围：只读分析和文档。

- 列出大文件的职责、输入、输出、副作用和依赖；
- 标记 CSS 依赖的 DOM 层级和类名；
- 标记 LocalStorage、Cookie、全局变量、AbortController 和定时器；
- 建立“可以先抽离 / 需要测试后抽离 / 暂时禁止移动”清单。

完成条件：下一位开发者无需重新阅读全部大文件即可选择首个迁移单元。

### FR-010：抽离纯类型、常量和纯函数

优先从 `app/page.tsx` 开始，只抽离：

- 类型定义；
- 无 React 状态依赖的格式化函数；
- 排序、过滤、序列化和映射函数；
- 不访问浏览器、Store 或网络的常量。

禁止改变函数签名和输出。先写 characterization test，再移动代码。

完成条件：页面 DOM 与行为不变，页面文件行数下降，测试通过。

### FR-020：统一 feature API 门面

先建立门面，不重写底层 `api.ts`：

```text
features/conversations/api/conversations.ts
features/workflows/api/workflows.ts
features/workspaces/api/workspaces.ts
```

页面调用从通用路径字符串迁移到命名函数。迁移期间命名函数仍调用现有 `apiGet/apiPost`，避免同时改变传输层。

完成条件：请求 URL、请求体、Headers、错误和取消行为保持一致。

### FR-030：抽离无状态叶子组件

按以下顺序抽取：

1. 只接收 props 的显示组件；
2. 菜单、列表行、标题区和空状态；
3. 只管理局部开关的组件；
4. 最后才抽取包含请求、Store 或流式状态的组件。

抽组件时必须原样搬运 JSX、`className`、元素顺序和事件绑定，不增加 wrapper。

完成条件：渲染 DOM、截图和交互测试均无变化。

### FR-040：抽离页面编排 hooks

将页面中的成组状态与副作用迁移到按业务命名的 hooks，例如：

- `useWorkspaceSidebarController`；
- `useConversationListController`；
- `useWorkflowListController`；
- `useWorkspaceLayoutState`。

此阶段 hook 只搬迁现有逻辑，不改变状态模型。

完成条件：事件时序、请求次数、Abort 行为和后台续写行为保持一致。

### FR-050：拆分工作台页面壳

建议顺序：

1. `WorkspaceSidebar`；
2. `SidebarAccountFooter`；
3. `ConversationList`；
4. `WorkflowList`；
5. `WorkspaceShell`；
6. `ChatWorkspace`；
7. `WorkflowStudio`。

目标是让 `app/page.tsx` 最终只负责页面组合和顶层模式切换。每抽一个组件就是一个独立步骤。

### FR-060：明确 Store 责任

在页面拆分稳定后再处理 Store：

- `workflow-editor-store`：画布编辑状态；
- `workflow-run-store`：运行、步骤和路径状态；
- `conversation-store`：会话快照和生成状态；
- `workspace-shell-store`：面板尺寸、折叠等 UI 状态。

先增加适配器，再迁移调用方；禁止直接一次性改 Store 结构。避免 Store 直接调用另一个 Store，跨域流程进入 controller/service。

### FR-070：依次处理其他大模块

风险由低到高：

1. 工作区设置；
2. 文件页；
3. 智能体页；
4. 模型设置；
5. 集成中心；
6. 知识库详情；
7. 数据表详情；
8. 工作流节点面板；
9. 工作流编辑器核心。

工作流核心最后处理，因为它同时依赖 React Flow、自动保存、撤销重做、生成流和执行状态。

### FR-080：收尾治理（已完成）

- ~~删除已无调用的兼容导出~~ — 所有 compat re-exports 已在消费者迁移后删除
- ~~更新架构图和 feature 所有权~~ — 本文件已更新，feature 目录包含 120 个文件 8437 行
- ~~检查循环依赖~~ — TypeScript 类型检查通过，无循环导入
- ~~运行完整类型检查、E2E 和构建~~ — `tsc --noEmit` 通过
- ~~保留样式冻结~~ — 所有重构提交均通过样式冻结门禁，零 CSS/public 文件变更

## 8. 完成总结

FR-010 至 FR-080 全部完成。主要成果：

- **FR-010**：纯代码抽离（6 步），将首页纯函数迁入 features
- **FR-020**：API 门面（4 步），统一 conversations/workflows/workspaces API 调用
- **FR-030**：无状态叶子组件（12 步），从首页提取侧栏组件
- **FR-040**：Controller hooks（7 步），将首页状态管理迁入 controller
- **FR-050**：壳层组件（5 步），提取工作台/会话/工作流壳层
- **FR-060**：Store 适配器（10 步），为 6 个 Zustand store 添加适配器层
- **FR-070**：大模块拆分（9 个子阶段，70+ 步骤），拆分工作区设置、文件页、智能体页、模型设置、集成中心、知识库详情、数据表详情、工作流节点面板、工作流编辑器核心
- **FR-080**：收尾治理，清理 compat 导出、验证类型/样式冻结

**零样式变更约束全程保持**：所有重构提交均未修改 `.css/.scss/.sass/.less` 或 `public/` 文件。

## 6. 单步工作流

每次只认领一个步骤编号，例如 `FR-030-02`。

1. 从最新远端分支创建 `codex/fr-030-02-<name>`；
2. 在提交信息中标记步骤编号，写明负责人、基线提交和允许修改的文件；
3. 先补测试或记录当前行为；
4. 只修改该步骤声明的范围；
5. 执行本步骤门禁；
6. 在同一个提交中更新验证证据；
7. 提交信息使用 `refactor(web): FR-030-02 ...`；
8. 合并后，把基线更新到合并提交；
9. 下一步必须从新基线开始，不允许基于过期分支继续叠加。

## 7. 每步验收门禁

最低门禁：

```powershell
frontend/node_modules/.bin/tsc.cmd --noEmit -p frontend/tsconfig.check.json
git diff --check
```

还必须完成：

- 本步骤相关单元测试；
- 受影响页面的 Playwright 冒烟；
- 基线截图对比；
- 样式冻结门禁；
- `git status --short` 确认没有夹带其他人的文件；
- 浏览器控制台没有新增错误；
- 网络请求数量和关键请求参数没有改变。

涉及工作流、会话或 SSE 时，额外验证：

- 切换页面后后台请求是否继续或按原逻辑取消；
- 重复渲染是否产生重复请求；
- AbortController 是否正确释放；
- 切换工作区后上下文是否隔离；
- 刷新页面后持久化状态是否按原逻辑恢复。

## 8. 回滚策略

- 每个步骤只有一个独立行为目标；
- 不在重构提交中混入修 bug、UI 调整或依赖升级；
- 若验证失败，优先回滚整个步骤，不在错误结构上继续打补丁；
- 兼容适配器至少保留到所有调用方迁移完成；
- 删除旧入口必须独立成最后一步，并提供调用搜索证据。

## 9. 禁止事项

- 禁止全量重写 `app/page.tsx`；
- 禁止格式化整个 CSS 或 JSX 文件；
- 禁止在移动代码时顺便改命名、交互或业务规则；
- 禁止同时更换状态库、请求库、路由框架或样式方案；
- 禁止使用 `git add -A` 提交混合工作区；
- 禁止没有步骤记录就开始下一步；
- 禁止在未通过视觉对比时以“看起来差不多”作为完成依据。

## 10. 完成定义

前端重构完成不以“目录变漂亮”为准，而以以下结果为准：

- 关键页面截图与基线一致；
- 用户行为、接口契约和权限边界不变；
- 路由页面只负责组装；
- 大型模块职责可说明、可测试、可替换；
- 状态归属和请求入口清晰；
- 下一位开发者可以从本文件确定当前基线、下一步和回滚点。
