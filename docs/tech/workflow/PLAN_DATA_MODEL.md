# 计划一等数据结构设计（PLAN_DATA_MODEL）

> 文档版本 1.1｜状态：规范性设计（按已实现形态定稿）｜更新时间：2026-12-13｜对应 WP：V30-WP-PLAN-1、V31-WP-02-1｜上级入口：[v3 需求拆解与排期](../../product/v3-AgentOS-需求拆解与排期.md)、[契约冻结登记](../agent/NODE_CONTRACT_FREEZE_V3.md)、[执行引擎](WORKFLOW_EXECUTION_ENGINE.md)

本文是计划一等数据结构（AgentOS 阶段一核心）的设计定稿。**写作口径=按已实现形态定稿**（V30-WP-PLAN-1 拆解稿曾提出 Plan/PlanVersion/PlanPin 三实体草案；实际实现采用**单表 + `plan_revision` 版本化**，本文如实登记实现形态，三实体草案仅在第 6 节留存演进注记）。

## 1. 实体与字段

### 1.1 唯一实体：`agent_plans`（`app/models/agent_plan.py`，迁移 `20261208_0076`）

| 字段 | 类型 | 语义 | 三形态归属 |
| :--- | :--- | :--- | :--- |
| `id` | varchar(64) PK | 计划标识（3b 生成路径 = `plan-<conversation>-<rev>` 形态） | 全形态 |
| `workspace_id` | varchar(64) NOT NULL | 租户/工作区归属（可见性主键） | 全形态 |
| `conversation_id` | varchar(64) NULL, idx | 生成态来源：会话 | ①生成态 |
| `thread_id` | varchar(128) NULL | 生成态来源：native run 线程 | ①生成态 |
| `source_run_id` | varchar(64) NULL | 生成态来源：产生该计划的运行（run 收尾接线） | ①生成态 |
| `plan_revision` | int NOT NULL | 会话内单调递增版本号；**draft 全保留不覆盖**（审计需要历史） | 全形态 |
| `status` | varchar(20) DEFAULT draft | 状态机（§2） | 全形态 |
| `title` | varchar(200) DEFAULT '' | 目标（人类可读标题） | ②计划内容 |
| `steps` | jsonb DEFAULT [] | 步骤编排，`write_todos` 契约形态 `[{step, activeForm, status}]`；步骤引用能力块（契约冻结登记 §2：细粒度节点不出现在新计划里） | ②计划内容 |
| `pinned_schedule` | jsonb NULL | 钉住态调度规格（形态复用 17 模块触发语义引用形态：`scheduleType/intervalMinutes/timeOfDay/weekdays/timezone/nextRunAt/maxSteps`） | ④钉住态 |
| `created_by` | varchar(64) NULL | 创建者（3b 接线路径 = run actor） | 全形态 |
| `created_at`/`updated_at` | TimestampMixin | 时间戳 | 全形态 |

**索引**：`(conversation_id, plan_revision)`（版本时间线）、`(workspace_id, status)`（最小面列表与调度扫描）。

### 1.2 与拆解稿的字段覆盖对照

| 拆解稿要求（V30-WP-PLAN-1） | 实现落点 |
| :--- | :--- |
| ①生成态来源（会话、消息、生成模型） | `conversation_id` + `thread_id` + `source_run_id`（消息级与模型级归因走 agent_events 事件流，审计视图投影时 join——与 18/FR-10 v2.0 "动作账"口径一致，不在行内冗余存储） |
| ②计划内容（步骤=能力块引用+输入输出+风险声明） | `steps` jsonb（`write_todos` 契约）；风险声明随审批策略档位（risk_only 执行器缺省），步骤级风险登记随 v3.1 计划可改补全 |
| ③约束声明（预算、审批策略档位） | `pinned_schedule.maxSteps`（钉住态）；draft 态预算随执行接线逐步落（登记为 v3.1 缺口，见 §6） |
| ④钉住态（批准人、时间、内容哈希、不可变） | 批准人/时间 = `plan.pinned` 审计事件（事件流为审计账，行内不冗余）；内容哈希同上随 v3.1 AUD-2 diff 补齐；不可变 = 状态机只允许 pinned→retired，无内容更新端点（路由守卫见 V30-WP-PLAN-5 AC4） |
| ⑤触发绑定（复用既有触发面） | `pinned_schedule` + 调度投递 `trigger_type=pinned_plan, trigger_id="plan:<plan_id>"`（无隐藏 trigger 行，见 §3.2） |
| ⑥状态机 | §2 |

## 2. 状态机（`PLAN_STATUS_TRANSITIONS`，服务层强制）

```
draft ──approve──▶ approved ──pin──▶ pinned ──retire──▶ retired
  │                   │                              
  └──retire──▶ retired ◀──retire──────────────────────┘（retired 为终态，无出边）
```

| 迁移 | 触发动作（API = `/api/v1/agent-plans`） | 权限 | 审计 |
| :--- | :--- | :--- | :--- |
| draft → approved | `POST /{plan_id}/approve`（计划最小面写动作） | `automation.write` + CSRF | `plan.approved` |
| approved → pinned | `POST /{plan_id}/pin`（body: `pinned_schedule`） | 同上 | `plan.pinned` |
| pinned → retired | `POST /{plan_id}/retire` | 同上 | `plan.retired` |
| draft → retired | 同上（草稿可直接废弃） | 同上 | `plan.retired` |

