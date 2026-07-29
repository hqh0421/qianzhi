# 参考项目调研索引

创建时间：2026-06-10
更新时间：2026-07-16（完成文档性质校准；原调研内容按历史快照保留）

> 本文是参考项目研究记录，不是千智实现清单。参考仓库可能已随时间变化；千智当前事实以[代码事实基线](../CODE_SYNC_BASELINE.md)和 `doc/tech/` 为准。

## 本地路径

| 项目 | GitHub | 本地路径 | 拉取方式 |
| --- | --- | --- | --- |
| Sim | https://github.com/simstudioai/sim | `reference-projects/sim` | `git clone --depth 1`，代理 `http://127.0.0.1:12334` |
| Dify | https://github.com/langgenius/dify | `reference-projects/dify` | `git clone --depth 1`，代理 `http://127.0.0.1:12334` |
| Pi | https://github.com/earendil-works/pi | `reference-projects/pi` | `git clone --depth 1`，代理 `http://127.0.0.1:7892` |
| scrapy-playwright | https://github.com/scrapy-plugins/scrapy-playwright | `reference-projects/scrapy-playwright` | `git clone --depth 1`；动态页面抓取、Playwright 生命周期与请求路由参考 |
| Crawl4AI | https://github.com/unclecode/crawl4ai | `reference-projects/crawl4ai` | `git clone --depth 1`；SPA 网络请求发现、控制台诊断与浏览器采集参考 |

动态站点关键词检索的落地结论：遵循 scrapy-playwright 与 Crawl4AI 的“浏览器按需启用、网络事件结构化”原则，
但在页面公开暴露搜索配置时进一步前移到纯 HTTP。`web_site_search` 从启动状态发现搜索页和 JSON API，
仅在没有公开适配器或必须读取 DOM 时才进入 Playwright 链路。

## 初步技术栈观察

### Sim

- 仓库形态：TypeScript monorepo。
- 包管理：Bun，根 `package.json` 声明 `packageManager: bun@1.3.13`。
- 构建编排：Turborepo。
- 主要目录：`apps/`、`packages/`、`docker/`、`helm/`。
- 前端信号：根依赖覆盖中包含 React 19、Next 16。
- 工程质量：Biome、Husky、lint-staged，并有多类契约同步和边界检查脚本。
- 适合作为参考的方向：轻量 AI workflow 产品、现代前端工程、Bun + Turbo monorepo、实时服务拆分、Kubernetes/Helm 部署结构。

### n8n

- 仓库形态：大型 TypeScript monorepo。
- 包管理：pnpm，根 `package.json` 声明 `packageManager: pnpm@10.32.1`。
- 运行要求：Node >= 22.22。
- 构建编排：Turborepo。
- 主要目录：`packages/`、`docker/`、`assets/`、`security/`。
- 开发脚本：明显区分前端、后端、AI、E2E、Docker build、worker、webhook 等工作流。
- 工程质量：Biome、ESLint、Jest、Vitest、Playwright、Lefthook，测试和发布链路很完整。
- 适合作为参考的方向：成熟自动化平台架构、节点/插件生态、工作流编辑器体验、企业级工程治理、CLI + worker + webhook 运行模型。

### Dify

- 仓库形态：Python API + Web 前端 + SDK/CLI 的复合仓库。
- 前端包管理：pnpm，根 `package.json` 声明 `packageManager: pnpm@11.5.2`。
- 运行要求：Node ^22.22.1。
- 后端信号：`api/pyproject.toml`，说明后端主要在 `api/` 下。
- 主要目录：`api/`、`web/`、`sdks/`、`cli/`、`docker/`、`docs/`、`e2e/`。
- 前端工具：Vite / vite-plus，ESLint。
- 适合作为参考的方向：LLM 应用平台、应用编排、数据集/知识库/RAG、模型供应商抽象、Python 后端与前端分离、Docker 化部署。

### Pi

- 仓库形态：TypeScript monorepo，专注于 AI 代理开发。
- 包管理：npm，使用 lockfile 确保依赖安全，直接外部依赖都被固定到精确版本。
- 运行要求：支持 Node 和 Bun 两种运行时，有独立的二进制构建。
- 核心包：
  - `@earendil-works/pi-ai`：统一的多供应商 LLM API（OpenAI、Anthropic、Google 等）
  - `@earendil-works/pi-agent-core`：带工具调用和状态管理的代理运行时
  - `@earendil-works/pi-coding-agent`：交互式编码代理 CLI
  - `@earendil-works/pi-tui`：带差异渲染的终端 UI 库
- 主要目录：`packages/`（核心包）、`.pi/`（内置扩展和技能）。
- 工程质量：Biome 用于代码规范，完整的测试套件，供应链安全加固（依赖固定、生命周期脚本审查等）。
- 适合作为参考的方向：
  - AI 代理运行时架构
  - 多模型供应商统一 API 封装
  - 交互式 CLI 工具设计
  - 会话持久化与压缩
  - 扩展生态系统（技能、扩展）
  - 供应链安全实践

## Dify 后端架构深度调研（2026-06-11）

### 整体架构

Dify 后端是 **Python Flask 应用**，参考价值极高（千智选择 FastAPI 替代 Flask，但架构模式照搬）。

### 关键技术栈

