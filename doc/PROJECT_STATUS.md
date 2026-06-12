# 千智项目进度台账

更新时间：2026-06-12

## 当前阶段

项目已经从 Next.js 全栈 MVP 验证，进入"前后端分离 + FastAPI 后端重构"阶段。

当前开发基线：

```text
前端：Next.js + React + TypeScript，继续沿用现有工作台 UI
后端：Python + FastAPI，承接后续全部业务 API
数据：PostgreSQL + SQLAlchemy + Alembic，逐步替换本地 JSON / 内存存储
任务：Redis + Celery，后续承接模型调用和工作流异步执行
部署：Docker Compose，规划 nginx / web / api / worker / db / redis
架构：对标 Dify 分层模式（Controller -> Service -> Repository -> Model）
```

## 已完成

| 类别 | 内容 | 关键文件 |
| :--- | :--- | :--- |
| 前端工作台 | 类 Sim 的中文企业工作台，包含左侧导航、工作流画布、右侧助手、节点库、日志面板 | `apps/web/app/page.tsx`, `apps/web/app/page.css` |
| 模型配置页 | 已统一为当前工作台风格，支持模型服务商、接口地址、模型名、访问密钥、测试连接、保存配置 | `apps/web/app/settings/models/page.tsx`, `apps/web/app/settings/models/page.css` |
| 工作流交互增强 | 画布已支持移动/选择模式切换、缩放、全屏、节点拖拽、节点重命名、节点菜单、节点库拖出/点击创建、手动连线、连线选中与删除 | `apps/web/app/page.tsx`, `apps/web/app/page.css` |
| 工作流列表操作 | 工作流列表已支持空白画布初始化、新建、重命名、复制、删除和右侧省略菜单 | `apps/web/app/page.tsx`, `apps/web/app/page.css` |
| 默认节点库 | 已按 `NODE_ELEMENTS.md` 建立 5 大类 30 个默认节点，包含 P0/P1/P2 优先级和 subBlocks 配置 | `apps/web/blocks/registry.ts`, `doc/tech/NODE_ELEMENTS.md` |
| 节点配置面板 | 已参考 Sim/Dify 的 schema-driven 方案，将 JSON 配置改为按 subBlocks 渲染的表单；变量、键值配置、选择器、开关等使用专门控件 | `apps/web/components/workflow/node-panel.tsx`, `apps/web/app/page.css` |
| 工作流持久化 | 已新增 Workflow / WorkflowNode / WorkflowEdge ORM、Repository、`PUT /api/v1/workflows/{id}/state`，画布节点/连线/配置会 debounce 保存到 PostgreSQL；支持 `DELETE /api/v1/workflows/{id}` 级联删除 | `backend/app/models/workflow.py`, `backend/app/repositories/workflow_repository.py`, `backend/app/api/v1/workflow.py`, `apps/web/app/page.tsx` |
| 前端 API 切换 | 首页和模型配置页主要请求已切到 `/api/v1/*` | `apps/web/app/page.tsx`, `apps/web/app/settings/models/page.tsx` |
| Next 代理 | 开发环境通过 rewrites 将 `/api/v1/*` 转发到 FastAPI | `apps/web/next.config.ts` |
| FastAPI 骨架 | 已建立 `api / services / core / models / schemas / libs / tasks` 分层 | `backend/app/*` |
| **Dify 分层架构重构** | **Session Factory + Repository + Service 注入 + Controller 薄路由，对标 Dify 架构模式** | `backend/app/db/`, `backend/app/repositories/`, `backend/app/services/model_service.py`, `backend/app/api/v1/model.py` |
| 模型 Provider 抽象 | 已有 Mock Provider 和 OpenAI-compatible Provider | `backend/app/core/model/*` |
| 模型配置后端 | FastAPI 已提供读取、保存、测试连接接口；数据库优先、文件兜底 | `backend/app/api/v1/model.py`, `backend/app/services/model_service.py` |
| Agent 后端原型 | FastAPI 已提供 Agent 列表和运行接口；当前 Agent 定义仍是静态配置 | `backend/app/api/v1/agent.py`, `backend/app/services/agent_service.py` |
| 工作流后端原型 | FastAPI 已提供工作流列表、自然语言生成、运行、状态保存、删除接口；DB 优先，内存兜底 | `backend/app/api/v1/workflow.py`, `backend/app/services/workflow_service.py` |
| 工作流生成交互 | 前端 Copilot 面板生成工作流时展示 5 步渐进动画（分析需求→规划节点→编排流程→连接节点→优化配置），底部骨架脉冲，完成后绿色勾动画 | `apps/web/components/workspace/copilot-panel.tsx`, `apps/web/app/page.css` |
| auto-save 防护 | 修复 auto-save 空画布覆盖 DB 数据：时间戳方案（加载/生成/切换工作流后 3 秒内跳过所有 auto-save），防抖 1500ms，ReactFlow 内部 onChange 不再误触回写 | `apps/web/app/page.tsx` |
| generate 错误处理 | generate 请求绕过 Next.js proxy 直连后端（proxy 对 30s+ 长请求超时返回 502 HTML），120s AbortController 超时，先 res.text() 再 JSON.parse 避免 HTML 解析崩溃，显示具体状态码 | `apps/web/app/page.tsx` |
| workflow FK 修复 | `_replace_nodes_and_edges()` 分两步 flush（先 nodes 再 edges），解决 asyncpg 批量插入时 edges 引用未入库 nodes 的 ForeignKeyViolationError | `backend/app/repositories/workflow_repository.py` |
| 模型调用超时 | httpx timeout 从 20s 增大到 90s，asyncio.wait_for 从 30s 增大到 60s，解决 mimo-v2.5 响应慢导致的 TimeoutError | `backend/app/core/model/openai_provider.py`, `backend/app/services/workflow_service.py` |
| DELETE 接口 | 后端新增 `DELETE /api/v1/workflows/{id}` 级联删除 Workflow+Nodes+Edges，前端 deleteWorkflow 调用后端 API | `backend/app/repositories/workflow_repository.py`, `backend/app/services/workflow_service.py`, `backend/app/api/v1/workflow.py` |
| 数据库初始化脚本 | 已规划核心表：模型配置、Agent、工作流、节点、边、运行记录 | `backend/sql/init.sql` |
| Docker 基础设施 | 已规划 nginx、web、api、worker、PostgreSQL、Redis 六服务 | `docker/docker-compose.yaml`, `docker/nginx/nginx.conf` |
| 本地启动脚本 | 一键启停（Docker db/redis + 后端 + 前端） | `dev.ps1`, `dev-stop.ps1` |
| 日志系统 | 按服务分文件（api/service/model/db + error.log），北京时间 | `backend/app/libs/logging.py` |

