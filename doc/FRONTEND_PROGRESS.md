﻿# 千智前端开发进度台账

更新时间：2026-06-22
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
| 2. 工作流画布 | P0 | 已完成 | 95% |
| 3. 节点库与配置 | P0 | 部分完成 | 70% |
| 4. Copilot 生成 | P0 | 部分完成 | 55% |
| 5. 执行状态可视化 | P0 | 部分完成 | 40% |
| 6. 运行日志面板 | P0 | 部分完成 | 70% |
| 7. 状态管理架构 | P0 | 部分完成 | 70% |
| 8. Undo/Redo | P0 | 已完成 | 95% |
| 9. 变量引用系统 | P0 | 部分完成 | 55% |
| 10. 快捷键体系 | P1 | 已完成 | 80% |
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
| 节点复制粘贴 | ✅ 已完成 | Cmd+C 复制选中节点、Cmd+V 粘贴到画布中心偏移位置 |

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
| 模型配置页面 | ✅ 已完成 | 已调整为独立设置页，不再复用工作台侧边栏 |
| 读取配置 | ✅ 已完成 | 页面进入加载后端配置 |
| 保存配置 | ✅ 已完成 | 保存供应商目录到后端数据库 |
| 测试连接 | ✅ 已完成 | 走后端真实测试接口 |
| OpenAI-compatible | ✅ 已完成 | 支持兼容接口 |
| 多 Provider 目录 | ✅ 已完成 | 支持 OpenAI / Anthropic / Ollama 三个默认入口 |
| 多模型类型 | ✅ 已完成 | 支持 LLM / Text Embedding / Rerank |
| 模型编辑能力 | ✅ 已完成 | 支持新增、编辑、删除、测试连接 |
| 地址模式切换 | ✅ 已完成 | 支持根地址补全和完整地址直连 |
| 默认模型选择 | 部分完成 | 后端按模型类型选默认记录，前端未单独做默认模型交互 |
| 调用成本记录 | 未完成 | 记录 token 消耗和费用 |

## 2026-06-22：模型配置前后端联调完成

### 本轮完成
- 模型供应商页拆成独立页面，去掉左侧侧边栏，主内容全宽展示。
- 模型配置前端组件独立拆分，页面只负责组合。
- 新增供应商目录保存链路：前端 `model-catalog` API → 后端 `model_configs`。
- 支持 `openai`、`anthropic`、`ollama` 三个默认供应商入口。
- 支持 `llm`、`text-embedding`、`rerank` 三种模型类型。
- 支持模型新增、编辑、删除、测试连接。
- 新增地址模式切换：
  - 根地址补全模式
  - 完整地址直连模式
- 知识库 embedding 已改为读取 `text-embedding` 模型配置。
- LLM / Agent / Workflow 节点 / 测试连接 已统一走标准 provider 调用链。

### 已验证
- `npm run type-check` 通过。
- 后端 `uv run python -m compileall app` 通过。

### 当前剩余
- 默认模型切换交互仍可继续增强。
- 费用统计与 token 明细未做前端展示。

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
| Cmd+C | ✅ 已完成 | 复制选中节点 |
| Cmd+V | ✅ 已完成 | 粘贴节点到画布 |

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
| 条件显隐 | ✅ 已完成 | — | SubBlockConfig.condition 按字段值动态显隐（datetime 已验证） |
| 凭据选择器 | 未完成 | P1 | 密钥不明文，选择已保存的凭据 |
| 节点配置校验 | ✅ 已完成 | — | SubBlockConfig.required + validateSubBlock() 实时校验 + 红色边框/错误提示 |

---

### FP-4：Copilot 工作流生成 🔄

| 子功能 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| 自然语言生成工作流 | ✅ 已完成 | — | 调后端 /generate 接口 |
| 生成步骤动画 | ✅ 已完成 | — | 5 步进度动画 |
| 自动保存到 DB | ✅ 已完成 | — | 生成完成后自动保存 |
| 错误处理 | ✅ 已完成 | — | 超时、解析失败、业务错误 |
| 防重复提交 | ✅ 已完成 | — | loading 态禁用发送 |
| 增量编辑工作流 | 部分完成 | P0 | 当前有工作流时改走 `/workflows/{workflowId}/copilot/edit`，在现有画布上增量修改 |
| 工具调用过程展示 | 部分完成 | P0 | 助手消息下方展示工具调用数量和新增节点摘要，详细参数展示待补 |
| 变更预览与确认 | 未完成 | P0 | 显示即将执行的变更，用户确认 |
| SSE 流式输出 | 未完成 | P1 | Copilot 回复实时显示 |
| Copilot 会话持久化 | 未完成 | P1 | 聊天记录和 checkpoint 入库 |

