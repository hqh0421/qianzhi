# 千智前端开发进度台账

更新时间：2026-06-12 20:30
参考项目：Sim（GitHub）、Dify（GitHub）
开发基线：Next.js 15 + React + TypeScript + React Flow 11 + Zustand 5

## 状态说明

| 状态 | 含义 |
| :--- | :--- |
| 已完成 | 已实现并可进入日常测试 |
| 部分完成 | 已有可用骨架或原型，还缺生产化能力 |
| 未完成 | 尚未开始 |
| 进行中 | 当前正在开发 |

---

## 一、模块总览

| 模块 | 优先级 | 状态 | Sim 对标完成度 |
| :--- | :--- | :--- | :--- |
| 1. 工作台外壳 | P0 | 已完成 | 90% |
| 2. 工作流画布 | P0 | 已完成 | 90% |
| 3. 节点库与配置 | P0 | 部分完成 | 60% |
| 4. Copilot 生成 | P0 | 部分完成 | 50% |
| 5. 执行状态可视化 | P0 | 未完成 | 0% |
| 6. 运行日志面板 | P0 | 部分完成 | 30% |
| 7. 状态管理架构 | P0 | 部分完成 | 50% |
| 8. Undo/Redo | P0 | 已完成 | 95% |
| 9. 变量引用系统 | P0 | 部分完成 | 55% |
| 10. 快捷键体系 | P1 | 已完成 | 70% |
| 11. 模型配置 | P0 | 已完成 | 60% |
| 12. Agent 页面 | P1 | 部分完成 | 20% |
| 13. 插件配置 | P1 | 部分完成 | 15% |
| 14. 用户认证 | P1 | 未完成 | 0% |
| 15. UI 组件库 | P1 | 未完成 | 10% |

---

## 二、P0 需求详表（必须完成才能生产化）

### FP-1：工作台外壳 ✅ 已完成

| 子功能 | 状态 | Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 中文企业工作台布局 | ✅ 已完成 | `workspace/[workspaceId]/layout.tsx` | 左侧导航 + 中间画布 + 右侧助手 |
| 左侧主导航 | ✅ 已完成 | `sidebar/` | 工作流、智能体、搜索、资源、帮助、模型配置 |
| 左侧导航折叠 | ✅ 已完成 | `sidebar/collapse` | 折叠后画布区域扩大 |
| 工作流列表 | ✅ 已完成 | `workflow-list` | 显示工作流列表，支持选中 |
| 工作流列表操作 | ✅ 已完成 | `workflow-list` | 新建、重命名、复制、删除、省略菜单 |
| 空白工作流初始化 | ✅ 已完成 | `workflow-editor` | 默认空白画布，不显示文字说明页 |
| 底部帮助/模型配置入口 | ✅ 已完成 | — | 左侧导航底部 |
| 顶部"新对话"入口 | ✅ 已完成 | — | 左侧导航栏顶部，点击进入独立聊天界面 |
| 多轮任务会话面板 | ✅ 已完成 | — | 消息气泡 + AI/用户头像 + 生成动画 + 追问 |
| 独立聊天界面 | ✅ 已完成 | — | Sim "New chat" 风格，居中问候 + 建议操作 + 底部工具栏 |
| 首页默认 = 新对话 | ✅ 已完成 | — | 打开页面默认显示聊天界面 |

**剩余工作**：无，后续随整体组件化迁移自然优化。

---

### FP-2：工作流画布 ✅ 已完成

