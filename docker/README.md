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

本地开发模式下，前端和后端均以源码挂载方式运行，支持热重载。

### 前置条件

- Docker & Docker Compose
- 项目代码已 clone 到本地

### 启动

```bash
cd docker

# 全部服务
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

# 重启后端（修改后端代码后）
docker compose restart backend worker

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
| Web (Next.js) | 8080 | 前端（热重载） |
| Backend (FastAPI) | 8000 | 后端 API |
| PostgreSQL | 15432 | 数据库 |
| Redis | 16379 | 缓存/消息队列 |
| MinIO | 19000 | 对象存储 |
| Sandbox | 15050 | 代码沙箱 |
| Skill Runner | 18295 | 技能运行器 |
| SearXNG | 18888 | 联网搜索 |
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
# 编辑 .env，设置 SKILL_RUNNER_INTERNAL_TOKEN 为随机值

# 3. 启动
docker compose -f docker-compose.bundle.yaml up -d
```

### 方式二：使用离线 bundle 包

```bash
# 1. 加载镜像
docker load -i images.tar

# 2. 启动
docker compose -f docker-compose.yaml up -d
```

### 环境变量配置

生产环境需要配置以下核心环境变量，可以在 compose 文件中直接设置，或者通过 `.env` 文件挂载。

| 变量 | 说明 |
|------|------|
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
# 全量构建 + 推送
.\scripts\build.ps1 -Version 1.0 -Push

# 只构建并推送 backend
.\scripts\build.ps1 -Only backend -Push

# 仅推送（不重新构建）
.\scripts\build.ps1 -SkipBuild -Push
```

更多构建参数参见 `scripts/build.ps1` 顶部注释。

### 更新部署

```bash
# 拉取最新镜像
docker compose -f docker-compose.bundle.yaml pull

# 重启服务
docker compose -f docker-compose.bundle.yaml up -d
```

### 备份

```bash
# 备份数据库
docker compose exec -T db pg_dump -U postgres qianzhi > backup.sql

# 备份 MinIO 数据
docker compose cp minio:/data ./minio-backup
```
