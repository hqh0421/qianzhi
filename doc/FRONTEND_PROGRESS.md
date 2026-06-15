# 千智前端开发进度台账

更新时间：2026-06-15 21:00
参考项目：Sim（GitHub）、Dify（GitHub）
开发基线：Next.js 15 + React + TypeScript + React Flow 11 + Zustand 5

## 状态说明

| 状态 | 含义 |
| :--- | :--- |
| 已完成 | 已实现并可进入日常测试 |
| 部分完成 | 已有可用骨架或原型，还缺生产化能力 |
| 未完成 | 尚未开始 |

---

## 一、模块总览

| 模块 | 优先级 | 状态 | Sim 对标完成度 |
| :--- | :--- | :--- | :--- |
| 1. 工作台外壳 | P0 | 已完成 | 90% |
| 2. 工作流画布 | P0 | 已完成 | 90% |
| 3. 节点库与配置 | P0 | 部分完成 | 60% |
| 4. Copilot 生成 | P0 | 部分完成 | 50% |
| 5. 执行状态可视化 | P0 | 未完成 | 0% |
| 6. 运行日志面板 | P0 | 部分完成 | 60% |
| 7. 状态管理架构 | P0 | 部分完成 | 50% |
| 8. Undo/Redo | P0 | 已完成 | 95% |
| 9. 变量引用系统 | P0 | 部分完成 | 55% |
| 10. 快捷键体系 | P1 | 已完成 | 70% |
| 11. 模型配置 | P0 | 已完成 | 60% |
| 12. AI 回复渲染 | P0 | 已完成 | 80% |

---

## 二、已完成模块

### FP-1：工作台外壳 ✅

| 子功能 | 说明 |
| :--- | :--- |
| 中文企业工作台布局 | 左侧导航 + 中间画布 + 右侧助手 |
| 左侧主导航 | 工作流、智能体、搜索、资源、帮助、模型配置 |
| 左侧导航折叠 | 折叠后画布区域扩大 |
| 工作流列表 | 显示工作流列表，支持选中 |
| 工作流列表操作 | 新建、重命名、复制、删除、省略菜单 |
| 空白工作流初始化 | 默认空白画布 |
| 底部帮助/模型配置入口 | 左侧导航底部 |
| 顶部"新对话"入口 | 左侧导航栏顶部，点击进入独立聊天界面 |
| 多轮任务会话面板 | 消息气泡 + AI/用户头像 + 生成动画 + 追问 |
| 独立聊天界面 | Sim "New chat" 风格，居中问候 + 建议操作 + 底部工具栏 |
| 首页默认 = 新对话 | 打开页面默认显示聊天界面 |

---

### FP-2：工作流画布 ✅

| 子功能 | 说明 |
| :--- | :--- |
| React Flow 画布 | 画布、节点、边基于 React Flow |
| 节点拖拽移动 | 移动模式下节点可拖动 |
| 选择模式 | 支持选择节点和连线 |
| 手动连线 | 端点拖线连接两个节点 |
| 连线选中与删除 | 可单独删除边 |
| 节点菜单 | 省略按钮展开复制、启用/禁用、删除 |
| 节点重命名 | 支持修改节点名称 |
| 缩放与 Ctrl+滚轮 | 按钮缩放和快捷缩放 |
| 全屏画布 | 全屏查看画布 |
| 画布右键菜单 | 右键弹出操作菜单 |
| 节点拖拽创建 | 从节点库拖到画布 |
| 节点点击创建 | 点击节点库条目添加到画布 |
| 框选/批量操作 | 手/鼠标模式切换 + 框选 + 批量删除 + H/V 快捷键 |
| 画布撤销/前进 | CanvasToolbar 撤销/重做按钮 + Ctrl+Z/Shift+Z |
| 保存工作流 | 画布工具栏保存按钮 + Ctrl+S + 自动保存开关 + Toast |
| 键盘快捷键 | Ctrl+Z/Shift+Z/S、H/V 模式切换、Delete 删除 |

**剩余**：节点复制粘贴（Cmd+C/V）

---

### FP-8：Undo/Redo 系统 ✅