| 子功能 | 状态 | Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| React Flow 画布 | ✅ 已完成 | `canvas.tsx` | 画布、节点、边基于 React Flow |
| 节点拖拽移动 | ✅ 已完成 | `onNodeDrag` | 移动模式下节点可拖动 |
| 选择模式 | ✅ 已完成 | `selection-mode` | 支持选择节点和连线 |
| 手动连线 | ✅ 已完成 | `onConnect` | 端点拖线连接两个节点 |
| 连线选中与删除 | ✅ 已完成 | `edge-menu` | 可单独删除边 |
| 节点菜单 | ✅ 已完成 | `node-menu` | 省略按钮展开复制、删除等 |
| 节点重命名 | ✅ 已完成 | `rename` | 支持修改节点名称 |
| 缩放与 Ctrl+滚轮 | ✅ 已完成 | `controls` | 按钮缩放和快捷缩放 |
| 全屏画布 | ✅ 已完成 | `fullscreen` | 全屏查看画布 |
| 画布右键菜单 | ✅ 已完成 | `canvas-menu` | 右键弹出操作菜单 |
| 节点拖拽创建 | ✅ 已完成 | `drag-to-canvas` | 从节点库拖到画布 |
| 节点点击创建 | ✅ 已完成 | `click-to-add` | 点击节点库条目添加到画布 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 框选/批量操作 | ✅ 已完成 | P0 | 手/鼠标模式切换 + 框选 + 批量删除 + H/V 快捷键 |
| 画布撤销/前进按钮 | ✅ 已完成 | P0 | CanvasToolbar 撤销/重做按钮 + Ctrl+Z/Shift+Z 快捷键 |
| 保存工作流按钮 | ✅ 已完成 | P0 | 画布工具栏保存按钮 + Ctrl+S 快捷键 + 自动保存开关 + Toast 通知 |
| 节点省略菜单操作恢复 | ✅ 已完成 | P0 | 省略按钮展开复制、启用/禁用、删除，与 undo 联动 |
| 键盘快捷键 | ✅ 已完成 | P1 | Ctrl+Z 撤销、Ctrl+Shift+Z 重做、Ctrl+S 保存、H/V 模式切换 |
| 节点复制粘贴 | 未完成 | P1 | Cmd+C 复制、Cmd+V 粘贴到画布 |

---

### FP-3：节点库与节点配置 🔄 部分完成

