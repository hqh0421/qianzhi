# 前端模块依赖与迁移边界清单

更新时间：2026-08-15

步骤：FR-001

基线提交：`c5f6083`

本文档记录 `frontend` 当前真实依赖、运行时副作用、样式结构耦合和允许的迁移顺序。后续开发者应先查本清单，再领取单个迁移单元，不需要重新通读全部大文件。

## 1. 技术与目录边界

- 路由与服务端入口：`app/`，使用 Next.js 15 App Router。
- 页面级业务实现：当前主要位于 `app/**/page.tsx`，后续逐步迁入 `features/`。
- 共享展示与工作流组件：`components/`。
- 客户端状态：`stores/`，共 6 个 Zustand store。
- 数据访问与业务 DTO：`lib/`，目前同时包含底层 HTTP、领域 API、类型和纯函数。
- 流式与复合交互：`hooks/`，包含工作流生成、工作流运行、智能体聊天和上传。
- 工作流节点定义：`blocks/`。
- 全局和页面样式：`app/**/*.css` 及一个 CSS Module。

当前依赖方向并未完全分层：页面可以直接调用 `lib/api.ts`、领域 `lib`、多个 store 和 hooks；组件也可以直接访问 API/store。FR-010 至 FR-060 的目标是逐步建立以下单向关系，但迁移期保留兼容入口：

```text
app route -> feature controller/component -> feature api/model -> shared api
                                      \-> store adapter -> existing stores
```

禁止让 `shared/` 反向依赖 `features/`、`app/` 或具体页面组件。

## 2. 路由与主要所有权

| 路由/入口 | 当前实现 | 当前职责 | 目标 feature |
| :--- | :--- | :--- | :--- |
| `/chat/new` | `app/chat/new/page.tsx` → 复用 `app/page.tsx` | 登录默认的新对话主工作台；pathname 强制 chat，避免恢复旧 workflow/logs 模块 | `workspace`、`conversations`、`workflows` |
| `/` | `app/page.tsx` | 旧链接兼容工作台入口；继续支持 workflow query/localStorage 语义，不在 FR-ROUTE-01 强制重定向 | `workspace`、`conversations`、`workflows` |
| `/settings/workspace` | `app/settings/workspace/page.tsx`（122 行） | FR-070-01 已收口：页面仅保留 router/浏览器事件与 feature props 组合；数据闭包、纯 model、API 和展示组件归入 feature | `workspaces` |
| `/settings/models` | `app/settings/models/**` | 模型供应商、模型目录和默认模型 | `model-settings` |
| `/files` | `app/files/page.tsx`（496 行） | FR-070-02 审计：22 组 state、列表/上传/创建/删除/编辑请求、文件夹导航和全部 JSX；按专项清单渐进拆分 | `files` |
| `/agents` | `app/agents/page.tsx` | 工作区智能体管理 | `agents` |
| `/integrations` | `app/integrations/page.tsx` 与 `integrations-hub.tsx` | 插件、技能、MCP、OAuth 和连接 | `integrations` |
| `/knowledge/**` | `app/knowledge/**` | 知识库、文档、分段、检索与统计 | `knowledge` |
| `/tables/**` | `app/tables/**` | 表定义、行列编辑、导入导出 | `tables` |
| `/workflow-apps` | `app/workflow-apps/**` | 工作流发布入口、定时任务和 API 指引 | `workflows` |
| `/logs` | `app/logs/page.tsx` 与 `components/workspace/logs/**` | 运行记录、链路与详情 | `workflows` |
| 认证路由 | `app/login`、密码恢复、邀请接受 | 登录、恢复与邀请接受；缺省或 root next 登录后进入 `/chat/new`，安全非根深链保持 | `auth` |

`app/api/**/route.ts` 是浏览器与后端之间的代理/流式边界，不得在页面拆分时顺带迁移或改变响应语义。

## 3. 大文件职责与风险

