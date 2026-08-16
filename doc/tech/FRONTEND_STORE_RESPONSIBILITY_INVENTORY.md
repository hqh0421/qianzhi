# 前端 Store 职责与迁移清单

更新时间：2026-08-16
适用阶段：FR-060
基线提交：`36277a8`

## 1. 目的与冻结原则

本清单是 FR-060 的唯一 Store 迁移入口。目标不是立即改写 Zustand Store，而是先用 feature adapter/selector 隔离调用方，再逐个迁移消费者，最后才评估状态结构调整。

冻结原则：

- 不改变 state 字段、action 参数、默认值、更新顺序或 Zustand middleware。
- 不改变 workflow 快照、undo/redo 入栈时机、React Flow 节点/边引用语义。
- 不改变 conversation `contextKey`、工作区隔离、草稿提升和后台生成快照语义。
- 不改变 execution 请求 URL/body、运行列表选择、节点着色、错误文案或 SSE 事件顺序。
- adapter 第一轮只委托旧 Store；旧入口在全部消费者完成迁移前保留。
- 禁止新增 Store 到 Store 的直接调用；既有 `workflow -> undo-redo`、`execution -> toast` 先记录为债务，不在低风险 adapter 步骤中顺带移除。

## 2. 当前职责与消费者

| 目标域 | 当前 Store | 字段/动作职责 | 直接消费者 | 已知耦合与首轮约束 |
| :--- | :--- | :--- | :--- | :--- |
| workspace shell UI | `stores/canvas.ts` | `mode`、fullscreen、ReactFlow instance 及 setters | `app/page.tsx`、`CanvasToolbar`、`WorkflowCanvas` | fullscreen 属于壳层，mode/instance 属于画布交互；第一步只适配首页 fullscreen 读取，不搬 mode/instance |
| workflow editor | `stores/workflow.ts` | nodes/edges、选择、增删改、run path、name、snapshot load、undo/redo 门面 | 首页、12 个 workflow 组件/编辑器、`workflow-canvas-stream` | 直接调用 `undo-redo`；节点变更与快照入栈顺序为冻结契约，先迁移只读 selector，后迁移写动作 |
| undo/redo stack | `stores/undo-redo.ts` | undo/redo 快照栈、深拷贝、最大 50 项 | 首页、`CanvasToolbar`、`workflow` Store | 暂不与 workflow Store 合并；adapter 必须继续由 workflow Store 执行恢复，UI 只能读取 canUndo/canRedo |
| workflow run | `stores/execution.ts` | 当前 workflow/列表、run 列表与详情、运行态、输入、错误、run path、加载/执行 API | 首页、`use-workflow-stream`、`useWorkflowListController` | 状态、网络和 toast 混合；SSE 大量使用 `getState/setState`，先做只读/列表 adapter，不触碰 stream 写入 |
| conversation | `stores/conversation.ts` | 多 context 消息快照、conversation/workflow context、生成步骤与活动、草稿提升 | 首页、ChatView、CopilotPanel、两个 stream hook、会话列表 controller；另有 2 个类型消费者 | 模块级 snapshot map 与 localStorage workspace key 是核心隔离契约；先适配只读视图，最后处理 stream 写入 |

补充：`stores/toast.ts` 保持 shared UI Store，不迁入某个 feature；本阶段只记录 `execution -> toast` 依赖，不改变提示行为。

## 3. 冻结契约

### 3.1 Workspace shell / canvas

- 初始 mode 仍为 `hand`，fullscreen 仍为 `false`，ReactFlow instance 仍为 `null`。
- `toggleFullscreen` 必须基于最新 state 翻转；`setFullscreen` 和 instance setter 参数不变。
- 页面只消费 fullscreen；工具栏与画布的 mode、缩放、fitView、instance 生命周期暂时保持原调用。

### 3.2 Workflow editor 与 undo/redo

- nodes/edges/selectedNodeId/name 的默认值不变。
- 删除、拖拽、连线、增删块和节点数据更新的快照保存时机不得改变。
- `loadFromSnapshot`、`reset`、undo、redo 对栈的清理/入栈顺序不得改变。
- 第一轮 adapter 不包装 `getState/setState` 流式写入，不改变 React Flow change 应用函数。