## 现有 UI 与 Sim 组件复用评估

结论：当前千智 UI 已经接近 Sim 的工作台信息架构，但仍是单文件原型实现。后续不建议继续在 `apps/web/app/page.tsx` 里堆功能，应按 Sim 的模块边界拆分，并选择性迁移可复用组件。

### 当前 UI 对比

| 模块 | Sim 现状 | 千智现状 | 差距判断 |
| :--- | :--- | :--- | :--- |
| 工作台布局 | `workspace/[workspaceId]/w/[workflowId]` 下按 action-bar、workflow-controls、workflow-block、workflow-edge、panel 等模块拆分 | 已有左侧导航、中央画布、右侧 Copilot/配置、底部日志，主要集中在 `apps/web/app/page.tsx` | 视觉框架接近，但工程结构需要拆分 |
| 画布引擎 | 基于 React Flow，节点、边、选择、视口、拖拽、连线由成熟库承接 | 已切换 React Flow，支持节点、边、拖拽、连线、选择和缩放 | 后续补快捷键、批量框选和运行态叠加 |
| 节点系统 | `blocks/registry.ts` + `blocks/types.ts` 管理大量 block、subBlock、工具和触发器 | 已有 30 个默认节点，但执行逻辑仍未覆盖全部节点 | 继续补节点运行器和真实工具集成 |
| 右侧配置面板 | `components/panel` 下按 editor、sub-block、工具输入等拆分，支持复杂表单 | 已按 subBlocks schema 渲染结构化表单，变量/键值配置不再直接暴露 JSON | 继续补条件显隐、凭据选择和变量引用 |
| 状态管理 | `stores/workflows`、`stores/canvas-mode`、`stores/undo-redo` 等 Zustand store | 已有 workflow store 基础，页面局部状态仍较多 | 继续拆 execution/ui/undo-redo store |
| Copilot | API、聊天、流式、任务状态、工作流修改链路完整 | 当前已有 AI 生成工作流 demo，但未形成完整操作协议 | 先参考协议设计，不能直接搬后端逻辑 |
| UI 基础组件 | `components/ui`、`components/emcn`、icons 体系完整 | 当前主要使用自写 CSS 和 lucide 图标 | Button/Input/Select/Dropdown 可选择性迁移或重建 |

### 组件复用优先级

