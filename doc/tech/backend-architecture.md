# 千智后端架构

最后校准：2026-08-17
事实范围：`backend/app/`、`backend/runtimes/`、`backend/migrations/`、`backend/tests/`
跨模块摘要：[代码事实基线](../CODE_SYNC_BASELINE.md)

## 1. 架构结论

千智后端是以 FastAPI 为入口、PostgreSQL 为主存储、Redis/Celery 承接后台任务、MinIO 保存原始文件的异步服务。业务资源统一以工作区为隔离边界；Agent、工作流、知识库、文件、模型配置与插件能力均通过服务层和运行时组件协作，而不是由单一大服务处理。

```text
Browser / Next.js
  ├─ JSON API ───────────────→ FastAPI API routers
  └─ direct SSE ─────────────→ Agent / Workflow stream endpoints
                                    │
                ┌───────────────────┼───────────────────┐
                ▼                   ▼                   ▼
          Identity/Workspace   AgentRuntime        WorkflowExecutor
                │             / Conversations       / NodeRegistry
                │                   │                   │
                ├──────────── Knowledge/RAG ────────────┤
                ├──────────── Workspace Files ──────────┤
                └──────────── Models/Tools/MCP/Skills/Integrations ─┘
                                    │
                   PostgreSQL + PgVector / Redis / MinIO
```

## 2. 技术栈

| 层 | 当前实现 |
| :--- | :--- |
| API | FastAPI、Pydantic v2、异步路由 |
| ORM / 迁移 | SQLAlchemy 2.0 async、Alembic |
| 数据库 | PostgreSQL、PgVector |
| 缓存与任务 | Redis、Celery |
| 对象存储 | MinIO（S3 兼容） |
| 模型协议 | OpenAI-compatible Provider |
| 日志 | Python logging 封装、控制台与轮转文件 |
| 开发环境 | `uv` 管理的 Python 3.12 |

开发启动仍保留 ORM 表存在性检查和少量兼容逻辑；生产数据库结构以 Alembic 迁移为准，不能用启动期补表替代迁移发布。

## 3. 代码分层

```text
backend/app/
├─ main.py                  # 应用创建、中间件、路由注册、生命周期
├─ api/v1/                  # HTTP/SSE 边界、鉴权依赖、请求响应转换
├─ schemas/                 # API 与服务输入输出模型
├─ services/                # 业务编排、事务边界、Agent chat handlers
├─ core/
│  ├─ agent/                # AgentRuntime、工具、子智能体与动态注册
│  ├─ nodes/                # 节点目录、Registry、Handlers
│  ├─ rag/                  # 解析、分段、索引、检索、重排
│  └─ file_system/          # MinIO 文件操作与 Agent 文件工具
├─ repositories/            # 持久化查询与写入封装
├─ models/                  # SQLAlchemy ORM
├─ tasks/                   # Celery 后台任务
├─ db/                      # Engine、Session、启动兼容检查
├─ libs/                    # 日志等基础封装
└─ utils/                   # 通用辅助逻辑
```

依赖方向以 `api → service/runtime → repository/model/infrastructure` 为主。运行时组件可以组合服务和仓储，但 API 层不应复制权限、事务或执行器逻辑。

独立部署的后端运行时不放入 `backend/app/`，统一位于：

```text
backend/runtimes/
└─ skill_runner/
   ├─ qianzhi_skill_runner/ # 内网 API、执行器与协议模型
   ├─ tests/                # 运行时独立回归测试
   ├─ examples/             # 可安装 Skill 示例
   ├─ pyproject.toml        # 独立 Python 依赖
   └─ Dockerfile            # 非 root 独立镜像
```

`skill_runner` 与主 API 通过内网 HTTP 协议通信。主 API 负责工作区鉴权、Skill 包的 MinIO 读取和产物持久化；runner 不应直接导入 `backend/app`，也不应进入主 API 镜像。

## 4. API 域

应用当前注册以下核心域：

