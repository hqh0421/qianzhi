# 前端架构指南

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

更新时间：2026-08-23

本文档是千智前端开发的**活架构指南**，面向日常功能开发和 AI 辅助开发。所有新增功能、组件和状态管理都应遵守本文档中的分层规则和模式约定。

前端无样式变更重构（FR-010 至 FR-080）已经闭环：API 门面、叶子组件、Controller、页面壳、Store 适配器和九个大模块均已迁入当前分层。本文件同时承接原重构方案的最终结论，历史逐步执行清单不再单独维护。

“重构已完成”指既定 FR-010～FR-080 验收通过，不表示所有页面都已达到理想粒度。知识库文档详情、命中测试、统计和多路召回仍列在下方“待拆”路由中，作为后续结构债务按功能改动顺带治理。

## 1. 技术栈

| 技术 | 版本 | 用途 |
|:---|:---|:---|
| Next.js | 15.1.8 | App Router、Turbopack dev |
| React | 19 | UI 渲染 |
| TypeScript | strict | 类型安全 |
| Zustand | 5 | 客户端状态管理 |
| React Flow | 11 | 工作流画布 |
| elkjs | — | 画布自动布局（ELK layered） |
| zod | — | 运行时 schema 校验 |
| lucide-react | — | 图标库 |
| react-markdown | — | Markdown 渲染 |
| Playwright | — | E2E 测试 |
| pnpm | — | 包管理 |

样式方案为 **plain CSS**（无 Tailwind、无 CSS-in-JS、无 CSS Module 化改造计划）。主样式文件 `app/page.css` 约 256 KB，包含全局和页面级选择器。

## 2. 目录结构与分层规则

```text
frontend/
  app/                    # 路由入口 + API Route Handlers
  features/               # Feature-sliced 模块（125 文件，10 个域）
    agents/               #   8 文件 — 智能体管理
    conversations/        #  12 文件 — 会话消息、上下文与人工审核
    files/                #   9 文件 — 文件库
    integrations/         #  16 文件 — 插件、技能、MCP、OAuth、动作 Trace
    knowledge/            #   9 文件 — 知识库详情
    model-settings/       #   9 文件 — 模型供应商与默认模型
    tables/               #  11 文件 — 数据表
    workflows/            #  27 文件 — 画布编辑器、节点面板、工具栏
    workspace/            #  16 文件 — 工作台壳层/侧栏/布局（UI-only，无 api/）
    workspaces/           #   8 文件 — 工作区设置/成员/邀请/审计
  components/             # 共享组件（~51 文件，迁移期保留）
  stores/                 # 6 个 Zustand store（全局状态）
  lib/                    # 共享工具库（15 文件：api、workflows、integrations 等）
  hooks/                  # 共享 hooks（5 个流式/上传 hook）
  blocks/                 # 工作流节点注册表（types.ts + registry.ts）
  e2e/                    # Playwright 测试（36 specs + visual baselines）
  public/                 # 静态资源
```

### 2.1 依赖方向规则

```text
app route → feature controller/component → feature api/model → shared api (lib/api.ts)
                                        \→ store adapter → existing stores (stores/*.ts)
```

- **禁止** `lib/`、`stores/`、`hooks/`、`blocks/` 反向依赖 `features/` 或 `app/`。
- **禁止** 新增 Store 到 Store 的直接调用。跨域流程进入 controller。
- **禁止** feature 之间直接互相导入；共享逻辑放 `lib/` 或 `components/`。

### 2.2 命名约定

- `workspace`（单数）= 工作台壳层、侧栏、布局，UI-only feature，无 `api/` 目录。
- `workspaces`（复数）= 工作区设置、成员管理、邀请和审计。
- 无 barrel 文件（`index.ts`）——所有导入使用深路径，如 `@/features/files/components/files-list`。

### 2.3 `app/api/` Route Handler 边界

`app/api/**/route.ts`（14 个）是浏览器与后端之间的代理/流式边界：