| 复用级别 | Sim 目录/模块 | 处理方式 | 原因 |
| :--- | :--- | :--- | :--- |
| 可直接参考/局部迁移 | `apps/sim/components/ui/*`、`apps/sim/components/emcn/icons/*` | 挑 Button、Select、Dropdown、Tooltip、图标封装等低业务组件迁移或按同样 API 重写 | 业务耦合低，能快速统一 UI 质感 |
| 改造后迁移 | `app/workspace/[workspaceId]/w/[workflowId]/components/workflow-controls`、`canvas-menu`、`action-bar` | 保留交互布局，替换为千智的路由、状态和中文文案 | 工具栏/菜单体验成熟，但依赖 Sim store |
| 改造后迁移 | `app/workspace/[workspaceId]/w/[workflowId]/components/panel` | 参考面板结构和 subBlock 渲染方式，先做千智自己的节点 schema | Sim 面板强依赖 block registry、credential、workspace 权限 |
| 只参考，不直接搬 | `stores/workflows/*`、`stores/undo-redo/*` | 参考 store 分层、undo/redo operation 设计，按千智数据模型重写 | Sim 数据结构很重，直接搬会绑定其 block/edge/权限模型 |
| 只参考，不直接搬 | `blocks/registry.ts`、`blocks/blocks/*` | 先抽 LLM、条件、代码、HTTP、知识检索、直接回复 6 类核心节点 | Sim 节点数量大，直接搬会引入大量工具依赖和授权逻辑 |
| 只参考，不直接搬 | `app/api/copilot/*`、`lib/copilot/*` | 参考流式事件、消息持久化、工作流修改意图协议 | 当前后端是 FastAPI，不能直接迁移 Next Route Handler |

### 前端重构建议

1. 先把当前 `page.tsx` 拆成 `components/workbench`、`components/workflow-canvas`、`components/workflow-panel`、`components/copilot-panel`、`stores/workflow`。
2. 引入 Zustand，建立 `workflowStore`、`canvasStore`、`selectionStore`、`executionStore`，再考虑 undo/redo。
3. 画布层优先切 React Flow；节点、边、视口、框选、连线、快捷键交给库处理。
4. 节点配置走 schema 驱动，参考 Sim 的 `SubBlockConfig`，但字段命名和后端协议使用千智自己的模型。
5. UI 低层组件可以先复用 Sim 的视觉尺寸和交互习惯，但中文企业版文案、颜色和信息密度按千智调整。

## Sim 对标分析：前端功能差距

基于 Sim 开源项目的 AGENTS.md 和代码结构分析，以下是千智前端相对于 Sim 的功能差距：

### 已有功能

| 功能 | 千智现状 |
| :--- | :--- |
| 工作台主页 | 有，但 Agent 列表是静态硬编码 |
| 模型配置页 | 有，已联调后端 |
| 左侧导航栏 | 有基础版 |
| 工作流画布 | 已切 React Flow，支持拖拽、连线、节点配置和 30 个默认节点 |

### P0 缺口：核心功能（不补齐则产品不可生产化）

| 功能 | Sim 的实现 | 千智差距 | 建议 |
| :--- | :--- | :--- | :--- |
| 状态管理 | Zustand（15+ store：workflow/execution/chat/panel/sidebar/folders/variables/undo-redo） | 已有 workflow store 基础，execution/ui/undo-redo 还未拆分 | 优先拆 execution store，承接运行态 |
| Workflow 可视化编辑器 | React Flow + 自定义节点 + 边编辑 + 拖拽连线 | React Flow 画布、节点拖拽、连线、选择、配置已完成；高级快捷键和批量操作待补 | 进入细节打磨，不再作为 P0 阻塞 |
| Block 节点系统 | 100+ 种节点（LLM/条件/代码/API/工具/循环等） | 已有 30 个默认节点和 schema 配置表单，真实执行器仍待补齐 | 优先补 P0 节点运行器 |
| 执行引擎 | 前端 Executor 实时执行，节点状态可视化（运行中/成功/失败） | 工作流定义已落 PostgreSQL；运行仍偏 Mock，缺 DAG 校验、真实节点执行、错误分支 | 后端实现 P0 节点真实执行 |
| 运行日志/调试 | 节点级输入输出、耗时、token 消耗、错误追踪 | 只有前端静态日志面板，缺 workflow_runs / step_runs 持久化和节点级状态 | 实现结构化运行记录与前端绑定 |
| API 契约 | Zod schema 前后端共享类型，requestJson 统一调用 | 接口已能跑通，但字段风格、错误结构、类型契约仍靠手动对齐 | 统一 camelCase、错误响应和前端 API client |

### P1 缺失：体验功能（影响可用性但不阻塞核心）

