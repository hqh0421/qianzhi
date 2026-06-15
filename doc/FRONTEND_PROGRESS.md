# 千智前端开发进度台账

更新时间：2026-06-15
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
| 节点复制粘贴 | 未完成 | Cmd+C 复制、Cmd+V 粘贴到画布 |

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
| 模型配置页面 | ✅ 已完成 | 风格统一到工作台 |
| 读取配置 | ✅ 已完成 | 页面进入加载后端配置 |
| 保存配置 | ✅ 已完成 | 保存后不恢复默认值 |
| 测试连接 | ✅ 已完成 | 走后端真实测试接口 |
| OpenAI-compatible | ✅ 已完成 | 支持兼容接口 |
| 多 Provider 选择器 | 未完成 | 支持多 Provider 切换 |
| 默认模型选择 | 未完成 | 配置默认使用模型 |
| 调用成本记录 | 未完成 | 记录 token 消耗和费用 |

---

### FP-11：快捷键体系 ✅

| 快捷键 | 状态 | 功能 |
| :--- | :--- | :--- |
| Ctrl+Z | ✅ 已完成 | 撤销 |
| Ctrl+Shift+Z | ✅ 已完成 | 重做 |
| Ctrl+S | ✅ 已完成 | 保存工作流 |
| H | ✅ 已完成 | 切换到拖拽模式 |
| V | ✅ 已完成 | 切换到框选模式 |
| Delete | ✅ 已完成 | 删除选中节点/连线 |

---

### FP-19：AI 回复 Markdown 渲染 ✅

| 场景 | 状态 | 文件 | 说明 |
| :--- | :--- | :--- | :--- |
| 聊天界面 AI 回复 | ✅ 已完成 | `chat-view.tsx` | 用户消息纯文本，AI 回复渲染 markdown |
| 助手面板 AI 回复 | ✅ 已完成 | `copilot-panel.tsx` | 同上 |
| 终端面板输出结果 | ✅ 已完成 | `terminal-panel.tsx` | 字符串值渲染 markdown |

**实现**：公共 `MarkdownRenderer` 组件 + `react-markdown` + `remark-gfm` + `rehype-highlight` + 120+ 行样式

---

## 三、未完成模块

