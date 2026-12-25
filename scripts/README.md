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

开发镜像不要由生产镜像重新打标签代替：开发目标包含热重载和开发依赖，而生产目标只包含运行依赖。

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
.\scripts\build.ps1 -Version v2.4              # 构建发布镜像
.\scripts\build.ps1 -Version v2.4 -Save        # 另存离线 Bundle + ZIP
.\scripts\build.ps1 -Version v2.4 -Push        # 另推镜像仓库
.\scripts\build.ps1                            # 本地构建，tag 为 dev-<sha>
.\scripts\build.ps1 -Version v2.4 -DryRun      # 只打印解析结果，不碰 docker
```

| 参数 | 含义 |
| :--- | :--- |
| `-Version` | 发布版本 `v2.4`（也接受 `2.4`）；缺省时依次取 `APP_IMAGE_TAG`、HEAD 上的精确 git tag，都没有则 `dev-<sha>` |
| `-Save` | 在 `dist/qianzhi-stack-<tag>/` 导出离线 Bundle 和 ZIP |
| `-Push` | 推送自研镜像；**必须**是已登记在版本映射表的发布版本 |
| `-Only` | 只构建/推送指定镜像：`backend,web,skill-runner,rpa-worker` |
| `-NoCache` | 禁用 Docker 构建缓存 |
| `-AllowDowngrade` | 允许构建低于已有最高 tag 的版本（重出旧版用） |
| `-DryRun` | 打印 tag 解析、镜像清单与推送开关后退出 |

**镜像 tag 规则（唯一来源：发布版本）**：

- 自研四个镜像只用发布版本作为 tag，例如 `qianzhi-backend:v2.4`。**没有 `v1` / `latest` 浮动别名**——
  分支名、版本号、镜像 tag 三者共用 `v1` 时，线上无法回答"跑的是哪版"。
- 第三方镜像保留上游 tag（`qianzhi-postgres:pg16`、`qianzhi-redis:7-alpine`…），与产品版本解耦，
  换版本不重推基础镜像。
- 构建时通过 `--build-arg APP_VERSION=<tag>` 固化版本，后端 `/health` 直接返回，部署后可核对。
- Bundle 内的 `docker-compose.yaml` 已把 tag 写成具体版本，并附 `VERSION` 文件（版本/提交/构建时间）。
- `-Push` 前置校验：非发布版本拒绝、未在 `docs/product/00-版本与需求映射.md` 登记拒绝、
  低于已有最高 tag 拒绝（除非 `-AllowDowngrade`）、工作区有未提交改动时告警。

交付包的启动、日志、停止和数据卷说明见 [docker/README.md](../docker/README.md)。

## 远程更新部署（v2）

在**已按 docker/README.md「生产部署」启动**的服务器上运行（bash）：

```bash
bash scripts/deploy-v2-remote.sh
```

可选指定镜像 tag（web/backend 由 build.ps1 锁步发布、同 tag，worker 共用 backend 镜像）：

```bash
bash scripts/deploy-v2-remote.sh v2.4
```

**tag 解析优先级**：位置参数 > `APP_IMAGE_TAG` 环境变量 > 按当前分支可达 tag 自动推导 >
拒绝执行。既无 git 又无显式 tag 时脚本会直接失败，不再静默按 compose 默认 tag 部署——
那是"线上跑 v0.4.2 而 compose 默认 v1"这类无声降级的根源。

**内置防呆（对应 omc release-versioning §6）**：

| 防呆 | 行为 |
| :--- | :--- |
| tag 必须存在于 git | 传入 git 里没有的版本号直接拒绝 |
| 禁止版本倒退 | 目标版本低于当前 `qianzhi-web` 容器镜像 tag 时失败，回滚须显式 `ALLOW_DOWNGRADE=1` |
| 同版本重复部署 | 放行，便于重跑 |
| 无法比较的 tag | 如 `v1`、`latest` 给出警告但不阻塞，需人工确认（生产 compose 已不接受此类 tag） |

自测（不触 docker，任意机器可跑）：

```bash
bash scripts/deploy-v2-remote.sh --selftest   # 当前 7/7 通过
```

部署成功后脚本会打印收尾清单：登记 `docs/product/00-版本与需求映射.md`、补 annotated tag、
记录回滚点。**这三步不自动执行**，由发版人确认。

生产 compose 的自研镜像写作 `${APP_IMAGE_TAG:?...}`，**没有默认值**：未指定 tag 时
compose 直接报错，不再静默回落到 `v1`。部署脚本会把目标 tag 导出给 compose 使用。

流程：版本防呆校验 → 拉取 web、backend 最新镜像（worker 与 backend 共用镜像）→ 重建
web、backend、worker 三个容器（`--no-deps`，不动 db/redis 等基础服务）→ 在
`qianzhi-backend` 容器内执行 `uv run python -m alembic upgrade head` 升级数据库。
任一步失败立即中止；仅用于增量更新，首次部署仍按 docker/README.md 全量启动。
注意 rpa-worker、steel-browser 不在本脚本更新范围内，需要时参照脚本内注释追加。

## 质量门禁与端到端脚本

| 脚本 | 用途 |
| :--- | :--- |
| `ci-gate.sh` | 后端 CI 质量门禁：Alembic 单 head、全量 `pytest`、增量 `ruff`、镜像依赖闭包检查与事件循环守卫（输出落盘 `output/ci-gate-last-run.txt`） |
| `event_loop_guard.py` | AST 静态扫描 `backend/app` 的 `async` 函数体内同步阻塞调用（`time.sleep` / `subprocess.*` / `requests.*`），由 `ci-gate.sh` 调用 |
| `e2e_kernel_scenarios.py` | 对已启动栈执行自研 Agent 内核端到端多场景验证（S1–S5），输出 JSON 报告 |
| `seed_mingjian_dataset.py` | 将 `backend/evals/scenarios/` 下的评测任务集同步到明鉴（MingJian/Opik）Dataset |

```bash
bash scripts/ci-gate.sh
```

```powershell
python scripts/event_loop_guard.py backend/app
python scripts/seed_mingjian_dataset.py --dry-run
```

## 文档治理脚本

| 脚本 | 用途 |
| :--- | :--- |
| `check-markdown-links.mjs` | 扫描 `docs/` 下 Markdown 本地链接与文档元数据，发现不存在的目标时返回失败状态 |

统一执行入口：

```powershell
pnpm docs:check
```

历史诊断脚本、一次性烟测脚本与已下线场景脚本已清理；后续持续回归统一收敛至 `backend/tests/`、`ci-gate.sh` 与 `accept-v1.ps1`。
