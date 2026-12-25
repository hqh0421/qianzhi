# Qianzhi Docker 部署说明

## 目录结构

```
docker/
├── docker-compose.yaml          # 本地开发 compose（源码挂载，热重载）
├── docker-compose.bundle.yaml   # 生产部署 compose（使用预构建镜像）
├── .env.example                 # 环境变量示例（复制为 .env 后修改）
├── nginx/                       # Nginx 配置
│   ├── nginx.conf               # 开发/通用配置
│   └── prod.nginx.conf          # 生产环境配置
└── volumes/                     # 持久化卷（配置、依赖等）
```

---

## 一、本地开发

本地开发模式下，自建服务使用 Dockerfile 的 `development` 目标与 `:dev` 标签。Backend、迁移和
Celery 复用同一个 Backend 开发镜像；前端和后端挂载源码并支持热重载。

### 前置条件

- Docker Desktop 与 Docker Compose v2
- 项目代码已 clone 到本地

### 启动

```bash
cd docker

# 全部服务；首次自动构建缺失的开发镜像
docker compose up -d

# 只启动基础依赖（后端/前端在本机运行时）
docker compose up -d db redis minio
```

### 常用命令

```bash
# 查看所有服务状态
docker compose ps

# 查看日志
docker compose logs -f backend
docker compose logs -f web

# Backend/Web 业务源码支持自动热重载，无需重启

# Skill Runner / RPA Worker 已挂载业务源码；修改业务代码后重启即可
docker compose restart qianzhi-skill-runner rpa-worker

# 修改依赖清单或 Dockerfile 后需要重新构建
docker compose up -d --build qianzhi-skill-runner rpa-worker
docker compose up -d --build backend worker migrations
docker compose up -d --build web
docker compose up -d --build paddleocr   # 自建 OCR 服务源码在 backend/runtimes/ocr_service

# 进入容器调试
docker compose exec backend bash
docker compose exec db psql -U postgres qianzhi

# 停止
docker compose down

# 停止并清除数据卷（慎用，会清空数据库）
docker compose down -v
```

### 服务端口

| 服务 | 端口 | 说明 |
|------|------|------|
| Nginx | 80 | 统一入口 |
| Web (Next.js) | 3000 | 前端（热重载） |
| Backend (FastAPI) | 18080 | 后端 API（热重载） |
| PostgreSQL | 15432 | 数据库 |
| Redis | 16379 | 缓存/消息队列 |
| MinIO | 19000 | 对象存储 |
| Sandbox | 15050 | 代码沙箱 |
| Skill Runner | 18295 | 技能运行器 |
| SearXNG | 18888 | 联网搜索 |

Skill Runner 的 `qianzhi_skill_runner/` 和 RPA Worker 的 `server.mjs` 只在开发 Compose 中以只读方式挂载。
这两项不会自动热重载；修改后需要执行上面的 `restart`。生产 `docker-compose.bundle.yaml` 继续使用预构建镜像，
不挂载仓库源码。
| OCR | 18765 | OCR 识别服务 |
| Steel Browser | 18300 | 自托管 RPA 浏览器 Runner / Live View |
| RPA Worker | 18310 | 受控 agent-browser 执行服务 |

---

## 二、生产部署

生产模式使用预构建的镜像，通过 `docker-compose.bundle.yaml` 部署。

### 方式一：从镜像仓库拉取（推荐）

```bash
# 1. 登录镜像仓库
docker login --username=<用户名> crpi-li5klpxia1drjg7b.cn-hangzhou.personal.cr.aliyuncs.com

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env，设置发布版本与密钥：
#   APP_IMAGE_TAG=v2.4        <- 必填，compose 不再有默认 tag（不会静默回落到 v1）
#   SKILL_RUNNER_INTERNAL_TOKEN=<随机值>

# 3. 启动（首次启动会自动建表）
docker compose -f docker-compose.bundle.yaml up -d
```