| 功能 | Sim 的实现 | 千智差距 | 建议 |
| :--- | :--- | :--- | :--- |
| 用户认证 | Better Auth + workspace 隔离 | 完全没有 | 后续用 JWT 或 Better Auth |
| Chat 对话界面 | 实时对话 + 工作流触发 + 流式输出 | 完全没有 | 第二阶段实现 |
| 文件夹管理 | Workspace -> Folder -> Workflow 三级组织 | 无组织层级 | 第二阶段实现 |
| Undo/Redo | 完整撤销重做栈 + 快捷键 | 完全没有 | 第二阶段实现 |
| 搜索面板 | Cmd+K 全局搜索 | 完全没有 | 第二阶段实现 |
| LLM Provider 配置 | 15+ Provider 前端可切换 | 后端有抽象，前端只单一配置 | 前端 Provider 选择器 |

### P2 缺失：扩展能力（长期目标）

| 功能 | Sim 的实现 | 千智差距 |
| :--- | :--- | :--- |
| Tool 工具集成 | 1000+ 集成（Slack/GitHub/Notion 等） | 完全没有 |
| Trigger 触发器 | 30+ 服务的 Webhook/Polling | 完全没有 |
| 变量系统 | 全局变量 + 环境变量 + 模板变量 | 完全没有 |
| 知识库/RAG | 文档上传 + 切片 + 向量化 + 检索 | 完全没有 |
| 模板市场 | 预置工作流模板 | 完全没有 |
| Collaborative Canvas | Socket.IO 实时协作编辑 | 完全没有 |
| Terminal/Console | 内嵌终端执行代码 | 完全没有 |

## 下一步：开发路线图

### 第一阶段：工作流核心（产品能用）

- [x] **1.1 Zustand 状态管理架构** — 已建立 workflow store 基础，后续再拆 execution/ui store
- [x] **1.2 React Flow 工作流编辑器** — 已引入 React Flow，支持节点拖拽、连线、选择
- [x] **1.3 Block 节点系统** — 已按节点文档注册 30 个默认节点
- [x] **1.4 节点配置面板** — 右侧配置面板已承接 subBlocks 表单
- [ ] **1.5 后端执行引擎** — 工作流定义已迁移到 PostgreSQL，下一步补 P0 节点真实执行、DAG 校验和错误处理
- [ ] **1.6 前端执行状态** — 节点级运行状态可视化（运行中/成功/失败/跳过）
- [ ] **1.7 运行日志面板** — 结构化日志：节点输入输出、耗时、token 消耗、错误信息
- [x] **1.8 节点连线持久化** — 画布节点位置、连线、配置已保存到后端 PostgreSQL

### 第二阶段：体验完善（产品好用）

- [ ] **2.1 用户认证** — 登录/注册 + 多租户隔离
- [ ] **2.2 Chat 对话界面** — 实时对话 + 流式输出 + 工作流触发
- [ ] **2.3 文件夹管理** — 工作流组织层级
- [ ] **2.4 Undo/Redo** — 撤销重做栈
- [ ] **2.5 搜索面板** — Cmd+K 全局搜索
- [ ] **2.6 Provider 选择器** — 前端支持切换不同 LLM Provider
- [ ] **2.7 API loading/error 状态** — 全局 loading、empty、error 状态处理

### 第三阶段：能力扩展（产品强大）

- [ ] **3.1 Tool 工具集成框架** — 可扩展的工具注册 + 配置
- [ ] **3.2 Trigger 触发器** — Webhook + Polling 触发工作流
- [ ] **3.3 变量系统** — 全局/环境/模板变量
- [ ] **3.4 知识库/RAG** — 文档上传 + 检索

### 第四阶段：Copilot 智能助手（对标 Sim Copilot）

> 当前 MVP 阶段：系统提示词 + 节点目录硬编码，一次性生成工作流 JSON。
> 完整目标：对标 Sim 的迭代式 Copilot（聊天驱动 + 工具调用 + 工作流编辑）。

#### 架构对比

| 维度 | 当前 MVP | Sim Copilot | 千智目标 |
| :--- | :--- | :--- | :--- |
| 生成方式 | 一次性生成完整 JSON | 迭代式：LLM 调用工具逐步修改 | 先一次性，后迭代 |
| 节点定义 | 后端 NODE_CATALOG 硬编码字符串 | 前端 `blocks/*.ts` → 自动生成 `tool-schemas-v1.ts` | 建立 Node Registry，自动生成 LLM schema |
| LLM 输入 | system prompt 里塞节点目录 | 工具 schema（JSON Schema）+ 工具 catalog | 工具 schema 自动生成 |
| 编辑工具 | 无 | `edit_workflow`（add/edit/delete/insert 操作） | 建立 edit_workflow 工具 |
| 流式输出 | 无 | SSE stream（mothership 事件） | 后续接入 |
| 会话管理 | 无 | Copilot chat 持久化（chats/checkpoints） | 后续接入 |
| 异步确认 | 无 | async tool confirmation（用户确认后执行） | 后续接入 |

