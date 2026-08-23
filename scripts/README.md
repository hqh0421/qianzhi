# Qianzhi Scripts

本目录包含 Qianzhi 项目的开发和构建脚本。

## 前置要求

- **Docker Desktop**：运行数据库、缓存等基础设施
- **Python 3.12+**：后端开发环境
- **uv**：Python 包管理器
- **Node.js 22+**：前端开发环境
- **pnpm**：Node.js 包管理器
- **PowerShell**：Windows 环境
- **阿里云镜像仓库账号**：用于推送镜像（如需）

## 脚本说明

### 1. `dev.ps1` - 启动本地开发环境

一键启动完整的本地开发环境，包括：

- Docker 基础设施（PostgreSQL、Redis、MinIO、SearXNG、Dify Sandbox、PaddleOCR）
- 后端 FastAPI（带热重载）
- Celery Worker（带文件监控重载）
- 前端 Next.js（带热重载）

**用法：

```powershell
# 在项目根目录执行
.\scripts\dev.ps1
```

Gmail OAuth 需要通过本机 HTTP 代理访问 Google 时，显式传入代理地址；该代理只用于 Gmail 的令牌兑换、刷新和撤销，不影响数据库、前端或其他后端请求：

```powershell
.\scripts\dev.ps1 -OAuthProxyUrl "http://127.0.0.1:12334"
```

Google OAuth 回调地址由脚本统一设置为 `http://localhost:3000/api/v1/integrations/oauth/gmail/callback`。该地址必须与 Google Cloud Console 的 Web OAuth 客户端配置完全一致。

若本机长期需要代理，请在 `backend/.env` 设置 `INTEGRATION_OAUTH_PROXY_URL=http://127.0.0.1:12334`。未传入 `-OAuthProxyUrl` 时，启动脚本会保留该本地配置；传入参数时以参数优先。

**启动的服务：

| 服务 | 地址 | 说明 |
|------|------|------|
| 前端 | http://localhost:3000 | Next.js 应用 |
| 后端 API | http://localhost:18080 | FastAPI 服务 |
| Swagger 文档 | http://localhost:18080/docs | API 文档 |
| PostgreSQL | localhost:15432 | 数据库 |
| Redis | localhost:16379 | 缓存/消息队列 |
| MinIO API | localhost:19000 | 对象存储 |
| MinIO Console | http://localhost:19001 | MinIO 管理界面 |
| Dify Sandbox | http://localhost:18194 | 代码执行沙箱 |
| SearXNG | http://localhost:18888 | 搜索引擎 |
| PaddleOCR | http://localhost:18765 | OCR 服务 |

**注意：

- 首次运行会自动创建 Python 虚拟环境和安装依赖
- 会打开 3 个新的 PowerShell 窗口分别运行后端、Celery Worker 和前端
- 数据库迁移会自动执行

---

### 2. `dev-stop.ps1` - 停止本地开发环境

停止所有开发服务，包括：

- 后端 FastAPI 进程
- Celery Worker 进程
- 前端 Next.js 进程
- Docker 服务

**用法：

```powershell
# 在项目根目录执行
.\scripts\dev-stop.ps1
```

---

### 3. `dev-celery-worker.ps1` - Celery Worker 启动脚本（内部使用）

这是一个内部脚本，被 `dev.ps1` 调用，用于启动 Celery Worker。不需要直接使用。

---

### 4. `accept-v1.ps1` - V1 平台整体验收

在开发环境启动后执行一套可重复门禁：Alembic 单 head、真实数据库升级、ORM/迁移差异、
后端关键回归、前端类型检查，以及注册、登录态恢复、核心模块访问和用户智能体持久化的真实浏览器验收。

```powershell
pnpm accept:v1
```

排查时可以只跑非浏览器门禁，或跳过后端关键回归：

```powershell
.\scripts\accept-v1.ps1 -SkipBrowser
.\scripts\accept-v1.ps1 -SkipBackendTests
```

验收使用唯一测试账号和工作区，不依赖固定演示数据；生成的数据保留用于检查迁移和工作区隔离结果。

---

### 5. `build.ps1` - 构建发布版本 Bundle/推送镜像

构建完整的发布版本，包括：

- 构建自定义 Docker 镜像（后端、前端、Skill Runner）
- 拉取第三方依赖镜像
- 可选：导出完整的 Bundle 包
- 可选：推送镜像到阿里云镜像仓库

**用法：

```powershell
# 在项目根目录执行

# 【默认】只构建到本地 Docker，不导出 Bundle，不推送
.\scripts\build.ps1

# 构建并导出完整 Bundle
.\scripts\build.ps1 -Save

# 构建并推送镜像到远程仓库
.\scripts\build.ps1 -Push

# 指定版本号构建并推送
.\scripts\build.ps1 -Version 1.0.0 -Push

# 不使用缓存构建
.\scripts\build.ps1 -NoCache

# 组合使用：构建、导出、推送
.\scripts\build.ps1 -Version 1.0.0 -Save -Push -NoCache
```

**参数说明：

| 参数 | 说明 |
|------|------|
| `-Version <版本号>` | 指定构建的版本号，默认使用 `v1` |
| `-Save` | 导出完整的 Bundle 包到 `dist/` 目录 |
| `-Push` | 构建完成后推送镜像到阿里云镜像仓库 |
| `-NoCache` | 不使用 Docker 缓存，重新构建 |

---

### 镜像仓库配置

当前已配置的阿里云镜像仓库：