### 3.3 Workflow run

- workflow、workflows、workflowRuns、selectedRunId、workflowRun 的选择/回填规则不变。
- `lastRunPath/lastRunEdges` 继续使用 `Map`，运行详情与最新运行加载后的着色恢复不变。
- `use-workflow-stream` 的事件顺序、取消、并发保护及直接 `setState` 更新本轮冻结。
- API 与 toast 从 Store 移出必须作为后续独立高风险步骤，并先增加 service 契约测试。

### 3.4 Conversation

- contextKey 格式、workspace localStorage key、draft 序号、chat/workflow context 切换不变。
- 非活动 context 的生成与消息更新继续写入对应 snapshot，不能覆盖当前视图。
- `promoteChatContext`、`getContextSnapshot`、编辑消息截断、clear 的语义不变。
- 两个 stream hook 的逐事件写入暂不迁移；先让 ChatView/CopilotPanel 通过只读 adapter 消费。

## 4. 最小迁移顺序

| 顺序 | 步骤 | 允许范围 | 必须门禁 |
| :--- | :--- | :--- | :--- |
| FR-060-02 | workspace shell fullscreen adapter | 新增 workspace feature adapter；仅迁移 `app/page.tsx` 的 fullscreen selector | TypeScript；adapter 定向测试；视觉/交互 10 项；CSS/public 零改动 |
| FR-060-03 | canvas interaction adapter | 迁移 `WorkflowCanvas` 的 mode/instance 读写，不迁 toolbar | TypeScript；画布交互定向测试；视觉/交互 |
| FR-060-04 | toolbar canvas/undo 只读 adapter | 迁移 toolbar 的 mode/fullscreen/canUndo/canRedo selector；动作仍委托旧 Store | TypeScript；撤销/重做与全屏交互；视觉 |
| FR-060-05 | workflow editor 只读 selectors | 先迁移只读取 selectedNodeId/nodes/edges 的叶子编辑器，每个小批独立提交 | TypeScript；既有 model/视觉门禁；禁止节点写入迁移 |
| FR-060-06 | conversation view adapter | 迁移 ChatView，再迁 CopilotPanel 的消息/生成态读取与 edit action | TypeScript；会话 context/选择/续写交互；视觉 |
| FR-060-07 | execution list/read adapter | 迁移 workflow list controller 与只读运行视图；stream 仍直连旧 Store | TypeScript；API/运行列表契约；视觉/交互 |
| FR-060-08 | 阶段审计 | 核对所有已迁消费者、剩余直连、高风险 service 前置条件 | 全量类型、定向、视觉/交互；文档独立提交 |

FR-060 不承诺在本阶段重写 Store 内部结构。execution API/SSE、conversation stream 写入、workflow/undo 跨 Store 协作只有在新增专项契约测试后才能进入后续阶段。

## 5. 首个代码步骤

FR-060-02 只新增 workspace shell adapter，并把首页的：

```ts
const isFullscreen = useCanvasStore((state) => state.isFullscreen)
```

迁移为 feature adapter hook。adapter 内部继续调用原 `useCanvasStore`；`CanvasToolbar`、`WorkflowCanvas`、Store 文件和所有 CSS 均不修改。该步骤用于验证 adapter 路径和门禁流程，不承担 Store 拆分。

## 6. 迁移记录