| 组件 | Dify 选择 | 千智选择 |
| :--- | :--- | :--- |
| Web 框架 | Flask + Gunicorn + gevent | FastAPI + Uvicorn |
| ORM | SQLAlchemy | SQLAlchemy 2.0 |
| 迁移 | Alembic | Alembic |
| 异步任务 | Celery + Redis | Celery + Redis |
| 数据库 | PostgreSQL | PostgreSQL |
| 缓存 | Redis | Redis |
| 包管理 | uv | uv |
| 容器化 | Docker Compose | Docker Compose |

### DDD 分层架构

```text
api/
├── controllers/        # 控制器层：解析请求、调用服务、返回响应
│   ├── console/        # 管理后台 API
│   ├── service_api/    # 服务 API
│   ├── web/            # 用户端 API
│   └── openapi/        # 开放 API
├── services/           # 服务层：编排业务逻辑
│   ├── app_service.py
│   ├── workflow_service.py
│   └── ...
├── core/               # 核心域：纯业务逻辑
│   ├── agent/          # Agent 执行引擎
│   ├── workflow/       # 工作流引擎
│   ├── tools/          # 工具调用框架
│   ├── rag/            # RAG 管线
│   └── model/          # 模型 Provider 抽象
├── models/             # SQLAlchemy ORM 模型
├── fields/             # 序列化字段定义
├── libs/               # 工具库（加密、SMTP、OAuth 等）
├── extensions/         # Flask 扩展初始化
├── migrations/         # Alembic 迁移
└── tasks/              # Celery 异步任务
```

### 千智借鉴点

1. **controller → service → core 分层**：API 层不含业务逻辑，服务层编排流程，核心域做纯计算。
2. **SQLAlchemy 模式**：模型继承公共基类，用 context manager 管理 session，按 tenant_id 隔离查询。
3. **Pydantic 做 DTO**：请求/响应用 Pydantic v2 模型校验，禁止 extra 字段。
4. **Celery 任务分离**：耗时操作（模型调用、工作流执行、文档索引）放 Celery worker 异步处理。
5. **加密存储**：API Key 通过 `libs/encryption.py` 加密后存储，不明文保存。
6. **审计日志**：全链路调用记录，模型调用有 token 和成本追踪。
7. **Docker 多服务**：nginx + api + worker + db + redis 独立容器，docker-compose.yaml 统一编排。

### 千智不照搬的点

1. **Flask → FastAPI**：千智选 FastAPI，原生 async 支持更好。
2. **完整插件系统**：Dify 的 plugin daemon 太复杂，千智 MVP 不需要。
3. **Python + Node 双后端**：Dify 后端 Python，前端 Next.js 分开部署。千智也是这个模式，但不引入 SDK 层。
4. **gevent 补丁**：Flask 需要 gevent 补丁才能异步，FastAPI 不需要。
5. **企业级 RAG 管线**：Dify 的 RAG 包含完整的切片、向量化、召回、重排链路，千智 MVP 先用简化版。

### Dify Session Factory 模式落地（2026-06-11）

已将 Dify 的数据库操作模式适配到千智的 async FastAPI 栈：

| Dify 原版 | 千智适配 |
| :--- | :--- |
| `session_factory.py`（同步 `sessionmaker`） | `app/db/session_factory.py`（异步 `async_sessionmaker`） |
| `session_factory.create_session()` → 同步 `Session` | `session_factory.create_session()` → 异步 `AsyncSession` |
| `with session_factory.create_session() as session:` | `session = session_factory.create_session()` + `try/commit/rollback/close` |
| `repositories/` 封装查询 | `app/repositories/model_repository.py` |
| Service 接收 `session: Session` 参数 | Service 接收 `session: AsyncSession` 参数 |
| Controller 用 `@with_session` 装饰器 | Controller 手动管理 session 生命周期（async 无法用同步装饰器） |

落地文件：
- `app/db/__init__.py` + `app/db/session_factory.py` — Session 工厂单例
- `app/repositories/__init__.py` + `app/repositories/model_repository.py` — ModelConfig 仓储
- `app/services/model_service.py` — 重构为 `ModelConfigService(session)` 类
- `app/api/v1/model.py` — 薄 Controller，统一 session 生命周期
- `app/api/v1/agent.py` + `app/api/v1/workflow.py` — 同步更新为新模式
- `app/main.py` — lifespan 中 `session_factory.configure()`

## 后续重点调研维度

1. 产品定位与信息架构
   - 三者分别如何组织工作流、应用、节点、模型、数据源、运行记录。
   - 新用户首次进入时的主要路径：模板、空白创建、导入、引导任务。

2. 技术栈选择
   - 前端框架、状态管理、工作流画布、组件系统、样式方案。
   - 后端语言与框架、任务调度、队列、实时通信、插件机制。
   - 数据库、缓存、对象存储、向量库、搜索、可观测性。

3. 工作流/节点系统
   - 节点定义格式、参数 schema、执行上下文、错误处理。
   - 可视化编辑器的数据模型、版本管理、导入导出。
   - 插件/集成扩展方式。

4. AI 能力抽象
   - 模型供应商适配层。
   - Agent、工具调用、RAG、知识库、评测、日志追踪。
   - 多租户、配额、凭据管理、安全边界。

5. 工程与部署
   - monorepo 边界、包依赖规则、测试策略、CI/CD。
   - Docker Compose、Helm、环境变量设计、迁移脚本。
   - 开发者体验：本地启动、mock、seed data、调试工具。

6. UI 风格与交互
   - 画布编辑器密度、节点样式、侧边栏结构、属性面板。
   - 空状态、模板库、运行日志、调试面板、错误反馈。
   - 面向开发者还是业务用户的视觉语言差异。
