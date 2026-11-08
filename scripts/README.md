# Qianzhi 脚本

所有脚本从仓库根目录运行。容器化开发只要求 Docker Desktop、Compose v2 和 PowerShell；
Python、uv、Node.js 与 pnpm 版本由开发镜像统一提供。

## 开发启动

```powershell
.\scripts\dev.ps1
```

可选 Gmail OAuth 代理：

```powershell
.\scripts\dev.ps1 -OAuthProxyUrl "http://127.0.0.1:12334"
```

启动脚本会先用 `docker image inspect` 检查四个自建 `:dev` 镜像，缺少哪个就显式构建哪个；全部存在时
跳过构建。随后使用 `up --no-build` 启动，因此不会尝试从镜像仓库拉取开发标签。启动内容包括基础设施、
FastAPI、Celery Worker、Next.js、Skill Runner 和 RPA Worker。主要地址为：

| 服务 | 地址 |
| :--- | :--- |
| 前端 | http://localhost:3000 |
| 后端 / Swagger | http://localhost:18080 / http://localhost:18080/docs |
| PostgreSQL | localhost:15432 |
| Redis | localhost:16379 |
| MinIO API / Console | localhost:19000 / http://localhost:19001 |
| Sandbox / Skill Runner | http://localhost:18194 / http://localhost:18295 |
| SearXNG / PaddleOCR | http://localhost:18888 / http://localhost:18765 |

数据库迁移由一次性 `migrations` 容器执行。Backend、迁移与 Celery 共用
`qianzhi-backend:dev`；Web 使用 `qianzhi-web:dev`。脚本只预检 Docker Compose v2。

Backend 与 Web 源码修改由容器自动热重载，不需要重新构建镜像。Skill Runner 与 RPA Worker
挂载业务源码，但不启用内部 watcher，修改后执行：

Skill Runner 与 RPA Worker 在开发 Compose 中挂载业务源码，但不启用容器内热重载。修改
`backend/runtimes/skill_runner/qianzhi_skill_runner/` 或 `backend/runtimes/rpa_worker/server.mjs` 后执行：

```powershell
docker compose -f .\docker\docker-compose.yaml restart qianzhi-skill-runner rpa-worker
```

修改 `pyproject.toml`、`package.json`、锁文件或 Dockerfile 后，必须重新构建对应服务：

```powershell
docker compose -f .\docker\docker-compose.yaml up -d --build backend worker migrations
docker compose -f .\docker\docker-compose.yaml up -d --build web
docker compose -f .\docker\docker-compose.yaml up -d --build qianzhi-skill-runner rpa-worker
```

开发镜像不要由生产 `v1` 镜像重新打标签代替：开发目标包含热重载和开发依赖，而生产目标只包含运行依赖。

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

## 远程更新部署（v2）

在**已按 docker/README.md「生产部署」启动**的服务器上运行（bash）：

```bash
bash scripts/deploy-v2-remote.sh
```

可选指定镜像 tag（默认按 docker-compose.bundle.yaml 声明拉取；web/backend 由
build.ps1 锁步发布、同 tag，worker 共用 backend 镜像）：

```bash
bash scripts/deploy-v2-remote.sh v1.2
```

tag 覆盖经 compose 变量 `${APP_IMAGE_TAG:-...}` 实现，只对本次部署生效；compose
文件仍是长期事实源，正式换版时应同步更新 bundle compose（或在服务器 `docker/.env`
设 `APP_IMAGE_TAG`）。

流程：拉取 web、backend 最新镜像（worker 与 backend 共用镜像）→ 重建 web、backend、worker
三个容器（`--no-deps`，不动 db/redis 等基础服务）→ 在 `qianzhi-backend` 容器内执行
`uv run python -m alembic upgrade head` 升级数据库。任一步失败立即中止；仅用于增量更新，
首次部署仍按 docker/README.md 全量启动。注意 rpa-worker、steel-browser 不在本脚本
更新范围内，需要时参照脚本内注释追加。

## 内部脚本

`dev-celery-worker.ps1` 由 `dev.ps1` 调用，不作为独立用户入口。

## 文档治理脚本

以下 `.mjs` 文件是使用 Node.js ES Module 格式编写的文档维护工具，不是产品运行代码或烟测脚本：

| 脚本 | 用途 |
| :--- | :--- |
| `standardize-docs.mjs` | 维护 `doc/tech` 模块目录、修复迁移后的文档引用，并为 `doc/` 下文档补齐统一版本元数据 |
| `check-markdown-links.mjs` | 扫描 `doc/` 下 Markdown 本地链接，发现不存在的目标时返回失败状态 |

统一执行入口：

```powershell
pnpm docs:standardize
pnpm docs:check
```

历史 RPA 基础设施和产品层登录烟测脚本已在验收完成后删除。后续持续回归由自动化测试和部署验收门禁承接。