- `/api/knowledge/*`（9 个）：知识库代理路由
- `/api/v1/agents/chat/stream`、`/api/v1/workflows/run/stream`、`/api/v1/workflows/generate/stream`、`/api/v1/workflows/{id}/copilot/edit/stream`：SSE 流式代理
- `/api/v1/knowledge-bases/{id}/queries/statistics`：统计代理

**不得在页面或功能重构中迁移或改变 Route Handler 的响应语义。**

## 3. Feature 规范模式

### 3.1 目录布局

每个 feature 遵循以下结构（按需包含子目录）：

```text
feature-name/
  api/<feature>.ts          # API 门面：URL 构建器 + 类型化请求函数
  components/<component>.tsx # 纯视图组件：只接收 controller 返回的 props
  hooks/use-*-controller.ts # Controller hook：所有状态、副作用和动作
  model/<feature>.ts        # 纯 TypeScript：类型、常量、纯函数
  store/use-*-adapter.ts    # Store 适配器：隔离 feature 与全局 store
  utils/                    # 可选：feature 内部工具函数
```

### 3.2 API 门面模式

每个 feature 的 `api/` 文件提供 URL 构建器和类型化请求函数：

```typescript
// features/files/api/files.ts
const filePaths = {
  list: '/api/v1/files/workspace/list',
  upload: (folderId?: string) =>
    folderId ? `/api/v1/files/workspace/upload?folder_id=${encodeURIComponent(folderId)}`
             : '/api/v1/files/workspace/upload',
  detail: (id: string) => `/api/v1/files/workspace/${encodeURIComponent(id)}`,
  content: (id: string) => `/api/v1/files/workspace/${encodeURIComponent(id)}/content`,
}

export async function listFiles(params?: { folderId?: string; search?: string }) {
  return apiGet<{ files?: WorkspaceFile[] }>(filePaths.list, { /* ... */ })
}
```

所有函数委托 `lib/api.ts` 的 `apiGet/apiPost/apiPut/apiPatch/apiDelete`，不直接使用 `fetch`。

### 3.3 Model 模式

`model/` 文件是**纯 TypeScript**，不导入 React，不执行 I/O：

- 领域实体接口（`WorkspaceFile`、`WorkspaceAgent`）
- API 输入/结果类型
- UI 表单类型（与领域类型分离，如 `AgentDraftForm` 用逗号分隔字符串）
- 常量/目录（`CANVAS_CATEGORY_LABELS`、`AVAILABLE_TOOLS`）
- 纯变换/过滤函数（`serializeAgentDraft`、`filterWorkspaceMembers`）

### 3.4 Controller Hook 模式

每个页面或面板使用**单个 controller hook**，组件只负责渲染：

```typescript
// features/workflows/hooks/use-canvas-toolbar-controller.ts
export function useCanvasToolbarController(props?: { onSave?: () => Promise<void>; workflowId?: string | null }) {
  // 状态
  const [saveStatus, setSaveStatus] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle')
  const [showAddPopover, setShowAddPopover] = useState(false)

  // Store 适配器
  const { mode, setMode, isFullscreen, toggleFullscreen } = useWorkflowToolbarStoreAdapter()
  const { canUndo, canRedo, undo, redo } = useWorkflowHistoryStoreAdapter()

  // 派生数据
  const groupedAddBlocks = useMemo(() => groupBlocksByCategory(filteredBlocks), [filteredBlocks])

  // 副作用
  useEffect(() => { /* 外部点击关闭 popover */ }, [])

  // 动作
  const handleSave = useCallback(async () => { /* ... */ }, [onSave])

  return {
    // State
    saveStatus, showAddPopover, groupedAddBlocks,
    // Pass-through
    mode, setMode, isFullscreen, canUndo, canRedo,
    // Actions
    handleSave, undo, redo, toggleFullscreen, handleAddBlock,
  }
}
```

