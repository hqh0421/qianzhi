# 配置体系与密钥管理方案

更新时间：2026-06-18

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

## 排期

| 阶段 | 优先级 | 状态 | 目标 |
| :--- | :--- | :--- | :--- |
| C1 配置清单梳理 | P0 | 未完成 | 列出当前所有配置来源，标记 env / DB / public |
| C2 Settings 统一入口 | P0 | 部分完成 | `backend/app/config.py` 只做配置读取和校验 |
| C3 密钥加密工具 | P0 | 未完成 | 基于 `API_ENCRYPTION_KEY` 实现 encrypt/decrypt/mask |
| C4 模型配置 BYOK 改造 | P0 | 未完成 | 模型 Key 入库加密，前端只显示脱敏值 |
| C5 Credentials 表 | P1 | 未完成 | 插件和 MCP 凭据统一保存、引用、授权 |
| C6 Docker/env 分层 | P1 | 未完成 | 本机、Docker、生产三套配置模板分离 |

## 验收标准

- 代码里不出现真实密钥、真实数据库密码。
- 用户保存的 API Key 不明文回显。
- 没有 `API_ENCRYPTION_KEY` 时开发环境可运行，但生产环境必须阻止启动或给出强提示。
- 模型配置页、插件配置页、MCP 配置页统一使用 Credentials 引用。
- 文档明确本机开发、Docker 开发、生产部署三种启动方式的配置差异。
