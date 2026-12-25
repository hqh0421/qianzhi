# Agent 内核稳定性与开源引入路线（技术主文件）

> 文档版本 v1.0｜对应产品需求：[模块 18 · Agent 内核稳定性与开源对齐](../../prd/modules/18-agent-runtime-stability.md)｜更新时间：2026-11-17｜状态：生效，随 FR 推进追加记录（只追加，不改写结论）

本文承接模块 18 的实现路径与开源引入决策。产品口径（做什么、如何验收、边界）以 PRD 为准，本文只回答"怎么做、从哪拿"。

## 0. 原则

1. **引入顺序**：整件使用开源工具 > 移植成熟做法（pattern）> 最小 vendoring（保留出处与许可证声明）。网络注入、压测、观测这类设施能力一律外购，禁止自研轮子；循环、快照、审批这类内核语义一律自有。
2. **证据先于宣称**：每个 FR 的完成以可复现产物为准（报告文件、运行 ID、脚本入库），登记到[版本映射表](../../product/00-版本与需求映射.md)。

## 1. 现状快照（2026-11-17，零上游形态落地 <24h）

| 面 | 状态 |
| :--- | :--- |
| `backend/app/` 生产代码 | langchain/langgraph 零 import（AST 口径），线性 while 循环 + 自有快照表 |
| `backend/pyproject.toml:26-29` | 仍声明 `langchain==1.3.18`、`langgraph==1.2.11`、`langgraph-checkpoint-postgres==3.1.2`，注释过期 |
| `backend/tests/test_agent_engine_boundary.py` | 实测 5 passed / 2 failed：反向断言"engine 必须承载上游"已失效；引用已删符号 `GraphCommand` |
| `backend/examples/`、部分 tests | 仍 import `langchain_core` / `langgraph.checkpoint.memory`；`test_agent_tool_transactions.py` 有 `importorskip("langchain")` |
| `backend/evals/upstream_alignment/` | 差分环境健在（独立 uv.lock，与生产解耦），但 `latest-report.json` generated_at=2026-09-03，未在新内核上重跑 |
| 生产里程 | v2.7/v2.7.1 未 push、未部署、零存量会话；工作台 native-only 无回退 |

## 2. FR → 实现路径

### FR-1 零上游边界收口（v2.7 前置）

改动清单（预计半天工作量，纯收口）：

1. `test_agent_engine_boundary.py`：守卫**反转**——`test_engine_is_the_only_place_that_knows_upstream_names` 改为"全仓生产代码 + 测试收集路径零上游 import"断言（`evals/upstream_alignment` 目录显式豁免，它是差分基线环境）；删除/重写 `GraphCommand` 契约测试为 `SuspendApproval` 语义。
2. `pyproject.toml`：摘三件上游依赖；重跑 `uv lock`，**检查传递依赖**（若有第三方库间接拉入 langchain，须在 lock 层确认并登记）。同步修正 26-29 行区域的过期注释。
3. `examples/graph_harness.py`、`examples/platform_environment.py`：改写为纯自研 API 示例或删除（保留价值低则删，注明去向）。
4. `test_agent_tool_transactions.py`：去掉 `importorskip("langchain")`，改自研符号。
5. `ci-gate.sh` 增加一条镜像依赖闭包断言：**注意镜像内 uv venv 无 pip**，用 `uv pip list` 或 lockfile 核对，不要用 `pip list`（既往踩坑）。
6. 文档尾巴：`LANGGRAPH_DECOUPLING.md` 头部 Phase 状态同步；`NATIVE_GRAPH_RUNTIME.md`、`POSTGRES_PERSISTENCE.md` 重写列入本 FR 后置子项（不阻塞依赖摘除合入）。

验收：全量套件 HEAD 全绿 + ci-gate 通过 + 依赖闭包无上游。

### FR-2 差分基线重跑（v2.7 前置）