**规则**：
- 单 hook 每页面/面板；**禁止**拆成互相调用的多个 hook。
- 返回扁平对象，按 `State / Derived / Actions` 注释分组。
- 组件为纯视图，解构 controller 返回值渲染 JSX。
- 无参数的 `useXxxController()` 优先；需要外部回调时用可选 props。

### 3.5 Store 适配器模式

Feature 通过 adapter 访问全局 store，不直接导入 store：

```typescript
// features/workflows/store/use-workflow-toolbar-store-adapter.ts
type CanvasStoreSource = { mode: string; setMode: (m: string) => void; isFullscreen: boolean; toggleFullscreen: () => void }

const selectMode = (s: CanvasStoreSource) => s.mode
const selectFullscreen = (s: CanvasStoreSource) => s.isFullscreen

export function useWorkflowToolbarStoreAdapter() {
  const mode = useCanvasStore(selectMode)
  const setMode = useCanvasStore((s) => s.setMode)
  const isFullscreen = useCanvasStore(selectFullscreen)
  const toggleFullscreen = useCanvasStore((s) => s.toggleFullscreen)
  return { mode, setMode, isFullscreen, toggleFullscreen }
}

// 可选：非 React 上下文的命令式访问
export function getWorkflowToolbarCanvasInstance() {
  return useCanvasStore.getState().reactFlowInstance
}
```

**规则**：
- 使用本地结构类型，不导入 store 的完整类型。
- 导出窄选择器和扁平返回对象。
- 可选 `get*()` 函数用于非 React 上下文（如回调内部）。
- 9 个 adapter 文件分布在 `workflows/store/`（6）、`conversations/store/`（2）、`workspace/store/`（1）。

### 3.6 新功能检查清单

| 步骤 | 操作 | 验证 |
|:---:|:---|:---|
| 1 | 在 `features/` 创建对应域目录，建立 `api/` + `model/` + `hooks/` + `components/` | 目录结构符合规范 |
| 2 | 在 `api/` 建立 URL 构建器和类型化请求函数 | 委托 `lib/api.ts`，不直接用 `fetch` |
| 3 | 在 `model/` 定义类型、常量和纯函数 | 无 React 导入，无 I/O |
| 4 | 在 `hooks/` 编写 controller hook | 单 hook，返回扁平对象 |
| 5 | 在 `components/` 编写纯视图组件 | 只接收 controller 返回值 |
| 6 | 如需访问全局 store，在 `store/` 创建 adapter | 本地结构类型，不直接导入 store |
| 7 | 在 `app/` 路由入口组合 feature 组件 | 路由页只做组装，不含业务逻辑 |
| 8 | 执行样式冻结门禁 | `git diff --name-only HEAD~1 -- frontend \| grep -E '\.(css\|scss\|sass\|less)$\|^frontend/public/'` 无输出 |

## 4. 路由所有权映射

| 路由 | 实现 | 行数 | 目标 Feature |
|:---|:---|---:|:---|
| `/` | `app/page.tsx` | 1612 | workspace + conversations + workflows（壳层） |
| `/chat/new` | `app/chat/new/page.tsx` | 1 | 重定向到 `/` |
| `/settings/workspace` | `app/settings/workspace/page.tsx` | 122 | workspaces |
| `/settings/models` | `app/settings/models/page.tsx` | 24 | model-settings |
| `/files` | `app/files/page.tsx` | 97 | files |
| `/agents` | `app/agents/page.tsx` | 90 | agents |
| `/integrations` | `app/integrations/page.tsx` | 21 | integrations |
| `/knowledge` | `app/knowledge/page.tsx` | 136 | knowledge |
| `/knowledge/[id]` | `app/knowledge/[id]/page.tsx` | 13 | knowledge |
| `/knowledge/[id]/documents/[docId]` | `app/knowledge/[id]/documents/[docId]/page.tsx` | 519 | knowledge（待拆） |
| `/knowledge/[id]/hit-testing` | `app/knowledge/[id]/hit-testing/page.tsx` | 463 | knowledge（待拆） |
| `/knowledge/[id]/statistics` | `app/knowledge/[id]/statistics/page.tsx` | 341 | knowledge（待拆） |
| `/knowledge/multi-retrieval` | `app/knowledge/multi-retrieval/page.tsx` | 379 | knowledge（待拆） |
| `/tables` | `app/tables/page.tsx` | 409 | tables |
| `/tables/[tableId]` | `app/tables/[tableId]/page.tsx` | 11 | tables |
| `/workflow-apps` | `app/workflow-apps/page.tsx` | 343 | workflows |
| `/logs` | `app/logs/page.tsx` | 1 | workflows |
| 认证路由 | `app/login`、密码恢复、邀请接受 | — | auth |