| 子功能 | 说明 |
| :--- | :--- |
| undo-redo store（快照模式） | 纯栈管理，最大 50 步，深拷贝快照 |
| 画布操作快照 | 添加/删除节点、添加/删除连线、拖动节点、修改配置 |
| DB 加载节点 undo | loadFromSnapshot 确保 DB 节点进入 undo 栈 |
| Cmd+Z/Cmd+Shift+Z | 撤销/重做 |
| 工具栏按钮联动 | CanvasToolbar 撤销/重做按钮 |
| auto-save 不干扰 undo | 比较节点内容，跳过无变化的 loadFromSnapshot |

---

### FP-10：模型配置 ✅

| 子功能 | 说明 |
| :--- | :--- |
| 模型配置页面 | 风格统一到工作台 |
| 读取配置 | 页面进入加载后端配置 |
| 保存配置 | 保存后不恢复默认值 |
| 测试连接 | 走后端真实测试接口 |
| OpenAI-compatible | 支持兼容接口 |

**剩余**：多 Provider 选择器、默认模型选择、调用成本记录

---

### FP-11：快捷键体系 ✅

| 快捷键 | 功能 |
| :--- | :--- |
| Ctrl+Z | 撤销 |
| Ctrl+Shift+Z | 重做 |
| Ctrl+S | 保存工作流 |
| H | 切换到拖拽模式 |
| V | 切换到框选模式 |
| Delete | 删除选中节点/连线 |

---

### FP-19：AI 回复 Markdown 渲染 ✅

| 场景 | 文件 | 说明 |
| :--- | :--- | :--- |
| 聊天界面 AI 回复 | `chat-view.tsx` | 用户消息纯文本，AI 回复渲染 markdown |
| 助手面板 AI 回复 | `copilot-panel.tsx` | 同上 |
| 终端面板输出结果 | `terminal-panel.tsx` | 字符串值渲染 markdown |

**实现**：公共 `MarkdownRenderer` 组件 + `react-markdown` + `remark-gfm` + `rehype-highlight` + 120+ 行样式

---

## 三、未完成模块

### FP-3：节点库与节点配置 🔄

**已完成**：节点库（30个）、折叠、拖拽/点击添加、配置面板、schema 表单、变量选择器、启用/禁用

**剩余**：

| 子功能 | 优先级 | 说明 |
| :--- | :--- | :--- |
| 条件显隐 | P0 | 根据上游选择动态显示配置项 |
| 凭据选择器 | P1 | 密钥不明文，选择已保存的凭据 |
| 节点配置校验 | P0 | 必填字段、类型校验、实时反馈 |

---

### FP-4：Copilot 工作流生成 🔄

**已完成**：自然语言生成、生成动画、自动保存、错误处理、防重复提交、常用追问

**剩余**：

| 子功能 | 优先级 | 说明 |
| :--- | :--- | :--- |
| 增量编辑工作流 | P0 | 对已有工作流做修改（加/删/改节点） |
| 工具调用过程展示 | P0 | 显示 Copilot 调用的工具和参数 |
| 变更预览与确认 | P0 | 显示即将执行的变更，用户确认 |
| SSE 流式输出 | P1 | Copilot 回复实时显示 |
| Copilot 会话持久化 | P1 | 聊天记录和 checkpoint 入库 |

---

### FP-5：执行状态可视化 ❌

**依赖**：后端 `workflow_runs` / `workflow_step_runs` 表 + API

| 子功能 | 说明 |
| :--- | :--- |
| 节点边框状态样式 | 运行中（蓝脉冲）/成功（绿勾）/失败（红叉）/跳过（灰） |
| 节点状态绑定 | 从 run API 读取 step_runs 映射到节点 |
| 运行进度条 | 顶部显示当前执行第几个节点 |
| 执行按钮状态 | 有运行按钮，缺 loading/禁用态 |
| 单节点调试状态 | 调试单节点时的状态展示 |

---

### FP-6：运行日志面板 🔄

**已完成**：底部日志面板、Tab 切换、运行记录列表、节点级输入输出（字段化视图）、Markdown 渲染

**剩余**：

| 子功能 | 说明 |
| :--- | :--- |
| 运行耗时和 token | 总耗时、每节点耗时、token |
| 日志搜索 | 日志内容可搜索 |
| 日志复制 | 日志内容可复制 |
| 错误堆栈展示 | 错误详情和堆栈 |

