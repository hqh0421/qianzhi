# Qianzhi 脚本

所有脚本从仓库根目录运行。开发要求 Docker Desktop、Python 3.12、uv、Node.js 22、
pnpm 10 和 PowerShell。

## 开发启动

```powershell
.\scripts\dev.ps1
```

可选 Gmail OAuth 代理：

```powershell
.\scripts\dev.ps1 -OAuthProxyUrl "http://127.0.0.1:12334"
```

启动内容：Docker 基础设施、FastAPI、Celery Worker 和 Next.js。主要地址为：

| 服务 | 地址 |
| :--- | :--- |
| 前端 | http://localhost:3000 |
| 后端 / Swagger | http://localhost:18080 / http://localhost:18080/docs |
| PostgreSQL | localhost:15432 |
| Redis | localhost:16379 |
| MinIO API / Console | localhost:19000 / http://localhost:19001 |
| Sandbox / Skill Runner | http://localhost:18194 / http://localhost:18295 |
| SearXNG / PaddleOCR | http://localhost:18888 / http://localhost:18765 |

启动前会同步后端开发依赖、升级数据库到 Alembic head，并执行 ORM/迁移差异门禁。
脚本也会预检 Docker Compose v2、uv 和 pnpm；缺失时在启动任何服务前退出。

## 停止

```powershell
.\scripts\dev-stop.ps1
```

脚本只停止本仓库启动的后端、Worker、前端进程和对应 Compose 项目。

## V1 验收

```powershell
pnpm accept:v1
```

可选参数：

```powershell
.\scripts\accept-v1.ps1 -SkipBrowser
.\scripts\accept-v1.ps1 -SkipBackendTests
```

门禁包括 Alembic 单 head、真实数据库升级与差异检查、后端关键回归、前端类型检查，
以及可选的真实浏览器平台主链。

## 构建与交付

```powershell
.\scripts\build.ps1
.\scripts\build.ps1 -Version 1.0.0 -Save
.\scripts\build.ps1 -Version 1.0.0 -Push
```

| 参数 | 含义 |
| :--- | :--- |
| `-Version` | 发布版本标签，默认 `v1` |
| `-Save` | 在 `dist/` 导出离线多容器 Bundle 和 ZIP |
| `-Push` | 推送自研镜像；执行前需自行完成 registry 登录 |
| `-NoCache` | 禁用 Docker 构建缓存 |

交付包的启动、日志、停止和数据卷说明见 [docker/README.md](../docker/README.md)。

## 内部脚本

`dev-celery-worker.ps1` 由 `dev.ps1` 调用，不作为独立用户入口。