---

### FP-5：执行状态可视化 🔄

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| 节点边框状态样式 | ✅ 已完成 | 运行中（蓝脉冲）/成功（绿勾）/失败（红叉）/跳过（灰） |
| 节点状态绑定 | ✅ 已完成 | 从 run API 读取 step_runs 映射到节点 |
| 运行进度条 | ✅ 已完成 | RunProgressBar 组件，画布顶部居中显示当前节点名和进度百分比 |
| 执行按钮状态 | 部分完成 | 右侧面板按钮已有 disabled 态，画布工具栏缺 loading |
| 单节点调试状态 | 部分完成 | 右侧面板有调试/执行按钮和状态反馈 |

**依赖**：后端 `workflow_runs` / `workflow_step_runs` 表 + API

---

### FP-6：运行日志面板 🔄

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| 底部日志面板 | ✅ 已完成 | 可折叠面板 |
| Tab 切换 | ✅ 已完成 | 运行日志/输出结果/输入数据 |
| 运行记录列表 | ✅ 已完成 | 左侧历史记录列表 |
| 节点级输入输出 | ✅ 已完成 | 字段化视图；对无输入端口节点显示固定配置执行态，不再强制用户填表 |
| Markdown 渲染 | ✅ 已完成 | 输出结果渲染 markdown |
| 运行耗时和 token | 未完成 | 总耗时、每节点耗时、token |
| 日志搜索 | ✅ 已完成 | terminal-panel 内置搜索框 + 高亮 + 上下导航 + 大小写切换 |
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
| executionStore | ✅ 已完成 | — | 运行状态 + lastRunPath/lastRunEdges（对齐 Sim 持久着色）+ runWorkflow/runSelectedNode + buildRunPath |
| copilotStore | 未完成 | P1 | Copilot 输入、生成状态、会话历史 |
| uiStore | 未完成 | P1 | 面板折叠、菜单状态 |
| page.tsx useState 迁移 | ✅ 已完成 | — | 运行相关状态迁到 executionStore，page.tsx 从 ~754 行减到 ~700 行 |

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
| FP-16 | SSE 流式输出 | 部分完成 | 运行状态实时推送已实现（block:started/completed/error），Copilot 流式输出待做 |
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
| RunProgressBar | `app/page.tsx`（内联） | 运行进度条 |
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
| conversationStore | `stores/conversation.ts` | 对话消息管理 + workflow 上下文 |
| executionStore | `stores/execution.ts` | 运行状态 + lastRunPath + API 调用 |
| idb（工具） | `lib/idb.ts` | 轻量 IndexedDB 封装，预留日志持久化 |

---

## 六、技术债

| 项目 | 严重度 | 说明 |
| :--- | :--- | :--- |
| page.tsx 仍有 ~700 行 | 中 | 运行状态已迁到 executionStore，剩余 generateWorkflow/handleChatSave 等可继续拆分 |
| CSS 未模块化 | 中 | 所有样式在 page.css，应拆分到组件级 CSS Module |
| 无单元测试 | 高 | blocks、stores、lib 均无测试 |
| 无 E2E 测试 | 中 | 关键流程无自动化测试 |

## 2026-06-18 P0 需求批量开发（第一轮）

### 本轮完成
1. **executionStore 抽取**（FP-7）
   - 新建 `stores/execution.ts`，管理 workflow/workflowRun/isRunning/workflowError/terminalTab/workflowInput 等状态
   - 抽取 runWorkflow/runSelectedNode/loadWorkflowRuns/loadWorkflowRunDetail API 逻辑到 store
   - page.tsx 从 ~754 行减到 ~700 行，运行相关 useState 全部迁移
2. **节点配置校验**（FP-3）
   - `SubBlockConfig` 新增 `required?: boolean`
   - LLM prompt、Agent 指令、条件表达式、代码、HTTP URL、文本模板 标记为必填
   - `validateSubBlock()` 实时校验 + 红色边框 + 错误提示
3. **节点复制粘贴**（FP-2 / FP-11）
   - Cmd+C 复制选中节点到 clipboardRef
   - Cmd+V 粘贴到画布中心偏移位置
4. **运行进度条**（FP-5）
   - `RunProgressBar` 组件，运行时显示在画布顶部居中
   - 显示当前执行节点名 + 进度百分比 + 进度条动画

