# 千智前端开发进度台�?

更新时间�?026-06-12
参考项目：Sim（GitHub）、Dify（GitHub�?
开发基线：Next.js 15 + React + TypeScript + React Flow 11 + Zustand 5

## 状态说�?

| 状�?| 含义 |
| :--- | :--- |
| 已完�?| 已实现并可进入日常测�?|
| 部分完成 | 已有可用骨架或原型，还缺生产化能�?|
| 未完�?| 尚未开�?|
| 进行�?| 当前正在开�?|

---

## 一、模块总览

| 模块 | 优先�?| 状�?| Sim 对标完成�?|
| :--- | :--- | :--- | :--- |
| 1. 工作台外�?| P0 | 部分完成 | 65% |
| 2. 工作流画�?| P0 | 已完�?| 85% |
| 3. 节点库与配置 | P0 | 部分完成 | 55% |
| 4. Copilot 生成 | P0 | 部分完成 | 40% |
| 5. 执行状态可视化 | P0 | 未完�?| 0% |
| 6. 运行日志面板 | P0 | 部分完成 | 30% |
| 7. 状态管理架�?| P0 | 部分完成 | 30% |
| 8. Undo/Redo | P0 | 已完�?| 95% |
| 9. 变量引用系统 | P0 | 部分完成 | 50% |
| 10. 快捷键体�?| P1 | 已完�?| 70% |
| 11. 模型配置 | P0 | 已完�?| 60% |
| 12. Agent 页面 | P1 | 部分完成 | 20% |
| 13. 插件配置 | P1 | 部分完成 | 15% |
| 14. 用户认证 | P1 | 未完�?| 0% |
| 15. UI 组件�?| P1 | 未完�?| 10% |

---

## 二、P0 需求详表（必须完成才能生产化）

### FP-1：工作台外壳 🔄 部分完成

| 子功�?| 状�?| Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 中文企业工作台布局 | �?已完�?| `workspace/[workspaceId]/layout.tsx` | 左侧导航 + 中间画布 + 右侧助手 |
| 左侧主导�?| �?已完�?| `sidebar/` | 工作流、智能体、搜索、资源、帮助、模型配�?|
| 左侧导航折叠 | �?已完�?| `sidebar/collapse` | 折叠后画布区域扩�?|
| 工作流列�?| �?已完�?| `workflow-list` | 显示工作流列表，支持选中 |
| 工作流列表操�?| �?已完�?| `workflow-list` | 新建、重命名、复制、删除、省略菜�?|
| 顶部"新对�?入口 | �?已完�?| Dify/Sim chat shell | 输入框旁 + 按钮，点击清空对话历史开始新对话 |
| 多轮任务会话面板 | �?已完�?| Dify/Sim conversation UX | 消息气泡列表 + 用户/AI头像 + 生成动画 + 追问 |
| 空白工作流初始化 | �?已完�?| `workflow-editor` | 默认空白画布，不显示文字说明�?|
| 底部帮助/模型配置入口 | �?已完�?| �?| 左侧导航底部 |

**剩余工作**�?

| 子功�?| 状�?| 优先�?| 说明 |
| :--- | :--- | :--- | :--- |
| 顶部“新对话”入�?| 未完�?| P0 | 放在工作台外壳最上方，进入可多轮对话的任务会�?|
| 多轮任务会话体验 | 未完�?| P0 | 参�?Dify/Sim 成熟前端方案，支持围绕当前工作流持续提问、生成、编辑和确认 |

---

### FP-2：工作流画布 🔄 部分完成

