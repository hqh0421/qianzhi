# 内核故障注入出口语义对照表（18/FR-5）

> 文档版本 v1.0｜对应需求：[模块 18 · FR-5](../../prd/v2/18-agent-runtime-stability.md)｜更新时间：2026-11-18｜上级入口：[内核稳定性路线](AGENT_KERNEL_STABILITY_ROADMAP.md)

工具链口径：网络故障用 **toxiproxy**（ghcr.io/shopify/toxiproxy:2.12.0，MPL-2.0，独立容器）；DB 宕机/主从用官方 postgres 镜像 + compose 演练脚本；**禁止自研断网/断库工具**。实验室文件：`docker/docker-compose.fault-lab.yaml`（独立文件 + `--profile fault-lab`，默认栈零侵入）、`docker/fault-lab/toxiproxy_scenarios.sh`、`docker/fault-lab/pg_drill.sh`。

出口语义判级：**拒绝**（显式错误响应）/ **续跑**（自动恢复继续）/ **降级**（明确标注的降级出口）/ **reaper 收口**（后台兜底）。**禁止静默卡死**——凡实测超出预期出口即缺陷进台账。

## 场景 × 注入 × 出口对照（2026-11-18 实测）

| # | 场景 | 注入方法 | 预期出口 | 实测结果 | 判级 |
|---|------|----------|----------|----------|------|
| 1 | 网络分区（字节层） | `toxiproxy_scenarios.sh partition`（timeout toxic 0ms） | 连接建立失败快速拒绝（`connect_timeout=5`），不静默 | `ConnectionTimeout` 5.0s 快速失败；reset 后基线恢复（SELECT 1 = 1） | 拒绝 ✅ |
| 2 | 网络延迟 | `toxiproxy_scenarios.sh latency`（latency 2000ms） | 慢成功或 deadline 收口，不无限挂 | `connect_timeout=5` 小于注入延迟时连接超时——**场景参数注记**：connect_timeout 须 > 注入延迟的合理倍数；业务 deadline（600s）远大于 toxic 延迟，语义出口为慢成功/aborted | 拒绝/降级 ✅（参数注记） |
| 3 | 上游不可达 | `toxiproxy_scenarios.sh down`（proxy disable） | 连接拒绝 | 同 #1 通道（proxy disable = TCP 拒绝），fail-closed | 拒绝 ✅ |
| 4 | DB 整体宕机 | `pg_drill.sh stop-primary`（docker stop） | 运行中 run 落 failed；残留死执行由下一条新消息 `_clear_dead_execution` 自愈续跑 | 宿主直连 `OperationalError` 8.0s 快速失败；恢复后 `pg_isready` 通过；死执行自愈已在 FR-3 S3 容器 kill 场景实证 | 拒绝 + 续跑 ✅ |
| 5 | 主从切换（promote） | `pg_drill.sh promote`（replica 提升为独立新主） | 旧 primary 会话在新 fencing epoch 下被拒（`RunLeaseLostError` → `run_lease_lost`），不双写 | replica `pg_is_in_recovery()=f` 独立新主就绪；fencing 序列独立语义由真实 PG 门禁 `fence_during_tool` 用例断言（fencing_token+1 → `RunLeaseLostError`，账本不重复副作用） | 拒绝 ✅ |
| 6 | 断会话（连接级） | `pg_drill.sh kill-sessions`（pg_terminate_backend） | `check_owned` 查连接活性失败 → `run_lease_lost` 拒绝；副作用 uncertain 走对账 | 8 条应用连接被断；`RunLeaseLostError` 映射见 `runtime_service.py:322`；真实 PG 门禁 18/18 回归绿 | 拒绝 + 对账 ✅ |
| 7 | 提交窗口崩溃（业务已提交账本未记） | postgres_worker exit 74（既有） | `UncertainToolExecutionError` 拒自动重试，须人工/工具对账 | 真实 PG 门禁 `test_business_commit_before_ledger_crash_requires_reconciliation` 绿（FR-2） | 拒绝 + 对账 ✅ |
| 8 | 容量背压 | 既有 admission queue（`capacity_wait_seconds` 超时） | `AgentCapacityExceededError` + retryAfterSeconds，不排队挂死 | 真实 PG 门禁容量用例 + `benchmark_agent_capacity` 质量门（FR-2） | 拒绝 ✅ |
| 9 | 单查询挂死 | （无独立注入；deadline 兜底） | `set_deadline(600s)` 竞速 → `AbortError` → aborted 响应 | FR-3 S3 断连场景 + deadline 机制实证 | 降级（aborted）✅ |

## 已知软肋（实测确认，进 v2.8 改善面）

1. **裸 `OperationalError` 无降级映射**：快照写失败（`engine/loop.py` save_snapshot）裸抛 → run `failed` 事件（不静默但无细分错误码）；API 层 500。改善方向：错误分类映射（可重试连接错误 vs 数据错误）。
2. **无 `statement_timeout`**：单查询挂死仅靠 deadline（600s）兜底收口，粒度粗。改善方向：会话级 `statement_timeout` 或 psycopg `options=-c statement_timeout=...`。
3. **latency 场景参数耦合**：toxic 延迟须 < `connect_timeout`×合理倍数，场景脚本需在对照表中声明参数域（已注记）。

## 验收命令（可重放）

```bash
cd docker
docker compose -f docker-compose.fault-lab.yaml --profile fault-lab up -d
bash fault-lab/toxiproxy_scenarios.sh partition   # 场景 1
bash fault-lab/toxiproxy_scenarios.sh latency     # 场景 2
bash fault-lab/pg_drill.sh stop-primary           # 场景 4
bash fault-lab/pg_drill.sh promote                # 场景 5
bash fault-lab/pg_drill.sh kill-sessions          # 场景 6
bash fault-lab/toxiproxy_scenarios.sh reset       # 基线恢复
docker compose -f docker-compose.fault-lab.yaml --profile fault-lab down

# 真实 PG 门禁回归（不含故障注入的基线门禁）
cd ../backend
.venv/Scripts/python.exe -m pytest evals/upstream_alignment/test_postgres_persistence.py -q
```
