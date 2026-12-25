# 配置体系与密钥管理方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

平台统一加密算法、KMS信封加密、密钥分层与轮换门禁见[整体安全技术架构](PLATFORM_SECURITY_ARCHITECTURE.md)。本文描述配置来源和当前Fernet实现，不把当前单全局密钥标记为最终生产密钥架构。

更新时间：2026-08-23（补充模型停用影响分析；通用 Credentials 属于 V2）

> 当前配置模型和跨模块边界以[代码事实基线](../../CODE_SYNC_BASELINE.md)为准。

参考项目：Sim、Dify、RAGFlow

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
- `model_provider_configs` 已按工作区保存供应商实例、支持类型和供应商级加密凭据；`model_configs` 保存具体模型及可选的地址/密钥覆盖，空模型密钥继承供应商密钥。
- `backend/app/services/model_provider_catalog.py` 与前端目录共同维护 60 个与当前执行引擎相交的 RAGFlow 兼容供应商入口；`scripts/catalog/sync-ragflow-model-catalog.mjs` 从 65 个 RAGFlow 工厂生成 1001 条模型预设，当前只声明运行时可执行的 LLM / Text Embedding / Rerank 能力。
- 模型目录已加入自然键唯一约束、每类型活动默认模型唯一约束，以及基于工作区目录版本戳 `updatedAt` 的乐观并发检查。
- 连接测试只精确读取被测模型及所属供应商凭据；复用已保存密钥时必须使用已保存 endpoint。LLM、Embedding、Rerank 分类型校验，并设置 45 秒总超时。
- 生产环境必须配置 `API_ENCRYPTION_KEY`；开发环境未配置时保持旧数据兼容，以便本地启动与逐步迁移。
- 模型停用采用两阶段确认：先计算知识库、工作流和用户智能体的精确引用并返回确定性 `impactHash`；存在影响时只有提交当前哈希才能停用，引用变化会触发 409 并要求重新审阅。

未完成：

- 没有统一梳理所有配置项。
- 插件凭据还没有独立 Credentials 表。
- 已有 `API_ENCRYPTION_KEY` 加密工具，但缺少密钥版本、轮换和批量重加密策略。
- 模型连接测试结果尚未持久化为可观测的供应商健康状态，Provider 能力注册仍是内置清单与工作区实例的组合。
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
- `BROWSER_USE_EXECUTABLE_PATH`
- `BROWSER_PROXY_SERVER`
- `BROWSER_PROXY_BYPASS`
- `BROWSER_PROXY_USERNAME`
- `BROWSER_PROXY_PASSWORD`
- `BROWSER_DISCOVERY_MAX_CONCURRENCY`
- `BROWSER_EXTRA_ARGS`
- `RPA_MAX_CONCURRENCY`
- `RPA_MAX_DOWNLOAD_BYTES`
- `RPA_ARTIFACT_DIR`
- `SITE_SEARCH_ADAPTER_TTL_SECONDS`
- `SITE_SEARCH_ADAPTER_MAX_ENTRIES`

浏览器渲染默认使用直连模式，并显式忽略 Chrome/Edge 的系统代理，避免本机代理导致
`ERR_CONNECTION_CLOSED` 或隧道连接失败。只有部署方设置 `BROWSER_PROXY_SERVER` 时才启用
显式代理；代理凭据属于系统级敏感配置，不得由 Agent 参数、网页内容或用户提示词覆盖。
Windows 未配置 `BROWSER_USE_EXECUTABLE_PATH` 时自动寻找 Chrome/Edge，容器环境由镜像指定
Chromium 路径。`BROWSER_EXTRA_ARGS` 仅允许可信运维配置使用。

`web_site_search` 使用进程内有界 TTL 缓存保存从公开页面发现的搜索页、搜索接口和详情页 URL，
默认 3600 秒、最多 128 个站点。缓存不保存搜索词、请求体、Cookie 或凭据；多进程部署时每个
worker 独立缓存，接口失败或响应结构变化会驱逐旧项并重新发现一次。

受约束 RPA 默认 `RPA_MAX_CONCURRENCY=1`，可配置范围为 1-4；并发槽位等待计入任务总超时。
`RPA_MAX_DOWNLOAD_BYTES` 默认 10 MiB、最大 50 MiB，且拒绝可执行文件、脚本和跨源下载。
`RPA_ARTIFACT_DIR` 可指定 trace 与公开下载的受控落盘目录；未配置时使用系统临时目录下的
`qianzhi-rpa-artifacts`。trace 可能包含页面内容，当前尚未内置 TTL 清理与鉴权下载接口，
生产环境必须把该目录置于非 Web 根目录并由运维任务定期清理。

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

模型配置已从单记录升级为“供应商实例 + 模型目录”，支持 LLM / Embedding / Rerank 三种模型类型，并按工作区隔离。

### 数据模型