已瘦身为壳的路由（≤122 行）已将业务逻辑迁入对应 feature。知识库子页面和 `app/page.tsx` 仍有较大体积，属于后续拆分对象。

## 5. Store 职责与契约

6 个 Zustand store 保持全局状态，feature 通过 adapter 访问：

| Store | 文件 | 职责 | 主要消费者 |
|:---|:---|:---|:---|
| canvas | `stores/canvas.ts`（29L） | 画布模式（hand/pointer）、全屏、ReactFlow instance | 首页、CanvasToolbar、WorkflowCanvas |
| workflow | `stores/workflow.ts`（480L） | nodes/edges、选择、增删改、run path、name、snapshot load、undo/redo 门面 | 首页、12 个 workflow 组件 |
| undo-redo | `stores/undo-redo.ts`（74L） | 快照栈（深拷贝，最大 50 项） | 首页、CanvasToolbar、workflow store |
| execution | `stores/execution.ts`（258L） | 工作流列表/详情、运行状态、输入、错误、run path | 首页、use-workflow-stream |
| conversation | `stores/conversation.ts`（379L） | 多 context 消息快照、context 隔离、生成步骤、草稿提升 | 首页、ChatView、CopilotPanel、stream hooks |
| toast | `stores/toast.ts`（41L） | 全局通知队列 | 所有 feature（shared UI store） |

### 5.1 冻结契约

- **canvas**：初始 mode `hand`，fullscreen `false`，instance `null`；`toggleFullscreen` 必须基于最新 state 翻转。
- **workflow**：nodes/edges/selectedNodeId/name 默认值不变；节点变更与快照入栈顺序为冻结契约。
- **undo-redo**：最大 50 项深拷贝快照；恢复必须由 workflow store 执行，UI 只读 canUndo/canRedo。
- **execution**：`lastRunPath/lastRunEdges` 使用 `Map`；SSE 大量使用 `getState/setState`，事件顺序冻结。
- **conversation**：contextKey 格式、workspace localStorage key、草稿提升语义不变；非活动 context 写入对应 snapshot，不覆盖当前视图。

### 5.2 已知跨 Store 债务

| 依赖 | 说明 |
|:---|:---|
| workflow → undo-redo | 直接调用 undo-redo store；拆除需先建立 service 契约 |
| execution → toast | 直接调用 toast store；拆除需先建立 service 契约 |

**禁止新增 store-to-store 直接调用。** 跨域流程进入 controller/service。

## 6. 持久化契约

### 6.1 LocalStorage

| Key | 所有者/用途 |
|:---|:---|
| `qianzhi_workspace_id` | 当前工作区，请求 header 来源 |
| `qianzhi_auth_token` | 旧客户端认证兼容 |
| `qianzhi_refresh_token` | 旧客户端刷新兼容 |
| `qianzhi_activeModule` | 首页 chat/workflow 模式 |
| `qianzhi_workflowId` | 当前工作流恢复 |
| `qianzhi_conversationId:<workflowId>` | 每个工作流对应的会话恢复 |
| `qianzhi_sidebar_conversations_collapsed` | 会话分组折叠状态 |
| `qianzhi_sidebar_workflows_collapsed` | 工作流分组折叠状态 |

### 6.2 Cookie

