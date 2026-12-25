# 明鉴评测平台对接（RSI 期一）

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档版本 1.0｜适用版本：V2（v2.6）｜状态：对接层已实现并通过契约测试；真实 HTTP 联调待明鉴栈可用｜更新时间：2026-11-10｜关联需求：[模块 16 §FR-8](../../prd/modules/16-agent-harness-self-improvement.md)

本文是千智侧对接明鉴的**唯一事实源**：协议基线、端口口径、错误语义、已验证与未验证边界。协议变更只改本文与 `backend/app/integrations/mingjian/`，不改领域逻辑。

## 1. 基线固化

| 项 | 值 | 来源 |
| :--- | :--- | :--- |
| 仓库 / 分支 | `D:/AI/MingJian`，`v1` | `git rev-parse` |
| Git HEAD | `28099d2`（feat: migrate product branding to Qianzhi） | `git log -1` |
| 版本 | `version.txt` = 2.2.42（Opik 2.2.42 全栈千智品牌分支） | 仓库根 |
| 产品定位 | **明鉴主评测、千智主运行**，明鉴通过 Adapter 调千智 `/run` | 明鉴 `QIANZHI_EVALUATION_TECH_DESIGN_V1.md` §1 |
| 协议核对方式 | 直接读明鉴 Java 源码的 record 定义与 JAX-RS 注解，不依赖二手文档 | 见 §4 逐条出处 |

明鉴升级后若 `EvaluationJobsResource` / `DatasetsResource` 的路径或 record 字段变化，只需改本文与客户端，并在本节更新基线。

## 2. 端口与地址口径（D-5 结案）

历史上存在 `8888` 与 `18080` 两套记录，现已核实：

| 项 | 实际值 | 依据 |
| :--- | :--- | :--- |
| 千智后端 | `http://localhost:18080`（容器内 `:8000`） | 千智 `docker/docker-compose.yaml` 端口映射、`scripts/dev.ps1` |
| 明鉴 Java 后端 | `http://localhost:8080`，API 前缀 `/api` | 明鉴 `scripts/dev.ps1`（"Java backend API: http://localhost:8080"）、`nginx_default_local.conf` 的 `/api/` 转发 |
| 明鉴前端 | `http://localhost:5173` | 同上；**不是** API 入口，仅人工建连接/看结果 |
| `8888` | 明鉴 compose 里 OTel Collector 的 Prometheus 指标端口 | `deployment/docker-compose/docker-compose.yaml` |

结论：**API 基址 = `http://localhost:8080/api`**。历史上以 `:8888` 或 `:5173/api` 作为明鉴 API 入口的记录均错，已按此修正。

容器内互访：明鉴容器访问千智用 `http://host.docker.internal:18080`（明鉴 `scripts/dev.ps1` 提示的联调口径）。

## 3. 鉴权与工作区

| 头 | 值 | 说明 |
| :--- | :--- | :--- |
| `Comet-Workspace` | `default` | 自托管默认工作区名（`ProjectService.DEFAULT_WORKSPACE_NAME`） |
| `Authorization` | API key | 仅远程鉴权模式需要；自托管 `AUTH_ENABLED=false` 时不校验 |

`AUTH_ENABLED` 默认 `false`（明鉴 `apps/qianzhi-backend/config.yml:320`），因此本地联调只发 `Comet-Workspace` 即可。云端/远程模式下发原始 key，**不加 `Bearer` 前缀**。

## 4. 端点清单（本版使用的部分）

所有路径相对 `{base}/v1/private`，字段一律 snake_case（明鉴 record 全部标注 `PropertyNamingStrategies.SnakeCaseStrategy`）。