| 文件 | 行数 | 输入 | 输出/渲染 | 副作用与依赖 | 分级 |
| :--- | ---: | :--- | :--- | :--- | :--- |
| `app/page.tsx` | 1493（FR-050 收口） | Auth、5 个 store、工作流生成/运行/发布、SSE hooks | 页面组合与顶层业务节点 props；Workspace/Sidebar/Content/Chat/WorkflowStudio 壳已下沉 feature | workflow context、全局快捷键、auto-save、AbortController、replay、动态加载 | FR-060 先建 Store adapter；核心副作用继续使用专项门禁渐进迁移 |
| `components/workflow/node-panel.tsx` | 1650 | Workflow store、节点定义、模型/智能体/技能/知识库 API | 节点配置、运行结果和工具表单 | 多个请求、异步 focus、由 `page.css` 深层选择器约束 | 暂时禁止整体移动 |
| `app/tables/[tableId]/page.tsx` | 1495 | URL 参数、`lib/tables`、本地表格状态 | 单元格编辑、筛选、排序、弹窗 | 全局键盘与 mousemove/mouseup、导入导出 | 测试后抽离 |
| `components/workspace/integrations-hub.tsx` | 1430 | 集成 API、Agent Registry、workspaceId | 市场、安装、OAuth、连接、技能和 MCP | URL query/history、confirm、location 跳转、大量异步状态 | 暂时禁止整体移动 |
| `app/knowledge/[id]/page.tsx` | 1299 | URL/search 参数、知识库与模型 API | 文档、分段、设置和重建索引 | 2 秒轮询、延迟刷新、下载窗口、直接 fetch | 测试后抽离 |
| `blocks/registry.ts` | 1066 | 节点 schema/type | 工作流节点注册表 | 模块级注册数据和 schema hydration | 可先抽纯数据，禁止改 ID/schema |
| `components/workspace/chat-shared.tsx` | 852 | 消息、工具调用、审批和资源数据 | 多种聊天消息与预览 | 复制反馈定时器、Markdown 渲染 | 测试后抽离 |
| 模型供应商设置 | 820 | 模型目录/API 与本地表单状态 | 模型供应商配置 | 多请求与弹窗编排 | 测试后抽离 |
| `components/workspace/terminal-panel.tsx` | 740 | 工作流运行/产物 | 终端、检查点和产物下载 | token/workspace storage、Blob URL 生命周期 | 暂时禁止整体移动 |
| `hooks/use-workflow-stream.ts` | 544 | 工作流、输入、callbacks | SSE 事件和运行状态 | AbortController、认证 headers、流式顺序 | 暂时禁止移动 |

## 4. 状态所有权

FR-060 的字段级职责、消费者和最小迁移顺序见 `doc/tech/FRONTEND_STORE_RESPONSIBILITY_INVENTORY.md`。

| Store | 当前所有权 | 迁移约束 |
| :--- | :--- | :--- |
| `stores/workflow.ts` | 画布节点、边、选择、编辑操作和部分撤销重做 | FR-060 已建 editor/history adapter；核心写操作留至 FR-070 工作流编辑器专项，不得改变节点更新顺序 |
| `stores/execution.ts` | 当前工作流、运行列表、运行详情、审批和执行状态 | FR-060 已建 list/page adapter；approval、Store API 与 SSE 保持冻结，后续需专项契约 |
| `stores/conversation.ts` | 按上下文保存消息、生成步骤、活动和工作流上下文 | FR-060 已建 view/context read adapter；contextKey、后台快照与 stream 写入继续冻结 |
| `stores/canvas.ts` | 画布工具模式、缩放相关 UI、全屏 | FR-060 已迁 workspace shell、WorkflowCanvas、CanvasToolbar；首页快捷键 imperative 路径随编辑器核心处理 |
| `stores/undo-redo.ts` | 独立撤销/重做快照 | FR-060 已适配可用态读取；与 workflow Store 的既有跨调用暂不合并 |
| `stores/toast.ts` | 全局提示队列和自动移除 | 作为 shared UI store，不迁入单一 feature |

组件不得新增跨 store 的直接编排；新增跨域流程应进入 controller/service。旧调用只有在所有消费者迁移完成后才能删除。

## 5. 数据访问边界

- `lib/api-config.ts`：API 前缀、后端 origin、公开与流式 URL。
- `lib/api.ts`：HTTP 方法、CSRF、认证刷新、workspace header 和 SSE POST。
- `lib/workflows.ts`：工作流、运行、会话和检查点 DTO/API。
- `lib/tables.ts`：数据表 DTO/API，以及 CSV 上传下载。
- `lib/integrations.ts`：集成目录、安装、配置、OAuth 连接和动作绑定。
- `lib/agent-registry.ts`：智能体、技能和 MCP DTO/API；包上传存在直接 token/workspace header。
- 知识库详情仍大量直接 `fetch`，尚无统一领域门面。

不可改变的请求语义：认证、CSRF、`X-Workspace-ID`、刷新重试、SSE 事件顺序和取消方式、FormData 上传、Blob 下载、URL/query/body 字段、错误文案，以及代理 Route Handler 与直连流式 URL 的区别。

FR-020 只增加命名领域函数，第一轮仍委托现有底层实现，不重写传输层。

## 6. 浏览器全局与持久化契约