| Cookie | 用途 |
|:---|:---|
| `qianzhi_access_token` | 认证令牌 |
| `qianzhi_refresh_token` | 刷新令牌 |
| `qianzhi_csrf_token` | CSRF 令牌（非 GET 请求自动带上 `X-CSRF-Token` header） |

**名称、默认值、读写与退出清理时机均不得改变。**

### 6.3 全局异步边界

- 首页：pointer resize、菜单外部点击、Escape、工作流快捷键、120 秒生成超时、画布 replay abort
- 数据表：全局快捷键、列宽拖动 mousemove/mouseup
- 知识库：2 秒轮询、3/5 秒延迟刷新
- 浮层/下拉：document 外部点击、Escape、resize、capture scroll
- 流式 hooks：每请求或每会话 AbortController
- 终端：Blob URL 延迟回收

抽离 effect 时必须原样搬运 setup/cleanup，并用请求次数和事件次数证明等价。

## 7. 请求语义契约

### 7.1 共享 API 层

`lib/api.ts`（315 行）是所有 HTTP 请求的基础：

- `ApiError` 类，统一错误处理
- Bearer token + `X-Workspace-ID` header（从 localStorage 读取）
- CSRF cookie 读取 + 非 GET 请求自动加 `X-CSRF-Token`
- 401 后 refresh token 轮换并重试
- GET 请求去重
- SSE POST 支持

### 7.2 不可变语义

以下请求语义**不得改变**：

| 语义 | 说明 |
|:---|:---|
| 认证 | Bearer token + Cookie 双通道；401 refresh-retry |
| CSRF | `qianzhi_csrf_token` cookie → `X-CSRF-Token` header |
| 工作区 | `X-Workspace-ID` header（所有请求） |
| SSE | 浏览器直连 FastAPI（`NEXT_PUBLIC_API_BASE`），不经过 Next.js 代理 |
| FormData | 文件上传使用 FormData，只带 CSRF header |
| Blob 下载 | 文件下载使用 anchor href 导航，不用 fetch |
| Route Handler | `/api/knowledge/*` 为代理路由；`/api/v1/*/stream` 为 SSE 代理 |
| URL/Query/Body | 字段名、编码方式、错误文案冻结 |

## 8. Feature 特定 API 契约

### 8.1 会话（conversations）

- 人工审核领域类型和过滤函数位于 `model/agent-approval.ts`，保持纯 TypeScript。
- 审批卡片状态、拒绝建议弹窗和提交动作分别由 conversation controller 管理；视图位于
  `components/agent-approval-cards.tsx`。
- `app/page.tsx` 不定义批准/拒绝业务动作，只提供统一 `onSend`；conversation controller 将批准或
  拒绝解析为类型化 `AgentApprovalResolution`。
- 批准保留原工具调用 key；拒绝建议必填并发送 `approvalDecision=reject`，不得伪装为普通新消息或
  仅在客户端隐藏旧卡片。
- 卡片与弹窗复用既有全局样式契约，本次功能不增加 CSS 或 public 资源。

### 8.2 文件库（files）

| 端点 | 方法 | 关键语义 |
|:---|:---|:---|
| `/api/v1/files/workspace/list` | GET | 固定 `limit=300`，可选 `folder_id`/`search`，`no-store` |
| `/api/v1/files/workspace/upload` | POST | FormData `file`，可选 `folder_id` query，CSRF only |
| `/api/v1/files/workspace/create` | POST | `{name, content:'', folder_id, resource_scope}` |
| `/api/v1/files/workspace/folder` | POST | 创建文件夹 |
| `/api/v1/files/workspace/:id` | DELETE | 删除文件/文件夹 |
| `/api/v1/files/workspace/:id/content` | GET/PUT | 读取/保存文本内容 |
| `/api/v1/files/workspace/:id/download` | GET | anchor href 下载（不用 fetch） |

行为规则：250ms 搜索防抖 → 服务端查询；类型/归属筛选为客户端过滤；文件夹优先排序（`zh-Hans-CN` collation）；`resource_scope` 默认 team；文件夹导航 push-stack + 搜索重置。