| 路由文件 | 主要职责 |
| :--- | :--- |
| `identity.py` | 注册、登录、会话、密码、工作区、成员、邀请、能力、审计、审计导出 |
| `model.py` | 工作区模型目录、默认模型、连接测试和 BYOK |
| `agent.py` | Agent 普通与流式对话入口、动态工具 |
| `agent_registry.py` | MCP Server/Tool、Skill 管理、内置子智能体、Workspace Agent 定义/发布/绑定/运行 |
| `agent_session.py` | 多 surface Agent session 解析 |
| `conversation.py` | 会话与消息持久化 API |
| `workflow*.py` | 工作流 CRUD、生成/编辑、运行、SSE、Schedule |
| `workflow_checkpoint.py` | Checkpoint、预览确认和恢复边界 |
| `knowledge.py` | 知识库、文档、索引、检索、统计、Graph RAG |
| `file.py` | 临时文件、会话附件、工作区文件库 |
| `data_table.py` | 工作区数据表、列/行管理、CSV 导入导出 |
| `integrations.py` | 插件目录/安装、厂商配置、OAuth 回调、Connection、动作绑定/执行、验收、升级/回滚 |

所有工作区资源接口都必须经过成员校验。服务端当前工作区按 `X-Workspace-ID` 请求头优先、`qianzhi_workspace_id` Cookie 兜底解析；解析到 ID 不代表授权，仍必须验证 `workspace_members`。

## 5. 身份与工作区

- 注册事务创建一个用户、一个用户命名的初始工作区和一条 `owner` 成员关系。
- 新用户不会固定获得“`default` + 初始工作区”两个空间。
- `default` 是旧单工作区资源的兼容 ID，通过代码中的 ContextVar 与列表排序维持。
- 固定角色为 `owner/admin/editor/member/viewer`；资源写入还需结合 capability 和资源归属检查。
- Cookie 会话采用 access/refresh 轮换，非安全方法执行 CSRF 校验。
- 登录限流已实现（`backend/app/services/identity_service.py:218`）。
- 审计导出已实现（`backend/app/api/v1/identity.py:522-559`）。

## 6. Agent 与会话

`AgentRuntime` 承担统一的多步模型/工具循环。当前支持 `workspace_agent`、`workflow_copilot`、`file_agent`、`knowledge_agent` 等内置 surface，以及工作区自定义智能体的 `user_agent`、`user_agent_trial` surface。

主入口在 **内置 `workspace_agent` surface** 中只委派给 6 个内置子智能体，不直接调用其内部工具；工作区自定义智能体发布并绑定后，可作为额外子智能体被主智能体调用。

会话使用 `conversations` 和 `conversation_messages` 持久化，并以工作区、surface、scope 和 key 形成唯一边界。新对话采用懒创建：没有首条用户消息时不落空会话。模型上下文含压缩与并发锁基础能力，但完整 trace tree、统一预算、可学习路由和独立 Agent Definition **ORM** 仍未生产化。Agent Definition resolver（非 ORM）已实现并测试。

## 7. 工作流执行

工作流通过 `WorkflowExecutor`、节点 Registry 和独立 handler 执行，运行时不再使用早期集中式 `_execute_node()` 大分支。但 `backend/app/services/workflow_service.py:2439-2716` 仍保留该函数的死亡代码，含对不存在的 `error` 节点类型的分支，需清理。

执行前进行节点、拓扑、handle 和变量引用校验，运行过程持久化 workflow run 与 step run。

Copilot 写入使用 `edit_workflow` 协议并经过 dry-run、预览确认、基线哈希和 checkpoint 保护。目录中的节点必须同时具备 Catalog 声明与 Registry Handler；“可在画布出现”仍不等于通过多租户生产验收。当前能力明细以 [节点体系](NODE_ELEMENTS.md) 和 [工作流生产化进度](../progress/WORKFLOW_PRODUCTION_PROGRESS.md) 为准。

`human_in_the_loop`、`tts`、`file-search` 在后端与前端 registry 中均无对应节点类型，无法出现在画布上。

## 8. 知识库与 RAG

知识库主链包括文档上传、MinIO 保存、Celery 索引、解析器路由、分段、Embedding、PgVector/关键词索引、混合检索、重排、元数据过滤和查询日志。后台任务必须显式携带并校验 `workspace_id`，避免 Worker 脱离请求上下文后跨空间读写。