### 已验证
- `pnpm --filter @qianzhi/web type-check` 通过。

### 后续待开发
- #7 执行按钮 loading/disabled 完善
- #9 变量类型提示 + 引用高亮
- #8 运行日志增强（耗时/token 汇总、复制、错误堆栈）
- #10 FP-20 节点库重构
- #11 错误卡片跳转 + 修复建议
- #12 工作流级助手会话隔离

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
| Copilot 会话按 workflowId 隔离 | 部分完成 | P0 | 前端本地会话已按 workflowId 切换隔离，后端历史消息加载待补 |
| 会话列表/新会话入口 | 未完成 | P0 | 每个工作流允许一个默认会话，后续支持多个会话 |
| 消息历史加载与保存 | 未完成 | P0 | 调后端 conversations/messages API |
| 上下文摘要展示 | 未完成 | P1 | 长对话压缩后，在 UI 上可查看摘要来源 |
| 工作流记忆提示 | 未完成 | P1 | 显示已记住的业务目标、偏好、约束和确认决策 |
| Sim Copilot 交互对标 | 未完成 | P0/P1 | 对标 workflow 级 chat、checkpoint、edit_workflow 工具过程展示 |

---

## 2026-06-18 FP-4 Copilot 增量编辑接入

### 本轮完成
- `CopilotPanel` 输入框根据上下文切换模式：
  - 无当前工作流：生成新工作流。
  - 有当前工作流：修改当前工作流。
- `page.tsx` 的 Copilot 提交逻辑已改为：
  - 当前有 workflow 时，先保存当前画布，再调用 `/api/v1/workflows/{workflowId}/copilot/edit`。
  - 后端返回 workflow 后，更新当前工作流列表和画布状态。
  - 没有 workflow 时，仍保留 `/api/v1/workflows/generate` 生成新工作流。
- `conversationStore` 增加 workflow 上下文：
  - `workflowId`
  - `conversationId`
  - `toolCalls`
  - `workflowDiff`
  - `metadata`
- 助手消息新增非 JSON 的变更摘要：
  - 显示调用了几个工作流工具。
  - 显示新增了哪些节点。
- 新增 `editWorkflowWithCopilot` 前端 API helper。

### 本轮验证
- `pnpm type-check` 通过。
- 浏览器验证通过：
  - 进入工作流页后右侧输入框显示“修改当前工作流”。
  - 输入 `add email notification node` 后走增量编辑接口。
  - 右侧助手返回“已插入节点 邮件通知”。
  - 消息下方展示“调用 1 个工作流工具 / 新增 1 个节点：邮件通知”。

### 后续未完成
- 前端还未从后端拉取历史 conversation messages。
- toolCalls 目前只展示摘要，后续需要可展开查看工具名、参数、结果和 workflowDiff。
- 还未做变更预览/确认流，当前默认直接 apply。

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

---

## 2026-06-18：Copilot 增量编辑交互修复

| 项目 | 状态 | 优先级 | 说明 |
| :--- | :--- | :--- | :--- |
| Copilot 工具过程展示 | 已完成 | P0 | 助手消息会展示查找节点、重命名、更新配置、校验等工具执行步骤，不再直接暴露裸 JSON。 |
| WorkflowDiff 结果摘要 | 已完成 | P0 | 助手会汇总新增、更新、删除节点和连线，方便用户确认修改结果。 |
| 画布同步刷新 | 已完成 | P0 | 工作流节点标题、配置或连线变化后会重新同步 React Flow 画布，修复后端已返回新 workflow 但前端不更新的问题。 |
| 继续优化项 | 未完成 | P1 | 工具过程后续需要做成更接近 Sim 的流式步骤、局部高亮和可回滚确认。 |

## 2026-06-19：SSE 流式执行推送（对齐 Sim execution-events）

### 问题
工作流执行时所有节点同时着色（并发），无法看到执行顺序。原因是后端一次性返回所有结果，前端批量渲染。

### 解决方案（对齐 Sim 架构）
1. **后端 SSE 端点**（`/api/v1/workflows/run/stream`）
   - `workflow_stream.py`：新增 `StreamingResponse` + `text/event-stream`
   - `_execute_with_streaming()`：复用 `workflow_service` 的执行循环，每节点执行前后推送 `block:started` / `block:completed` / `block:error`
   - 事件格式对齐 Sim 的 `ExecutionEvent`（`execution:started` → `block:*` → `execution:completed` → `[DONE]`）
   - 使用 `asyncio.Queue` 实现 producer-consumer 模式

