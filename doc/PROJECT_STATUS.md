# 千智项目进度台账

更新时间：2026-06-11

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
| 前端 API 切换 | 首页和模型配置页主要请求已切到 `/api/v1/*` | `apps/web/app/page.tsx`, `apps/web/app/settings/models/page.tsx` |
| Next 代理 | 开发环境通过 rewrites 将 `/api/v1/*` 转发到 FastAPI | `apps/web/next.config.ts` |
| FastAPI 骨架 | 已建立 `api / services / core / models / schemas / libs / tasks` 分层 | `backend/app/*` |
| **Dify 分层架构重构** | **Session Factory + Repository + Service 注入 + Controller 薄路由，对标 Dify 架构模式** | `backend/app/db/`, `backend/app/repositories/`, `backend/app/services/model_service.py`, `backend/app/api/v1/model.py` |
| 模型 Provider 抽象 | 已有 Mock Provider 和 OpenAI-compatible Provider | `backend/app/core/model/*` |
| 模型配置后端 | FastAPI 已提供读取、保存、测试连接接口；数据库优先、文件兜底 | `backend/app/api/v1/model.py`, `backend/app/services/model_service.py` |
| Agent 后端原型 | FastAPI 已提供 Agent 列表和运行接口；当前 Agent 定义仍是静态配置 | `backend/app/api/v1/agent.py`, `backend/app/services/agent_service.py` |
| 工作流后端原型 | FastAPI 已提供工作流列表、自然语言生成、运行接口；当前工作流仍是内存存储 | `backend/app/api/v1/workflow.py`, `backend/app/services/workflow_service.py` |
| 数据库初始化脚本 | 已规划核心表：模型配置、Agent、工作流、节点、边、运行记录 | `backend/sql/init.sql` |
| Docker 基础设施 | 已规划 nginx、web、api、worker、PostgreSQL、Redis 六服务 | `docker/docker-compose.yaml`, `docker/nginx/nginx.conf` |
| 本地启动脚本 | 一键启停（Docker db/redis + 后端 + 前端） | `dev.ps1`, `dev-stop.ps1` |
| 日志系统 | 按服务分文件（api/service/model/db + error.log），北京时间 | `backend/app/libs/logging.py` |

## Sim 对标分析：前端功能差距

基于 Sim 开源项目的 AGENTS.md 和代码结构分析，以下是千智前端相对于 Sim 的功能差距：

### 已有功能

| 功能 | 千智现状 |
| :--- | :--- |
| 工作台主页 | 有，但 Agent 列表是静态硬编码 |
| 模型配置页 | 有，已联调后端 |
| 左侧导航栏 | 有基础版 |
| 工作流画布 | 有基础拖拽+连线，但无节点系统 |

### P0 缺失：核心功能（不实现则产品不可用）

| 功能 | Sim 的实现 | 千智差距 | 建议 |
| :--- | :--- | :--- | :--- |
| 状态管理 | Zustand（15+ store：workflow/execution/chat/panel/sidebar/folders/variables/undo-redo） | 完全没有，全靠 useState | 建立 Zustand store 基础架构 |
| Workflow 可视化编辑器 | React Flow + 自定义节点 + 边编辑 + 拖拽连线 | 仅有静态画布，不能编辑节点属性 | 引入 React Flow 替换现有画布 |
| Block 节点系统 | 100+ 种节点（LLM/条件/代码/API/工具/循环等） | 只有5个硬编码 Agent，无节点系统 | 先做 LLM/条件/代码/API 4种核心节点 |
| 执行引擎 | 前端 Executor 实时执行，节点状态可视化（运行中/成功/失败） | 后端只有 Mock，前端无状态展示 | 后端实现真实执行，前端展示节点状态 |
| 运行日志/调试 | 节点级输入输出、耗时、token 消耗、错误追踪 | 仅有模拟日志文本 | 实现结构化日志面板 |
| API 契约 | Zod schema 前后端共享类型，requestJson 统一调用 | 无，前后端类型靠手动对齐 | 后续可引入 Zod contract |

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

- [ ] **1.1 Zustand 状态管理架构** — 建立 workflow store / execution store / UI store 基础
- [ ] **1.2 React Flow 工作流编辑器** — 引入 React Flow 替换现有画布，支持节点拖拽、连线、选择
- [ ] **1.3 Block 节点系统** — 先做 4 种核心节点：LLM 调用、条件分支、代码执行、API 请求
- [ ] **1.4 节点配置面板** — 右侧配置面板承接不同节点类型的参数表单
- [ ] **1.5 后端执行引擎** — 工作流从内存迁移到 PostgreSQL，实现真实的节点顺序执行
- [ ] **1.6 前端执行状态** — 节点级运行状态可视化（运行中/成功/失败/跳过）
- [ ] **1.7 运行日志面板** — 结构化日志：节点输入输出、耗时、token 消耗、错误信息
- [ ] **1.8 节点连线持久化** — 画布节点位置、连线、配置保存到后端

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
- [ ] **3.5 模板市场** — 预置工作流模板
- [ ] **3.6 Celery 异步任务** — 耗时操作异步化

### 后端待办（贯穿全程）

- [ ] **B.1 Agent ORM + Repository** — 建 agents 表和 AgentRepository
- [ ] **B.2 Workflow ORM + Repository** — 建 workflows/workflow_nodes/workflow_edges 表
- [ ] **B.3 运行记录表** — 建 agent_runs / workflow_runs / workflow_step_runs
- [ ] **B.4 Alembic migration** — 不再只依赖 init.sql
- [ ] **B.5 camelCase 统一** — 后端响应字段统一 camelCase

## 最近验证记录

| 项目 | 结果 |
| :--- | :--- |
| 前端 `pnpm build` | 通过 |
| FastAPI app 导入 | 通过 |
| Dify 分层架构重构（Session Factory + Repository + Service） | 通过 |
| 模型配置 DB 读写 | 通过，数据已持久化到 PostgreSQL |
| 模型连接测试 | 通过 |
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
