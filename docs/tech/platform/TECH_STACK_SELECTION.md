# 千智技术选型与当前架构

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

版本：v0.6
日期：2026-07-16
阶段：FastAPI、Next.js 与 PostgreSQL/PgVector 主链已落地，当前进入工作区隔离、Agent、工作流和 RAG 生产化收口

> 本文记录技术选型及其理由；当前模块和实现边界以 [代码事实基线](../../CODE_SYNC_BASELINE.md) 与 [后端架构](backend-architecture.md) 为准。

## 1. 总体结论

千智当前采用：

```text
前端：TypeScript + Next.js + React
后端：Python + FastAPI
数据库：PostgreSQL
ORM：SQLAlchemy 2.0
迁移：Alembic
缓存/队列：Redis + Celery
模型接入：OpenAI-compatible Provider 抽象，DeepSeek 优先，Mock 兜底
部署：Docker Compose + Nginx
```

前端继续沿用现有中文企业工作台，不做大重构；后端从 Next.js Route Handlers 迁移到独立 FastAPI 服务。

### 前端核心依赖（截至 2026-06-26）

| 依赖 | 版本 | 用途 |
| :--- | :--- | :--- |
| Next.js | 15 | 框架 |
| React | 19 | UI |
| React Flow | 11 | 画布引擎 |
| Zustand | 5 | 状态管理 |
| **elkjs** | **0.11** | **画布自动布局（ELK layered 算法，对齐 Dify）** |
| web-worker | 1.5 | elkjs 依赖 |

## 2. 架构图

```text
Browser
  -> Next.js Web (frontend, port 3000)
  -> fetch('/api/v1/*')
  -> Next.js rewrites
  -> FastAPI API (backend/app, port 8000)
  -> services
  -> core model / workflow / agent logic
  -> SQLAlchemy models
  -> PostgreSQL / Redis
```

生产环境目标：

```text
Nginx
  /      -> web:3000
  /api/  -> api:8000

api     -> PostgreSQL + Redis
worker  -> Redis broker + PostgreSQL
```

## 3. 目录职责

| 路径 | 职责 |
| :--- | :--- |
| `frontend/` | Next.js 前端，包含工作台、模型配置页、旧备份 API |
| `backend/app/main.py` | FastAPI 应用入口，lifespan 中初始化 Session Factory |
| `backend/app/db/` | **Session Factory 单例**（对标 Dify `core/db/session_factory.py`），启动时 configure 一次 |
| `backend/app/api/v1/` | API 控制层（Controller），薄路由 + 统一 session 生命周期管理 |
| `backend/app/repositories/` | **数据访问层**（对标 Dify Repository 模式），封装 ORM 查询 |
| `backend/app/services/` | 业务编排层，接收 session 参数，不含 session 管理 |
| `backend/app/core/` | 核心能力层，当前已有模型 Provider 抽象 |
| `backend/app/models/` | SQLAlchemy ORM 模型 |
| `backend/app/schemas/` | Pydantic 请求/响应 DTO |
| `backend/app/libs/` | 日志、数据库兼容层（已迁移到 `db/`） |
| `backend/app/tasks/` | Celery 任务，当前待补 |
| `backend/sql/init.sql` | 当前数据库初始化脚本，后续应迁移到 Alembic |
| `docker/` | Docker Compose 和 Nginx 配置 |

## 4. 前端设计约束

前端保持当前风格：

- 中文企业工作台。
- 左侧导航 + 中间工作区 + 右侧助手/配置面板。
- 蓝绿主色，浅色背景，紧凑卡片。
- 模型配置页、工作流页、智能体页必须保持一致视觉语言。
- 前端 API 调用统一走 `/api/v1/*`。

当前仍保留旧 Next Route Handlers，但只作为备份，不作为新功能扩展入口。

## 5. 后端分层规则（对标 Dify 架构）

### Session Factory 层

位置：`backend/app/db/session_factory.py`

职责：

- 提供全局异步 Session 工厂单例（`session_factory`）。
- 启动时在 `main.py` lifespan 中调用 `session_factory.configure()` 一次。
- 任何模块通过 `session_factory.create_session()` 获取新 session。
- 调用方负责 commit / rollback / close。

对标 Dify：`core/db/session_factory.py` 的 `SessionFactory` 单例。

### Controller 层（API 层）

位置：`backend/app/api/v1`

职责：

- 定义薄路由。
- 调用 `session_factory.create_session()` 创建 session。
- 实例化 Service（注入 session）。
- 统一管理 session 生命周期：`try → commit → except rollback → finally close`。
- 返回前端需要的响应结构。
- 文件回退等基础设施逻辑可留在 Controller 层。

不应包含业务逻辑、ORM 查询、模型调用细节。

### Repository 层

位置：`backend/app/repositories`

职责：

- 封装所有 ORM 查询操作（CRUD）。
- 接收 `AsyncSession` 参数，不含 session 管理。
- 每个领域一个 Repository（如 `ModelConfigRepository`）。