- FR-060-02：已新增 `useWorkspaceShellStoreAdapter` 和纯 selector，首页的 fullscreen 响应式读取已迁移；首页键盘流程中的 `useCanvasStore.getState()`、CanvasToolbar 与 WorkflowCanvas 保持原样，留给后续画布交互 adapter。TypeScript、定向 `1 passed`、视觉/交互 `10 passed`。
- FR-060-03：已新增 `useWorkflowCanvasStoreAdapter`；WorkflowCanvas 的 mode、setMode、instance 注册和 drop 时最新 instance 读取均经 adapter 委托旧 Canvas Store。CanvasToolbar、Store 文件和 ReactFlow 契约未修改。TypeScript、定向 `1 passed`、视觉/交互 `10 passed`。
- FR-060-04：已新增 `useWorkflowToolbarStoreAdapter`；CanvasToolbar 的 mode/fullscreen、instance 读取及 canUndo/canRedo 派生已迁移，Workflow Store undo/redo 与节点/布局逻辑保持直连。TypeScript、定向 `2 passed`、视觉/交互 `10 passed`。
- FR-060-05：已新增 workflow editor selected-node 只读 adapter，VariablesEditor、EndOutputsEditor、ConditionBuilderEditor 三个叶子消费者已迁移；本地 draft 与 effect 依赖不变。TypeScript、定向 `1 passed`、视觉/交互 `10 passed`。
- FR-060-06-01：已新增 conversation view adapter 并迁移 ChatView 的消息、生成态、步骤、活动与编辑动作读取；引用、排序和滚动行为保持，CopilotPanel/context/stream 未迁移。TypeScript、定向 `1 passed`、视觉/交互 `10 passed`。
- FR-060-06-02：CopilotPanel 已通过专用组合 hook 复用 conversation view selectors，仅保留原四个订阅，不新增 isGenerating；workflow 生成 props 与 context/stream 不变。TypeScript、定向 `1 passed`、视觉/交互 `10 passed`。
- FR-060-07-01：已新增 execution active-workflow 只读 adapter，workflow list controller 的重命名成功/回滚、置顶与删除判断均在原时点读取最新 workflow ID；Execution Store API/SSE 未迁移。TypeScript、定向/API `4 passed`、视觉/交互 `10 passed`。
- FR-060-07-02：已新增 execution page adapter，首页整组响应式 state/actions 改经 feature 边界；adapter 继续无 selector 订阅旧 Store，state/action 引用不变，approval imperative 与 SSE 未迁移。TypeScript、定向 `1 passed`、视觉/交互 `10 passed`。
- FR-060-06-03：首页 conversationId 响应式读取已迁入 context 只读 adapter；消息发送与侧栏继续获得原 null/ID，所有 imperative context/snapshot/stream 操作冻结。TypeScript、定向/API `3 passed`、视觉/交互 `10 passed`。
- FR-060-05-02：首页 undo/redo 可用态已迁入 history 只读 adapter，仍严格按原栈长度派生；Workflow Store action、快捷键、snapshot 与 CanvasToolbar 不变。TypeScript、定向 `1 passed`、视觉/交互 `10 passed`。

## 7. FR-060 收口审计

FR-060 已为架构方案指定的四个责任域建立兼容边界：

- workspace shell：fullscreen、画布 mode/instance、toolbar canvas/history 读取均经 adapter；
- workflow editor：selectedNodeId 叶子读取与首页 history availability 已经 adapter；
- workflow run：workflow list active ID 与首页响应式 execution state/actions 已经 adapter；
- conversation：ChatView、CopilotPanel 与首页 conversationId 已经 view/context adapter。

剩余直接调用按风险归类如下：

- `use-workflow-stream` 对 Execution Store 的事件级 `getState/setState`，以及首页 approval imperative 流程：SSE、审批、运行详情和 API 时序耦合，冻结到专项测试后处理；
- `use-generate-stream`、`use-agent-chat-stream`、会话列表 controller 与首页对 Conversation Store 的 imperative 调用：涉及 contextKey、非活动快照、草稿提升和后台续写，冻结；
- 首页、WorkflowCanvas、CanvasToolbar、节点组件与 `workflow-canvas-stream` 对 Workflow Store 的写操作：涉及 React Flow 引用、snapshot、快捷键、replay 和节点更新顺序，归入 FR-070 工作流节点面板/编辑器核心；
- Workflow Store 到 UndoRedo Store、Execution Store 到 Toast Store 的既有依赖：未新增同类耦合，拆除前必须先建立 service/transaction 契约。

因此 FR-060 完成的是“明确责任、建立 adapter、迁移低风险调用方”，不是伪装成低风险的一次性 Store 重写。旧 Store 入口仅在对应高风险消费者后续全部迁移并通过专项门禁后删除。