`APP_IMAGE_TAG` 未设置时 compose 会直接报错，而不是拉一个旧的浮动 tag——这是有意的：
线上必须能回答"跑的是哪一版"。可用版本见 [docs/product/00-版本与需求映射.md](../docs/product/00-版本与需求映射.md)。

**数据库初始化**：schema 的唯一来源是 Alembic。首次 `up -d` 会先执行 `migrations`
一次性服务（`alembic upgrade head`），`backend` / `worker` 等它成功退出后才启动；
`volumes/db/legacy_init.sql` 是历史归档，不再挂进 `docker-entrypoint-initdb.d`
（它与全量迁移链重复建表）。生产镜像自带 `alembic.ini` 与 `migrations/`，
`backend/Dockerfile` 在构建期会断言这两个文件存在。

**OCR 服务**：`paddleocr` 使用自建镜像 `qianzhi-paddleocr:${APP_IMAGE_TAG}`
（源码 `backend/runtimes/ocr_service`，RapidOCR / ONNXRuntime CPU），接口与后端
`OcrEngine` 完全兼容。旧的第三方 `blazordevlab/paddleocrapi:latest` 镜像层损坏、
无法完整拉取，已从构建与部署链路中移除。

### 方式二：使用离线 bundle 包

```bash
# 1. 加载镜像
docker load -i images.tar

# 2. 核对版本（由 scripts/build.ps1 -Save 生成，含 release/commit/built_at）
cat VERSION

# 3. 启动（包内 compose 已写死本次发布 tag，无需再设 APP_IMAGE_TAG）
docker compose -f docker-compose.yaml up -d
```

### 环境变量配置

生产环境需要配置以下核心环境变量，可以在 compose 文件中直接设置，或者通过 `.env` 文件挂载。

| 变量 | 说明 |
|------|------|
| `APP_IMAGE_TAG` | 发布版本 tag（如 `v2.4`），用于 compose 自研镜像插值；未设置时 compose 拒绝启动 |
| `APP_ENV` | 运行环境，生产设为 `production` |
| `SECRET_KEY` | 会话密钥，生产必须修改 |
| `DATABASE_URL` | 数据库连接串 |
| `REDIS_URL` | Redis 连接串 |
| `AUTH_ENABLED` | 是否启用认证 |
| `AUTH_ALLOW_REGISTRATION` | 是否允许注册 |
| `DEFAULT_MODEL_PROVIDER` | 默认模型提供商 |
| `DEFAULT_MODEL_NAME` | 默认模型名称 |
| `SKILL_RUNNER_INTERNAL_TOKEN` | 技能运行器内部通信令牌，生产必须设置随机值 |

### 构建镜像

```bash
# 全量构建 + 推送（-Push 必须是已登记在版本映射表的发布版本）
.\scripts\build.ps1 -Version v2.4 -Push

# 只构建并推送 backend
.\scripts\build.ps1 -Only backend -Version v2.4 -Push

# 仅推送（不重新构建）
.\scripts\build.ps1 -SkipBuild -Only backend -Version v2.4 -Push
```

更多构建参数参见 `scripts/build.ps1` 顶部注释。

### 更新部署

生产更新必须走发版脚本，不要直接 `pull && up -d`（那样会跳过数据库迁移）：

```bash
bash scripts/deploy-v2-remote.sh v2.7
```

脚本顺序：版本防呆 → 拉取 web/backend 镜像 → 用新镜像执行一次性 `migrations`
服务（先于服务重启，避免新代码跑在旧表结构上）→ 重建 web/backend/worker。
`--no-deps` 保证不触碰 db/redis/minio 等基础服务；迁移失败会立即中止发版。

### 备份

```bash
# 备份数据库
docker compose exec -T db pg_dump -U postgres qianzhi > backup.sql

# 备份 MinIO 数据
docker compose cp minio:/data ./minio-backup
```