2. **前端 `useWorkflowStream` hook**（`hooks/use-workflow-stream.ts`）
   - 复用 Sim 的 `processSSEStream` 模式：`fetch` + `response.body.getReader()` + 按 `\n\n` 分割
   - `onBlockStarted` → `lastRunPath.set(blockId, 'running')` → 节点蓝色脉冲
   - `onBlockCompleted` → `lastRunPath.set(blockId, 'success')` → 节点绿色边框
   - `onBlockError` → `lastRunPath.set(blockId, 'error')` → 节点红色边框
   - `onExecutionCompleted` → 更新 `workflowRun` + 停止 loading
   - 支持 `AbortController` 取消

3. **executionStore 升级**
   - `BlockRunStatus` 类型扩展为 `'running' | 'success' | 'error'`
   - page.tsx 节点着色逻辑：SSE 模式用 `lastRunPath` 逐节点着色，非 SSE 模式 fallback 到全局 `isRunning`

4. **main.py 路由注册**
   - `workflow_stream.router` 注册到 `/api/v1/workflows`

### 已验证
- `pnpm --filter @qianzhi/web type-check` 通过

### 后续可优化
- 非 SSE 端点（`/run`）保留作为 fallback
- 重连机制（Sim 的 `reconnect` 功能）
- Agent 流式输出（`stream:chunk` / `stream:done` 事件）

## 2026-06-19：执行状态管理对齐 Sim

### 调研结论（基于 Dify / Sim 源码分析）
- **Dify**：执行状态纯内存 Zustand，刷新清空；运行历史 PostgreSQL；前端几乎不用 localStorage
- **Sim**：执行状态纯内存 Zustand + Map<workflowId> 隔离；`lastRunPath`/`lastRunEdges` 执行完后持久保持节点着色；IndexedDB 持久化 terminal console 和 undo-redo；`workflow_execution_snapshots` 表保存执行时工作流定义快照

### 本轮完成
1. **executionStore 升级**（FP-7）
   - 新增 `lastRunPath: Map<string, 'success' | 'error'>` — 每个节点的执行结果
   - 新增 `lastRunEdges: Map<string, 'success' | 'error'>` — 每条连线的执行结果
   - 新增 `buildRunPath()` — 从 workflowRun.steps 构建结果 Map
   - `runWorkflow`/`runSelectedNode` 执行完后自动构建 lastRunPath
   - `loadWorkflowRuns` 加载最近一次执行时同步恢复 lastRunPath
   - `loadWorkflowRunDetail` 加载历史记录时恢复 lastRunPath
   - 新增 `clearRunPath()` 清除方法
2. **节点着色对齐 Sim**（FP-5）
   - page.tsx useEffect 用 `lastRunPath` 替代临时 `stepStatusMap`
   - 执行完后节点颜色持续保持（成功=绿、失败=红），刷新页面后从 DB 恢复
   - `lastRunPath` 加入 useEffect 依赖，状态变化时自动重渲染
3. **新增 idb.ts 工具**（为后续 IndexedDB 持久化预留）
   - 轻量 IndexedDB 封装（get/set/del），无外部依赖

### 后续待实现
- IndexedDB 持久化终端日志（需前端实时 console 输出支持，当前日志由后端 DB 管理）
- Workflow Execution Snapshot（后端保存执行时工作流定义快照）
- 连线执行结果着色（自定义 Edge 组件）
- 多工作流并发执行隔离

## 2026-06-20：LLM Tool Calling + AutoLayout + 节点配置增强

### 本轮完成

| 功能 | 文件 | 说明 |
| :--- | :--- | :--- |
| starter 变量默认值输入 | `node-panel.tsx` | VariablesEditor 新增 `defaultValue` 输入框，VariableItem 类型扩展 |
| generating 状态修复 | `page.tsx` | 移除 `isStreamingPath` 条件判断，`finally` 块始终执行 `setIsGeneratingWorkflow(false)` |
| 后端 starter 节点输出结构化 | 后端 `handlers.py` | starter 输出 JSON `{"query":"用户输入"}`，支持 `defaultValue` 回退 |

### 前端待跟进
- starter 变量默认值已在 UI 可配置，后端已支持读取
- 节点库仍缺 `knowledge`/`wecom`/`email`/`slack`/`discord`/`schedule` 等类型的配置注册
- 工具调用过程展示（tool_call_start / tool_call_result 实时流）待做