1. `backend/evals/upstream_alignment/` 内独立 `uv sync`（环境不变，上游版本固定正是对照价值）。
2. 重跑全套：8 项行为差分、native_safety 10 组、真实 PG 故障门禁 18 项、capacity-benchmark（2 槽×8 并发×5 轮口径）。
3. 重生成 `latest-report.json`，确认 generated_at 晚于 FR-1 合入提交。
4. 验证防漂移机制对新内核生效："已登记缺口被修复时门禁也应失败"。
5. 新差异如实按 S 级台账登记；旧形态结论（default 5/8、native 7/8、StateBackend 不支持）不迁移引用——新报告是唯一现行事实。

风险预案：若暴露 S1 级行为差异，FR-3/4 顺延，部署门禁拒绝——**不允许"差异已知但先上生产"**。

### FR-3 新内核真实端到端（v2.7 前置）

环境：`build.ps1 -Version <当前>` 重建 + `qianzhi-v27-local` bundle 栈（`--pull never` 绕镜像源坏层；`docker/.env` 的 `APP_IMAGE_TAG` 与镜像 tag 一致——既往灰度踩坑）+ 已注册模型通道（小米 mimo / ModelScope，密钥人工落库）。

四场景脚本化（放 `scripts/` 下成 e2e 用例，可重放）：

| 场景 | 判定点 |
| :--- | :--- |
| 多轮常规对话 | 第二轮不再复现"checkpoint 身份必炸"类问题；快照逐步落 `agent_graph_snapshots` |
| 审批挂起→跨请求恢复 | `agent_pending_approvals` 生命周期；决定后精确恢复不重规划 |
| 执行中断连→租约交接 | kill 进程后 lease handoff / fencing token 生效，会话不死 |
| 预算吃穿 | 确定性终止 + skipped 如实标注（`no_change_label` 口径） |

产出：四场景运行 ID/终态/耗时回填映射表。

### FR-4 部署门禁登记（v2.7 前置）

`deploy-v2-remote.sh` 或部署检查清单加三证据位（FR-1 测试绿截图/日志、FR-2 报告路径+日期、FR-3 台账条目链接）；缺位 fail-closed，例外放行须记录拍板人与理由（对齐映射表既有"部署注意"文风）。

### FR-5 故障注入补面（v2.8）

**不自研工具，整件引入**：

- 网络分区/延迟/断连：**toxiproxy**（独立容器，MPL-2.0；不修改其源码，进程边界隔离，无传染问题）。
- DB 宕机/主从切换：compose `fault-lab` profile——双 postgres 容器流复制 + `docker stop` / promote 演练脚本；断会话继续复用既有 `pg_terminate_backend` 模式。
- 出口语义对照表：每场景写明预期（拒绝/续跑/降级/reaper 收口），实测不符即缺陷，进台账——**已落地**：[故障注入出口语义对照表](FAULT_INJECTION_EXIT_SEMANTICS.md)（2026-11-18 九场景实测，含三条已知软肋进 v2.8 改善面）。

### FR-6 多实例持续负载与 24h 长稳（v2.8）

- 负载器：**Locust**（Apache-2.0）。**注意 k6 为 AGPL-3.0**，公司合规敏感，默认不用（引入须单独过许可评审）。
- soak 指标 SQL 审计脚本（入库）：卡死会话数、`agent_graph_snapshots` 体积分布、`agent_run_leases`/`agent_pending_approvals` 残留、reaper 触发数。
- 体积异常增长阈值：首轮 soak 出基线后登记到本节（PRD【待确认】项的落点）。
- 夜间例行：本地/测试机排程即可，不占生产额度。

### FR-7 提交窗口自动对账恢复（v2.8）

- 做法：**Outbox 模式**（业界标准，无代码来源问题）——`host_tools` 业务事务内同库写 outbox 行，账本完成记录由后台收敛循环搬运；崩溃窗口由对账器扫描 outbox 未收敛行，按 `call_id` + `approval_key` 语义决定"重放既有结果"或"幂等重执行"。
- 与 LangGraph pending-writes 三元组语义对齐（Phase 2 已实证过），at-least-once 口径不变。

