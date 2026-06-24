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
.\dev.ps1        # 启动全部服务
.\dev-stop.ps1   # 停止全部服务
```

访问地址：
- 前端：http://localhost:8080
- 后端 API：http://localhost:8500
- Swagger 文档：http://localhost:8500/docs

### All-in-One 镜像部署（推荐）

所有服务打包在一个镜像里，拉一个镜像就能跑。

```powershell
# 一键构建 + 启动
.\deploy.ps1

# 停止
.\deploy.ps1 -Stop
```

启动后访问 http://localhost 即可。

#### 镜像内容

| 组件 | 说明 |
| :--- | :--- |
| Nginx | 反向代理，统一入口（端口 80） |
| Next.js 前端 | 静态文件 + standalone server |
| FastAPI 后端 | gunicorn + uvicorn worker |
| Celery Worker | 异步任务 |
| PostgreSQL | 数据库（pgvector 扩展） |
| Redis | 缓存 + Celery Broker |
| MinIO | 对象存储（S3 兼容） |
| Dify Sandbox | 代码沙箱 |

#### 构建镜像（build.ps1）

```powershell
.\build.ps1                        # 构建 qianzhi:latest
.\build.ps1 -Version 1.0           # 同时打 qianzhi:1.0 标签
.\build.ps1 -Save                  # 构建并导出 tar 到 dist/
.\build.ps1 -Version 1.0 -Save     # 构建 + 版本标签 + 导出
.\build.ps1 -NoCache               # 不使用缓存重新构建
```

构建产物：
- `qianzhi:latest` — Docker 本地镜像
- `qianzhi:<version>` — 版本标签镜像（可选）
- `dist/qianzhi-latest.tar` — 离线部署包（可选）

#### 部署脚本（deploy.ps1）

```powershell
.\deploy.ps1                    # 构建镜像 + 启动容器
.\deploy.ps1 -Version 1.0       # 构建指定版本 + 启动
.\deploy.ps1 -Stop              # 停止并移除容器
.\deploy.ps1 -Restart           # 重启容器
.\deploy.ps1 -Logs              # 查看容器日志
.\deploy.ps1 -Port 8888         # 指定端口启动
.\deploy.ps1 -DataDir /mnt/data # 指定数据目录
```

自定义密码：

```powershell
$env:POSTGRES_PASSWORD = "mypassword"
$env:MINIO_ROOT_PASSWORD = "mypassword"
.\deploy.ps1
```

#### 导出离线部署包

```powershell
.\build.ps1 -Version 1.0 -Save
# 产出：dist/qianzhi-1.0.tar

# 目标机器加载镜像
docker load -i dist/qianzhi-1.0.tar
docker run -d -p 80:80 -v qianzhi-data:/data qianzhi:1.0
```

#### 开发模式（多容器）

开发时用 docker-compose 启动基础设施，前后端跑在宿主机上支持热加载：

```powershell
.\dev.ps1        # 启动全部服务
.\dev-stop.ps1   # 停止全部服务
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
├── docker/            # Docker 部署配置
│   ├── Dockerfile           # All-in-One 镜像
│   ├── docker-compose.yaml  # 开发模式（多容器）
│   ├── start-all.sh         # 容器内启动脚本
│   └── nginx/               # Nginx 配置
├── doc/               # 项目文档
├── build.ps1          # 一键构建镜像
├── deploy.ps1         # 一键部署（构建 + 启动）
├── dev.ps1            # 本地开发一键启停
└── dev-stop.ps1       # 停止开发服务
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

数据库启动时会自动补字段并创建索引，定义在：

- `backend/sql/init.sql`
- `backend/app/main.py`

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
