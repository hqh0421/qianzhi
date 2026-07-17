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
# 启动基础设施
docker compose -f docker/docker-compose.yaml up -d db redis minio qianzhi-sandbox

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

模型供应商页现在支持三类默认供应商入口：

- `openai`
- `anthropic`
- `ollama`

每个供应商下可维护三类模型：

- `llm`
- `text-embedding`
- `rerank`

保存链路：

1. 前端页面保存到 `apps/web/app/api/model-catalog/route.ts`
2. 前端路由转发到后端 `backend/app/api/v1/model.py`
3. 后端写入数据库表 `model_configs`

## 数据库字段

`model_configs` 当前新增字段：

- `model_type`
- `name`
- `is_full_url`
- `is_default`
- `enabled`

数据库结构由 `backend/migrations/versions/` 中的 Alembic 迁移统一管理。
开发脚本和生产容器会在后端启动前执行 `python -m alembic upgrade head`。

修改 ORM 模型后，需要生成并检查增量迁移：

```powershell
cd backend
uv run python -m alembic revision --autogenerate -m "describe_change"
uv run python -m alembic upgrade head
uv run python -m alembic check
```

开发和生产启动都带有 `alembic check` 门禁；模型与迁移不一致时不会启动 API。

## 运行时取值规则

- 聊天、Agent、工作流默认读取 `llm`
- 知识库嵌入默认读取 `text-embedding`
- `rerank` 预留给后续检索重排模块

## 测试连接

模型卡片上的 `测试连接` 会按模型类型调用不同测试逻辑：

- `llm`：聊天补全测试
- `text-embedding`：embedding 测试
- `rerank`：重排测试

## 当前页面能力

- 模型供应商页已拆成独立设置页，不再复用工作台侧边栏
- 支持供应商级凭据和模型级配置
- 支持模型新增、编辑、删除、测试连接
- 支持模型地址两种模式：
  - 根地址补全模式
  - 完整地址直连模式
- 默认保留 `openai`、`anthropic`、`ollama` 三个供应商入口

### 地址填写规则

- 默认模式：填写服务根地址，通常到 `/v1`，由后端按模型类型补全具体请求路径
- 完整地址模式：打开“完整地址”开关后，填写内容会被当作最终请求地址，后端不再补全路径