### FP-3：节点库与节点配置 🔄

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 节点库（30个） | ✅ 已完成 | — | 折叠、拖拽/点击添加 |
| 配置面板 | ✅ 已完成 | — | schema 表单渲染 |
| 变量选择器 | ✅ 已完成 | — | 输入 {{ 触发变量选择 |
| 启用/禁用开关 | ✅ 已完成 | — | 切换节点启用状态 |
| 条件显隐 | 未完成 | P0 | 根据上游选择动态显示配置项 |
| 凭据选择器 | 未完成 | P1 | 密钥不明文，选择已保存的凭据 |
| 节点配置校验 | 未完成 | P0 | 必填字段、类型校验、实时反馈 |

---

### FP-4：Copilot 工作流生成 🔄

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 自然语言生成工作流 | ✅ 已完成 | — | 调后端 /generate 接口 |
| 生成步骤动画 | ✅ 已完成 | — | 5 步进度动画 |
| 自动保存到 DB | ✅ 已完成 | — | 生成完成后自动保存 |
| 错误处理 | ✅ 已完成 | — | 超时、解析失败、业务错误 |
| 防重复提交 | ✅ 已完成 | — | loading 态禁用发送 |
| 增量编辑工作流 | 未完成 | P0 | 对已有工作流做修改（加/删/改节点） |
| 工具调用过程展示 | 未完成 | P0 | 显示 Copilot 调用的工具和参数 |
| 变更预览与确认 | 未完成 | P0 | 显示即将执行的变更，用户确认 |
| SSE 流式输出 | 未完成 | P1 | Copilot 回复实时显示 |
| Copilot 会话持久化 | 未完成 | P1 | 聊天记录和 checkpoint 入库 |

---

### FP-5：执行状态可视化 🔄

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| 节点边框状态样式 | ✅ 已完成 | 运行中（蓝脉冲）/成功（绿勾）/失败（红叉）/跳过（灰） |
| 节点状态绑定 | ✅ 已完成 | 从 run API 读取 step_runs 映射到节点 |
| 运行进度条 | 未完成 | 顶部显示当前执行第几个节点 |
| 执行按钮状态 | 未完成 | 有运行按钮，缺 loading/禁用态 |
| 单节点调试状态 | 未完成 | 调试单节点时的状态展示 |

**依赖**：后端 `workflow_runs` / `workflow_step_runs` 表 + API

---

### FP-6：运行日志面板 🔄

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| 底部日志面板 | ✅ 已完成 | 可折叠面板 |
| Tab 切换 | ✅ 已完成 | 运行日志/输出结果/输入数据 |
| 运行记录列表 | ✅ 已完成 | 左侧历史记录列表 |
| 节点级输入输出 | ✅ 已完成 | 字段化视图 |
| Markdown 渲染 | ✅ 已完成 | 输出结果渲染 markdown |
| 运行耗时和 token | 未完成 | 总耗时、每节点耗时、token |
| 日志搜索 | 未完成 | 日志内容可搜索 |
| 日志复制 | 未完成 | 日志内容可复制 |
| 错误堆栈展示 | 未完成 | 错误详情和堆栈 |

---

### FP-7：状态管理架构 🔄

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| workflowStore | ✅ 已完成 | — | 节点、边、选中、名称 |
| undoRedoStore | ✅ 已完成 | — | 快照栈管理 |
| canvasStore | ✅ 已完成 | — | 手/框选模式 |
| toastStore | ✅ 已完成 | — | 全局通知 |
| conversationStore | ✅ 已完成 | — | 对话消息管理 |
| page.tsx 组件化 | ✅ 已完成 | — | 从 2000 行拆到 ~400 行 |
| executionStore | 未完成 | P0 | 运行状态、当前 runId、节点状态 |
| copilotStore | 未完成 | P1 | Copilot 输入、生成状态、会话历史 |
| uiStore | 未完成 | P1 | 面板折叠、菜单状态 |
| page.tsx useState 迁移 | 未完成 | P0 | 剩余 useState 全部迁到对应 store |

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

### FP-20：节点库（集成插件重构）🔄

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
## 2026-06-15 执行错误友好提示

### 已完成
- 工作流运行和单节点执行现在兼容后端 `{detail}` 错误字段。
- 对 `sourceHandle`、`unexpected`、网络中断等常见底层错误增加用户可理解的中文提示。
- 条件分支缺出口时，前端提示会说明需要检查“是/否”或“继续/完成”等下游出口，而不是直接显示英文异常。

### 已验证
- `pnpm --filter @qianzhi/web type-check` 通过。
- 后端真实重跑闹钟工作流已成功，前端后续可直接展示成功结果或友好错误。

### 后续待优化
- 错误提示需要继续做成可点击的错误卡片：支持跳转到问题节点、问题连线。
- 运行日志里失败节点应增加“修复建议”区域，区分配置缺失、模型失败、网络失败、凭据缺失、工作流结构错误。
## 2026-06-15 新增需求：工作流级助手会话隔离

### 当前判断
- 前端已有 `conversationStore` 和 `CopilotPanel` 原型，能做多轮 UI 展示。
- 当前会话仍偏全局状态，没有严格按 workflowId 隔离，也没有从后端加载/保存会话历史。
- 这个需求已在“Copilot 会话持久化”里部分覆盖，但需要拆成 P0/P1 明确排期。

### 新增排期
| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| Copilot 会话按 workflowId 隔离 | 未完成 | P0 | 切换工作流时加载当前工作流会话，不串历史消息 |
| 会话列表/新会话入口 | 未完成 | P0 | 每个工作流允许一个默认会话，后续支持多个会话 |
| 消息历史加载与保存 | 未完成 | P0 | 调后端 conversations/messages API |
| 上下文摘要展示 | 未完成 | P1 | 长对话压缩后，在 UI 上可查看摘要来源 |
| 工作流记忆提示 | 未完成 | P1 | 显示已记住的业务目标、偏好、约束和确认决策 |
| Sim Copilot 交互对标 | 未完成 | P0/P1 | 对标 workflow 级 chat、checkpoint、edit_workflow 工具过程展示 |

### 后续验收标准
- A 工作流的助手消息不会出现在 B 工作流。
- 刷新页面后，当前工作流的助手会话能恢复。
- 用户多轮修改工作流时，前端能展示“建议变更 -> 用户确认 -> 应用结果”的闭环。
- 生成失败或模型输出不可用时，前端必须展示可理解的兜底说明和可继续操作入口。

## 2026-06-15 页面刷新保持当前子页面

### 已完成
- 页面刷新后保持当前模块（新对话/工作流/智能体/集成/日志）不跳回默认页。
- 刷新后保持当前选中的工作流，不回退到第一个工作流。
- 使用 localStorage 持久化 `activeModule` 和 `workflowId`。
- 修复 SSR hydration 不匹配：`activeModule` 初始化为 `'chat'`，hydrated 后从 localStorage 恢复。
- hydration 期间渲染空白占位，避免闪烁。

### 实现细节
- `activeModule` 初始化为 `'chat'`（服务端和客户端一致），`useEffect` 中从 localStorage 读取并恢复。
- `workflowId` 在切换工作流时写入 localStorage，加载时优先恢复。
- `hydrated` 状态控制：hydration 前返回空白 `<main>`，hydration 完成后渲染主内容。

### 已验证
- `pnpm --filter @qianzhi/web type-check` 通过。

## 2026-06-15 FP-5 执行状态可视化（节点状态绑定）

### 已完成
- `WorkflowBlock` 组件新增 `stepStatus` prop，支持 `succeeded/failed/skipped/running` 四种状态。
- 节点边框和背景色根据运行状态动态变化：成功绿色、失败红色、跳过灰色、运行中蓝色。
- 运行中节点添加蓝色脉冲动画（`nodeStatusPulse`）。
- 节点右上角显示状态图标：成功勾、失败叉、跳过横线、运行中旋转圈。
- `page.tsx` 中构建 `stepStatusMap`，将 `workflowRun.steps` 的状态映射到画布节点 data。
- 正在执行时所有节点显示 `running` 状态，执行完成后显示最终状态。

### 已验证
- `pnpm --filter @qianzhi/web type-check` 通过。