### 8.3 智能体（agents）

- 11 个请求在 `/agents/registry/**` 下，使用 `encodeURIComponent(agentId)`
- 草稿保存：逗号分割 → trim → filter
- 生成：首轮 `currentDraft: undefined`，历史截断为最近 10 轮
- 发布/禁用/恢复 = in-place map；保存 = head upsert；binding = head upsert
- 已批准运行保留原始 prompt、conversationId、单个 `approved` key、`resumeSnapshot`
- `lib/agent-registry.ts` 同时管理 skills + MCP，不能整体迁入 agents feature

**已知有意缺陷**（需独立项目处理）：mount effect 中 bindings 首个 catch 吞错误使 builtinError catch 几乎不可达；workspace/bindings 成功 setter 缺 cancelled guard；cleanup 只设 cancelled 不 abort。

### 8.4 模型设置（model-settings）

- 4 路径 8 调用点：`GET/PUT /model/catalog`、`POST /model/providers/test`、`PUT /model/catalog/default`、`PATCH /model/catalog/models/:id/enabled`
- 启用模型**必须先静默测试**
- 自动测试队列：`pendingAutoTests` ref + `autoTestTrigger` state 组成**顺序队列**，不可并行/Promise.all/AbortController
- 凭据继承：密钥不透明掩码，`fullUrl` null/boolean 三态
- `lib/model-catalog.ts` 有外部消费者（workflow、knowledge），不能整体迁入 feature

### 8.5 工作区设置（workspaces）

- 邀请加载需要 `workspace.member_manage` 权限；审计加载需要 `audit.read` 权限
- 管理员不能修改自己或其他管理员；owner 角色不可编辑
- 工作区切换：先清 invitation token/url/source-workspace → switch API + localStorage → reload
- 审计查询：`limit`、`action`、`resource_type`；导出 = POST + CSRF/workspace headers + Blob URL
- 加载顺序：默认工作区取 `qianzhi_workspace_id`，否则列表首项；members/permissions/current-user 并行请求

## 9. CSS/DOM 耦合规则

### 9.1 全局冻结规则

所有 `.css`、`.scss`、`.sass`、`.less` 文件和 `public/` 资源默认冻结。组件提取**允许改变源码文件边界**，但**不允许**：

- 增加 DOM wrapper 元素
- 替换元素类型（`div` → `section` 等）
- 调整 sibling/child 顺序
- 修改 className、内联 style、CSS 变量名

### 9.2 敏感 DOM 结构

| 位置 | 敏感选择器 |
|:---|:---|
| `app/page.css` | 直接子级选择器约束侧栏、日志、节点面板和弹窗 |
| 页面 | `:has()` 控制终端折叠、节点快捷添加、菜单打开时的父级状态 |
| 日志和弹窗 | 多层 `>` 与 `:nth-child()` 定位列和子元素 |
| 开关 | `input:checked + sibling` 邻接结构 |
| 数据表 | 直接子元素和固定列顺序 |
| 知识库 | `tr:nth-child(even)` |
| 文件列表 | 7 列 `display: contents` 网格；footer 3 spans 通过 `:nth-child` 固定到列 4-6 |
| 智能体 | builtin 卡片 `id=builtin-${agent.id}` `:target` 语义 |
| 模型设置 | `.modelSettingsPage.settingsShell > .settingsWorkspace` 布局结构 |
| 背景图 | 绑定 `public/` 下现有资源路径 |

### 9.3 样式冻结门禁

每次提交前执行：

```powershell
git diff --name-only HEAD~1 -- frontend | rg '\.(css|scss|sass|less)$|^frontend/public/'
```

预期无输出。

## 10. 已知技术债务

以下债务需要**独立项目**处理，不得在其他功能开发中"顺便修复"：