| 子功�?| 状�?| Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| React Flow 画布 | �?已完�?| `canvas.tsx` | 画布、节点、边基于 React Flow |
| 节点拖拽移动 | �?已完�?| `onNodeDrag` | 移动模式下节点可拖动 |
| 选择模式 | �?已完�?| `selection-mode` | 支持选择节点和连�?|
| 手动连线 | �?已完�?| `onConnect` | 端点拖线连接两个节点 |
| 连线选中与删�?| �?已完�?| `edge-menu` | 可单独删除边 |
| 节点菜单 | �?已完�?| `node-menu` | 省略按钮展开复制、启�?禁用、删除，�?undo 联动 |
| 节点重命�?| �?已完�?| `rename` | 支持修改节点名称 |
| 缩放�?Ctrl+滚轮 | �?已完�?| `controls` | 按钮缩放和快捷缩�?|
| 全屏画布 | �?已完�?| `fullscreen` | 全屏查看画布 |
| 画布右键菜单 | �?已完�?| `canvas-menu` | 右键弹出操作菜单 |
| 节点拖拽创建 | �?已完�?| `drag-to-canvas` | 从节点库拖到画布 |
| 节点点击创建 | �?已完�?| `click-to-add` | 点击节点库条目添加到画布 |

**剩余工作**�?

| 子功�?| 状�?| 优先�?| 说明 |
| :--- | :--- | :--- | :--- |
| 框�?批量操作 | �?已完�?| P0 | �?鼠标模式切换 + 框�?+ 批量删除 + H/V 快捷�?|
| 画布撤销/前进按钮修复 | �?已完�?| P0 | CanvasToolbar 撤销/重做按钮 + Ctrl+Z/Shift+Z 快捷�?|
| 保存工作流按�?| �?已完�?| P0 | 画布工具栏保存按�?+ Ctrl+S 快捷�?+ 自动保存开�?+ Toast 通知 |
| 节点省略菜单操作恢复 | �?已完�?| P0 | 省略按钮展开复制、启�?禁用、删除，�?undo 联动 |
| 键盘快捷�?| �?已完�?| P1 | Ctrl+Z 撤销、Ctrl+Shift+Z 重做、Ctrl+S 保存 |
| 节点复制粘贴 | 未完�?| P1 | Cmd+C 复制、Cmd+V 粘贴到画�?|

---

### FP-3：节点库与节点配�?🔄 部分完成

| 子功�?| 状�?| Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 默认节点库（30个） | �?已完�?| `blocks/registry.ts` | 5 大类 30 个节�?|
| 节点库折�?| �?已完�?| `block-palette` | 折叠后画布扩�?|
| 节点拖拽添加 | �?已完�?| `drag-to-canvas` | 从节点库拖到画布 |
| 节点点击添加 | �?已完�?| `click-to-add` | 点击添加到画�?|
| 节点库精简展示 | �?已完�?| `block-palette` | 只显示名称和图标 |
| 点击节点进入配置 | �?已完�?| `node-panel` | 点击切到配置�?|
| schema 表单配置 | �?已完�?| `sub-blocks` | �?subBlocks 渲染表单 |
| 配置面板滚动 | �?已完�?| `panel-scroll` | 内容可滚�?|

**剩余工作**�?

| 子功�?| 状�?| 优先�?| 说明 |
| :--- | :--- | :--- | :--- |
| 变量引用下拉选择 | 未完�?| P0 | 配置字段支持选择上游节点输出变量 |
| 条件显隐 | 未完�?| P0 | 根据上游选择动态显示配置项 |
| 凭据选择�?| 未完�?| P1 | 密钥不明文，选择已保存的凭据 |
| 节点配置校验 | 未完�?| P0 | 必填字段、类型校验、实时反�?|
| 节点启用/禁用开�?| �?已完�?| `enabled` | 切换节点启用状�?|

---

### FP-4：Copilot 工作流生�?🔄 部分完成

| 子功�?| 状�?| Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 自然语言生成工作�?| �?已完�?| `copilot-panel` | 输入需求生成节点连�?|
| 生成过程动画 | �?已完�?| �?| 5步渐进动�?|
| 生成后自动保�?| �?已完�?| `auto-save` | 结果保存�?PostgreSQL |
| 生成错误处理 | �?已完�?| �?| 绕过 proxy�?20s 超时 |
| 空提示防重复提交 | �?已完�?| �?| 空白输入禁用提交 |

