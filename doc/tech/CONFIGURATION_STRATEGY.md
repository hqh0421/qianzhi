# 配置体系与密钥管理方案

更新时间：2026-07-16（完成代码同步；模型 BYOK 已加密落库，通用 Credentials 仍待实现）

> 当前配置模型和跨模块边界以[代码事实基线](../CODE_SYNC_BASELINE.md)为准。

参考项目：Sim

## 目标

后续配置体系对齐 Sim 的分层方式：代码只保留非敏感兜底默认值，真实部署配置由环境变量注入，用户级密钥和插件凭据进入数据库并加密保存。

## Sim 对齐结论

Sim 不是把所有配置都写进代码，也不是把所有模型 Key 都只放在 env。

| 配置类别 | Sim 做法 | 我们的目标做法 |
| :--- | :--- | :--- |
| 数据库连接 | `DATABASE_URL` 环境变量 | `DATABASE_URL` 环境变量 |
| Redis / Queue | `REDIS_URL` 环境变量 | `REDIS_URL` / Celery env |
| 应用安全密钥 | `ENCRYPTION_KEY` / `API_ENCRYPTION_KEY` | `SECRET_KEY` / `API_ENCRYPTION_KEY` |
| 平台托管模型 Key | env，例如 `OPENAI_API_KEY` | env，例如 `OPENAI_API_KEY` / `DEEPSEEK_API_KEY` |
| 用户自带模型 Key | BYOK，数据库加密保存 | 模型配置页保存到 DB，加密存储 |
| 插件凭据 | credential / OAuth / API key，数据库加密保存 | Credentials 表，加密存储 |
| Copilot 内部服务 Key | `COPILOT_API_KEY` env | `COPILOT_API_KEY` env |
| 前端公开配置 | `NEXT_PUBLIC_*` | `NEXT_PUBLIC_*` |

## 当前状态

已完成：

- `backend/app/config.py` 修复为干净配置入口，避免中文乱码导致启动失败。
- 本地开发端口临时调整为 PostgreSQL `15432`、Redis `16379`，避开 Windows 本机端口占用/保留问题。
- `backend/.env` 和 `backend/.env.example` 已同步当前本地开发配置。
- 模型配置的 `api_key` 已通过 SQLAlchemy 类型在写库时使用 Fernet 加密；读取后仅在受信任的后端运行时解密，API 响应统一返回不含原始长度与内容的掩码 `••••`。
- 模型目录保存支持掩码值回传：未重新输入密钥时保留原有密钥，不会把掩码写回数据库；旧的单配置接口会要求重新输入完整密钥。
- 生产环境必须配置 `API_ENCRYPTION_KEY`；开发环境未配置时保持旧数据兼容，以便本地启动与逐步迁移。

未完成：

- 没有统一梳理所有配置项。
- 模型配置页保存的 API Key 还没有按 Sim BYOK 方式加密。
- 插件凭据还没有独立 Credentials 表。
- 缺少 `API_ENCRYPTION_KEY` 加密工具和密钥轮换策略。
- Docker 内外环境变量还没有完全区分：容器内应连 `db:5432` / `redis:6379`，宿主机本地开发才连 `localhost:15432` / `localhost:16379`。

## 目标分层

### 1. 系统级配置：env

这些配置由 `.env`、Docker Compose、生产 Secret Manager 注入：

- `DATABASE_URL`
- `REDIS_URL`
- `CELERY_BROKER_URL`
- `CELERY_RESULT_BACKEND`
- `SECRET_KEY`
- `API_ENCRYPTION_KEY`
- `DEFAULT_MODEL_PROVIDER`
- `DEFAULT_MODEL_NAME`
- `OPENAI_API_KEY`
- `DEEPSEEK_API_KEY`
- `COPILOT_API_KEY`

### 2. 工作区/用户级配置：数据库加密

这些配置由用户在前端页面填写，后端保存前加密：

- 用户自带模型 API Key
- 企业微信、飞书、钉钉、邮箱等插件凭据
- MCP server token / header / OAuth token
- 第三方工具 API Key

### 3. 前端公开配置：NEXT_PUBLIC

只允许放公开信息：

- `NEXT_PUBLIC_API_BASE`
- `NEXT_PUBLIC_APP_NAME`
- 公开 feature flag

禁止放任何密钥。

---

## 模型配置目录（已落地）