### 后端今日变更摘要（影响前端）

| 变更 | 影响 |
| :--- | :--- |
| LLM Tool Calling 模式上线 | Copilot 编辑走 tool calling，不再走规则 planner |
| AutoLayout 自动布局 | 后端每次保存自动重排节点位置，前端无需手动计算坐标 |
| add_node 自动连线 | 新增节点自动插入到 end 前，前端画布自动更新连线 |
| edge ID hash 截断 | edge ID 从 79 字符缩短到 14 字符，DB 字段 VARCHAR(128) |
| asyncpg 缓存禁用 | DB schema 变更后不再报 InvalidCachedStatementError |

## 2026-06-21：API 配置层对齐 Dify 架构

### 问题
千智前端的 API 请求层存在重复和不一致：
- `publicApiUrl()` 返回完整 URL（含 origin），但 `next.config.ts` 已有 rewrite `/api/v1/:path*` → 后端，前端其实可以用相对路径
- 每个 `fetch` 调用都重复写 `headers: { 'Content-Type': 'application/json' }`、`res.json()`、错误处理
- API route（knowledge、model-catalog）只是薄代理，增加了维护成本

### 本轮完成

| 功能 | 文件 | 说明 |
| :--- | :--- | :--- |
| 清理 api-config.ts | `lib/api-config.ts` | 对齐 Dify `config/index.ts` 模式，`publicApiUrl()` 改为返回相对路径（通过 rewrite 代理），新增 `API_PREFIX` 常量 |
| 新增 lib/api.ts | `lib/api.ts` | 对齐 Dify `service/base.ts` 模式，封装 `apiGet/apiPost/apiPut/apiDelete/apiSsePost`，自动处理 Content-Type、JSON 解析、错误提取 |
| 迁移 page.tsx | `app/page.tsx` | 4 处 `fetch(publicApiUrl(...))` → `apiGet/apiPut/apiDelete/apiPost` |
| 迁移 stores/execution.ts | `stores/execution.ts` | 2 处 `fetch(publicApiUrl(...))` → `apiPost` |
| 迁移 lib/workflows.ts | `lib/workflows.ts` | 3 处 `fetch(publicApiUrl(...))` → `apiPost/apiGet` |
| 修复 model-providers/test | `app/api/model-providers/test/route.ts` | 硬编码 URL → `backendApiUrl()` |

### 架构对齐

| Dify 模式 | 千智对齐后 |
| :--- | :--- |
| `API_PREFIX` 从环境变量读 | `API_PREFIX = '/api/v1'` + Next.js rewrite 代理 |
| `base()` fetch 封装 | `lib/api.ts` — 自动处理 Content-Type、JSON 解析、错误提取 |
| `get/post/put/del` 便捷方法 | `apiGet/apiPost/apiPut/apiDelete` |
| `ssePost` 流式 | `apiSsePost`（stream hook 保持自定义 SSE 解析） |
| 前端用相对路径 | `publicApiUrl()` 返回 `/api/v1/xxx`，通过 rewrite 代理到后端 |

### 保持不变

- `backendApiUrl()` — API route 服务端调后端用
- `next.config.ts` rewrite — 核心代理机制
- stream hooks — 自定义 SSE 解析逻辑不替换（use-workflow-stream、use-generate-stream）

### 已验证
- `pnpm --filter @qianzhi/web type-check` 通过（待验证）

### 后续可优化
- SSE 流式调用统一到 `apiSsePost`（当前 stream hook 保持自定义解析）
- CSRF 防护（后续加 cookie 认证时需要）
- Token 刷新机制

### 2026-06-22 知识库详情刷新

- `apps/web/app/knowledge/[id]/page.tsx` 在任一文档处于 `pending` 或 `processing` 时，会每 2 秒自动轮询一次文档列表。
- 轮询采用静默刷新方式（`cache: no-store`，且不重置页面级 loading），因此上传状态会从“等待中”自动切换到“已完成”。

### 2026-06-22 知识库前端联调状态

- 知识库详情页当前已验证可正常编译，`badge()` 状态徽标、文档列表、片段查看、手动添加、删除文档等交互恢复正常。
- 上传文件后，前端会先立即刷新一次文档列表，再在文档处于 `pending` / `processing` 时持续轮询，因此用户不需要手动刷新页面即可看到索引完成状态。
- 当前前端无需感知 MinIO：上传请求仍然提交到原有 `/api/knowledge/{id}/documents` 接口，文件落盘逻辑已下沉到后端对象存储实现。