**剩余工作**�?

| 子功�?| 状�?| 优先�?| 说明 |
| :--- | :--- | :--- | :--- |
| 增量编辑工作�?| 未完�?| P0 | 对已有工作流做修改（�?�?改节点） |
| 工具调用过程展示 | 未完�?| P0 | 显示 Copilot 调用的工具和参数 |
| 变更预览与确�?| 未完�?| P0 | 显示即将执行的变更，用户确认 |
| SSE 流式输出 | 未完�?| P1 | Copilot 回复实时显示 |
| Copilot 会话持久�?| 未完�?| P1 | 聊天记录�?checkpoint 入库 |
| 常用追问按钮 | �?已完�?| �?| 4个常用追�?|

---

### FP-5：执行状态可视化 �?未完�?

**依赖**：后�?`workflow_runs` / `workflow_step_runs` �?+ API

| 子功�?| 状�?| Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 节点边框状态样�?| 未完�?| `workflow-block.tsx` | 运行中（蓝脉冲）/成功（绿勾）/失败（红叉）/跳过（灰�?|
| 节点状态绑�?| 未完�?| `executionStore` | �?run API 读取 step_runs 映射到节�?|
| 运行进度�?| 未完�?| `run-progress` | 顶部显示当前执行第几个节�?|
| 执行按钮状�?| 部分完成 | `run-button` | 有运行按钮，�?loading/禁用�?|
| 单节点调试状�?| 未完�?| `debug-mode` | 调试单节点时的状态展�?|

---

### FP-6：运行日志面�?🔄 部分完成

**依赖**：后端运行记�?API

| 子功�?| 状�?| Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 日志面板基础布局 | �?已完�?| `terminal-panel` | 底部日志面板 |
| Tab 切换（日�?运行�?| �?已完�?| `terminal-tabs` | logs �?runs tab |
| 运行记录列表 | 部分完成 | `run-history` | 有静态列表，未绑定真�?API |
| 节点级输入输�?| 未完�?| `step-detail` | 每个 step 展示 inputs/outputs/error |
| 运行耗时�?token | 未完�?| `run-metrics` | 总耗时、每节点耗时、token |
| 日志搜索 | 未完�?| `log-search` | 日志内容可搜�?|
| 日志复制 | 未完�?| `log-copy` | 日志内容可复�?|
| 错误堆栈展示 | 未完�?| `error-stack` | 错误详情和堆�?|

---

### FP-7：状态管理架�?🔄 部分完成

| 子功�?| 状�?| Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| workflowStore | �?已完�?| `stores/workflows/` | Zustand store 管理节点、边、选中状�?|
| page.tsx 组件�?| �?已完�?| �?| �?2000 行拆�?~400 行，7 个子组件 |
| 页面状态仍�?useState | ⚠️ 待迁�?| �?| workflowList/workflowError 等仍�?useState |

**剩余工作**�?

| 子功�?| 状�?| 优先�?| 说明 |
| :--- | :--- | :--- | :--- |
| canvasStore 拆分 | 未完�?| P0 | 画布模式、缩放、选中独立 store |
| executionStore | 未完�?| P0 | 运行状态、当�?runId、节点状�?|
| copilotStore | 未完�?| P1 | Copilot 输入、生成状态、会话历�?|
| uiStore | 未完�?| P1 | 面板折叠、模块切换、菜单状�?|
| page.tsx useState 迁移 | 未完�?| P0 | 剩余 useState 全部迁到对应 store |

---

### FP-8：Undo/Redo 系统 �?已完�?

**依赖**：无（纯前端�?