父子分段、多知识库检索、Embedding 缓存、结果格式化和 RAPTOR 已有实现；外部知识库和成熟的 Agentic retrieval router 尚未完成。多模态当前是基础解析能力，不能等同于完整图文联合理解。

Graph RAG 已落地：包含实体、关系、事实、构建运行、文档版本和 LLM 抽取候选等 ORM 模型，`GraphService` 与 `GraphExtractionService` 实现，以及 `/knowledge-bases/*/graph/*` 端点。详见 `doc/CODE_SYNC_BASELINE.md` 第 8 节。

## 9. 文件与附件

- 新 MinIO 对象统一以 `workspace/{workspace_id}/{domain}/...` 隔离；文件库和会话附件使用 `files`，知识库使用 `knowledge/{kb_id}`，工作流临时对象使用 `temp`。
- 对象键使用稳定 `workspace_id`，不使用可修改、可重名的工作区名称。MinIO/S3 的“目录”是对象前缀，首次写入对象后才会显示。
- 文件库和 Agent 文件工具共享该资产模型。
- 主页面会话上传直接创建正式工作区文件，返回真实 `file_*` ID，来源标记为 `chat_attachment`。
- Agent 按当前 `workspace_id + file_id` 读取和解析；无法证明工作区归属的旧 `chat_attachments/` URL 不允许绕过边界读取。
- 当前发送轮同步解析并限制正文注入量；解析缓存、按问题检索、页码引用和跨轮自动复用仍是后续优化项。

## 10. 模型与插件

模型配置按工作区和模型类型管理，支持 Provider 连接测试、默认模型和加密 BYOK。动态扩展支持 HTTP、MCP 和 Skill 三类工具。

出站 URL 在 Workspace MCP Server 保存、动态工具注册等路径执行 SSRF 校验，但**动态 HTTP 工具和动态 MCP 工具的执行路径尚未覆盖**（`backend/app/core/agent/dynamic_tools/executors/http_executor.py` 无执行期校验），这是已知安全缺口。

MCP 当前实现的是工具管理和调用子集，不是完整 MCP Host；Resources、Prompts、OAuth 自动发现、Sampling、Elicitation、Tasks、完整恢复和工具级审批尚未实现。插件/MCP 通用 Credentials 模型也尚未建立。

Integrations 面已完整：7 家已连接厂商（Gmail、Google Calendar、Outlook、GitHub、Notion、飞书、钉钉）、11 个目录插件、26 个显式绑定动作；升级/回滚/发布签名、跨进程刷新锁、厂商验收探针框架已实现。

## 11. 数据与基础设施边界

- PostgreSQL 是业务事实源；Redis 用于缓存、队列和部分运行协调，不能替代业务持久化。
- MinIO 保存文件二进制，数据库保存工作区归属、对象键、元数据和生命周期状态。
- Celery 任务不能依赖 HTTP 请求中的隐式工作区状态，任务参数必须带资源 ID 和工作区 ID。
- SSE 由浏览器直连 FastAPI；普通 JSON API 可经 Next.js rewrite。两条链都必须携带一致的 Cookie、CSRF 和工作区上下文。

## 12. 尚未闭环的架构项

- 完整 IDOR 自动化矩阵、设备/IP 风控、审计告警。
- Agent Definition 独立 ORM、完整 trace/评测、统一 token/tool budget。
- 工作流企业级异步调度、补偿、独立预览持久化。
- 附件解析缓存、长文档查询相关检索、引用定位和病毒扫描。
- 外部知识源、成熟检索路由。
- MCP 全协议、统一凭据保险库和工具级审批。
- 动态 HTTP/MCP 工具执行期的 SSRF 校验缺口。
- 早期集中式 `_execute_node()` 死代码清理。

## 13. 文档维护规则

架构事实改变时，先更新代码和迁移，再同步本文及 [代码事实基线](../CODE_SYNC_BASELINE.md)；功能完成度同步更新 `doc/progress/`，产品目标变化同步更新 `doc/prd/`。历史研究结论保留在 `doc/reference/`，不得写成当前实现。
