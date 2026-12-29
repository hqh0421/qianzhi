# Qianzhi · v3

**English** | [简体中文](README.zh-CN.md)

**Qianzhi platform license: [AGPL-3.0-only](LICENSE)** · Separate SDK [qianzhi-harness](https://github.com/hqh0421/qianzhi-harness): Apache-2.0

> **A self-hosted AgentOS platform for personal productivity and enterprise AI applications, paired with the lightweight, embeddable Python Agent Harness ([qianzhi-harness](https://github.com/hqh0421/qianzhi-harness)).**

Qianzhi addresses two needs:

1. **For developers:** the standalone open-source [qianzhi-harness](https://github.com/hqh0421/qianzhi-harness) (v0.2.0), a thin, embeddable Python Agent Harness for building controlled agent applications against Ollama or OpenAI-compatible models without deploying a heavyweight server.
2. **For teams and enterprises:** the full self-hosted AgentOS platform (Next.js + FastAPI + Celery + PostgreSQL + Redis + MinIO), with workspace isolation, two execution tracks, RAG/OCR, code sandboxes, browser RPA, MCP integration, Harness RSI evaluation, and observability.

Separate commercial licensing for the Qianzhi platform may be arranged. See [License](#license). Individual features have different acceptance and release states; refer to the current project status and code baseline.

---

## Core features

- **Lightweight Agent Harness core:** a linear execution loop, prefix-cache-friendly message protocol, deterministic five-layer assembly (repair → structure → context → summarization → memory), repair of dangling tool calls, head/tail truncation of long outputs, soft and hard step budgets, and stall detection.
- **Dual-track execution (Agent Harness + deterministic workflow):** open-ended exploration uses ReAct or Plan-and-Execute with Harness guardrails; controlled business processes use visual workflows with checkpoints and explicit cancellation/retry. The tracks share permission, approval, event and recovery semantics.
- **Trusted execution and human-in-the-loop approval (HITL):** approval suspension and resumption, cross-process leases/fencing tokens, independent tool transactions, and durable event-cursor replay. The platform enforces credentials and authorization instead of relying on prompt constraints.
- **Standalone open-source embeddable SDK ([qianzhi-harness](https://github.com/hqh0421/qianzhi-harness) v0.2.0):** AgentLoop, SqliteAgentStore, OpenAICompatibleChatModel, BudgetGuardMiddleware, GuardrailMiddleware, three model profiles (guarded / balanced / autonomous), and four standard patterns: run_react, run_plan_and_execute, run_structured_step and run_verify_refine.
- **Full-stack enterprise capabilities:** multiple workspaces and RBAC; knowledge-base RAG and PaddleOCR document-layout parsing; MinIO file assets; MCP and remote CLI/MCP access; isolated code sandboxes; Steel Browser and RPA Worker; Harness RSI evaluation regression; OpenTelemetry GenAI mapping; and an Alipay web-payment billing module. Feature availability and verification vary; the payment module is not a claim of production payment acceptance.
- **Model flexibility and self-hosting:** OpenAI, Anthropic, local Ollama and OpenAI-compatible gateways; encrypted BYOK and Docker Compose orchestration.

---

## Architecture

<p align="center">
  <img src="assets/architecture.en.svg" alt="Qianzhi AgentOS architecture diagram" width="100%" />
</p>

---

## Quick start

### Option 1: Use only the embeddable Python Agent Harness (recommended)

Python 3.12+ is sufficient to get started without deploying PostgreSQL, Redis or Docker.

```powershell
pip install git+https://github.com/hqh0421/qianzhi-harness.git
```

Minimal example using local Ollama or an OpenAI-compatible endpoint:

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
        prompt="Summarize how to ensure idempotent agent tool calls in three sentences.",
        checkpointer=store,
        thread_id="demo-001",
        profile="balanced",
        max_steps=6,
    )
    print(state["messages"][-1].content)

asyncio.run(main())
```

Start Ollama and ensure the named model is available before running the example. See the standalone repository [hqh0421/qianzhi-harness](https://github.com/hqh0421/qianzhi-harness) for source, documentation and more examples.

### Option 2: Start the full Qianzhi platform (local development)

Prerequisites: **Docker Desktop**, **Python 3.12**, **uv**, **Node.js 22**, **pnpm 10** and **PowerShell**.

```powershell
.\scripts\dev.ps1
```

The script starts PostgreSQL, Redis, MinIO, SearXNG, Sandbox, Skill Runner, PaddleOCR, Steel Browser and RPA Worker, and starts FastAPI, Celery Worker and Next.js in separate terminals.

| Service | Address |
| :--- | :--- |
| Web workspace | http://localhost:3000 |
| Backend API | http://localhost:18080 |
| Swagger documentation | http://localhost:18080/docs |
| MinIO Console | http://localhost:19001 |
| SearXNG | http://localhost:18888 |
| Steel Browser | http://localhost:18300 |
| RPA Worker | http://localhost:18310 |

Stop the development environment:

```powershell
.\scripts\dev-stop.ps1
```

### Acceptance checks and build

```powershell
# Backend CI quality gate (Alembic + pytest + incremental ruff)
bash scripts/ci-gate.sh

# Preview the build plan for a registered release version (does not publish)
$releaseVersion = Read-Host "Registered release version"
.\scripts\build.ps1 -Version $releaseVersion -DryRun
```

See [scripts/README.md](scripts/README.md) and [docker/README.md](docker/README.md) for script and container details.

---

## Repository layout

```text
assets/                    Architecture and project presentation assets
frontend/                  Next.js web workspace
backend/                   FastAPI, Celery, Agent/Workflow core, Alembic migrations, tests
docker/                    Development and delivery Compose, database baseline, runtime config
scripts/                   Start, stop, acceptance, CI gate and build scripts
.workflow/                 CI workflow definitions
docs/                      Product plans, architecture, progress and acceptance documentation
```

> - The Python Harness has been separated into the standalone [hqh0421/qianzhi-harness](https://github.com/hqh0421/qianzhi-harness) repository for reuse as a dependency across the Qianzhi ecosystem.
> - Remote systems and IDEs integrate with the Qianzhi platform via **CLI / MCP**. The former thin remote HTTP client (sdk/) was removed to avoid confusion with the embeddable qianzhi-harness.

---

## Documentation

The main documents are maintained in Chinese:

- [Documentation index](docs/README.md)
- [Product direction](docs/prd/PRODUCT_DIRECTION.md)
- [Agent Engine / Harness SDK roadmap](docs/product/agent-engine-sdk-roadmap.md)
- [V3 product documentation](docs/prd/README.md)
- [V3 active-context allowlist](docs/ACTIVE_DOCUMENTS.md)
- [Technical architecture index](docs/tech/README.md)
- [Source-code baseline](docs/CODE_SYNC_BASELINE.md)
- [Project status and acceptance evidence](docs/progress/PROJECT_STATUS.md)

Source code, database migrations and automated tests remain the final sources of truth. If documentation conflicts with the implementation, follow the code and update the documentation accordingly.

---

## Contributing and security

- Before submitting a PR, run the applicable unit tests and code checks (bash scripts/ci-gate.sh or the relevant pytest / ruff commands).
- Never commit .env files, Alipay sandbox credentials, private keys or actual customer data. Report security vulnerabilities to the maintainer privately; do not publish exploit details in public issues.

## License

- The Qianzhi platform's own code is licensed under the **GNU Affero General Public License v3.0 only (AGPL-3.0-only)**. See [LICENSE](LICENSE) for the full license text, including Section 13 on remote network interaction.
- The standalone SDK [qianzhi-harness](https://github.com/hqh0421/qianzhi-harness) is available under **Apache License 2.0**.
- Commercial use under the AGPL is permitted subject to its terms. Alternative commercial licensing for platform code may be arranged only under a separate written agreement with the applicable rights holders; this repository does not grant any automatic commercial exception to AGPL obligations.
- Third-party components, assets and bundled materials remain subject to their respective original licenses and notices. Their license and NOTICE files are preserved, and the standalone SDK's Apache-2.0 license does not automatically apply to the platform.