| 子功�?| 状�?| Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| undo-redo store（快照模式） | �?已完�?| `stores/undo-redo/` | 纯栈管理，最�?50 步，深拷贝快�?|
| 画布操作快照 | �?已完�?| `snapshot` | 添加/删除节点、添�?删除连线、拖动节点、修改配�?|
| DB 加载节点 undo | �?已完�?| �?| loadFromSnapshot 确保 DB 节点进入 undo �?|
| Cmd+Z 撤销 | �?已完�?| `undo` | 撤销上一步操�?|
| Cmd+Shift+Z 重做 | �?已完�?| `redo` | 重做已撤销操作 |
| 工具栏按钮联�?| �?已完�?| `undo-redo-buttons` | CanvasToolbar 撤销/重做按钮 |
| auto-save 不干�?undo | �?已完�?| �?| 比较节点内容，跳过无变化�?loadFromSnapshot |

**实现文件**�?
- `stores/undo-redo.ts` �?纯栈管理（pushUndo/popUndo/pushRedo/popRedo�?
- `stores/workflow.ts` �?快照模式 undo/redo（保存完�?nodes+edges 快照�?
- `components/workflow/canvas-toolbar.tsx` �?画布工具栏（撤销/重做按钮�?
- `components/workflow/workflow-canvas.tsx` �?onConnect 改用 store addEdge
- `app/page.tsx` �?键盘快捷�?+ loadFromSnapshot 防重复触�?

---

### FP-9：变量引用系�?🔄 部分完成

**依赖**：无（纯前端，基于当前节点数据结构）

| 子功�?| 状�?| Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 变量选择器组�?| �?已完�?| `variable-selector` | 下拉显示上游节点输出变量，支持搜�?|
| `{{` 触发自动补全 | �?已完�?| `auto-complete` | 输入 `{{` 弹出变量列表 |
| 上游节点自动计算 | �?已完�?| `upstream-calc` | 根据边连接自动计算上游节�?|
| 变量类型提示 | 未完�?| `type-hint` | 显示变量类型（string/number/object�?|
| 变量引用高亮 | 未完�?| `highlight` | 编辑器中变量引用高亮显示 |

**实现文件**�?
- `components/workflow/variable-selector.tsx` �?变量选择器组�?
- `components/workflow/node-panel.tsx` �?集成到配置表�?
- `blocks/types.ts` �?新增 `variable` 字段类型

---

### FP-10：模型配�?�?已完�?

| 子功�?| 状�?| Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 模型配置页面 | �?已完�?| `settings/models` | 风格统一到工作台 |
| 读取配置 | �?已完�?| �?| 页面进入加载后端配置 |
| 保存配置 | �?已完�?| �?| 保存后不恢复默认�?|
| 测试连接 | �?已完�?| �?| 走后端真实测试接�?|
| OpenAI-compatible | �?已完�?| �?| 支持兼容接口 |

**剩余工作**�?

| 子功�?| 状�?| 优先�?| 说明 |
| :--- | :--- | :--- | :--- |
| �?Provider 选择�?| 未完�?| P1 | 支持切换不同模型服务�?|
| 默认模型选择 | 未完�?| P1 | 工作�?Agent 默认使用的模�?|
| 模型调用成本记录 | 未完�?| P2 | 记录每次调用�?token 和费�?|

---

## 三、P1 需求概表（体验增强�?

| 编号 | 功能 | 状�?| Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- | :--- |
| FP-11 | 快捷键体�?| 未完�?| `keyboard-shortcuts` | Cmd+K 搜索、Cmd+Z 撤销、Delete 删除 |
| FP-12 | Agent 页面 | 部分完成 | `agents` | 有静态原型，需数据库化 |
| FP-13 | 插件配置�?| 部分完成 | `plugins` | 有节点外观，需专属配置表单 |
| FP-14 | 用户认证 | 未完�?| `auth` | 登录/注册 + 多租户隔�?|
| FP-15 | UI 组件�?| 未完�?| `components/ui` | Button/Input/Select/Dropdown 统一组件 |
| FP-16 | SSE 流式输出 | 未完�?| `copilot-stream` | Copilot 和运行状态实时推�?|
| FP-17 | 文件夹管�?| 未完�?| `folders` | 工作流组织层�?|
| FP-18 | 搜索面板 | 未完�?| `cmdk` | Cmd+K 全局搜索 |

