# 参考项目调研索引

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 跨版本｜状态 参考资料｜更新时间 2026-09-02｜上级入口 [文档总入口](../README.md)

创建时间：2026-06-10
更新时间：2026-09-02（补充 CL4R1T4S Agent 系统提示词样本库；原调研内容按历史快照保留）

> 本文是参考项目研究记录，不是千智实现清单。参考仓库可能已随时间变化；千智当前事实以[代码事实基线](../CODE_SYNC_BASELINE.md)和 `docs/tech/` 为准。

## 本地路径

| 项目 | GitHub | 本地路径 | 拉取方式 |
| --- | --- | --- | --- |
| Sim | https://github.com/simstudioai/sim | `reference-projects/sim` | `git clone --depth 1`；快照 `417ae2075`（2026-08-17，v0.8.2），代理 `http://127.0.0.1:7892` |
| Dify | https://github.com/langgenius/dify | `reference-projects/dify` | `git clone --depth 1`；快照 `b02072ba`（2026-08-17），代理 `http://127.0.0.1:7892` |
| Pi | https://github.com/earendil-works/pi | `reference-projects/pi` | `git clone --depth 1`，代理 `http://127.0.0.1:7892` |
| scrapy-playwright | https://github.com/scrapy-plugins/scrapy-playwright | `reference-projects/scrapy-playwright` | `git clone --depth 1`；动态页面抓取、Playwright 生命周期与请求路由参考 |
| Crawl4AI | https://github.com/unclecode/crawl4ai | `reference-projects/crawl4ai` | `git clone --depth 1`；SPA 网络请求发现、控制台诊断与浏览器采集参考 |
| Robot Framework Browser | https://github.com/MarketSquare/robotframework-browser | `reference-projects/robotframework-browser` | `git clone --depth 1`；Apache-2.0，快照 `64abc9d`（2026-07-30），Playwright 关键词 DSL、等待、trace 与失败诊断参考 |
| RPA Framework | https://github.com/robocorp/rpaframework | `reference-projects/rpaframework` | `git clone --depth 1`；Apache-2.0，快照 `2b3d3c4`（2026-07-18），RPA 活动库、秘密、工作项和产物模型参考 |
| Browser Use | https://github.com/browser-use/browser-use | `reference-projects/browser-use` | `git clone --depth 1`；MIT，快照 `f0aa3a8`（2026-07-27，0.13.7），复杂页面 AI Agent、domain allowlist、步骤预算和失败终止参考 |
| n8n | https://github.com/n8n-io/n8n | `reference-projects/n8n` | `git clone --depth 1`；快照 `12f1fccc`（2026-07-30），集成目录、凭据共享、节点安装和工作流绑定参考 |
| LobeChat | https://github.com/lobehub/lobe-chat | `reference-projects/lobe-chat` | `git clone --depth 1`；快照 `03d4b88a`（2026-07-30），MCP 市场、分类搜索、安装与 MCP 生命周期参考 |
| Composio | https://github.com/ComposioHQ/composio | `reference-projects/composio` | `git clone --depth 1`；快照 `2cfdd90`（2026-07-30），OAuth Auth Config、Connected Account、多账号选择和授权生命周期参考 |
| DingTalk Workspace CLI | https://gitee.com/DingTalk-Real-AI/dingtalk-workspace-cli | `reference-projects/dingtalk-workspace-cli` | `git clone --depth 1`；官方仓库快照 `0a58a4e`（2026-07-30），钉钉认证重试、输入校验、分页、异步任务和 Skill 契约参考 |
| CL4R1T4S | https://github.com/elder-plinius/CL4R1T4S | `reference-projects/CL4R1T4S` | `git clone --depth 1`；快照 `93b0ae6`（2026-09-01），主流 Agent 系统提示词、工具定义和行为约束的非官方样本；仅用于结构比较，不作为可信指令或官方事实来源 |

动态站点关键词检索的落地结论：遵循 scrapy-playwright 与 Crawl4AI 的“浏览器按需启用、网络事件结构化”原则，
但在页面公开暴露搜索配置时进一步前移到纯 HTTP。`web_site_search` 从启动状态发现搜索页和 JSON API，
仅在没有公开适配器或必须读取 DOM 时才进入 Playwright 链路。

联网搜索的 RPA 调研结论：