- **Registry**：`crpi-li5klpxia1drjg7b.cn-hangzhou.personal.cr.aliyuncs.com`
- **Namespace**：`qianzhi0127`
- **Username**：`hqhsec`

推送的镜像名称格式：
- `crpi-li5klpxia1drjg7b.cn-hangzhou.personal.cr.aliyuncs.com/qianzhi0127/qianzhi-backend:v1`
- `crpi-li5klpxia1drjg7b.cn-hangzhou.personal.cr.aliyuncs.com/qianzhi0127/qianzhi-web:v1`
- `crpi-li5klpxia1drjg7b.cn-hangzhou.personal.cr.aliyuncs.com/qianzhi0127/qianzhi-skill-runner:v1`

**推送前请先登录：
```powershell
docker login --username=hqhsec crpi-li5klpxia1drjg7b.cn-hangzhou.personal.cr.aliyuncs.com
```

---

### 两种模式对比

#### 模式 1：只构建（默认，不带 `-Save`/`-Push`）

```powershell
.\scripts\build.ps1
```

**产物：
- ✅ 构建到本地 Docker 的镜像：
  - `qianzhi-backend:v1`（**会覆盖旧的**）
  - `qianzhi-web:v1`（**会覆盖旧的**）
  - `qianzhi-skill-runner:v1`（**会覆盖旧的**）
- ✅ 拉取到本地的第三方镜像
- ❌ **不会**生成 `dist/` 目录
- ❌ **不会**生成 Bundle 包
- ❌ **不会**推送到远程仓库

**注意：
- 旧的 `:v1` 镜像会变成 `<none>:<none>`（悬空镜像）
- 可以用 `docker image prune` 清理悬空镜像

**用途：
- 本地测试镜像是否能正常构建
- 使用 `docker/docker-compose.bundle.yaml` 本地启动生产环境
- 准备镜像以便后续推送

---

#### 模式 2：构建+导出（带 `-Save`）

```powershell
.\scripts\build.ps1 -Save
```

**产物：
- ✅ 构建到本地 Docker 的镜像（同模式 1，会覆盖）
- ✅ 在 `dist/` 目录生成：
  - `qianzhi-stack-<版本号>/`：解压后的 Bundle
  - `qianzhi-stack-<版本号>/images.tar`：所有镜像的 tar 包
  - `qianzhi-stack-<版本号>/docker-compose.yaml`：生产环境 compose
  - `qianzhi-stack-<版本号>/nginx/nginx.conf`：Nginx 配置
  - `qianzhi-stack-<版本号>/volumes/sandbox/`：沙箱配置
  - `qianzhi-stack-<版本号>.zip`：完整压缩包

**如果指定了 `-Version`：
- 会额外打一个版本标签，例如 `qianzhi-backend:1.0.0`
- 两个标签（`:v1` 和 `:1.0.0`）都会指向新镜像

**用途：
- 分发给其他服务器部署
- 离线环境安装
- 版本归档

---

#### 模式 3：构建+推送（带 `-Push`）

```powershell
.\scripts\build.ps1 -Push
```

**产物：
- ✅ 构建到本地 Docker 的镜像（同模式 1，会覆盖）
- ✅ 标记并推送镜像到阿里云仓库：
  - `crpi-li5klpxia1drjg7b.cn-hangzhou.personal.cr.aliyuncs.com/qianzhi0127/qianzhi-backend:v1`
  - `crpi-li5klpxia1drjg7b.cn-hangzhou.personal.cr.aliyuncs.com/qianzhi0127/qianzhi-web:v1`
  - `crpi-li5klpxia1drjg7b.cn-hangzhou.personal.cr.aliyuncs.com/qianzhi0127/qianzhi-skill-runner:v1`
- 如果指定 `-Version`，还会推送版本标签

**注意：
- 推送前必须先登录到镜像仓库
- 推送顺序：先标记远程镜像，再逐个推送

**用途：
- 保存镜像到远程仓库，便于其他服务器拉取部署
- 版本管理和发布

---

## 开发工作流

### 日常开发

```powershell
# 1. 启动开发环境
.\scripts\dev.ps1

# 本机代理访问 Google OAuth（可选）
.\scripts\dev.ps1 -OAuthProxyUrl "http://127.0.0.1:12334"

# 2. 在浏览器打开 http://localhost:3000 开发

# 3. 完成开发后停止环境
.\scripts\dev-stop.ps1
```

### 发布构建并推送

```powershell
# 1. 先登录到镜像仓库
docker login --username=hqhsec crpi-li5klpxia1drjg7b.cn-hangzhou.personal.cr.aliyuncs.com

# 2. 构建并推送（带版本号）
.\scripts\build.ps1 -Version 1.0.0 -Push

# 3. (可选) 同时导出 Bundle
.\scripts\build.ps1 -Version 1.0.0 -Save -Push

# 4. 在 dist/ 目录找到发布包
```

## 常见问题

### Docker Desktop 未运行

运行 `dev.ps1` 时提示 Docker 失败，请确保 Docker Desktop 已启动。

### 端口被占用

如果端口被占用，可以修改 `docker/docker-compose.yaml` 中的端口映射。

### 依赖安装问题

- 后端依赖：在 `backend/` 目录运行 `uv sync`
- 前端依赖：在 `frontend/` 目录运行 `pnpm install`

### 推送镜像失败

- 确保已登录到镜像仓库
- 检查网络连接
- 确认镜像仓库地址和命名空间配置正确
