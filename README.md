# 千智（Qianzhi）· v3

> **面向个人效率与企业 AI 应用交付的开源自托管 AgentOS 平台，以及零 LangChain / LangGraph 依赖的嵌入式 Python Agent Runtime & Harness SDK（`qianzhi-harness`）。**

千智同时解决两件事：
1. **对开发者**：提供独立开源的嵌入式 Python SDK [qianzhi-harness](https://github.com/hqh0421/qianzhi-harness)（v0.2.0 · Apache-2.0），不部署重型服务端即可直连 Ollama / OpenAI 兼容模型快速构建可控 Agent 应用；
2. **对团队与企业**：提供完整的自托管 AgentOS 平台（Next.js + FastAPI + Celery + PostgreSQL + Redis + MinIO），覆盖工作区隔离、双轨编排、RAG/OCR、代码沙箱、浏览器 RPA、MCP 协议接入、Harness RSI 评测与可观测闭环。

---

## 核心特性

- **自研零上游 Agent 内核**：彻底摘除 LangChain / LangGraph 依赖，内置前缀缓存友好报文协议、确定性五层 Harness 装配（`repair → structure → context → summarization → memory`）、悬空 `tool_calls` 自动修补、长输出头尾截断、软硬步数预算与停滞熔断。
- **双轨执行范式（Agent Harness + 确定性 Workflow）**：开放式探索任务走 ReAct / Plan-and-Execute + Harness 护栏；强管控业务流程走可视化 Workflow + Checkpoint + 显式取消/重试，两者共享统一权限、审批、事件与恢复语义。
- **可信执行与人工审批（HITL）**：支持审批挂起与恢复、跨进程租约 / fencing token、独立工具事务与持久事件游标重放；凭据与授权由平台强制，不依赖 Prompt 约束。
- **嵌入式 Python SDK（`qianzhi-harness` v0.2.0）**：内置 `AgentLoop`、`SqliteAgentStore`、`OpenAICompatibleChatModel`、`BudgetGuardMiddleware`、`GuardrailMiddleware`、三档模型能力配置（`guarded` / `balanced` / `autonomous`）与四大标准范式（`run_react`、`run_plan_and_execute`、`run_structured_step`、`run_verify_refine`）。
- **企业级全栈能力**：多工作区与 RBAC、知识库 RAG + PaddleOCR 版面解析、MinIO 文件资产、MCP 协议与 CLI/MCP 远端接入、隔离代码沙箱、Steel Browser + RPA Worker、Harness RSI 评测回归、OpenTelemetry GenAI 观测映射与支付宝网页支付计费模块。
- **模型无关 & 私有化部署**：支持 OpenAI、Anthropic、本地 Ollama 与任意 OpenAI 兼容网关，支持 BYOK 加密与 Docker Compose 一键编排。

---

## 总体架构

```mermaid
flowchart TD
    SDK["嵌入式 SDK · qianzhi-harness (独立仓 v0.2.0)"] --> LLM["模型网关 (OpenAI / Anthropic / Ollama / 兼容端点)"]
    WEB["Web 工作台 · Next.js (frontend/)"] --> API["控制与运行面 · FastAPI (backend/)"]
    MCP["外部系统 / IDE · CLI & MCP"] --> API
    API --> KERNEL["自研 Agent 内核 (engine / harness) + Workflow 引擎"]
    KERNEL --> LLM
    API --> WORKER["异步执行 · Celery Worker"]
    KERNEL --> PG["PostgreSQL + pgvector"]
    API --> REDIS["Redis"]
    API --> MINIO["MinIO 对象存储"]
    KERNEL --> SANDBOX["隔离代码沙箱 & Skill Runner"]
    KERNEL --> RPA["Steel Browser & RPA Worker"]
```

---

## 快速开始

### 方式一：仅使用嵌入式 Python SDK（`qianzhi-harness`，推荐）

无需部署 PostgreSQL、Redis 或 Docker，本地 Python 3.12+ 即可快速构建 Agent：

```powershell
# 从 GitHub 安装
pip install git+https://github.com/hqh0421/qianzhi-harness.git

# 或从 Gitee 镜像安装（国内推荐）
pip install git+https://gitee.com/xiaohuanghexiaofu/qianzhi-harness.git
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

更多说明、源码与完整示例见独立仓库：[GitHub](https://github.com/hqh0421/qianzhi-harness) / [Gitee 镜像](https://gitee.com/xiaohuanghexiaofu/qianzhi-harness)（Apache-2.0）。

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
# V1 封板基线回归（非浏览器门禁）
.\scripts\accept-v1.ps1 -SkipBrowser

# 后端 CI 质量门禁（Alembic + pytest + 增量 ruff）
bash scripts/ci-gate.sh

# 构建多容器发布包
.\scripts\build.ps1 -Version 1.0.0 -Save
```

脚本与容器说明见 [scripts/README.md](scripts/README.md) 与 [docker/README.md](docker/README.md)。

---

## 仓库目录

```text
frontend/                  Next.js 前端工作台
backend/                   FastAPI、Celery、Agent/Workflow 内核、Alembic 迁移与测试
docker/                    开发与交付 Compose、数据库基线与运行时配置
scripts/                   启动、停止、验收、CI 门禁与构建脚本
.workflow/                 Gitee Go CI 流水线定义
doc/                       产品规划、技术架构、进度与验收文档
```

> - 嵌入式 Python SDK `qianzhi-harness` 已拆分为独立开源仓库（[GitHub](https://github.com/hqh0421/qianzhi-harness) / [Gitee](https://gitee.com/xiaohuanghexiaofu/qianzhi-harness)，Apache-2.0），供千智系各产品统一以依赖方式引入；
> - 远程系统或 IDE 对千智平台的调用统一通过 **CLI / MCP** 接入，原远端 HTTP 瘦客户端 `sdk/` 已移除，避免与嵌入式 `qianzhi-harness` SDK 产生歧义。

---

## 文档导航

- [项目文档总入口](doc/README.md)
- [产品方向总纲](doc/prd/PRODUCT_DIRECTION.md)
- [Agent Engine / Harness SDK 路线图](doc/product/agent-engine-sdk-roadmap.md)
- [V1 封板范围](doc/prd/v1/README.md)
- [V2 统一规划](doc/prd/v2/README.md)
- [技术架构索引](doc/tech/README.md)
- [代码事实基线](doc/CODE_SYNC_BASELINE.md)
- [项目进度与验收证据](doc/progress/PROJECT_STATUS.md)

代码、数据库迁移与自动化测试是最终事实来源；文档与实现冲突时请以代码为准并同步修正文档。

---

## 贡献与安全说明

- 提交 PR 前请确保相关单元测试与代码检查通过（`bash scripts/ci-gate.sh` 或对应模块 `pytest` / `ruff`）。
- 切勿提交 `.env`、`.alipay-sandbox.*`、私钥或任何真实客户数据；发现安全漏洞请通过私密渠道联系维护者，勿在公开 Issue 中披露利用细节。

## 开源许可（License）

当前仓库根目录**尚未提交 `LICENSE` 文件**（按 [路线图](doc/product/agent-engine-sdk-roadmap.md) 规划拟对公用核心包采用 **Apache-2.0**）。请在将仓库切换为公开开源前完成许可证选择、依赖/第三方素材权属与密钥扫描，并补齐根目录 `LICENSE` 文件。