| 编号 | 债务 | 严重度 | 说明 |
|:---|:---|:---|:---|
| D-1 | `app/page.tsx` 仍有 1612 行 | 高 | 工作流生成/运行/发布、SSE hooks、全局快捷键和 auto-save 仍集中在首页 |
| D-2 | `components/workspace/` 和 `components/workflow/` 约 8900 行未迁入 feature | 高 | chat-shared(852L)、terminal-panel(740L)、chat-view(438L)、copilot-panel(373L) 等 |
| D-3 | Store 结构未拆分 | 中 | 6 个全局 store 通过 adapter 隔离，但内部结构未调整 |
| D-4 | 无单元测试 | 高 | blocks、stores、lib 均无单元测试 |
| D-5 | Agents mount effect 缺陷 | 中 | bindings catch 吞错误、缺 cancelled guard、cleanup 不 abort |
| D-6 | Model settings 测试队列串行 | 低 | 自动测试队列不可并行，性能受限于串行执行 |

## 11. 共享 Hooks 与 Blocks

### 11.1 共享 Hooks（`hooks/`）

| Hook | 行数 | 用途 |
|:---|---:|:---|
| `use-workflow-stream.ts` | 545 | 工作流运行 SSE 事件消费 |
| `use-generate-stream.ts` | 321 | Copilot 工作流生成 SSE |
| `use-agent-chat-stream.ts` | 303 | Agent 聊天 SSE |
| `use-agent-chat.ts` | 116 | Agent 聊天状态管理 |
| `use-file-upload.ts` | 86 | 文件上传 |

这些 hook 涉及 SSE 流式协议和 AbortController 生命周期，属于最高风险模块，不得在无专项测试的情况下修改。

### 11.2 工作流节点注册表（`blocks/`）

| 文件 | 行数 | 内容 |
|:---|---:|:---|
| `types.ts` | 96 | `SubBlockConfig`（~30 种子块 widget 类型）、`BlockConfig`、`NodeCategory` |
| `registry.ts` | 1066 | 27 个节点类型注册（start/end/llm/agent/condition/code/tool/api/webhook/template/variable/loop/iteration/classifier/router/wait/search/translate/evaluator/datetime/knowledge/table/file/json/list/parallel/merge） |

`registry.ts` 为模块级注册数据，可先抽纯数据，**禁止改节点 ID 或 schema 结构**。

### 11.3 共享 lib 模块（`lib/`）

| 文件 | 行数 | 用途 |
|:---|---:|:---|
| `api.ts` | 315 | HTTP 基础层（ApiError、认证、CSRF、刷新、SSE） |
| `workflows.ts` | 473 | 工作流、运行、会话和检查点 DTO/API |
| `integrations.ts` | 450 | 集成目录、安装、配置、OAuth 连接 |
| `tables.ts` | 224 | 数据表 DTO/API、CSV 上传下载 |
| `agent-registry.ts` | 190 | 智能体、技能、MCP DTO/API |
| `workflow-canvas-stream.ts` | 170 | 画布回放引擎 |
| `model-catalog.ts` | 169 | 模型目录（有 workflow/knowledge 外部消费者） |
| `auth-session.ts` | 66 | 认证会话管理 |

## 12. 开发规范速查

| # | 规则 |
|:---|:---|
| 1 | 新功能放 `features/<domain>/`，遵循 api + model + hooks + components 结构 |
| 2 | 路由页只做组装，不含业务逻辑；业务状态进 controller hook |
| 3 | 每个页面/面板一个 controller hook；禁止拆成互相调用的多个 hook |
| 4 | API 请求走 feature `api/` 门面，委托 `lib/api.ts`，不直接用 `fetch` |
| 5 | 访问全局 store 必须通过 feature `store/` adapter，不直接导入 store |
| 6 | 禁止新增 store-to-store 直接调用；跨域流程进 controller |
| 7 | 不修改 CSS 文件和 `public/` 资源；组件提取不增加 DOM wrapper |
| 8 | 不改变 localStorage key、cookie 名、请求语义和 Route Handler 响应 |