| LocalStorage key | 所有者/用途 |
| :--- | :--- |
| `qianzhi_workspace_id` | 当前工作区与请求 header |
| `qianzhi_auth_token`、`qianzhi_refresh_token` | 旧客户端认证兼容 |
| `qianzhi_activeModule` | 首页 chat/workflow/logs 模式 |
| `qianzhi_workflowId` | 当前工作流恢复 |
| `qianzhi_conversationId:<workflowId>` | 每个工作流对应的会话恢复 |
| `qianzhi_sidebar_conversations_collapsed` | 会话分组折叠 |
| `qianzhi_sidebar_workflows_collapsed` | 工作流分组折叠 |
| Auto-save key | 工作流自动保存开关 |

Cookie 契约包括 `qianzhi_access_token`、`qianzhi_refresh_token` 和 `qianzhi_csrf_token`。名称、默认值、读写与退出清理时机均不得改变。

全局异步边界：

- 首页的 pointer resize、菜单外部点击、Escape、工作流快捷键、120 秒生成超时和画布 replay abort。
- 数据表详情的全局快捷键、列宽拖动监听。
- 知识库详情的 2 秒轮询和 3/5 秒延迟刷新。
- 下拉/浮层的 document 外部点击、Escape、resize 和 capture scroll。
- 流式 hooks 的每请求或每会话 AbortController。
- 终端下载的 Blob URL 延迟回收。

抽离 effect 时必须原样搬运 setup/cleanup，并用请求次数、事件次数和卸载测试证明等价。

## 7. 样式与 DOM 耦合

所有 CSS 和视觉资源继续冻结。以下结构尤其不能改变：

- `app/page.css` 使用直接子级选择器约束侧栏、日志、节点面板和弹窗。
- 页面使用 `:has()` 控制终端折叠、节点快捷添加、菜单打开时的父级状态。
- 日志和弹窗使用多层 `>` 与 `:nth-child()` 定位列和子元素。
- 开关依赖 `input:checked + sibling` 邻接结构。
- 数据表 CSS 依赖直接子元素和固定列顺序。
- 知识库表格依赖 `tr:nth-child(even)`。
- 多处背景图路径绑定 `public/` 下现有资源。

抽组件允许改变源码文件边界，但不允许增加 DOM wrapper、不允许替换元素类型、不允许调整 sibling/child 顺序，也不允许改 className。

## 8. 迁移分级

### 可以先抽离

每项先写 characterization test，再逐个独立提交：

1. 首页的会话标题、置顶排序和保存 payload 纯函数。
2. 首页的 workflow preview 合并与变更判断纯函数。
3. 首页的 starter variable 规范化与序列化函数。
4. 首页的错误消息、消息映射、storage key 和 canvas snapshot 纯函数。
5. 数据表详情的值格式化、解析、过滤和列排序纯函数。
6. 节点面板的 duration/JSON/value 检查与 action payload 纯函数。

### 需要测试后抽离

- 首页侧栏列表、标题区、空状态和弹窗展示组件。
- 首页会话、工作流加载及选择 controller。
- 数据表单元格编辑器和拖动行为。
- 知识库文档轮询与设置提交。
- 模型设置卡片与弹窗编排。
- 聊天消息展示分支。

最低保护：固定 DOM/截图、关键交互 E2E、请求参数与次数断言。

### 暂时禁止移动

- 首页的工作流生成、预览确认和画布 replay 链路。
- 所有流式协议 hooks。
- `node-panel.tsx`、`integrations-hub.tsx` 整体。
- Workflow、Execution、Conversation store 的状态结构。
- `app/api/**` Route Handlers。
- 所有 CSS、视觉资源和依赖 CSS 的 DOM 层级。

解除禁止条件：对应行为测试覆盖、调用方清单完整，并且有独立 adapter 保持旧契约。

## 9. 后续唯一执行顺序

1. `FR-010-01`：为首页会话标题、置顶排序、保存 payload 建立测试并迁入 `features/workspace/model`。
2. `FR-010-02`：迁移 workflow preview 合并/变更判断纯函数。
3. `FR-010-03`：迁移 starter variables 纯函数。
4. `FR-010-04`：迁移消息映射、错误处理与 canvas snapshot 纯函数。
5. 再评估数据表和节点面板纯函数，不与首页批次混合。

第一步只允许新增纯模块、测试、调整 `app/page.tsx` import 和更新台账；禁止修改 JSX、CSS、Store、API、hooks 和可见文案。

## 10. FR-001 完成结论

- 首页是首要拆分对象，但第一刀只能是顶部纯函数。
- 现有领域 `lib` 可作为兼容层，FR-020 不应先重写 `api.ts`。
- 页面壳拆分必须晚于纯函数、API 门面和无状态组件稳定。
- Store 重构必须晚于页面壳，并采用 adapter 渐进迁移。
- 工作流核心、流式链路、OAuth 和深层 CSS 结构是最高风险区，最后处理。