`model_configs` 已从单配置升级为模型目录，支持 LLM / Embedding / Rerank 三种模型类型。

### 数据模型

| 字段 | 说明 |
| :--- | :--- |
| `provider_id` | 供应商 ID |
| `model_type` | `llm` / `text-embedding` / `rerank` |
| `name` | 展示名称 |
| `base_url` | 模型服务地址 |
| `is_full_url` | 是否把 `base_url` 当作最终请求地址直连 |
| `model` | 具体模型名 |
| `api_key` | 访问密钥 |
| `temperature` | 仅 `llm` 相关 |
| `max_tokens` | 仅 `llm` 相关 |
| `context_window` | 上下文窗口大小 |
| `thinking_mode` | 是否启用思考模式 |
| `is_default` | 当前类型的默认模型 |
| `enabled` | 是否启用 |

### 选择规则

- `ModelConfigService.get_config()` 兼容旧逻辑，返回默认 `llm`
- `ModelConfigService.get_config_by_id(config_id, model_type="llm")` 按模型配置记录 ID 读取启用模型，供工作流 LLM 节点下拉选择
- `ModelConfigService.resolve_config(model_type=...)` 按类型取默认模型
- 知识库索引和检索优先取 `text-embedding`
- 连接测试根据 `model_type` 分支执行
- `is_full_url=false` 时，后端按模型类型补全路径
- `is_full_url=true` 时，后端直接请求配置里的完整地址

### 工作流 LLM 节点绑定

LLM 节点右侧配置里的"模型"是 `model-select` 字段：

- 前端从 `/api/model-catalog` 读取模型目录
- 下拉只展示 `type === "llm"` 且 `enabled === true` 的模型
- 下拉值保存模型配置记录 `id`，不是裸 `model` 名称
- 后端执行 `llm` 节点时，如果 `config.model` 能命中启用的 LLM 配置记录，就使用该记录的 `provider_id`、`base_url`、`is_full_url`、`api_key`、`model`
- 如果 `config.model` 为空、未命中或没有 session，则回退到全局默认 LLM 配置
- 节点级 `temperature` 和 `maxTokens` 会覆盖所选模型配置里的默认值

### Provider 能力

- LLM 运行时统一走 provider 工厂
- `openai` / OpenAI-compatible / `ollama` 走官方 OpenAI SDK 调用链
- `anthropic` 走官方 Anthropic SDK 调用链
- `text-embedding` / `rerank` 根据模型类型走独立接口
- 测试连接与运行时共用同一套配置字段和地址模式

### 相关文件

- `backend/app/models/model_config.py` — ORM 模型
- `backend/app/repositories/model_repository.py` — 数据访问层
- `backend/app/services/model_service.py` — 业务逻辑
- `backend/app/api/v1/model.py` — API 路由
- `backend/app/core/model/provider.py` — Provider 抽象协议
- `backend/app/core/model/openai_provider.py` — OpenAI 兼容 Provider
- `backend/app/core/model/mock_provider.py` — Mock Provider（开发/测试兜底）

---

## 排期

| 阶段 | 优先级 | 状态 | 目标 |
| :--- | :--- | :--- | :--- |
| C1 配置清单梳理 | P0 | 未完成 | 列出当前所有配置来源，标记 env / DB / public |
| C2 Settings 统一入口 | P0 | 部分完成 | `backend/app/config.py` 只做配置读取和校验 |
| C3 密钥加密工具 | P0 | 已完成 | 基于 `API_ENCRYPTION_KEY` 实现 Fernet encrypt/decrypt/mask；密钥轮换策略后续补充 |
| C4 模型配置 BYOK 改造 | P0 | 已完成 | 模型 Key 写库加密、运行时透明解密、前端/API 仅返回掩码 |
| C5 Credentials 表 | P1 | 未完成 | 插件和 MCP 凭据统一保存、引用、授权 |
| C6 Docker/env 分层 | P1 | 未完成 | 本机、Docker、生产三套配置模板分离 |

## 验收标准

- 代码里不出现真实密钥、真实数据库密码。
- 用户保存的 API Key 不明文回显。
- 没有 `API_ENCRYPTION_KEY` 时开发环境可运行，但生产环境必须阻止启动或给出强提示。
- 模型配置页、插件配置页、MCP 配置页统一使用 Credentials 引用。
- 文档明确本机开发、Docker 开发、生产部署三种启动方式的配置差异。
