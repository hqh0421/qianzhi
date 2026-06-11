# 千智项目进度台账

更新时间：2026-06-11

## 当前阶段

项目已经从 Next.js 全栈 MVP 验证，进入“前后端分离 + FastAPI 后端重构”阶段。

当前开发基线：

```text
前端：Next.js + React + TypeScript，继续沿用现有工作台 UI
后端：Python + FastAPI，承接后续全部业务 API
数据：PostgreSQL + SQLAlchemy + Alembic，逐步替换本地 JSON / 内存存储
任务：Redis + Celery，后续承接模型调用和工作流异步执行
部署：Docker Compose，规划 nginx / web / api / worker / db / redis
```

## 已完成

| 类别 | 内容 | 关键文件 |
| :--- | :--- | :--- |
| 前端工作台 | 类 Sim 的中文企业工作台，包含左侧导航、工作流画布、右侧助手、节点库、日志面板 | `apps/web/app/page.tsx`, `apps/web/app/page.css` |
| 模型配置页 | 已统一为当前工作台风格，支持模型服务商、接口地址、模型名、访问密钥、测试连接、保存配置 | `apps/web/app/settings/models/page.tsx`, `apps/web/app/settings/models/page.css` |
| 前端 API 切换 | 首页和模型配置页主要请求已切到 `/api/v1/*` | `apps/web/app/page.tsx`, `apps/web/app/settings/models/page.tsx` |
| Next 代理 | 开发环境通过 rewrites 将 `/api/v1/*` 转发到 FastAPI | `apps/web/next.config.ts` |
| FastAPI 骨架 | 已建立 `api / services / core / models / schemas / libs / tasks` 分层 | `backend/app/*` |
| 模型 Provider 抽象 | 已有 Mock Provider 和 OpenAI-compatible Provider | `backend/app/core/model/*` |
| 模型配置后端 | FastAPI 已提供读取、保存、测试连接接口；支持数据库优先、文件兜底思路 | `backend/app/api/v1/model.py`, `backend/app/services/model_service.py` |
| **Dify 分层架构重构** | **已完成 Session Factory + Repository + Service 注入 + Controller 薄路由的 Dify 风格分层** | `backend/app/db/`, `backend/app/repositories/`, `backend/app/services/model_service.py`, `backend/app/api/v1/model.py` |
| Agent 后端原型 | FastAPI 已提供 Agent 列表和运行接口；当前 Agent 定义仍是静态配置 | `backend/app/api/v1/agent.py`, `backend/app/services/agent_service.py` |
| 工作流后端原型 | FastAPI 已提供工作流列表、自然语言生成、运行接口；当前工作流仍是内存存储 | `backend/app/api/v1/workflow.py`, `backend/app/services/workflow_service.py` |
| 数据库初始化脚本 | 已规划核心表：模型配置、Agent、工作流、节点、边、运行记录 | `backend/sql/init.sql` |
| Docker 基础设施 | 已规划 nginx、web、api、worker、PostgreSQL、Redis 六服务 | `docker/docker-compose.yaml`, `docker/nginx/nginx.conf` |
| 本地启动脚本 | 已新增本地开发启动/停止脚本 | `dev.ps1`, `dev-stop.ps1` |

## 当前已发现问题

| 优先级 | 问题 | 说明 | 建议处理 |
| :--- | :--- | :--- | :--- |
| P0 | Workflow 仍是内存存储 | FastAPI 重启后工作流丢失 | 按 Dify 模式建 Repository 迁移到 PostgreSQL |
| P0 | Agent 仍是静态定义 | 不支持后台配置、版本管理和模板市场 | 建立 `agents` 表和 seed 数据 |
| P0 | 字段命名未完全对齐 | 前端期望 `durationMs`，后端 workflow 当前返回 `duration_ms` | API 响应统一 camelCase |
| P1 | Docker web 服务路径可能不完整 | compose 中 web 挂载 `apps/web`，但 pnpm workspace 锁文件在根目录 | Docker 联调时调整构建上下文或挂载根目录 |
| P1 | Celery worker 还未真正接任务 | `tasks` 目录仍是空壳 | 先完成同步 API，再接异步任务 |

## 下一步：补充细节与优化细节

### P0：后端联调与数据持久化

- [x] 修复 FastAPI 启动错误（`WorkflowListResponse` 导入）。
- [x] Session Factory + Repository + Service 分层重构（对标 Dify）。
- [x] 数据库 session 生命周期管理（commit / rollback / close）。
- [x] 前端 `/api/v1/model/config` 读写联调通过。
- [ ] 为 `agents`、`workflows`、`agent_runs`、`workflow_runs` 建 SQLAlchemy models + Repository。
- [ ] 建 Alembic migration，不再只依赖 `init.sql`。
- [ ] 将工作流从内存 `_workflows` 迁移到 PostgreSQL（建 `WorkflowRepository`）。
- [ ] 将 Agent 静态定义迁移为 seed 数据。

### P0：工作流运行细节

- [ ] 定义节点配置 schema。
- [ ] 保存每次运行的 step 输入、输出、耗时、状态、错误。
- [ ] 当前先保持顺序执行，后续再升级 DAG。
- [ ] 运行失败时返回结构化错误，不让前端只收到 500。
- [ ] 右侧配置面板开始承接节点配置展示。

### P1：体验优化细节

- [ ] 模型配置页保存后刷新状态摘要。
- [ ] 工作流为空时从后端 seed 默认工作流。
- [ ] 前端运行日志展示真实后端 step 结果。
- [ ] 增加 API loading、empty、error 状态。
- [ ] 保留当前中文企业化风格，避免功能页风格漂移。

## 最近验证记录

| 项目 | 结果 |
| :--- | :--- |
| 前端 `pnpm build` | 通过 |
| FastAPI app 导入 | 通过 |
| Dify 分层架构重构（Session Factory + Repository + Service） | 通过，所有模块导入正常 |
| 模型配置 DB 读写 | 通过，数据已持久化到 PostgreSQL |
| 前端 `/settings/models` 页面 | 已统一工作台风格 |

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
- 文档和代码注释统一 UTF-8 中文，避免乱码继续扩散。