### FR-8 快照版本升级路径（v2.9）

- 借鉴 **LangGraph serializer 版本头 + dsh "相邻版本迁移链"** 两个 pattern（均只取做法不取码）：payload 携带 `schema_version`，读端维护 `{vN→vN+1}` converter 链，拒绝跨代跳迁。
- 表结构演进继续走 Alembic（public 职责不变）；payload 形态演进走 converter（runtime schema 自管，`setup()` 幂等性保持）。
- 演练：手工构造 v1 形态快照入库，验证升级读或 fail-closed 拒绝 + 运维动作提示；记录进台账。首个真实 converter 可以在 v2 形态出现时再写，但**机制与演练必须在 v2.9 就位**。

### FR-9 生产观测与灰度口径（v2.9）

- 整件引入 **OpenTelemetry Python SDK**（Apache-2.0），span/事件命名遵循 **GenAI semantic conventions**（不自造 schema）；`agent_event_store` 已有结构化事件，加 OTLP exporter 映射层即可。
- 灰度观察窗口定义：放量比例、必看指标（错误率/恢复失败/快照膨胀/审批滞留）、回滚触发线（旧镜像 tag 即回滚点，对齐映射表 §4-⑦）。

### FR-10/11 评估项（v3.0，只出结论）

- FR-10：在 checkpoint 写入点旁路**影子事件流**（append-only 表或 jsonl 文件），跑一个迭代周期 + 回放校验器；结论文档回答"fork/审计收益 vs 双写成本"，是否替换恢复源另立需求版本。
- FR-11：调研 dsh `packages/compaction` 分层策略与 Claude Code auto-compact 触发阈值实践（社区口径 ~0.92，【未验证】以官方文档复核），对照自有 `agent_harness_compaction_ratio=0.8` 出参数结论。

**FR-10 预评估结论（2026-11-21 用户问询触发；正式结论以影子双轨数据为准）**：

1. **回退需求不用 session log 实现，走快照指针回拨**——`QianzhiAgentStore` 已保留全量历史快照（`list_snapshots`/`load_snapshot`），内核已有从任意历史时点重跑的原语（19/FR-5 `replay_delegate`）。回退 = 线程最新态指针回拨（新增 `agent_thread_latest` 指针表 + `rewind_latest_to`），比日志方案便宜一个量级，已按此落地（见 [CONVERSATION_SYSTEM.md §回退语义](CONVERSATION_SYSTEM.md)）。
2. **不整体迁移 dsh session log**。它解决"单一真相源"（消灭 messages 表与内核状态双源漂移）——这是我们真实的病，但解药要付三笔成本：双写迁移窗口、压缩变日志分代重写、存量会话迁移；且我们的 `agent_events` 已是 append-only 游标回放流（断线恢复在用），session log 的回放/审计收益有七成已在场。
3. **触发立项的明确条件**：产品要做**会话级 Branch（从任意回复分叉）或全量回放审计**时，凭影子双轨数据单独立项——不为回退这类可以用快照解决的需求而迁。
4. 影子评估要验证的核心假设不变：**"日志投影 == 内核消费状态"能否严格成立**；成立则双源漂移有终极解，不成立则快照派继续加固。

## 3. 开源引入矩阵