---

### FP-7：状态管理架构 🔄

**已完成**：workflowStore、undoRedoStore、canvasStore、toastStore、conversationStore、page.tsx 组件化

**剩余**：

| 子功能 | 优先级 | 说明 |
| :--- | :--- | :--- |
| executionStore | P0 | 运行状态、当前 runId、节点状态 |
| copilotStore | P1 | Copilot 输入、生成状态、会话历史 |
| uiStore | P1 | 面板折叠、菜单状态 |
| page.tsx useState 迁移 | P0 | 剩余 useState 全部迁到对应 store |

---

### FP-9：变量引用系统 🔄

**已完成**：变量选择器组件、{{ 触发自动补全、上游节点自动计算

**剩余**：

| 子功能 | 说明 |
| :--- | :--- |
| 变量类型提示 | 显示变量类型（string/number/object） |
| 变量引用高亮 | 编辑器中变量引用高亮显示 |

---

## 四、P1 需求池

| 编号 | 功能 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| FP-12 | Agent 页面 | 部分完成 | 有静态原型，需数据库化 |
| FP-13 | 插件配置页 | 部分完成 | 有节点外观，需专属配置表单 |
| FP-14 | 用户认证 | 未完成 | 登录/注册 + 多租户隔离 |
| FP-15 | UI 组件库 | 未完成 | Button/Input/Select/Dropdown 统一组件 |
| FP-16 | SSE 流式输出 | 未完成 | Copilot 和运行状态实时推送 |
| FP-17 | 文件夹管理 | 未完成 | 工作流组织层级 |
| FP-18 | 搜索面板 | 未完成 | Cmd+K 全局搜索 |

---

## 五、组件与文件清单

### 组件

| 组件 | 文件 | 说明 |
| :--- | :--- | :--- |
| Page | `app/page.tsx` | 主布局、状态管理、业务函数 |
| WorkflowCanvas | `components/workflow/workflow-canvas.tsx` | React Flow 画布 |
| WorkflowBlock | `components/workflow/workflow-block.tsx` | 自定义节点 + 省略菜单 |
| WorkflowEdge | `components/workflow/workflow-edge.tsx` | 自定义连线 |
| BlockPalette | `components/workflow/block-palette.tsx` | 节点库侧边栏 |
| NodePanel | `components/workflow/node-panel.tsx` | 节点配置面板 |
| CanvasToolbar | `components/workflow/canvas-toolbar.tsx` | 画布工具栏 |
| VariableSelector | `components/workflow/variable-selector.tsx` | 变量选择器 |
| MarkdownRenderer | `components/ui/markdown.tsx` | Markdown 渲染组件 |
| ToastContainer | `components/ui/toast-container.tsx` | Toast 通知容器 |
| ChatView | `components/workspace/chat-view.tsx` | 独立聊天界面 |
| CopilotPanel | `components/workspace/copilot-panel.tsx` | AI 助手面板 |
| TerminalPanel | `components/workspace/terminal-panel.tsx` | 终端/日志面板 |
| AgentsModule | `components/workspace/agents-module.tsx` | 智能体模块 |
| IntegrationsModule | `components/workspace/integrations-module.tsx` | 集成模块 |
| LogsModule | `components/workspace/logs-module.tsx` | 日志模块 |

### Store

| Store | 文件 | 说明 |
| :--- | :--- | :--- |
| workflowStore | `stores/workflow.ts` | 节点、边、选中、名称 |
| undoRedoStore | `stores/undo-redo.ts` | 快照栈管理 |
| canvasStore | `stores/canvas.ts` | 手/框选模式 |
| toastStore | `stores/toast.ts` | 全局通知 |
| conversationStore | `stores/conversation.ts` | 对话消息管理 |

---

## 六、技术债

| 项目 | 严重度 | 说明 |
| :--- | :--- | :--- |
| page.tsx 仍有 ~400 行 | 中 | 需继续拆分到独立组件和 store |
| CSS 未模块化 | 中 | 所有样式在 page.css，应拆分到组件级 CSS Module |
| 无单元测试 | 高 | blocks、stores、lib 均无测试 |
| 无 E2E 测试 | 中 | 关键流程无自动化测试 |
