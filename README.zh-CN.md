# 千智（Qianzhi）· v3

[English](README.md) | **简体中文**

**千智平台许可：[AGPL-3.0-only](LICENSE)** · 独立 SDK [qianzhi-harness](https://github.com/hqh0421/qianzhi-harness)：Apache-2.0

> **面向个人效率与企业 AI 应用交付的自托管 AgentOS 平台，配套轻薄嵌入式 Python Agent Harness（[`qianzhi-harness`](https://github.com/hqh0421/qianzhi-harness)）。**

千智同时解决两件事：
1. **对开发者**：提供独立开源的轻薄嵌入式 Python Agent Harness [qianzhi-harness](https://github.com/hqh0421/qianzhi-harness)（v0.2.0），无需部署重型服务端即可直连 Ollama / OpenAI 兼容模型快速构建可控 Agent 应用；
2. **对团队与企业**：提供完整的自托管 AgentOS 平台（Next.js + FastAPI + Celery + PostgreSQL + Redis + MinIO），覆盖工作区隔离、双轨编排、RAG/OCR、代码沙箱、浏览器 RPA、MCP 协议接入、Harness RSI 评测与可观测闭环。

千智平台另可通过独立协议安排商业授权，见文末许可说明。各模块的实现状态与验收边界以现行项目进度和代码基线为准。

---

## 核心特性

- **轻薄自研 Agent Harness 内核**：全新设计的轻量化线性执行循环，内置前缀缓存友好报文协议、确定性五层 Harness 装配（`repair → structure → context → summarization → memory`）、悬空 `tool_calls` 自动修补、长输出头尾截断、软硬步数预算与停滞熔断。
- **双轨执行范式（Agent Harness + 确定性 Workflow）**：开放式探索任务走 ReAct / Plan-and-Execute + Harness 护栏；强管控业务流程走可视化 Workflow + Checkpoint + 显式取消/重试，两者共享统一权限、审批、事件与恢复语义。
- **可信执行与人工审批（HITL）**：支持审批挂起与恢复、跨进程租约 / fencing token、独立工具事务与持久事件游标重放；凭据与授权由平台强制，不依赖 Prompt 约束。
- **独立开源嵌入式 SDK（[`qianzhi-harness`](https://github.com/hqh0421/qianzhi-harness) v0.2.0）**：内置 `AgentLoop`、`SqliteAgentStore`、`OpenAICompatibleChatModel`、`BudgetGuardMiddleware`、`GuardrailMiddleware`、三档模型能力配置（`guarded` / `balanced` / `autonomous`）与四大标准范式（`run_react`、`run_plan_and_execute`、`run_structured_step`、`run_verify_refine`）。
- **企业级全栈能力**：多工作区与 RBAC、知识库 RAG + PaddleOCR 版面解析、MinIO 文件资产、MCP 协议与 CLI/MCP 远端接入、隔离代码沙箱、Steel Browser + RPA Worker、Harness RSI 评测回归、OpenTelemetry GenAI 观测映射与支付宝网页支付计费模块。各模块验收状态以现行证据为准，支付模块不代表真实生产支付验收。
- **模型无关 & 私有化部署**：支持 OpenAI、Anthropic、本地 Ollama 与任意 OpenAI 兼容网关，支持 BYOK 加密与 Docker Compose 一键编排。

---

## 总体架构

<p align="center">
  <img src="assets/architecture.svg" alt="千智 Qianzhi 总体架构图" width="100%" />
</p>

---

## 快速开始

### 方式一：仅使用嵌入式 Python Agent Harness（`qianzhi-harness`，推荐）

无需部署 PostgreSQL、Redis 或 Docker，本地 Python 3.12+ 即可快速构建 Agent：

```powershell
pip install git+https://github.com/hqh0421/qianzhi-harness.git
```

最小可运行示例（直连本地 Ollama 或任意 OpenAI 兼容端点）：

```python
import asyncio
from qianzhi_harness import (
    OpenAICompatibleChatModel,
    SqliteAgentStore,
    run_react,
)

async def main() -> None:
    store = SqliteAgentStore(".qianzhi_agent.db")
    await store.setup()

    model = OpenAICompatibleChatModel(
        base_url="http://127.0.0.1:11434/v1",
        model="qwen2.5-coder:14b",
        api_key="ollama",
    )

    state = await run_react(
        model=model,
        prompt="用三句话总结如何保障 Agent 工具调用的幂等性。",
        checkpointer=store,
        thread_id="demo-001",
        profile="balanced",
        max_steps=6,
    )
    print(state["messages"][-1].content)

asyncio.run(main())
```

运行前请启动 Ollama 并确保相应模型可用。更多说明、源码与完整示例见独立仓库：[hqh0421/qianzhi-harness](https://github.com/hqh0421/qianzhi-harness)。

### 方式二：启动完整千智平台（本地开发）

前置要求：**Docker Desktop**、**Python 3.12**、**uv**、**Node.js 22**、**pnpm 10**、**PowerShell**。

```powershell
.\scripts\dev.ps1
```

脚本会拉起 PostgreSQL、Redis、MinIO、SearXNG、Sandbox、Skill Runner、PaddleOCR、Steel Browser 和 RPA Worker，并在独立终端启动 FastAPI、Celery Worker 和 Next.js。

| 服务 | 地址 |
| :--- | :--- |
| 前端工作台 | http://localhost:3000 |
| 后端 API | http://localhost:18080 |
| Swagger 文档 | http://localhost:18080/docs |
| MinIO Console | http://localhost:19001 |
| SearXNG | http://localhost:18888 |
| Steel Browser | http://localhost:18300 |
| RPA Worker | http://localhost:18310 |

停止开发环境：

```powershell
.\scripts\dev-stop.ps1
```

### 验收与打包

```powershell
# 后端 CI 质量门禁（Alembic + pytest + 增量 ruff）
bash scripts/ci-gate.sh

# 查看已登记发布版本的构建方案（不触发发布）
$releaseVersion = Read-Host "已登记的发布版本"
.\scripts\build.ps1 -Version $releaseVersion -DryRun
```

脚本与容器说明见 [scripts/README.md](scripts/README.md) 与 [docker/README.md](docker/README.md)。

---

## 仓库目录

```text
assets/                    架构图与开源展示素材
frontend/                  Next.js 前端工作台
backend/                   FastAPI、Celery、Agent/Workflow 内核、Alembic 迁移与测试
docker/                    开发与交付 Compose、数据库基线与运行时配置
scripts/                   启动、停止、验收、CI 门禁与构建脚本
.workflow/                 CI 流水线定义
docs/                       产品规划、技术架构、进度与验收文档
```

> - 嵌入式 Python Agent Harness `qianzhi-harness` 已拆分为独立开源仓库（[hqh0421/qianzhi-harness](https://github.com/hqh0421/qianzhi-harness)），供千智系各产品统一以依赖方式引入；
> - 远程系统或 IDE 对千智平台的调用统一通过 **CLI / MCP** 接入，原远端 HTTP 瘦客户端 `sdk/` 已移除，避免与嵌入式 `qianzhi-harness` 产生歧义。

---

## 文档导航

- [项目文档总入口](docs/README.md)
- [产品方向总纲](docs/prd/PRODUCT_DIRECTION.md)
- [Agent Engine / Harness SDK 路线图](docs/product/agent-engine-sdk-roadmap.md)
- [V3 产品文档](docs/prd/README.md)
- [V3 现行上下文白名单](docs/ACTIVE_DOCUMENTS.md)
- [技术架构索引](docs/tech/README.md)
- [代码事实基线](docs/CODE_SYNC_BASELINE.md)
- [项目进度与验收证据](docs/progress/PROJECT_STATUS.md)

代码、数据库迁移与自动化测试是最终事实来源；文档与实现冲突时请以代码为准并同步修正文档。

---

## 贡献与安全说明

- 提交 PR 前请确保相关单元测试与代码检查通过（`bash scripts/ci-gate.sh` 或对应模块 `pytest` / `ruff`）。
- 切勿提交 `.env`、`.alipay-sandbox.*`、私钥或任何真实客户数据；发现安全漏洞请通过私密渠道联系维护者，勿在公开 Issue 中披露利用细节。

## 开源许可（License）

- 千智平台自有代码采用 **GNU Affero General Public License v3.0 only（AGPL-3.0-only）** 开源许可，完整条款见 [LICENSE](LICENSE)，其中第 13 条规定了远程网络交互的相关义务。
- 独立嵌入式 SDK [qianzhi-harness](https://github.com/hqh0421/qianzhi-harness) 已采用 **Apache License 2.0** 开源。
- 在遵守 AGPL 条款的前提下允许商业使用；平台代码的其他商业授权只能通过与相应权利人另行签订书面协议取得。本仓库不自动授予任何 AGPL 义务的商业豁免。
- 第三方组件、资源与随附材料继续适用各自原有许可及声明，保留其许可证与 NOTICE 文件。独立 SDK 的 Apache-2.0 许可不自动适用于平台。