| 用途 | 方法与路径 | 请求要点 | 成功响应 |
| :--- | :--- | :--- | :--- |
| 查数据集 | `GET /datasets?name=&project_name=&size=1` | 名称过滤可能是模糊匹配，**必须按 name 精确比对** | `200 {content:[...]}` |
| 建数据集 | `POST /datasets` | `{name, description(≤255), project_name}`；`project_name` 不存在会自动创建 | `201` + `Location` 末尾为 dataset id |
| 写条目 | `PUT /datasets/items` | `{dataset_name 或 dataset_id, project_name, items:[{source:"sdk", data:{...}, tags:[...]}]}`，单批 ≤1000 | `204` |
| 建评测任务 | `POST /evaluation-jobs` | 见 §5 | `201` + EvaluationJob |
| 预检 | `POST /evaluation-jobs/preflight` | 同创建体，**不落库** | `200` |
| 查任务 | `GET /evaluation-jobs/{id}` | — | `200` EvaluationJob |
| 取消任务 | `POST /evaluation-jobs/{id}/cancel` | — | `200` EvaluationJob |
| 已完成条目 | `GET /evaluation-jobs/{id}/completed-items` | — | `200 {job_id, dataset_item_ids:[...]}` |
| 连通性探测 | `GET /datasets?size=1` | 只读 | `200` 且含 `content` |

出处：`api/resources/v1/priv/DatasetsResource.java`（108/190/221/507 行附近）、`EvaluationJobsResource.java`（53/65/85/127/145/162 行附近）。

## 5. 评测任务请求体（真实契约）

```json
{
  "provider": "qianzhi",
  "connection_id": "<明鉴侧已存的千智连接 UUID，必填>",
  "agent": { "id": "research", "version": "可选，缺省取平台默认" },
  "dataset_id": "<UUID，必填>",
  "dataset_version_id": "<UUID，可选>",
  "mapping": { "input": "$.userMessage", "expected_output": "$.expectedOutcome", "session_id": "$.conversationId" },
  "metrics": ["agent_task_completion", "trajectory_accuracy", "latency", "success"],
  "execution": { "concurrency": 2, "timeout_seconds": 120, "max_retries": 1 },
  "pass_threshold": 0.8
}
```

关键约束（全部来自 Java record 上的校验注解）：

- `mapping.input` 必填（`@NotBlank`），值为 JSONPath；我们固定 `$.userMessage`，任务集无真值列故不映射 `expected_output`。
- `metrics` 非空、每个 ≤100 字符；`execution` 三个字段全部必填，`concurrency` 1–100、`timeout_seconds` 1–600、`max_retries` 0–5。
- `pass_threshold` 0.0–1.0，标注为 informational（不影响任务状态）。
- 状态机：`queued → running → succeeded / partially_succeeded / failed / cancelled`；`completed-items` 用于 worker 重启后跳过已完成样本，幂等由明鉴侧保证。

## 6. 错误语义与降级（fail-open）

客户端只抛四类异常，全部在 `backend/app/integrations/mingjian/errors.py`：

| 异常 | 触发 | 调用方处置 |
| :--- | :--- | :--- |
| `MingjianUnavailableError` | 连接失败、超时、5xx | RSI 本次归档跳过，实验照常完成；记录告警，不重试风暴 |
| `MingjianRejectedError` | 4xx（含 422 校验） | 重试无用，暴露 `status_code` 与 `detail` 给人 |
| `MingjianContractError` | 响应缺字段/非 JSON/枚举未知 | 停止归档并告警：明鉴版本可能已变，须核对 §1 基线 |
| `MingjianDisabledError` | `MINGJIAN_EVAL_ENABLED=false` | 正常降级，不告警 |

**降级边界**：明鉴不可用不得影响千智主链与实验执行本身。RSI 的价值是"更快发现问题"，不能反过来成为新的故障点。

## 7. 本版已实现 / 未实现

已实现（`backend/app/integrations/mingjian/`）：

- `dataset.py`：`evals/*.yaml` → Dataset item 的纯归约（rubric 快照进条目、caseId 去重、内容哈希命名），无 IO。
- `client.py`：数据集查/建/写条目、评测任务建/查/取消/已完成条目、连通性探测；`httpx.MockTransport` 可注入。
- `scripts/seed_mingjian_dataset.py`：CLI，`--dry-run` / `--probe` / 实际写入；与后端共用同一套解析与客户端。
- 单测 28 项：`backend/tests/test_mingjian_dataset.py`（10）、`backend/tests/test_mingjian_client.py`（18）。

未实现（留给 v2.7）：