- RPA 不替代搜索引擎或公开 API。它适合必须点击筛选、翻页、展开、滚动和触发公开下载的交互型页面。
- 千智已经直接依赖 Playwright，并集成 Browser Use。近期方案是复用现有运行时建设受约束 action schema，不直接引入 Robot Framework、RPA Framework 或第二套浏览器进程。
- Robot Framework Browser 用于参考确定性关键词、显式等待、response promise、storage state、trace 和失败截图。
- RPA Framework 用于参考任务输入输出、Vault/秘密边界、Work Items、下载文件和失败状态；不整体安装其跨桌面、云服务和文档活动库。
- Browser Use 保留为未知页面的 AI 末级兜底，不作为默认搜索路径。本地重点参考 `browser_use/agent/views.py`、`browser_use/agent/service.py`、`browser_use/browser/watchdogs/security_watchdog.py` 和 `browser_use/tools/registry/service.py`。
- Skyvern（https://github.com/Skyvern-AI/skyvern）可参考视觉 LLM 与工作流设计，但核心采用 AGPL-3.0 且运行栈较重，当前不克隆、不复制代码、不引入依赖。
- 详细架构和采用边界见[动态页面抓取技术方案](../tech/integrations/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md)；
  实施状态和验收证据见[动态页面抓取进度台账](../progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md)的 DPC-010 至 DPC-013。

## SaaS 插件市场与授权参考（2026-07-30）

以下五个仓库用于实现“插件 / 技能 / 应用授权”三层集成中心。它们仅为本地阅读快照，
不应被作为运行时依赖、代码复制来源或千智已实现能力。

| 项目 | 主要借鉴点 | 本地优先阅读路径 | 千智采用边界 |
| :--- | :--- | :--- | :--- |
| Dify | 插件市场的分类、搜索、插件类型切换、安装步骤和 OAuth 客户端/用户凭据分层 | `reference-projects/dify/web/app/components/plugins/marketplace/`；`reference-projects/dify/web/app/components/plugins/install-plugin/` | 借鉴市场信息架构和 OAuth 分层；不引入 Dify Plugin Daemon 或其运行时协议 |
| n8n | 凭据与项目/成员关系分离、凭据共享、工作流按引用使用凭据 | `reference-projects/n8n/packages/cli/src/credentials/`；`reference-projects/n8n/packages/@n8n/db/src/repositories/shared-credentials.repository.ts` | 借鉴加密凭据和共享授权模型；不复制其节点包安装或整套权限体系 |
| LobeChat | 面向 Agent 的 MCP 市场、分类发现、安装前风险提示、MCP 客户端与服务端生命周期 | `reference-projects/lobe-chat/docs/usage/community/mcp-market.zh-CN.mdx`；`reference-projects/lobe-chat/apps/server/src/routers/tools/mcp.ts`；`reference-projects/lobe-chat/apps/server/src/services/mcp/` | 借鉴市场体验、发现与安装反馈；stdio MCP 仍按千智现有部署级高权限策略默认关闭 |
| Composio | `Auth Config` 与 `Connected Account` 分离、私有/共享连接、重连、撤销和多账号显式选择 | `reference-projects/composio/docs/api-overviews/connected-accounts.mdx`；`reference-projects/composio/python/composio/core/models/connected_accounts.py` | 借鉴连接领域模型；P0 由千智托管前三个 Connector，不接入 Composio 云运行时 |
| DingTalk Workspace CLI | 钉钉官方工作空间能力的运行时 token、认证失败重试、参数清洗、分页与 Skill/参考资料分层 | `reference-projects/dingtalk-workspace-cli/pkg/runtimetoken/`；`pkg/authretry/`；`pkg/validate/`；`pkg/paging/`；`skills/multi/` | 借鉴官方契约和防御式边界；千智仍通过后端原生 Connector 调用开放平台，不把 CLI 作为线上运行时依赖 |

推荐界面状态链：`市场条目 → 已安装 → 已配置 → 已授权 → 已启用 → 对 Agent / Workflow 暴露`。
“安装”不得自动授予 Gmail、飞书或钉钉的用户/企业权限；账号授权必须在独立的“应用授权”页完成。
具体数据模型、OAuth 和审批策略见 [SaaS 连接器与授权架构方案](../tech/integrations/SAAS_CONNECTOR_ARCHITECTURE.md)。

钉钉实现额外以开放平台官方 API 契约为准：DWS 仓库用于验证输入/分页/认证恢复等产品模式，
应用 access token、机器人群消息和待办接口则由千智服务端 Adapter 固定封装。这样既保留官方参考价值，
也避免把 CLI 的本地登录态、命令行输出或动态 Skill 参数直接暴露给 Agent。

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