#### 4.1 Node Registry（节点注册表）

- [ ] 建立 `backend/app/core/nodes/registry.py` — 节点定义唯一真相源
- [ ] 每个节点类型一个文件：`llm.py`, `condition.py`, `code.py` 等
- [ ] 包含：type, name, description, inputs, outputs, config_schema
- [ ] 自动生成 LLM 工具 schema（JSON Schema）供 Copilot 使用
- [ ] 前端 Block 定义从后端 Registry 同步（或共享 types）
- [ ] 新增节点只需在 registry 加一个文件，Copilot 自动识别

#### 4.2 edit_workflow 工具

- [ ] LLM 可调用的工具：add/edit/delete/insert 节点和边
- [ ] 输入：操作类型 + 节点/边数据
- [ ] 输出：修改后的完整工作流 JSON
- [ ] 参考 Sim `lib/copilot/tools/server/workflow/edit-workflow/engine.ts`

#### 4.3 Copilot 聊天会话

- [ ] Copilot chat 持久化（存数据库）
- [ ] 每次对话保存 checkpoint（可回滚）
- [ ] SSE 流式输出（LLM 回复实时推送到前端）
- [ ] 参考 Sim `api/copilot/chat/stream/route.ts`

#### 4.4 异步工具确认

- [ ] 危险操作（删除节点、部署等）需要用户确认
- [ ] async tool confirmation 机制
- [ ] 参考 Sim `lib/copilot/async-runs/lifecycle.ts`

#### 4.5 MCP 集成

- [ ] 支持 MCP（Model Context Protocol）服务器
- [ ] Copilot 可调用外部 MCP 工具
- [ ] 参考 Sim `lib/mcp/` 目录
- [ ] **3.5 模板市场** — 预置工作流模板
- [ ] **3.6 Celery 异步任务** — 耗时操作异步化

### 后端待办（贯穿全程）

- [ ] **B.1 Agent ORM + Repository** — 建 agents 表和 AgentRepository
- [x] **B.2 Workflow ORM + Repository** — 已建 workflows/workflow_nodes/workflow_edges ORM 和 Repository
- [ ] **B.3 运行记录 ORM + Repository** — `init.sql` 已规划 agent_runs / workflow_runs / workflow_step_runs，仍需 ORM、Repository 和运行写入
- [ ] **B.4 Alembic migration** — 不再只依赖 init.sql
- [ ] **B.5 camelCase 统一** — 后端响应字段统一 camelCase

## 最近验证记录

| 项目 | 结果 |
| :--- | :--- |
| 前端 `pnpm build` / tsc | 通过，零错误 |
| FastAPI app 导入 | 通过 |
| Dify 分层架构重构 | 通过 |
| 模型配置 DB 读写 | 通过 |
| 模型连接测试 | 通过 |
| 工作流生成（LLM + fallback） | 通过，nodes/edges 正确入库 |
| 工作流删除（DB 级联） | 通过 |
| auto-save 防护（时间戳方案） | 通过，空画布不再覆盖 DB 数据 |
| generate 绕过 proxy 直连 | 通过，30s+ 长请求不再 502 |
| FK 约束（两步 flush） | 通过，edges 不再引用未入库 nodes |
| Git v1 分支提交 | 已提交 54 个文件 |

## 本地入口

- 前端工作台：http://localhost:3000
- 模型配置：http://localhost:3000/settings/models
- FastAPI：http://localhost:8000
- FastAPI 文档：http://localhost:8000/docs

## 后续原则

- 新业务 API 默认写在 `backend/app/api/v1`，不要继续扩展 Next Route Handlers。
- 前端继续使用 `/api/v1/*`，由 Next rewrites 代理到 FastAPI。
- 后端按 `api(Controller) -> services -> repositories -> models` 分层，对标 Dify 架构模式。
- Session 由 Controller 层通过 `session_factory.create_session()` 创建，向下传递，Controller 统一管理 commit/rollback/close。
- 新增数据库表时同步建 Repository 类，Service 接收 session 参数。
- 前端状态管理用 Zustand，数据获取用 React Query，组件库用 Tailwind。
- 文档和代码注释统一 UTF-8 中文，避免乱码继续扩散。