非法迁移（如 `pinned → approved`、`retired → *`）由服务层 `PlanStatusError` 拒绝，API 层映射 409。**修改=重新生成**：已批准/已钉住内容不可变，模型下一轮 `write_todos` 产生新 `plan_revision` 新行（draft 全保留）。

## 3. 与既有结构的关系

### 3.1 与 `workflows` / `workflow_runs`

计划是**新实体，不复用 workflows 表**。命名边界（拆解稿 R5 落实）：`Workflow.pinned_at`（侧栏置顶）语义不动、与新语义无关；harness 内 `PlanRuntimeState`（运行内脚手架状态）不升为一等实体。旧画布工作流存量只读兼容（冻结登记 §1），新计划不引用细粒度节点。

### 3.2 与触发面（17 域）与执行底座（03）

- 钉住计划**不新增触发类型**：到期投递由 `run_due_pinned_plans_once`（`pinned_plan_scheduler_loop` 60s 多实例安全）扫描 `status=pinned` 且 `pinned_schedule.nextRunAt` 到期的计划，**CAS 推进 `next_run_at` 与投递 queued 同事务**（复用 03 口径，双实例不重复投递、重启后 queued 仍在库）；
- 投递形态：`AgentTriggerRun(trigger_type="pinned_plan", trigger_id="plan:<plan_id>")`——无隐藏 trigger 行，run 行即队列项（迁移 0075 执行租约）；
- 执行器 `_execute_pinned_plan_target`：计划步骤编排驱动**新 agent 会话**，`approval_mode="risk_only"`（钉住不构成免审批——FR-8 常驻口径），预算取调度规格 `maxSteps`；
- 终态：钉住 run 为纯 run 终态（succeeded/failed/interrupted/waiting_approval），`waiting_approval` 挂 `run_ref_id=conversationId`（接管=打开会话继续对话）。

### 3.3 与审计视图（18/FR-10 v2.0 结论）

审计视图按工作区和计划版本读取定时执行的持久运行事件。`GET /api/v1/agent-plans/{id}/audit` 需要 `automation.read`，同一个计划 ID 对应一个版本。事件包含原生运行 ID `runId` 和钉住队列运行 ID `pinnedRunId`。先请求第一页，有更多事件时把返回的 `nextCursor` 传给下一页的 `after`。

调度执行从队列快照取 `plan_id`、`plan_revision` 和队列运行 ID `pinned_run_id`，写入同一次执行的每条持久事件 `detail`，并标为 `event_contract_version: 2`。来自运行事件载荷的同名字段仍经白名单过滤。历史事件及普通对话缺少可信计划关联时不进入审计结果。审批恢复的可信关联和独立审计留存仍待补齐。

## 4. 生成态接线（3b，旁路增强）

native run 收尾时把 `write_todos` 的最终编排落为 draft 行（`record_plan`），**旁路增强失败不阻断主链**（主对话与执行不受计划落库影响）。模型不得直写状态：`write_todos` 只产出内容，状态迁移只能经 API 写动作（人审）。

## 5. 收口判据映射（V30-WP-PLAN-1 AC 对照）

| AC | 落点 | 状态 |
| :--- | :--- | :--- |
| AC1★ 文档（本文）含三形态字段表、状态机、关系表 + 评审记录 | 本文 §1~§3；评审记录见 §7 | 本文交付 |
| AC2〔迁移〕单 head + 真库三步 | 迁移 `20261208_0076`；2026-12-09 验收实测 0074↔0076 升降级 | ✅ 已验收 |
| AC3★ schema round-trip + 未知字段拒绝 | `tests/test_agent_plan_service.py`（全量 1556 内） | ✅ |
| AC4〔守卫〕`test_workflow_pinning.py` 全绿 + 计划钉住命名不含 pinned_at | 全量套件内；`pinned_schedule` 命名独立 | ✅ |
| AC5★ 能力引用字段可表达 MCP 清单 + 知识引用 | `steps` jsonb 契约 + 冻结登记 §2（A1 包语义可导出性待 v3.1 AUD-3 编辑面时补结构化校验） | ✅（形态层） |

## 6. 演进注记（不属本期）

- **v3.1（AUD-2/AUD-3）**：内容哈希与版本 diff、计划可改（派生新草稿→重新批准）、draft 态预算声明结构化；
- **v3.1（候选，待拍板）**：钉住计划下线动作的 API 语义完善（retire 已覆盖状态面；"下线后不再入队"的调度面行为在 `run_due_pinned_plans_once` 仅扫 pinned 状态天然满足，验收断言补入 PLAN-6 端到端）、钉住计划预算/熔断复用 17 域（Opus 拆解候选 #4）；
- **三实体草案留存**：PlanVersion/PlanPin 独立实体在"多工作区共享计划模板"场景出现时再评估，当前单表版本化已满足三形态与审计需求，不做提前抽象。