| 子功能 | 状态 | Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 默认节点库（30个） | ✅ 已完成 | `blocks/registry.ts` | 5 大类 30 个节点 |
| 节点库折叠 | ✅ 已完成 | `block-palette` | 折叠后画布扩大 |
| 节点拖拽添加 | ✅ 已完成 | `drag-to-canvas` | 从节点库拖到画布 |
| 节点点击添加 | ✅ 已完成 | `click-to-add` | 点击添加到画布 |
| 节点库精简展示 | ✅ 已完成 | `block-palette` | 只显示名称和图标 |
| 点击节点进入配置 | ✅ 已完成 | `node-panel` | 点击切到配置页 |
| schema 表单配置 | ✅ 已完成 | `sub-blocks` | 按 subBlocks 渲染表单 |
| 配置面板滚动 | ✅ 已完成 | `panel-scroll` | 内容可滚动 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 变量引用下拉选择 | ✅ 已完成 | P0 | 输入 {{ 触发变量选择器，支持搜索上游节点输出 |
| 节点启用/禁用开关 | ✅ 已完成 | P0 | 切换节点启用状态 |
| 条件显隐 | 未完成 | P0 | 根据上游选择动态显示配置项 |
| 凭据选择器 | 未完成 | P1 | 密钥不明文，选择已保存的凭据 |
| 节点配置校验 | 未完成 | P0 | 必填字段、类型校验、实时反馈 |

---

### FP-4：Copilot 工作流生成 🔄 部分完成

| 子功能 | 状态 | Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 自然语言生成工作流 | ✅ 已完成 | `copilot-panel` | 输入需求生成节点连线 |
| 生成过程动画 | ✅ 已完成 | — | 5步渐进动画 |
| 生成后自动保存 | ✅ 已完成 | `auto-save` | 结果保存到 PostgreSQL |
| 生成错误处理 | ✅ 已完成 | — | 绕过 proxy，120s 超时 |
| 空提示防重复提交 | ✅ 已完成 | — | 空白输入禁用提交 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 增量编辑工作流 | 未完成 | P0 | 对已有工作流做修改（加/删/改节点） |
| 工具调用过程展示 | 未完成 | P0 | 显示 Copilot 调用的工具和参数 |
| 变更预览与确认 | 未完成 | P0 | 显示即将执行的变更，用户确认 |
| SSE 流式输出 | 未完成 | P1 | Copilot 回复实时显示 |
| Copilot 会话持久化 | 未完成 | P1 | 聊天记录和 checkpoint 入库 |
| 常用追问按钮 | ✅ 已完成 | — | 4个常用追问 |

---

### FP-5：执行状态可视化 ❌ 未完成

**依赖**：后端 `workflow_runs` / `workflow_step_runs` 表 + API

| 子功能 | 状态 | Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 节点边框状态样式 | 未完成 | `workflow-block.tsx` | 运行中（蓝脉冲）/成功（绿勾）/失败（红叉）/跳过（灰） |
| 节点状态绑定 | 未完成 | `executionStore` | 从 run API 读取 step_runs 映射到节点 |
| 运行进度条 | 未完成 | `run-progress` | 顶部显示当前执行第几个节点 |
| 执行按钮状态 | 部分完成 | `run-button` | 有运行按钮，缺 loading/禁用态 |
| 单节点调试状态 | 未完成 | `debug-mode` | 调试单节点时的状态展示 |

---

### FP-6：运行日志面板 🔄 部分完成

**依赖**：后端运行记录 API

| 子功能 | 状态 | Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 日志面板基础布局 | ✅ 已完成 | `terminal-panel` | 底部日志面板 |
| Tab 切换（日志/运行） | ✅ 已完成 | `terminal-tabs` | logs 和 runs tab |
| 运行记录列表 | 部分完成 | `run-history` | 有静态列表，未绑定真实 API |
| 节点级输入输出 | 未完成 | `step-detail` | 每个 step 展示 inputs/outputs/error |
| 运行耗时和 token | 未完成 | `run-metrics` | 总耗时、每节点耗时、token |
| 日志搜索 | 未完成 | `log-search` | 日志内容可搜索 |
| 日志复制 | 未完成 | `log-copy` | 日志内容可复制 |
| 错误堆栈展示 | 未完成 | `error-stack` | 错误详情和堆栈 |

---

### FP-7：状态管理架构 🔄 部分完成

| 子功能 | 状态 | Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| workflowStore | ✅ 已完成 | `stores/workflows/` | Zustand store 管理节点、边、选中状态 |
| undoRedoStore | ✅ 已完成 | `stores/undo-redo.ts` | 快照模式 undo/redo 栈管理 |
| canvasStore | ✅ 已完成 | `stores/canvas.ts` | 手/框选模式切换 |
| toastStore | ✅ 已完成 | `stores/toast.ts` | 全局通知管理 |
| conversationStore | ✅ 已完成 | `stores/conversation.ts` | 对话消息管理 |
| page.tsx 组件化 | ✅ 已完成 | — | 从 2000 行拆到 ~400 行，7 个子组件 |
| 页面状态仍用 useState | ⚠️ 待迁移 | — | workflowList/workflowError 等仍用 useState |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| executionStore | 未完成 | P0 | 运行状态、当前 runId、节点状态 |
| copilotStore | 未完成 | P1 | Copilot 输入、生成状态、会话历史 |
| uiStore | 未完成 | P1 | 面板折叠、模块切换、菜单状态 |
| page.tsx useState 迁移 | 未完成 | P0 | 剩余 useState 全部迁到对应 store |

---

### FP-8：Undo/Redo 系统 ✅ 已完成

**依赖**：无（纯前端）

| 子功能 | 状态 | Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| undo-redo store（快照模式） | ✅ 已完成 | `stores/undo-redo/` | 纯栈管理，最大 50 步，深拷贝快照 |
| 画布操作快照 | ✅ 已完成 | `snapshot` | 添加/删除节点、添加/删除连线、拖动节点、修改配置 |
| DB 加载节点 undo | ✅ 已完成 | — | loadFromSnapshot 确保 DB 节点进入 undo 栈 |
| Cmd+Z 撤销 | ✅ 已完成 | `undo` | 撤销上一步操作 |
| Cmd+Shift+Z 重做 | ✅ 已完成 | `redo` | 重做已撤销操作 |
| 工具栏按钮联动 | ✅ 已完成 | `undo-redo-buttons` | CanvasToolbar 撤销/重做按钮 |
| auto-save 不干扰 undo | ✅ 已完成 | — | 比较节点内容，跳过无变化的 loadFromSnapshot |

**实现文件**：
- `stores/undo-redo.ts` — 纯栈管理（pushUndo/popUndo/pushRedo/popRedo）
- `stores/workflow.ts` — 快照模式 undo/redo（保存完整 nodes+edges 快照）
- `components/workflow/canvas-toolbar.tsx` — 画布工具栏（撤销/重做按钮）
- `components/workflow/workflow-canvas.tsx` — onConnect 改用 store addEdge
- `app/page.tsx` — 键盘快捷键 + loadFromSnapshot 防重复触发

---

### FP-9：变量引用系统 🔄 部分完成

**依赖**：无（纯前端，基于当前节点数据结构）

| 子功能 | 状态 | Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 变量选择器组件 | ✅ 已完成 | `variable-selector` | 下拉显示上游节点输出变量，支持搜索 |
| `{{` 触发自动补全 | ✅ 已完成 | `auto-complete` | 输入 `{{` 弹出变量列表 |
| 上游节点自动计算 | ✅ 已完成 | `upstream-calc` | 根据边连接自动计算上游节点 |
| 变量类型提示 | 未完成 | `type-hint` | 显示变量类型（string/number/object） |
| 变量引用高亮 | 未完成 | `highlight` | 编辑器中变量引用高亮显示 |

**实现文件**：
- `components/workflow/variable-selector.tsx` — 变量选择器组件
- `components/workflow/node-panel.tsx` — 集成到配置表单
- `blocks/types.ts` — 新增 `variable` 字段类型

---

### FP-10：模型配置 ✅ 已完成

| 子功能 | 状态 | Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- |
| 模型配置页面 | ✅ 已完成 | `settings/models` | 风格统一到工作台 |
| 读取配置 | ✅ 已完成 | — | 页面进入加载后端配置 |
| 保存配置 | ✅ 已完成 | — | 保存后不恢复默认值 |
| 测试连接 | ✅ 已完成 | — | 走后端真实测试接口 |
| OpenAI-compatible | ✅ 已完成 | — | 支持兼容接口 |

**剩余工作**：

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 多 Provider 选择器 | 未完成 | P1 | 支持切换不同模型服务商 |
| 默认模型选择 | 未完成 | P1 | 工作流/Agent 默认使用的模型 |
| 模型调用成本记录 | 未完成 | P2 | 记录每次调用的 token 和费用 |

---

## 三、P1 需求概表（体验增强）

| 编号 | 功能 | 状态 | Sim 对标 | 说明 |
| :--- | :--- | :--- | :--- | :--- |
| FP-11 | 快捷键体系 | ✅ 已完成 | `keyboard-shortcuts` | Ctrl+Z 撤销、Ctrl+Shift+Z 重做、Ctrl+S 保存、H/V 模式切换、Delete 删除 |
| FP-12 | Agent 页面 | 部分完成 | `agents` | 有静态原型，需数据库化 |
| FP-13 | 插件配置页 | 部分完成 | `plugins` | 有节点外观，需专属配置表单 |
| FP-14 | 用户认证 | 未完成 | `auth` | 登录/注册 + 多租户隔离 |
| FP-15 | UI 组件库 | 未完成 | `components/ui` | Button/Input/Select/Dropdown 统一组件 |
| FP-16 | SSE 流式输出 | 未完成 | `copilot-stream` | Copilot 和运行状态实时推送 |
| FP-17 | 文件夹管理 | 未完成 | `folders` | 工作流组织层级 |
| FP-18 | 搜索面板 | 未完成 | `cmdk` | Cmd+K 全局搜索 |
| FP-19 | AI 回复 Markdown 渲染 | ✅ 已完成 | `copilot-markdown` | 聊天/助手面板 AI 回复渲染 markdown，公共组件 + GFM + 代码高亮 |

---

## 四、需求评估：FP-19 AI 回复 Markdown 渲染

### 问题描述
大模型生成的结果（工作流描述、节点说明、追问回复等）都带着 `###`、`***`、`-`、`1.` 等原始 markdown 标识符，直接显示为纯文本，用户交互体验差。

### 参考项目方案
| 项目 | 方案 |
| :--- | :--- |
| Dify | 前端 `react-markdown` 渲染 AI 回复，支持 GFM、代码高亮、表格 |
| Sim | 前端 markdown 渲染 + 流式输出逐段渲染 |

### 渲染范围（全场景覆盖）

| 场景 | 文件 | 说明 |
| :--- | :--- | :--- |
| 聊天界面 AI 回复 | `components/workspace/chat-view.tsx` | 用户消息保持纯文本，AI 回复渲染 markdown |
| 助手面板 AI 回复 | `components/workspace/copilot-panel.tsx` | 同上 |
| 运行日志面板 | `components/workspace/logs-module.tsx` | 日志输出渲染 markdown（代码块、列表） |
| 日志面板输出 | `components/workspace/terminal-panel.tsx` | 输出结果渲染 markdown |
| 节点配置描述 | `components/workflow/workflow-block.tsx` | 节点 body 描述渲染 markdown |
| 节点配置面板 | `components/workflow/node-panel.tsx` | 配置项中的 AI 生成内容渲染 markdown |

### 前端改动

| 改动项 | 文件 | 说明 |
| :--- | :--- | :--- |
| 安装 `react-markdown` | `package.json` | 轻量 markdown 渲染库（~30KB gzipped） |
| 安装 `remark-gfm` | `package.json` | 支持 GFM（表格、删除线、任务列表） |
| 安装 `rehype-highlight` | `package.json` | 代码块语法高亮 |
| Markdown 组件 | `components/ui/markdown.tsx` | 抽取公共 `<Markdown>` 组件，所有场景复用 |
| 各场景替换 | 上述 6 个文件 | AI 内容从 `{text}` 改为 `<Markdown>{text}</Markdown>` |
| Markdown 样式 | `app/page.css` | 渲染后的 h1-h6、p、ul/ol、code、pre、table、blockquote 样式 |

### 后端改动
| 改动项 | 说明 |
| :--- | :--- |
| 无需改动 | 后端直接返回 LLM 原始输出（含 markdown），前端负责渲染 |

### 预估工作量
纯前端，2-3 小时（抽取公共组件 + 6 处替换 + 样式）。

---

## 五、组件清单与文件映射

### 已有组件

| 组件 | 文件 | 行数 | 职责 |
| :--- | :--- | :--- | :--- |
| Page（主入口） | `app/page.tsx` | ~400 | 主布局、状态管理、业务函数 |
| WorkflowCanvas | `components/workflow/workflow-canvas.tsx` | ~106 | React Flow 画布 |
| WorkflowBlock | `components/workflow/workflow-block.tsx` | — | 自定义节点组件 |
| WorkflowEdge | `components/workflow/workflow-edge.tsx` | — | 自定义连线组件 |
| BlockPalette | `components/workflow/block-palette.tsx` | — | 节点库侧边栏 |
| NodePanel | `components/workflow/node-panel.tsx` | — | 节点配置面板 |
| CanvasToolbar | `components/workflow/canvas-toolbar.tsx` | — | 画布工具栏（撤销/重做/保存/模式切换） |
| VariableSelector | `components/workflow/variable-selector.tsx` | — | 变量选择器 |
| ToastContainer | `components/ui/toast-container.tsx` | — | Toast 通知容器 |
| ChatView | `components/workspace/chat-view.tsx` | — | 独立聊天界面（Sim "New chat" 风格） |
| CopilotPanel | `components/workspace/copilot-panel.tsx` | — | AI 助手面板 |
| TerminalPanel | `components/workspace/terminal-panel.tsx` | — | 终端/日志面板 |
| AgentsModule | `components/workspace/agents-module.tsx` | — | 智能体模块 |
| IntegrationsModule | `components/workspace/integrations-module.tsx` | — | 集成模块 |
| LogsModule | `components/workspace/logs-module.tsx` | — | 日志模块 |
| EditorPanel | `components/workspace/editor-panel.tsx` | — | 编辑器面板 |
| PluginToolbar | `components/workspace/plugin-toolbar.tsx` | — | 插件工具栏 |

### 已有 Store

| Store | 文件 | 状态 | 职责 |
| :--- | :--- | :--- | :--- |
| workflowStore | `stores/workflow.ts` | ✅ 已完成 | 节点、边、选中、名称 |
| undoRedoStore | `stores/undo-redo.ts` | ✅ 已完成 | 快照栈管理 |
| canvasStore | `stores/canvas.ts` | ✅ 已完成 | 手/框选模式 |
| toastStore | `stores/toast.ts` | ✅ 已完成 | 全局通知 |
| conversationStore | `stores/conversation.ts` | ✅ 已完成 | 对话消息管理 |
| executionStore | — | 未完成 | 运行状态、节点状态 |
| copilotStore | — | 未完成 | Copilot 输入、会话 |
| uiStore | — | 未完成 | 面板折叠、菜单 |

### 已有 Block 定义

| 文件 | 节点类型 | 说明 |
| :--- | :--- | :--- |
| `blocks/registry.ts` | 全部 30 个 | 注册表，含 subBlocks 配置 |
| `blocks/types.ts` | — | BlockConfig 类型定义 |
| `blocks/llm.ts` | llm | LLM 节点 |
| `blocks/condition.ts` | condition | 条件分支节点 |
| `blocks/code.ts` | code | 代码执行节点 |
| `blocks/api-block.ts` | api | HTTP 请求节点 |

### 已有 Library

| 文件 | 职责 |
| :--- | :--- |
| `lib/workflows.ts` | WorkflowDefinition 类型、fallback 生成 |
| `lib/workflow-runner.ts` | 前端工作流运行器（Mock） |
| `lib/workflow-generator.ts` | 前端工作流生成器（旧，已被后端替代） |
| `lib/model-config.ts` | 模型配置类型 |
| `lib/model-runner.ts` | 模型调用 runner |
| `lib/agents.ts` | Agent 静态定义 |
| `lib/plugins.ts` | 插件定义 |
| `lib/server-workflows.ts` | 服务端工作流存储 |
| `lib/server-model-config.ts` | 服务端模型配置 |
| `lib/mock-runner.ts` | Mock 执行器 |

---

## 五、开发优先级排序

### 第一批：画布体验补齐（1-2 天）

1. **FP-8 Undo/Redo** — 纯前端，无依赖，立即可做
2. **FP-9 变量引用** — 纯前端，无依赖，立即可做
3. **FP-2 框选/批量操作** — React Flow 内置能力，立即可做

### 第二批：状态管理重构（2-3 天）

4. **FP-7 canvasStore** — 画布状态从 page.tsx 迁出
5. **FP-7 executionStore** — 运行状态独立 store
6. **FP-7 page.tsx useState 迁移** — 剩余状态迁到 store

### 第三批：执行状态（依赖后端，3-4 天）

7. **FP-5 节点运行状态可视化** — 等后端 workflow_runs API
8. **FP-6 运行日志面板重构** — 等后端 workflow_step_runs API

### 第四批：Copilot 增强（依赖后端，3-4 天）

9. **FP-4 增量编辑** — 等后端 edit_workflow 工具
10. **FP-4 工具调用展示** — 等后端 SSE 协议

---

## 六、Sim 对标差距分析

### 前端架构对比

| 维度 | Sim | 千智当前 | 差距 |
| :--- | :--- | :--- | :--- |
| 组件数 | 50+ 独立组件 | ~13 个组件 | 缺 UI 基础组件、面板子组件 |
| Store 数 | 15+ Zustand stores | 1 个 workflowStore | 缺 canvas/execution/copilot/ui store |
| 页面入口 | 按 workspace/[id]/w/[id] 拆分 | 单 page.tsx 集中 | 需拆分到独立页面/布局 |
| Undo/Redo | 完整实现 + 快捷键 | 未实现 | 完全空白 |
| 变量引用 | 下拉选择 + 自动补全 + 高亮 | 未实现 | 完全空白 |
| 执行状态 | 节点边框变色 + 进度条 + SSE | 未实现 | 完全空白 |
| 运行日志 | 节点级输入输出 + 搜索 + 复制 | 基础布局 | 需绑定真实数据 |
| 快捷键 | Cmd+K/Z/C/V/Delete/Space | 未实现 | 完全空白 |
| UI 组件库 | 完整的 Button/Input/Select/Dropdown | 自写 CSS | 需统一组件库 |

### 已对齐的部分

| 功能 | Sim 实现 | 千智实现 | 对齐度 |
| :--- | :--- | :--- | :--- |
| React Flow 画布 | ✅ | ✅ | 90% |
| 节点拖拽创建 | ✅ | ✅ | 95% |
| 手动连线 | ✅ | ✅ | 90% |
| 节点配置面板 | ✅ | ✅ | 70% |
| 节点库 | ✅ | ✅（30个） | 80% |
| Copilot 生成 | ✅ | ✅ | 50% |
| 工作流持久化 | ✅ | ✅ | 80% |

---

## 七、技术债

| 项目 | 严重度 | 说明 |
| :--- | :--- | :--- |
| page.tsx 仍有 ~400 行 | 中 | 需继续拆分到独立组件和 store |
| workflowStore 用 require('reactflow') | 低 | 应改为 import |
| 部分旧 Next Route Handlers 未清理 | 低 | `app/api/workflows/*` 等旧路由 |
| CSS 未模块化 | 中 | 所有样式在 page.css，应拆分到组件级 CSS Module |
| 无单元测试 | 高 | blocks、stores、lib 均无测试 |
| 无 E2E 测试 | 中 | 关键流程无自动化测试 |
| TypeScript strict 模式未启用 | 低 | 可逐步启用 |

---

## 2026-06-15 验证记录

### 已完成

- 前端运行记录 API 类型已覆盖 `currentStep`、`progress`、`inputs`、`outputs`、`error`、`durationMs`。
- `fetchWorkflowRuns()` 和 `fetchWorkflowRunDetail()` 已接入真实 FastAPI 路由。
- `TerminalPanel` 已支持运行历史列表和单次运行 step 明细列表。
- `LogsModule` 已从单次运行步骤展示调整为运行记录列表展示。

### 已验证

- `pnpm --filter @qianzhi/web type-check` 通过。
- Next rewrite 验证通过：`http://localhost:3000/api/v1/workflows/wf_1781243075156/runs?limit=5` 能读取后端真实运行记录。
- 后端实际运行生成的 `wfr_1781490656567` 能通过前端代理接口读回，说明前端数据入口已通。

### 仍需关注

- 浏览器自动化工具当前不可用，未能自动点击 UI 做截图级验证；需要在页面上确认底部运行日志面板是否已经显示最新 run。
- 运行记录列表已支持 step 级 inputs/outputs/error 详情；后续需要继续把节点运行状态映射回画布节点边框。
- PowerShell 输出中文有 mojibake，页面内中文是否正常以浏览器实际显示为准。

### 下一步小目标

前端运行记录数据入口和节点级详情已通。下一步建议把节点运行状态映射回画布节点边框，并补搜索、复制、日志过滤等辅助能力。
## 2026-06-15 运行日志节点详情补齐

### 已完成
- 底部 `运行日志` 面板从总览输出改为 Sim 式三栏结构：运行记录、节点列表、节点详情。
- 支持点击某个运行节点后，在右侧查看该节点的 `输出 / 输入 / 错误 / 原始` 数据。
- 节点列表行增加选中态和 hover 态，默认优先选中失败节点；没有失败节点时选中最后一个节点，方便查看最终输出。
- 保留顶部 `输出结果` Tab 作为整条工作流的总输出，节点级排查放到 `运行日志` 内完成。
- 二次调整：移除日志区左侧“工作流总览”列，默认只展示当前运行工作流的节点日志。
- 二次调整：节点详情不再直接展示 JSON 文本，改为字段化结果视图，数组/对象支持折叠展开。
- 二次调整：日志区从三栏改为两栏，节点列表和详情区可用宽度更接近 Sim 的布局。

### 已验证
- `pnpm --filter @qianzhi/web type-check` 通过。
- `http://localhost:3000` 返回 200。
- `http://localhost:3000/api/v1/workflows/wf_1781243075156/runs?limit=5` 返回 200，前端代理仍能读取真实运行记录。

### 验证限制
- 内置浏览器插件连接失败：本地插件写入运行资产时提示找不到路径。
- 本机 Playwright CLI 未缓存且当前网络策略禁止临时拉取，因此未完成截图级自动化验证；需要在页面上人工确认节点点击切换效果。

### 后续待优化
- 当前版本先冻结，不继续优化日志 UI。
- 下一轮需要继续参考 Sim 的 Output 面板样式，细化字段间距、层级缩进、数组折叠、复制按钮、搜索过滤和大字段展示，避免复杂输出时阅读成本过高。