| 用途 | 项目/来源 | 许可证 | 使用档位 | 对应 FR | 备注 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 网络故障注入 | DataDog/toxiproxy | MPL-2.0 | 整件使用（独立容器） | FR-5 | 不改其源文件则无 copyleft 传染 |
| 负载/浸泡测试 | Locust | Apache-2.0 | 整件使用 | FR-6 | k6 为 AGPL-3.0，规避 |
| DB 主从演练 | 官方 postgres 镜像 + 自写 compose 脚本 | PostgreSQL License | 整件使用 | FR-5 | 脚本薄，不算轮子 |
| 观测标准与 SDK | OpenTelemetry（含 GenAI semconv） | Apache-2.0 | 整件使用 + 命名遵循 | FR-9 | 替换自造事件 schema 倾向 |
| 提交窗口恢复 | Outbox pattern（Chris Richardson 模式库） | 概念（CC BY 类） | 模式移植 | FR-7 | 无第三方代码 |
| 快照序列化版本管理 | LangGraph checkpoint serializer | MIT | 模式移植（版本头+迁移链） | FR-8 | 不 vendoring 代码 |
| 事件溯源会话日志 | deepseek-ai/deepseek-harness（dsh） | MIT | 模式评估 | FR-10 | developer preview，只借方向 |
| pending writes 对账语义 | LangGraph | MIT | 已移植（Phase 2 实证） | FR-7 关联 | 保持差分基线对照 |
| 压缩分层/阈值 | dsh packages/compaction、Claude Code 实践 | MIT/闭源（仅公开口径） | 参数借鉴 | FR-11 | 闭源产品只看公开文档口径 |

**明确不引入**（防范围蔓延）：Cordis 可逆 effect/HMR、可热替换 agent loop、任何把第三方 agent 框架拉回运行时依赖的方案。理由见 PRD §7-2。

## 4. 与既有文档的关系

- [LANGGRAPH_DECOUPLING.md](LANGGRAPH_DECOUPLING.md)：Phase 5 的"依赖侧/守卫侧"欠账即本文件 FR-1，完成后应回写 Phase 5 为完成态。
- [POSTGRES_PERSISTENCE.md](POSTGRES_PERSISTENCE.md)、NATIVE_GRAPH_RUNTIME.md：描述停留在上游适配层时代，FR-1 合入后重写（子项，不阻塞）。
- `docs/progress/AGENT_UPSTREAM_ALIGNMENT_PROGRESS.md`：R03/R04/Q02/Q03/R06 缺口编号与本文件 FR-5/6/7/9 对应，进度回写台账。

## 5. 变更记录