### 6.1 会话裁尾 × 计划（V30-WP-02-1 AC4 现状行为登记，2026-12-09）

只登记事实、不做处置裁决（处置口径归拆解 §8.3 C9 待拍板）：

| 行为 | 现状 |
| :--- | :--- |
| 裁尾删除消息对**计划草稿行** | 不级联删除：`agent_plans` 行按 `conversation_id` 关联仍可见（版本化全保留语义优先——审计需要历史） |
| 裁尾对**已钉住计划** | 不影响钉住态与调度：03 队列以计划行为锚（`plan:<id>`），裁尾只动消息/会话侧 |
| 裁尾后**重新生成计划** | 走正常 `record_plan` 版本化：新 revision 新行，旧行保留 |
| 归类建议（供 C9 拍板参考） | 计划属"留痕可逆"级：草稿可经 retire 废弃，钉住可退役，均留审计——不宜归入"静默消失"的不可逆级 |

## 7. 评审记录

| 项 | 记录 |
| :--- | :--- |
| 实现一致性核对 | 2026-12-09，本会话验收执行（对照 `agent_plan.py`/`agent_plan_service.py`/`agent_plans.py`/`agent_trigger_execution_service.py` 实现逐节核对，含真库迁移实测与 API 冒烟） |
| 需求版本登记义务 | 本组需求尚无模块 PRD 卡号（拆解 §8.3 C1）：本文不对外宣称"已立项"，卡号归属与需求版本升版时点**待拍板**后按映射表纪律登记 |

## 8. 钉住计划单次文本验收（V31-WP-02-1）

对应 [02/FR-4](../../prd/modules/02-agent-conversation.md)。本节扩展运行记录，原计划版本和批准流程保持不变。

- 迁移 `20261213_0078` 在 `agent_trigger_runs` 增加两个可空 JSONB 列。上线先迁移再更新读写服务。历史行默认空，不回填推测结果。回退应用时可暂留两列，降级数据库会删除成果快照与验收记录，执行前须保留必要数据。
- 复跑取得真实最终助手消息的标识、会话与非空正文后，在成功终态保存 `delivery_snapshot`。正文按 UTF-8 计算 SHA-256。计划内容指纹与成果内容指纹分别表示执行方法和本次结果，禁止互换。取消、缺失消息、模拟占位正文均不得成为可验收成果。
- `GET /api/v1/agent-plans/{plan_id}/runs` 保留原字段。各行新增 `delivery`。无可见成果为 null。查看要求本工作区的运行创建人具备计划读取和会话访问能力，并且对应助手消息仍在。来源被裁尾后不再投影正文。可见性变化本身不会抹除数据库快照，部署时应将快照及退回原因纳入数据留存与删除范围。
- `POST /api/v1/agent-plans/{plan_id}/runs/{run_id}/review` 由有会话访问与自动化写入能力的运行创建人携带 CSRF 凭证提交，字段为 `decision`（accepted 或 returned）、`contentHash`（取自 delivery）和可选 `reason`（退回时去空白后必填，上限 2000 字符）。成功返回 `{delivery}`。处理人和时间来自服务端。
- 对运行行加锁后复核来源、版本和决定。提交时对来源会话及消息持共享锁，与来源裁尾串行；列表查询不加锁。缺字段、空正文或正文与 SHA-256 不符的快照不显示、不开放验收，不影响其他运行。相同决定、相同规范化原因的重试返回原结果。指纹过期或冲突返回 409，不覆盖先前决定。版本线、调度与外部系统不因退回发生变化。验收记录保存在 `delivery_review`。
- 集成测试见 [test_plan_delivery_postgres.py](../../../backend/tests/test_plan_delivery_postgres.py)。仅在显式指定临时 PostgreSQL 的 `QIANZHI_PLAN_DELIVERY_TEST_DATABASE_URL` 后运行。测试创建独立 schema，覆盖迁移、来源可见性、并发冲突和 HTTP 往返。真实登录及外部模型运行另验。

### 8.1 本地验证记录（2026-12-13）

- 运行、计划、会话等相关后端用例 159 通过，其中临时 PostgreSQL 集成测试 4 通过。采用相关表基线验证 0077 → 0078 → 0077 → 0078，迁移单头 0078。临时实例未安装 pgvector，未通过从 0001 建空库的完整验证。
- 全量后端 1688 通过、18 跳过、17 失败。浏览器与网页抓取相关 4 个测试文件在未改动的 63f79036 复测，17 个失败用例名称完全相同。保留网络限制，未放宽校验。
- [浏览器验收](../../../frontend/e2e/plan-delivery-review.spec.ts) 2 通过，使用模拟接口，覆盖确认、退回、重新加载、来源跳转、冲突与窄屏。前端类型检查、生产构建通过。真实用户登录、模型生成、调度执行与业务签收串联仍需在集成环境验证。未发布。
- 2026-12-13 后续稳健性复核：新增损坏快照隔离、来源裁尾并发、同一计划多次运行独立决定的回归。隔离 PostgreSQL 16 专项 7 项、相关运行/计划/触发回归 30 项通过；本轮未重跑浏览器端到端。
