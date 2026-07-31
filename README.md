# Qianzhi 千智

AI 工作流编排平台，支持可视化构建、Copilot 对话式生成、多模型接入和代码沙箱执行。

---

## 快速开始

### 环境要求

- Docker Desktop（含 Docker Compose）
- Git

### 克隆项目

```bash
git clone https://github.com/your-org/qianzhi.git
cd qianzhi
```

### 开发模式

开发模式下，基础设施（数据库/Redis/MinIO/沙箱）跑在容器里，前后端跑在宿主机上，支持热加载。

```bash
# 启动基础设施（包括宿主机后端需要的 Skill Runner）
docker compose -f docker/docker-compose.yaml up -d db redis minio qianzhi-sandbox qianzhi-skill-runner

# 启动后端（新终端）
cd backend
uv venv --python 3.12
uv sync
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8500

# 启动前端（新终端）
cd apps/web
pnpm install
pnpm dev
```

或使用一键脚本：

```powershell
.\scripts\dev.ps1        # 启动全部服务
.\scripts\dev-stop.ps1   # 停止全部服务
```

访问地址：
- 前端：http://localhost:8080
- 后端 API：http://localhost:8500
- Swagger 文档：http://localhost:8500/docs

### 交付部署：单 ZIP，多容器启动

生产交付不再使用 all-in-one 单容器，而是：

- 前端、后端构建为你自己的镜像
- Nginx、PostgreSQL、Redis、MinIO、Sandbox 继续使用现成官方镜像
- 最终把整套镜像和 compose 配置打成一个 ZIP 给用户下载
- 用户解压一次，然后用 `docker compose` 启动多个独立容器

#### 构建交付包

```powershell
.\scripts\build.ps1 -Save
.\scripts\build.ps1 -Version 1.0 -Save
.\scripts\build.ps1 -Version 1.0 -Save -NoCache
```

构建内容：

- 自研镜像：`qianzhi-web`、`qianzhi-backend`
- 第三方镜像：`nginx`、`pgvector`、`redis`、`minio`、`langgenius/dify-sandbox`
- 交付文件：`dist/qianzhi-stack-<version>.zip`

ZIP 内包含：

- `images.tar`：整套镜像离线包
- `docker-compose.yaml`：交付用多容器编排文件
- `nginx/nginx.conf`
- `volumes/sandbox/conf/config.yaml`
- `volumes/sandbox/dependencies/python-requirements.txt`
- Alembic baseline 与增量迁移均已包含在后端镜像中
- `README.txt`

#### 用户如何部署 ZIP

1. 安装 Docker Desktop，确保 `docker` 和 `docker compose` 可用。
2. 解压 `qianzhi-stack-<version>.zip` 到任意目录，例如 `D:\qianzhi-stack`。
3. 进入解压目录。

```powershell
cd D:\qianzhi-stack
```

4. 导入整套镜像。

```powershell
docker load -i images.tar
```

5. 启动所有容器。

```powershell
docker compose -f docker-compose.yaml up -d
```

6. 打开系统。

- 主入口：http://localhost
- Sandbox：http://localhost:18194
- PostgreSQL：`localhost:15432`
- Redis：`localhost:16379`
- MinIO：`http://localhost:19001`

常用命令：

```powershell
# 查看状态
docker compose -f docker-compose.yaml ps

# 查看日志
docker compose -f docker-compose.yaml logs -f

# 停止
docker compose -f docker-compose.yaml down

# 停止并删除数据卷
docker compose -f docker-compose.yaml down -v
```

#### 开发模式（多容器）

开发时用 docker-compose 启动基础设施，前后端跑在宿主机上支持热加载：

```powershell
.\scripts\dev.ps1        # 启动全部服务
.\scripts\dev-stop.ps1   # 停止全部服务
```

---

## 项目结构

```
qianzhi/
├── apps/web/          # Next.js 前端
├── backend/           # FastAPI 后端
│   ├── app/
│   │   ├── api/v1/    # API 路由
│   │   ├── core/      # 核心逻辑（引擎/节点/Agent/模型）
│   │   ├── models/    # ORM 模型
│   │   ├── services/  # 业务服务层
│   │   └── config.py  # 配置（环境变量读取）
│   ├── runtimes/      # 独立后端运行时（独立依赖与镜像）
│   │   └── skill_runner/ # 可执行 Skill 运行容器
│   ├── migrations/    # Alembic 数据库迁移
│   ├── tests/         # 后端回归测试
│   ├── sql/           # 数据库初始化
│   └── Dockerfile
├── docker/            # Docker 配置
│   ├── docker-compose.yaml         # 开发模式（多容器）
│   ├── docker-compose.bundle.yaml  # 交付模式（多容器）
│   └── nginx/                      # Nginx 配置
├── apps/
│   └── web/
│       └── Dockerfile              # 前端生产镜像
├── doc/               # 项目文档
└── scripts/           # 开发、构建与运维脚本
    ├── build.ps1      # 构建并导出 ZIP 交付包
    ├── dev.ps1        # 本地开发一键启动
    ├── dev-celery-worker.ps1 # Celery Worker 启动入口
    └── dev-stop.ps1   # 停止开发服务
```

---

## 模型配置

本节更新：2026-07-22。