---

## 四、组件清单与文件映射

### 已有组件

| 组件 | 文件 | 行数 | 职责 |
| :--- | :--- | :--- | :--- |
| Page（主入口�?| `app/page.tsx` | ~400 | 主布局、状态管理、业务函�?|
| WorkflowCanvas | `components/workflow/workflow-canvas.tsx` | ~106 | React Flow 画布 |
| WorkflowBlock | `components/workflow/workflow-block.tsx` | �?| 自定义节点组�?|
| WorkflowEdge | `components/workflow/workflow-edge.tsx` | �?| 自定义连线组�?|
| BlockPalette | `components/workflow/block-palette.tsx` | �?| 节点库侧边栏 |
| NodePanel | `components/workflow/node-panel.tsx` | �?| 节点配置面板 |
| CopilotPanel | `components/workspace/copilot-panel.tsx` | �?| AI 助手面板 |
| TerminalPanel | `components/workspace/terminal-panel.tsx` | �?| 终端/日志面板 |
| AgentsModule | `components/workspace/agents-module.tsx` | �?| 智能体模�?|
| IntegrationsModule | `components/workspace/integrations-module.tsx` | �?| 集成模块 |
| LogsModule | `components/workspace/logs-module.tsx` | �?| 日志模块 |
| EditorPanel | `components/workspace/editor-panel.tsx` | �?| 编辑器面�?|
| PluginToolbar | `components/workspace/plugin-toolbar.tsx` | �?| 插件工具�?|

### 已有 Store

| Store | 文件 | 状�?| 职责 |
| :--- | :--- | :--- | :--- |
| workflowStore | `stores/workflow.ts` | �?已完�?| 节点、边、选中、名�?|
| canvasStore | �?| 未完�?| 画布模式、缩�?|
| executionStore | �?| 未完�?| 运行状态、节点状�?|
| copilotStore | �?| 未完�?| Copilot 输入、会�?|
| uiStore | �?| 未完�?| 面板折叠、菜�?|

### 已有 Block 定义

| 文件 | 节点类型 | 说明 |
| :--- | :--- | :--- |
| `blocks/registry.ts` | 全部 30 �?| 注册表，�?subBlocks 配置 |
| `blocks/types.ts` | �?| BlockConfig 类型定义 |
| `blocks/llm.ts` | llm | LLM 节点 |
| `blocks/condition.ts` | condition | 条件分支节点 |
| `blocks/code.ts` | code | 代码执行节点 |
| `blocks/api-block.ts` | api | HTTP 请求节点 |

### 已有 Library

| 文件 | 职责 |
| :--- | :--- |
| `lib/workflows.ts` | WorkflowDefinition 类型、fallback 生成 |
| `lib/workflow-runner.ts` | 前端工作流运行器（Mock�?|
| `lib/workflow-generator.ts` | 前端工作流生成器（旧，已被后端替代） |
| `lib/model-config.ts` | 模型配置类型 |
| `lib/model-runner.ts` | 模型调用 runner |
| `lib/agents.ts` | Agent 静态定�?|
| `lib/plugins.ts` | 插件定义 |
| `lib/server-workflows.ts` | 服务端工作流存储 |
| `lib/server-model-config.ts` | 服务端模型配�?|
| `lib/mock-runner.ts` | Mock 执行�?|

---

## 五、开发优先级排序

### 第一批：画布体验补齐�?-2 天）

1. **FP-8 Undo/Redo** �?纯前端，无依赖，立即可做
2. **FP-9 变量引用** �?纯前端，无依赖，立即可做
3. **FP-2 框�?批量操作** �?React Flow 内置能力，立即可�?

### 第二批：状态管理重构（2-3 天）

4. **FP-7 canvasStore** �?画布状态从 page.tsx 迁出
5. **FP-7 executionStore** �?运行状态独�?store
6. **FP-7 page.tsx useState 迁移** �?剩余状态迁�?store