- **成对盲评 Judge（FR-9）**与 **回归门禁（FR-10）**：需要把评分写回明鉴 Trace（`PUT /traces/feedback-scores`）与 Experiment item，涉及先建 trace 再挂分数，属独立一步。
- **实验条目归档**：`PUT /experiments/items` 要求 `trace_id` 已存在；千智本地实验不产生明鉴 trace，故不半途实现。
- **真实 HTTP 联调**：本机没有明鉴栈（不构建镜像的前提下无法启动 Java + ClickHouse + MySQL 全套）。

## 8. 联调步骤（明鉴栈可用后执行）

```bash
# 1. 起明鉴栈（明鉴仓库，需构建 mingjian-*:dev 镜像）
cd D:/AI/MingJian && ./scripts/dev.ps1

# 2. 只探测连通性与契约（不写数据）
cd D:/AI/Qianzhi && backend/.venv/Scripts/python.exe scripts/seed_mingjian_dataset.py --probe

# 3. 看计划（不联网）
backend/.venv/Scripts/python.exe scripts/seed_mingjian_dataset.py --dry-run

# 4. 写入 Dataset
backend/.venv/Scripts/python.exe scripts/seed_mingjian_dataset.py --project qianzhi-rsi

# 5. 在明鉴 UI（http://localhost:5173）确认 Dataset 条目数 = 18、分集 train 8 / validation 4 / holdout 6
```

第 5 步是真正的验收：脚本自称成功不算成功，能在明鉴界面看到 18 条自包含条目、且 holdout 标记可筛，才算任务集固化成。

### 8.1 2026-11-10 构建受阻记录（明天从这里接着做）

明鉴栈 `scripts/dev.ps1 -Build` 从源码构建，卡在基础镜像拉取：

| 基础镜像 | 用途 | 状态 |
| :--- | :--- | :--- |
| `maven:3.9.16-amazoncorretto-25-al2023` | Java 后端构建 | 可从 `docker.1ms.run` 拉取 |
| `amazoncorretto:25.0.3-al2023` | Java 运行时 | 可从 `docker.1ms.run` 拉取 |
| `nginx:1.30.1-alpine-otel` | 前端运行时 | 可从 `docker.1ms.run` 拉取 |
| `docker:29.5.1` | Runner 执行器 | 可从 `docker.1ms.run` 拉取 |
| `node:20.19.6-alpine3.23` | 前端构建 | **各镜像源均无此 tag**（`docker.1ms.run` / `registry.dockermirror.com` / `docker.m.daocloud.io` / 阿里云均 MISS） |

环境事实：Docker daemon（29.6.2）不走 shell 的代理，无法直连 `registry-1.docker.io`（`docker pull hello-world` 超时）；镜像是通过带前缀的镜像源中转的。

明天两条路（择一）：
1. **给 daemon 配代理**（`~/.docker/config.json` 的 `proxies` 或 Docker Desktop 设置），一次解决所有上游 tag；
2. **只改前端 Dockerfile 的 node tag** 到镜像源里确实存在的版本（如 `node:20-alpine`），并用 `docker build --build-arg` 覆盖——但这会改动明鉴仓库，需你确认后再动。

若暂时不动明鉴栈，FR-18/FR-19 的前端工作与后端联调可以解耦：面板按已落库的 `harness_judgements` / `harness_experiment_verdicts` / `harness_releases` 渲染，不依赖明鉴在线。

2026-11-11 进展：FR-18 已按此解耦思路落地为「后端一键编排 + 极简面板」，面板只读编排表状态与已落库结论；FR-19 跳转入口在配置 `NEXT_PUBLIC_MINGJIAN_BASE_URL` 后显示。明鉴栈依旧不可用，§7 的真实 HTTP 联调仍未执行，一键编排的真实模型/Celery 全链也未跑，不能据此宣称期一 E2E 通过。

## 9. 变更记录

| 日期 | 变更 |
| :--- | :--- |
| 2026-11-10 | 建立本文；D-5 端口口径结案（明鉴 API = `:8080/api`，8888 为 OTel 指标）；完成 FR-8 对接层 |
| 2026-11-10 | 补 §8.1：明鉴栈构建受阻于 `node` 基础镜像不可得，附环境事实与明日两条解法 |
| 2026-11-11 | §8.1 补 FR-18 一键编排解耦落地进展与仍未验证的联调边界 |
