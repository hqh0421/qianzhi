# Qianzhi 千智

千智是面向企业场景的 AI Agent 与工作流平台。V1 功能和工程基线已封板；后续生产化、
企业治理和高码 Agent 能力统一进入 V2。

## 开发环境

要求：Docker Desktop、Python 3.12、uv、Node.js 22、pnpm 10 和 PowerShell。

```powershell
.\scripts\dev.ps1
```

脚本会启动 PostgreSQL、Redis、MinIO、SearXNG、Sandbox、Skill Runner、PaddleOCR、
Steel Browser 和 RPA Worker，并在独立终端启动 FastAPI、Celery Worker 和 Next.js。

| 服务 | 地址 |
| :--- | :--- |
| 前端 | http://localhost:3000 |
| 后端 API | http://localhost:18080 |
| Swagger | http://localhost:18080/docs |
| MinIO Console | http://localhost:19001 |
| SearXNG | http://localhost:18888 |
| Steel Browser | http://localhost:18300 |
| RPA Worker | http://localhost:18310 |

停止开发环境：

```powershell
.\scripts\dev-stop.ps1
```

## V1 封板验收

开发环境启动后执行：

```powershell
pnpm accept:v1
```

只运行非浏览器门禁：

```powershell
.\scripts\accept-v1.ps1 -SkipBrowser
```

验收包含数据库迁移一致性、后端关键回归、前端类型检查和可选真实浏览器主链。

## 发布构建

```powershell
.\scripts\build.ps1 -Version 1.0.0 -Save
```

发布采用多容器 Bundle；详细参数和运维命令见 [scripts/README.md](scripts/README.md) 与
[docker/README.md](docker/README.md)。

## 目录

```text
frontend/          Next.js 前端
backend/           FastAPI、Celery、Agent/Workflow 内核、迁移和测试
packages/qianzhi-harness/  千智统一自研 Agent Runtime & Harness Python SDK（v0.2.0）
docker/            开发与交付 Compose
scripts/           启动、停止、验收和构建脚本
doc/               产品、技术、进度和参考文档
agent-scenarios/   Agent Harness 内部演示场景
```

## 文档入口

- [项目文档总入口](doc/README.md)
- [V1 封板范围](doc/prd/v1/README.md)
- [V2 统一规划](doc/prd/v2/README.md)
- [代码事实基线](doc/CODE_SYNC_BASELINE.md)
- [项目状态与验收证据](doc/progress/PROJECT_STATUS.md)
- [技术架构索引](doc/tech/README.md)

代码、数据库迁移和自动化测试是最终事实来源；文档与实现冲突时先修正文档。