### 第三批：执行状态（依赖后端�?-4 天）

7. **FP-5 节点运行状态可视化** �?等后�?workflow_runs API
8. **FP-6 运行日志面板重构** �?等后�?workflow_step_runs API

### 第四批：Copilot 增强（依赖后端，3-4 天）

9. **FP-4 增量编辑** �?等后�?edit_workflow 工具
10. **FP-4 工具调用展示** �?等后�?SSE 协议

---

## 六、Sim 对标差距分析

### 前端架构对比

| 维度 | Sim | 千智当前 | 差距 |
| :--- | :--- | :--- | :--- |
| 组件�?| 50+ 独立组件 | ~13 个组�?| �?UI 基础组件、面板子组件 |
| Store �?| 15+ Zustand stores | 1 �?workflowStore | �?canvas/execution/copilot/ui store |
| 页面入口 | �?workspace/[id]/w/[id] 拆分 | �?page.tsx 集中 | 需拆分到独立页�?布局 |
| Undo/Redo | 完整实现 + 快捷�?| 未实�?| 完全空白 |
| 变量引用 | 下拉选择 + 自动补全 + 高亮 | 未实�?| 完全空白 |
| 执行状�?| 节点边框变色 + 进度�?+ SSE | 未实�?| 完全空白 |
| 运行日志 | 节点级输入输�?+ 搜索 + 复制 | 基础布局 | 需绑定真实数据 |
| 快捷�?| Cmd+K/Z/C/V/Delete/Space | 未实�?| 完全空白 |
| UI 组件�?| 完整�?Button/Input/Select/Dropdown | 自写 CSS | 需统一组件�?|

### 已对齐的部分

| 功能 | Sim 实现 | 千智实现 | 对齐�?|
| :--- | :--- | :--- | :--- |
| React Flow 画布 | �?| �?| 90% |
| 节点拖拽创建 | �?| �?| 95% |
| 手动连线 | �?| �?| 90% |
| 节点配置面板 | �?| �?| 70% |
| 节点�?| �?| ✅（30个） | 80% |
| Copilot 生成 | �?| �?| 50% |
| 工作流持久化 | �?| �?| 80% |

---

## 七、技术�?

| 项目 | 严重�?| 说明 |
| :--- | :--- | :--- |
| page.tsx 仍有 ~400 �?| �?| 需继续拆分到独立组件和 store |
| workflowStore �?require('reactflow') | �?| 应改�?import |
| 部分�?Next Route Handlers 未清�?| �?| `app/api/workflows/*` 等旧路由 |
| CSS 未模块化 | �?| 所有样式在 page.css，应拆分到组件级 CSS Module |
| 无单元测�?| �?| blocks、stores、lib 均无测试 |
| �?E2E 测试 | �?| 关键流程无自动化测试 |
| TypeScript strict 模式未启�?| �?| 可逐步启用 |

---

## 本轮进度记录

### 已完�?

- 运行记录面板已经开始绑定真�?API，能展示 run 列表�?step 详情结构�?
- 前端类型定义已经补上 `currentStep`、`progress`、`inputs`、`outputs`、`durationMs` 这些字段，方便后面完整渲染�?
- 运行历史面板、终端面板和页面层的调度逻辑已经对齐到真实数据源�?

### 已验�?

- `pnpm --filter @qianzhi/web type-check` 通过�?
- 浏览器里工作台主布局和运行记录面板仍然能正常渲染�?

### 仍需验证

- 后端恢复可写后，前端点击“运行流程”是否能�?run 记录稳定刷新到面板里�?
- 单次 run �?step 明细是否能稳定显示，不再依赖静态假数据�?
- 运行后切换工作流时，run 面板是否会正确刷新到当前工作流�?

### 下一步小目标

把前端日志面板的真实运行记录联调跑完，然后再继续做节点执行、调试和高可用流程�?
