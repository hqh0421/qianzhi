# 千智（Qianzhi）· v3

[English](README.md) | **简体中文**

**千智平台许可：[AGPL-3.0-only](LICENSE)** · 独立 SDK [qianzhi-harness](https://github.com/hqh0421/qianzhi-harness)：Apache-2.0

面向个人效率、团队知识与业务应用的自托管 AgentOS，用于构建智能体应用和可控 AI 工作流。

## 为什么选择千智

- **双轨执行。** 智能体探索与确定性工作流共享运行基础设施，根据任务选择合适的执行方式。
- **运行时控制。** 平台包含工作区身份与权限、检查点、人工审批与取消、工具策略和持久化执行记录。
- **连接业务上下文。** 知识库检索、文档 OCR、文件存储、模型配置、MCP、受控技能、浏览器自动化及工作区数据表。
- **自托管与集成。** Next.js 网页工作台与 FastAPI 接口，配套 Celery 后台任务和 Docker Compose 基础设施。

面向无需部署完整平台的开发者，独立的 [qianzhi-harness SDK](https://github.com/hqh0421/qianzhi-harness) 提供可嵌入的 Python 智能体能力。

## 架构

![千智平台逻辑架构图](assets/architecture.svg)

网页工作台与远程 MCP 客户端访问 API。后端与后台任务共享智能体执行、工作流协调、知识和工具等应用模块。Redis 协调 Celery 任务，PostgreSQL 与 MinIO 持久化记录及文件资产。模型端点与工具运行服务独立配置。图示为逻辑职责，并非生产网络拓扑。

## 快速开始

### 本地运行平台

依赖：Git、支持 Compose v2 的 Docker Engine/Desktop，以及运行辅助脚本的 PowerShell。源码质量检查还需要 Python 3.12+ 与 uv；网页构建在容器内使用 Node.js 与 pnpm。

```powershell
git clone https://github.com/hqh0421/qianzhi.git
cd qianzhi
```

首次启动前参考 [Docker 环境变量示例](docker/.env.example) 和 [后端环境变量示例](backend/.env.example) 配置本地环境，自行生成独立密钥和凭据，不要直接使用示例值。必需文件、镜像前置条件和配置方法详见 [Docker 使用说明](docker/README.md)。

```powershell
.\scripts\dev.ps1
```

辅助脚本构建缺失的应用开发镜像并启动 Compose，数据库迁移为启动依赖，后端与网页源码按开发方式挂载。

| 本地入口 | 地址 |
| --- | --- |
| 网页工作台 | http://localhost:3000 |
| 后端 API | http://localhost:18080 |
| Swagger API 文档 | http://localhost:18080/docs |
| MinIO 控制台 | http://localhost:19001 |
| Skill Runner | http://localhost:18295 |
| RPA Worker / Steel Browser | http://localhost:18310 / http://localhost:18300 |

```powershell
docker compose -f .\docker\docker-compose.yaml ps
docker compose -f .\docker\docker-compose.yaml logs -f backend
.\scripts\dev-stop.ps1
```

### 仅使用 Python SDK

独立 [qianzhi-harness](https://github.com/hqh0421/qianzhi-harness) 仓库提供支持版本、安装方法和可运行示例。SDK 独立授权，不等同于平台部署。

## 仓库结构

| 路径 | 职责 |
| --- | --- |
| [frontend/](frontend/) | Next.js 网页工作台、智能体对话、工作流、知识与管理界面 |
| [backend/](backend/) | FastAPI 应用、共享执行模块、数据库迁移与测试 |
| [backend/runtimes/](backend/runtimes/) | OCR 服务、Skill Runner 和 RPA Worker |
| [docker/](docker/) | 开发与交付 Compose 配置 |
| [scripts/](scripts/) | 开发、质量门禁和构建脚本 |
| [docs/](docs/) | 项目文档 |
| [assets/](assets/) | 可编辑项目图示 |

## 开发与验证

在仓库根目录的 bash 环境运行后端质量门禁：

```bash
bash scripts/ci-gate.sh
```

门禁检查 Alembic 迁移头、运行 pytest 并检查改动的后端 Python 文件。数据库或镜像相关检查可能需要额外准备。前端构建与测试命令见 [frontend/package.json](frontend/package.json)。详细说明参见 [脚本指南](scripts/README.md) 与 [技术文档](docs/tech/README.md)。

## 部署与使用边界

开发 Compose 不代表生产安全与高可用保障。生产使用前应正确配置模型和集成端点、限制服务暴露、保护持久化数据，并验证身份、权限、资源消耗、依赖安全和支付集成等能力。参见 [Docker 部署说明](docker/README.md)。

本公开仓库提供平台源码。各功能和集成的成熟度与验证程度不同，以实现代码及测试为准，而非架构示意或项目规划。独立商业授权版本是未来可能的发展方向，不表示相关产品已经发布。

## 贡献与安全

提交变更前阅读 [项目文档](docs/README.md) 并运行适用测试。不要提交实际凭据、密钥、客户数据或本地环境配置。发现安全漏洞请私下联系维护者，不要在公开 Issue 中披露利用细节。

社区参与请参阅 [贡献指南](CONTRIBUTING.md)、[安全政策](SECURITY.md) 和 [行为准则](CODE_OF_CONDUCT.md)。

## 开源许可（License）

- 千智平台自有代码采用 **GNU Affero General Public License v3.0 only（AGPL-3.0-only）** 开源许可，完整条款见 [LICENSE](LICENSE)，其中第 13 条规定了远程网络交互的相关义务。
- 独立嵌入式 SDK [qianzhi-harness](https://github.com/hqh0421/qianzhi-harness) 已采用 **Apache License 2.0** 开源。
- 在遵守 AGPL 条款的前提下允许商业使用；平台代码的其他商业授权只能通过与相应权利人另行签订书面协议取得。本仓库不自动授予任何 AGPL 义务的商业豁免。
- 第三方组件、资源与随附材料继续适用各自原有许可及声明，保留其许可证与 NOTICE 文件。独立 SDK 的 Apache-2.0 许可不自动适用于平台。