- 2026-11-17 建文：对应模块 18 PRD 立项，FR-1~4 定为 v2.7 生产部署前置。
- 2026-11-18 FR-1~4 全闭环：FR-1 `5e7d5dd3`（守卫反转+摘依赖+17 测试/2 示例移植，实测暴露修复内核 3 处挂起/恢复回归）；FR-2 五报告重生成+防漂移双向演练+2 缺陷修复（对账入口 aget_state 残留、PG 挂起旧 decision 遮蔽）；FR-3 四场景真实模型全过（`scripts/e2e_kernel_scenarios.py`，GLM 通道）+ 4 处生产级缺陷修复（死执行清理被 binding 挡死、恢复策略翻转、恢复装配不同源、运行时 schema provision 缺口——后者以 `app/core/agent/runtime_provision.py` 接入 migrations 服务）；FR-4 证据门 fail-closed（selftest 13/13，真实路径从拒绝走到放行）。harness 质量发现登记：plan_and_execute 恢复下弱模型不完成既有计划（v2.8+ 改善项）。
- 2026-11-18 FR-5 落地：toxiproxy fault-lab（独立 compose + profile，默认栈零侵入）+ pg_drill（宕机/promote/断会话）九场景实测全过，出口语义对照表建文；三条软肋（裸 OperationalError 无降级映射、无 statement_timeout、latency 参数耦合）登记进 v2.8 改善面。
- 2026-11-18 FR-7 落地：agent_tool_outbox 表 + execute_tool 在 effect 提交后立即回写 result + outbox_reconcile_service lifecycle 收敛器（result 形态校验，效应未知窗口保持人工）——真实 PG 门禁新增 exit 75 精确窗口用例，崩溃后无人工自动对账、效果恰记一次（19/19 绿）。
- 2026-11-18 FR-8 落地：快照版本迁移链（_upgrade_payload 懒升级 + SNAPSHOT_VERSION_CONVERTERS 登记 + 断号/越版 fail-closed 带运维动作），演练 5 项（v1→v2 样本升版读 / 断号拒 / 越版拒 / 写路径恒新版本 / store 端到端）全过；首个真实 converter 待 v3 形态出现时登记。
- 2026-11-18 FR-9 落地：opentelemetry api+sdk+semconv 依赖入列；app/core/agent/observability.py 集中映射层（内核事件→GenAI spans，属性遵循 semantic-conventions-genai Development 口径），HostInvocation.emit 挂镜像点，settings.otel_enabled 默认关零开销；验收 3 项（关闭零 span / 开启命名断言 / 异常吞掉不打断内核）。OTLP exporter 与灰度窗口留 v2.9 生产灰度阶段接线。
- 2026-11-18 模块 19 立项（需求版本 v2.2，PRD 新建）：FR-1 审批恢复完成引导（实测缺陷驱动，loop 瞬态标记 + RequiredPlanMiddleware 注入）、FR-2 压缩口径对照结论文档（核心四条达标，参数不动）、FR-3 通道韧性测试证据 15 项（分类矩阵/Retry-After/退避上限/402 快失败）。
- 2026-11-18 FR-6 基线落地：evals/soak 独立环境（Locust 2.47 整件引入 + audit_soak.py 四类指标 SQL 审计）；首轮短浸泡（5 并发×3 分钟，2,800 请求）——失败率 1.1% 全为上游限流 429（重试机制消化 168 次中的 136 次，19/FR-3 运行时证据）；浸泡后审计 0 卡死/0 租约残留/0 outbox 未收敛、快照 p50=731B/p95=1508B/max=1633B 无膨胀；**体积告警线（PRD 待确认项落点）：p95×10≈15KB、max×10≈16KB，连续两夜间周期超线才升级**。24h 长稳周期待独立测试机窗口。
- 2026-11-18 FR-10 评估结论文档（SHADOW_EVENT_LOG_EVALUATION.md）：**维持自有快照恢复源不替换**——恢复语义 O(1) 读+决策重放与审计需求（事件表已覆盖）现状满足；日志形态增量（fork）无当前场景；影子机制（回放等价性持续证据）列为 v3.0 实施项，立项需单开需求版本。
- 2026-11-18 FR-7 补充实测：浸泡环境暴露 outbox_reconcile_loop 签名 bug（main 无参启动 TypeError——生产 lifespan 崩溃），修复为纯 cancel 语义；另发现 provider 重试在限流下的真实消化率（136/168=81%）。
- 2026-11-18 内核能力对齐第二批（模块 19）：①收尾否决门落地——engine 中性协议（Middleware.finish_gate + collect_finish_gates，内核不知业务语义）+ 计划契约实现（第一次 PLAN-GATE 修正走 HumanMessage——历史尾部为 AI 文本时 ToolMessage 无前置 tool_call 会被 OpenAI 兼容 API 拒；第二次 fail-closed），确定性桩 5 项全过；上轮原型回滚的根因（ToolMessage 形态 + 桩状态机缺陷）在本轮修正。②时间旅行回放落地——store.load_snapshot(checkpoint_id)（PG+InMemory）+ loop 回放分支 + GraphRuntime.replay_from（不做死亡清理、binding 照常校验），桩 2 项（历史时点重跑执行 / 未知 id 报错带指引）。
- 2026-11-18 真实 key 能力验收（用户要求，GLM glm-4-flash-250414 通道）：①**token 级流式端到端 PASS**——验收暴露三处缺陷并修复（events 挂载无人 import 致类未挂载全降级 ainvoke；挂载类名错；loop 判定 not request.tools 对 supervisor 恒 False 致通道死路），终态 SSE 70 chunk 帧 / 首 token 2.06s / 帧跨度 1.89s 真流式节奏 / 全轮流式（provider events 补 tool_calls 分片聚合，工具轮语义完整）；②**收尾否决门真实模型 S5**——挂起/批准/修正/二次拒绝三段行为全部按设计发生，GLM-flash 不跟随引导如实登记（免费档模型上限，强通道后补任务级 PASS）；③Actor serial 锁随镜像入列（并发桩门禁）。验收教训：桩全绿 ≠ 端到端工作（挂载/判定/容器三处断点全是桩测不到的接线层），真实 key 端到端必须作为能力验收必经步骤。
- 2026-11-19 约束三分层与退役机制立项（模块 19 FR-4）：框架约束显式分三类——①能力补丁型（脚手架，随模型变强退役）②业务契约型（围栏，永驻不可被配置/模型绕过）③工程可靠性型（地基，永驻）；产品演进路径 = 模型能力分档评测 → 约束档位配置 → 退役决策经 RSI 采纳/回归门禁闭环（RSI 从提示词优化扩展到约束档位优化，复用 16/FR-4/10/13/14 既有机制零新建编排）。Cordis 运行期微内核评估结论：不引入（决策 7/18 §7-2 + 多实例一致性坑）；取其神弃其形——能力声明化即本 FR 的约束清单标注。
- 2026-11-19 模型经济学批次收口（模块 14 ME-1~3）：ME-1 native 角色模型拆分落地（executor 角色解析 + graph_builder per-spec 子模型传导 + binding 隔离/确定性/变更传导三重门禁）；ME-2 核心机制落地（candidate_boundary modelRolePolicy 白名单/校验/强制人工复核，生产同步点=采纳后落 agent_model_policy，ME-1 解析自动生效）；ME-3 判定无需独立实施（ME-1 + 既有路由置信度已覆盖简单任务全链快模型，supervisor 汇总轮保 main 为质量底座）。
- 2026-12-02 FR-5 软肋①②处置收口（对照表 v1.1）：①快照写故障语义——`engine/snapshot_failures.py` 瞬态分类（类名白名单，引擎层零依赖）+ 有界重试（2 次/0.2s~0.4s）+ `SnapshotWriteUnavailableError` 细分码（run.failed detail `error_kind` 出站），loop 四处 save_snapshot 全部走 resilient 包装；②statement_timeout 注入两个 PG 连接构造点（默认 30s，0 关闭，负数拒绝）。验收 `test_snapshot_failure_semantics.py` 13 项全绿；全量回归 1509 passed。同轮 19/FR-2/3/5 口径对账实测收口（FR-3 韧性 17 项 / FR-5 时间旅行 9 项全绿复测，FR-2 结论文档核对）——v2.8 期一主体 17/18/19/14 全系列实现且验证闭环（18/FR-6 连续两夜浸泡与 24h 长稳周期待独立测试机窗口；未打 tag 未部署）。
- 2026-12-02 FR-5 主从切换/toxiproxy 细粒度演练补齐（对照表 v1.2，真实栈 dev-63d93de + fault-lab）：九场景处置后内核全数复证（partition 6s 拒 / latency 11s 慢成功 / down 1s 拒 / stop-primary 0.0s 拒+后台 tick fail-closed+恢复自愈 / promote 独立新主+fencing 门禁在案 / kill-sessions 8 连接终止 / #7~#9 由 PG 门禁与软肋②新机制覆盖）；方法学注记三项沉淀（toxiproxy `[::]` 绑定与 Windows 宿主 IPv4 转发不兼容→客户端一律容器内=真实故障面；timeout toxic 静默吞包→客户端必须带 connect_timeout；partition 实测 6s 口径修正）。同轮 18/FR-6 第一夜 soak 启动（22:51 起 8h×10 用户四只读路径，容器内 audit 链路验证通：lease 0/outbox 0，stuck=348/approval=80 为旧卷历史残留非本轮增量）；连续两夜窗口以「今夜实跑 + 次夜系统级 schtasks 排程」补齐。