对标 Dify：`repositories/` 层 + `DifyAPIRepositoryFactory`。

### Service 层

位置：`backend/app/services`

职责：

- 接收 `AsyncSession` 参数，通过 Repository 操作数据。
- 编排业务流程（判断新建/更新、调用 Provider 等）。
- 处理业务错误和降级逻辑。
- 不直接管理 session 生命周期（commit/rollback 由 Controller 负责）。

对标 Dify：Service 层接收 session 参数，不含 session 管理。

### Core 层

位置：`backend/app/core`

职责：

- 模型 Provider 抽象。
- 后续工作流执行器。
- 后续工具调用、知识库检索、节点运行逻辑。

Core 层尽量不依赖 FastAPI，便于测试和复用。

### Model / Schema 层

位置：

- `backend/app/models`
- `backend/app/schemas`

规则：

- ORM 用 SQLAlchemy。
- API DTO 用 Pydantic。
- 对前端响应优先统一 camelCase。
- 数据库字段可以保持 snake_case。

### 调用链路（以模型配置为例）

```text
Controller (api/v1/model.py)
  session = session_factory.create_session()
  service = ModelConfigService(session)        ← session 注入
    repo = ModelConfigRepository(session)      ← session 向下传递
      ORM 查询 / 创建 / 更新
  session.commit()                             ← Controller 统一提交
  session.close()
```

## 6. 当前 API 规划

```text
GET  /health

GET  /api/v1/model/config
POST /api/v1/model/config
POST /api/v1/model/providers/test

GET  /api/v1/agents
GET  /api/v1/agents/{agent_id}
POST /api/v1/agents/{agent_id}/run

GET  /api/v1/workflows
GET  /api/v1/workflows/{workflow_id}
POST /api/v1/workflows/generate
POST /api/v1/workflows/run

GET  /api/v1/runs
GET  /api/v1/runs/{run_id}
```

## 7. 数据库规划

P0 表：

| 表 | 说明 |
| :--- | :--- |
| `model_configs` | 模型配置 |
| `agents` | Agent 定义 |
| `agent_runs` | Agent 运行记录 |
| `workflows` | 工作流定义 |
| `workflow_nodes` | 工作流节点 |
| `workflow_edges` | 工作流边 |
| `workflow_runs` | 工作流运行记录 |
| `workflow_step_runs` | 工作流步骤运行记录 |

当前状态：

- `init.sql` 已有主要建表规划。
- SQLAlchemy ORM 目前只实现了 `ModelConfig`。
- 需要补齐其余 ORM 和 Alembic migration。

## 8. 模型 Provider 策略

当前抽象：

```python
class ModelProvider(Protocol):
    async def chat_completion(...) -> ModelResponse:
        ...
```

已实现：

- `MockProvider`
- `OpenAICompatibleProvider`

使用策略：

- 本地开发可使用 Mock。
- 真实调用优先 DeepSeek。
- 兼容接口可接 OpenAI、硅基流动、火山方舟等服务。
- 业务代码不得直接绑定某个模型 SDK。

## 9. 工作流策略

当前阶段：

- 支持自然语言生成工作流。
- 节点配置采用 catalog/subBlocks schema，后端以 Registry 和独立 Handler 执行。
- 画布已具备节点拖拽、缩放、全屏、手动连线、连线选中与删除。
- 支持工作流列表空白画布初始化、新建、复制、重命名和删除。
- 画布节点、连线、配置已通过 `PUT /api/v1/workflows/{id}/state` 保存到 PostgreSQL。
- 支持 DAG 执行、条件分支、循环/迭代基础能力、单节点调试和运行记录。
- 生成和编辑经过 schema/DAG/lint 门禁、dry-run 预览确认与 checkpoint 保护。
- 节点必须按真实、受限或 stub 分级，目录存在不代表生产可用。

下一步：

- 收口显式 stub 和受限节点，补齐节点契约测试。
- 增强异步调度、取消、重试、超时、补偿和跨实例恢复。
- 继续统一前端 schema、Copilot catalog 与后端 handler 的一致性门禁。
- 完善凭据选择、工具审批和运行审计。

## 10. 本地开发方式

推荐脚本：

```powershell
.\scripts\dev.ps1
```

脚本目标：

1. 启动 Docker 中的 PostgreSQL 和 Redis。
2. 启动 FastAPI 后端：`http://localhost:8000`。
3. 启动 Next.js 前端：`http://localhost:3000`。

停止：

```powershell
.\scripts\dev-stop.ps1
```

注意：

- 开发启动仍保留表存在性和兼容检查；生产结构发布必须执行 Alembic migration。
- Docker Compose 全服务模式还需要进一步验证。

## 11. 当前最高优先级

1. 完成工作区隔离、迁移执行和 IDOR 回归矩阵。
2. 收口 Agent 附件解析缓存、长文档检索与引用定位。
3. 收口工作流 stub、异步调度、取消/重试/补偿和恢复。
4. 完善 Agent trace、评测、预算和工具审批。
5. 完善插件统一凭据、MCP 协议能力与供应链治理。