模型供应商目录已与仓库内 RAGFlow 参考清单对齐，内置 60 个当前可执行类型的供应商入口，包括 OpenAI、Anthropic、Gemini、DeepSeek、Moonshot、Tongyi-Qianwen、ZHIPU-AI、SILICONFLOW、Ollama、OpenRouter、NVIDIA、Cohere、Voyage AI 等。

私有部署或模型网关统一通过 **OpenAI-API-Compatible** 入口配置。供应商实例写入 `model_provider_configs`，具体模型写入 `model_configs`，均按工作区隔离。

系统目录支持三类模型：

- `llm`
- `text-embedding`
- `rerank`

保存链路：

1. `/settings/models` 通过 `apps/web/app/settings/models/components/model-provider-settings.tsx` 组装目录请求
2. `apps/web/lib/api.ts` 直接请求后端 `backend/app/api/v1/model.py`
3. 后端在同一目录保存事务中写入 `model_provider_configs` 和 `model_configs`

## 数据库字段

`model_provider_configs` 保存供应商实例的展示信息、支持的模型类型、供应商级地址和加密 API Key；`model_configs` 保存具体模型及其模型级覆盖项。模型级地址或密钥为空时继承供应商配置。

`model_configs` 的主要目录字段：

- `model_type`
- `name`
- `is_full_url`
- `is_default`
- `enabled`

数据库同时约束：

- 同一工作区内 `(provider_id, model_type, model)` 唯一
- 同一工作区、同一模型类型最多只有一个“已启用且默认”的模型
- 目录保存携带 `updatedAt`，旧页面覆盖新配置时返回冲突并要求刷新

数据库结构由 `backend/migrations/versions/` 中的 Alembic 迁移统一管理。
开发脚本和生产容器会在后端启动前执行 `python -m alembic upgrade head`。此外，
development 环境的 API 进程会在每次启动（包括 `uvicorn --reload` 热重载）
时自动升级到 Alembic head，避免运行期间拉取新迁移后出现模型与数据库版本漂移。
非开发环境不会从应用进程隐式执行迁移。

修改 ORM 模型后，需要生成并检查增量迁移：

```powershell
cd backend
uv run python -m alembic revision --autogenerate -m "describe_change"
uv run python -m alembic upgrade head
uv run python -m alembic check
```

开发和生产启动都带有 `alembic check` 门禁；模型与迁移不一致时不会启动 API。

## 运行时取值规则

- 聊天、Agent、工作流未指定模型时读取默认 `llm`
- 知识库嵌入未指定模型时读取默认 `text-embedding`
- `rerank` 预留给后续检索重排模块
- 显式传入供应商和模型时只接受精确匹配，不会静默回退到默认模型
- 禁用默认模型时会清除其默认状态，并从同类型已启用模型中补选默认项

## 测试连接

模型卡片上的 `测试连接` 会按模型类型调用不同测试逻辑：

- `llm`：聊天补全测试
- `text-embedding`：要求返回非空、有限数值向量
- `rerank`：要求真实重排接口成功并返回非空结果，不使用异常降级分数

连接测试只读取当前模型或其所属供应商的凭据，不借用默认模型密钥；复用已保存密钥时强制绑定已保存地址，单次探测最长 45 秒。

内置能力标签取 RAGFlow 清单与当前运行时的交集：页面只展示当前可执行的 LLM / Embedding / Rerank；非 OpenAI 原生协议供应商可通过兼容网关或完整地址模式接入。历史已配置类型仍会保留显示，避免迁移丢配置。

## 当前页面能力

- 模型供应商页保持独立设置页外壳和简洁返回栏，不复用 `/settings/workspace` 的顶栏与设置侧栏
- 内容区对齐 RAGFlow 的 3/5 + 2/5 三分区布局：左侧设置默认模型和管理已配置模型，右侧浏览、搜索和筛选 60 个供应商入口
- 60 个供应商全部复用 RAGFlow 原始 SVG Symbol 或独立 SVG 图标；RAGFlow 无独立品牌图标的入口使用其通用模型图标
- 添加/编辑模型支持搜索 65 个 RAGFlow 工厂中的 1001 条 LLM / Text Embedding / Rerank 预设，自动带入模型类型、上下文窗口和 Thinking 默认值；无静态清单的本地服务仍可直接填写自定义模型标识
- 默认模型使用按供应商树形分组的自定义下拉，支持模型/供应商搜索、真实供应商图标和当前项高亮
- 可选供应商支持整卡点击配置和悬停添加；已配置区域按供应商、`default` 实例、模型三级展示
- 实例支持展开/收起、删除和设置；模型行支持启停、编辑、测试和删除
- 默认模型只在顶部默认模型区选择，已配置模型行不再提供重复的“设为默认”操作
- Text Embedding 和 Rerank 默认模型可从树形下拉中清除，LLM 默认模型保持必选
- 供应商级地址和 API Key 收敛到展开后的实例设置入口，模型可继承，也可通过模型级配置覆盖
- 支持模型新增、编辑、删除、测试连接
- 支持模型启用/禁用和按类型设置默认模型
- 支持模型地址两种模式：
  - 根地址补全模式
  - 完整地址直连模式
- 内置供应商目录由前后端同名清单提供，私有服务通过 OpenAI-API-Compatible 入口接入

### 地址填写规则

- 默认模式：填写服务根地址，通常到 `/v1`，由后端按模型类型补全具体请求路径
- 完整地址模式：打开“完整地址”开关后，填写内容会被当作最终请求地址，后端不再补全路径