| 表 | 主要字段 | 说明 |
| :--- | :--- | :--- |
| `model_provider_configs` | `workspace_id`、`provider_id`、`name`、`description`、`short_label`、`vendor`、`supported_types`、`credential_base_url`、`credential_full_url`、`credential_api_key`、`docs_url` | 保存工作区供应商实例及供应商级加密凭据；同一工作区的 `provider_id` 唯一 |
| `model_configs` | `workspace_id`、`provider_id`、`model_type`、`name`、`base_url`、`is_full_url`、`model`、`api_key`、`temperature`、`max_tokens`、`context_window`、`thinking_mode`、`is_default`、`enabled` | 保存具体模型及模型级覆盖；同一工作区的 `(provider_id, model_type, model)` 唯一 |

内置供应商为 `openai`、`anthropic` 和 `ollama`。设置页允许每个工作区创建 OpenAI-compatible 自定义供应商实例。模型级 `base_url` / `api_key` 可覆盖供应商配置；模型密钥留空时继承所属供应商密钥。数据库使用部分唯一索引保证同一工作区、同一模型类型最多只有一个 `is_default=true AND enabled=true` 的模型。

### 选择规则

- `ModelConfigService.get_config()` 兼容旧逻辑，返回默认 `llm`
- `ModelConfigService.get_config_by_id(config_id, model_type="llm")` 按模型配置记录 ID 读取启用模型，供工作流 LLM 节点下拉选择
- `ModelConfigService.resolve_config(model_type=...)` 在没有显式供应商/模型选择时按类型取默认模型
- 显式提供供应商和模型时必须精确命中；找不到时返回空，不会回退到其他默认模型
- 知识库索引和检索优先取 `text-embedding`
- 模型禁用时会撤销其默认状态；若该类型不存在活动默认项，则从其他已启用模型中补选一个
- 目录读取持有工作区共享锁，保存持有工作区排他锁；保存用请求中的 `updatedAt` 对比工作区目录版本戳，成功写入后推进版本，过期请求返回 409，避免混合快照、并发覆盖和删除记录造成版本回退
- `is_full_url=false` 时，后端按模型类型补全路径
- `is_full_url=true` 时，后端直接请求配置里的完整地址

### 工作流 LLM 节点绑定

LLM 节点右侧配置里的"模型"是 `model-select` 字段：

- 前端从 `/api/model-catalog` 读取模型目录
- 下拉只展示 `type === "llm"` 且 `enabled === true` 的模型
- 下拉值保存模型配置记录 `id`，不是裸 `model` 名称
- 后端执行 `llm` 节点时，如果 `config.model` 能命中启用的 LLM 配置记录，就使用该记录的 `provider_id`、`base_url`、`is_full_url`、`api_key`、`model`
- 如果 `config.model` 为空或运行路径没有显式选择，则使用全局默认 LLM；显式模型 ID/供应商模型未命中时不静默换用默认模型
- 节点级 `temperature` 和 `maxTokens` 会覆盖所选模型配置里的默认值

### Provider 能力

- LLM 运行时统一走 provider 工厂
- `openai` / OpenAI-compatible / `ollama` 走官方 OpenAI SDK 调用链
- `anthropic` 走官方 Anthropic SDK 调用链
- `text-embedding` / `rerank` 根据模型类型走独立接口
- 内置能力清单为 OpenAI=`llm/text-embedding`、Anthropic=`llm`、Ollama=`llm/text-embedding`；自定义 OpenAI-compatible 可声明 `rerank`，历史已配置类型以兼容并集保留
- 测试连接按记录 ID 或供应商 + 模型精确查找，模型级密钥为空时仅继承同供应商密钥，不读取默认模型密钥；使用存量密钥时地址和完整地址模式必须与存量配置一致
- LLM 探测要求返回非空文本；Embedding 探测要求非空且全部为有限数值的向量；Rerank 使用严格模式，异常时不返回降级分数，并要求非空排序结果
- API 为单次连接测试设置 45 秒总超时；测试与运行时共用同一套地址模式

### 相关文件

- `backend/app/models/model_config.py` — 模型与供应商实例 ORM
- `backend/app/repositories/model_repository.py` — 数据访问层
- `backend/app/repositories/model_provider_repository.py` — 供应商实例数据访问层
- `backend/app/services/model_service.py` — 业务逻辑
- `backend/app/api/v1/model.py` — API 路由
- `backend/migrations/versions/20260721_0016_add_model_provider_configs.py` — 供应商表、目录唯一约束与历史数据回填迁移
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
| C4A 供应商实例与模型继承 | P0 | 已完成 | 供应商级加密凭据独立落库，模型允许按项覆盖或继承 |
| C4B 模型目录一致性 | P0 | 已完成 | 自然键/活动默认唯一约束、`updatedAt` 乐观并发、禁用默认模型自动补选 |
| C5 Credentials 表 | P1 | 未完成 | 插件和 MCP 凭据统一保存、引用、授权 |
| C6 Docker/env 分层 | P1 | 未完成 | 本机、Docker、生产三套配置模板分离 |

## 验收标准

- 代码里不出现真实密钥、真实数据库密码。
- 用户保存的 API Key 不明文回显。
- 没有 `API_ENCRYPTION_KEY` 时开发环境可运行，但生产环境必须阻止启动或给出强提示。
- 模型配置页、插件配置页、MCP 配置页统一使用 Credentials 引用。
- 文档明确本机开发、Docker 开发、生产部署三种启动方式的配置差异。
