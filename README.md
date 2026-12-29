# Qianzhi · v3

**English** | [简体中文](README.zh-CN.md)

**Qianzhi platform license: [AGPL-3.0-only](LICENSE)** · Separate SDK [qianzhi-harness](https://github.com/hqh0421/qianzhi-harness): Apache-2.0

Self-hosted AgentOS for building agent applications and controlled AI workflows, from personal productivity to team knowledge and business operations.

## Why Qianzhi

- **Two execution paths.** Agent-based exploration and deterministic workflows share execution infrastructure; use the approach appropriate to the task.
- **Control at the runtime.** Workspace identity and permissions, checkpoints, approval and cancellation, tool policy and durable execution records are represented in the platform.
- **Connect work to context.** Knowledge-base retrieval, document OCR, file storage, model configuration, MCP, managed skills, browser automation and workspace data tables.
- **Self-host and integrate.** A Next.js web workspace and FastAPI endpoints, with Celery background jobs and Docker Compose infrastructure.

The dedicated [qianzhi-harness SDK](https://github.com/hqh0421/qianzhi-harness) is a separate embeddable Python project for developers who do not need the full platform.

## Architecture

![Qianzhi platform logical architecture](assets/architecture.en.svg)

The web workspace and remote MCP clients call the API. Backend and background worker share application modules for agent execution, workflow coordination, knowledge and tools. Redis coordinates Celery jobs; PostgreSQL and MinIO persist records and file assets. Model endpoints and tool runtimes are configured separately. The diagram shows logical responsibilities, not a production network topology.

## Get started

### Run the platform locally

Requirements: Git, Docker Engine/Desktop with Compose v2, PowerShell for the helper script. Source code quality checks also require Python 3.12+ and uv. The web build uses Node.js and pnpm inside the container.

```powershell
git clone https://github.com/hqh0421/qianzhi.git
cd qianzhi
```

Before the first start, configure the local environment using [Docker's example](docker/.env.example) and the [backend example](backend/.env.example); generate unique secrets and credentials rather than deploying example values. Follow [Docker setup](docker/README.md) for required files, image prerequisites and configuration.

```powershell
.\scripts\dev.ps1
```

The helper builds missing application development images and starts Compose. Database migrations run as a startup dependency. Backend and web source changes are mounted for development.

| Local endpoint | Address |
| --- | --- |
| Web workspace | http://localhost:3000 |
| API | http://localhost:18080 |
| Swagger API docs | http://localhost:18080/docs |
| MinIO Console | http://localhost:19001 |
| Skill Runner | http://localhost:18295 |
| RPA Worker / Steel Browser | http://localhost:18310 / http://localhost:18300 |

```powershell
docker compose -f .\docker\docker-compose.yaml ps
docker compose -f .\docker\docker-compose.yaml logs -f backend
.\scripts\dev-stop.ps1
```

### Use only the Python SDK

See [qianzhi-harness](https://github.com/hqh0421/qianzhi-harness) for its supported versions, installation and runnable examples. The SDK is licensed independently and is not the platform deployment.

## Repository layout

| Path | Responsibility |
| --- | --- |
| [frontend/](frontend/) | Next.js workspace, agent chat, workflow, knowledge and administration UI |
| [backend/](backend/) | FastAPI application, shared execution modules, migrations and tests |
| [backend/runtimes/](backend/runtimes/) | OCR service, skill runner and RPA worker |
| [docker/](docker/) | Development and delivery Compose definitions |
| [scripts/](scripts/) | Development, quality gate and build helpers |
| [docs/](docs/) | Project documentation, primarily in Chinese |
| [assets/](assets/) | Editable project diagrams |

## Development and verification

Run the checked-in backend gate from the repository root in a bash environment:

```bash
bash scripts/ci-gate.sh
```

The gate inspects the Alembic migration head, runs pytest and checks changed backend Python files; database-dependent or image-dependent checks may require additional setup. Use [frontend/package.json](frontend/package.json) for frontend build and test commands. See the [script guide](scripts/README.md) and [technical documentation](docs/tech/README.md) for details.

## Deployment and scope

The development Compose stack is not a production security or availability guarantee. Configure model endpoints and integrations, restrict published services, protect persistent data, and validate identity, authorization, resource consumption, dependency security and any payment integration before production use. See [Docker deployment notes](docker/README.md).

This public repository provides the platform source code. Features and integrations can have different maturity and verification levels; code and tests, rather than illustrative architecture or project plans, define what is implemented. A separately licensed commercial edition is a possible future direction, not a claim of a released product.

## Contributing and security

Review [project documentation](docs/README.md) and run applicable tests before submitting changes. Do not commit real credentials, keys, customer data or local environment files. Please report vulnerabilities privately to the maintainer instead of publishing exploit details.

See [Contribution guide](CONTRIBUTING.md), [Security policy](SECURITY.md) and [Code of conduct](CODE_OF_CONDUCT.md) for community participation.

## License

- The Qianzhi platform's own code is licensed under the **GNU Affero General Public License v3.0 only (AGPL-3.0-only)**. See [LICENSE](LICENSE), including Section 13 on remote network interaction.
- The standalone SDK [qianzhi-harness](https://github.com/hqh0421/qianzhi-harness) is available under **Apache License 2.0**.
- Commercial use under the AGPL is permitted subject to its terms. Alternative commercial licensing for platform code may be arranged only under a separate written agreement with the applicable rights holders; this repository does not grant any automatic commercial exception to AGPL obligations.
- Third-party components, assets and bundled materials remain subject to their respective original licenses and notices. Their license and NOTICE files are preserved, and the standalone SDK's Apache-2.0 license does not automatically apply to the platform.
