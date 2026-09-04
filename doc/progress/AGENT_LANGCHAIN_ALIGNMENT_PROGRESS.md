# Agent 对齐 LangChain 系列长期实施进度

> 更新：2026-09-03｜状态：进行中｜目标：架构、执行行为与生产稳定性逐步接近 LangChain / LangGraph / Deep Agents。

## 1. 目标与完成口径

“99%”是长期对齐要求，目前没有证据支持已达到该程度。上一轮[基础改造验收](../acceptance/AGENT_THREE_LAYER_ACCEPTANCE_2026-09-03.md)仅完成内部基础实现，不是本目标的完成证据。本专项保持进行中，单批测试通过不得关闭总目标。

范围包含 Framework 抽象与组合、Runtime 持久执行、Harness 上下文/环境/委派、高码复用及故障/容量验证。生产平台治理必须有真实证据，不能以相似类名、模拟数据库或测试数量代替。既有工具所有权、租户授权、审批和不可信代码隔离是强制约束。

实现程度统一使用以下等级，不用主观百分比：

| 等级 | 含义 |
| --- | --- |
| S0 | 未实现，或仅有设计 |
| S1 | 有部分实现，但关键行为/边界缺失 |
| S2 | 本地行为回归通过；可以使用模型/数据库替身，不能推导生产效果 |
| S3 | 固定兼容上游基线的差分行为与真实集成验收通过 |
| S4 | 真实故障恢复、并发/长稳与发布回归门禁通过 |

只有锁定兼容基线、用例清单和环境后，才计算“已通过的对齐用例/全部适用对齐用例”。该比值是已声明范围内的行为覆盖率，不是生态整体兼容率或可用性。任何 P0 授权/数据丢失/重复副作用缺陷都阻止完成，即使比值达到 99%。不能通过删掉难测项或重定义分母提高完成度。

## 2. 基线登记

| 对象 | 本地快照 | 核对结果 |
| --- | --- | --- |
| LangChain | 1.3.18；`f5ee2b65f4cf2f1a9fe688bcae6ad2af966582bd` | 已更新 master，补齐 sparse 的 libs/langchain_v1；原 1.0.8 实为 langchain-classic，已纠正误读 |
| LangGraph | 1.2.11；`11738d83db4320bb191804342b5c76ae7eca54a0` | 已更新 main；固定发行包隔离安装和首批图执行差分通过 |
| Deep Agents | 0.7.13；`54fe91fd3745e285899961bfe74380c837674164` | 已更新 main；要求 langchain >=1.3.18，与当前直接版本范围相符 |

核对依据为 `reference-projects/langchain-ai_*/` 的 git HEAD 与 pyproject。2026-09-03 同时核对官方[Middleware](https://docs.langchain.com/oss/python/langchain/middleware/overview)、[自定义 hooks](https://docs.langchain.com/oss/python/langchain/middleware/custom)、[持久化](https://docs.langchain.com/oss/python/langgraph/persistence)、[Deep Agents](https://docs.langchain.com/oss/python/deepagents/overview)。网页是功能参考，不充当可复现依赖锁。

用户已授权更新参考仓库；三者均快进至本次 fetch 的默认分支且工作树干净，详情与更新前 commit 见[上游基线](../reference/LANGCHAIN_UPSTREAM_BASELINE.md)。最初所谓“1.0.8 与 Deep Agents 不兼容”是目录误读，不作为实际兼容性结论保留。

隔离环境已建立在 `backend/evals/langchain_alignment/`，完整传递依赖、下载源和制品哈希固定在 uv.lock；实际导入并运行 LangChain 1.3.18、LangGraph 1.2.11、Deep Agents 0.7.13。发行包与默认分支源码分别记录，不将版本相同当成内容哈希相同。复现与测量边界见[差分说明](../../backend/evals/langchain_alignment/README.md)，完整观察见[机器报告](../../backend/evals/langchain_alignment/latest-report.json)。

首批八项按路径分别记录：默认 Runtime 五项一致、三项未支持；新增原生高码路径七项一致、一项未支持。后端已加入可选 langchain 依赖组并完成锁定、安装和集成测试。[原生适配](../tech/agent/LANGGRAPH_NATIVE_ADAPTER.md)位于应用代码中，可由高码显式调用；平台默认 Runtime、现有 provider 与运行状态 API 尚未迁移，不合并两条路径的完成程度。

## 3. 对齐矩阵（24 项，初始盘点）

| ID | 层/能力 | 程度 | 已有证据 | 未完成项/下一验收 |
| --- | --- | --- | --- | --- |
| F01 | 版本化定义与执行上下文 | S2 | 内部定义 round-trip / 高码运行回归 | 完整字段、版本迁移与上游语义对照 |
| F02 | 消息/模型/结构化输出协议 | S1 | 既有 provider 与运行 schema | 多模态 content blocks、统一错误/输出适配 |
| F03 | 节点式生命周期 | S1 | A1 已补规划/汇总 hooks、所有清理器执行、主异常优先与失败终态回归 | 上游节点状态更新/跳转语义、完整模型调用覆盖差分；本批通过不代表整项等效 |
| F04 | wrap middleware/短路/重试 | S1 | 原生高码路径直接复用上游 wrap，短路差分和重试预算检查通过 | 默认链迁移、完整状态命令/重试组合、失败预算持久性 |
| F05 | 策略与图/子图组合 | S1 | ReAct / Plan Runtime | 通用状态转移、reducer、可组合策略与业务解耦 |
| F06 | 上游兼容适配层 | S1 | 应用代码新增原生 Harness/Runtime/tool adapter；后端依赖安装与高码示例通过 | 现有 provider/工具 schema/平台状态事件映射、默认链迁移；不是无缝替代 |
| R01 | 检查点与持久事务 | S1 | 原生路径接入上游 PostgreSQL saver、sync durability，独立提交与客户端崩溃恢复实测；持久路径新增宿主 session_factory 契约，业务提交先于账本记录的顺序与崩溃窗口经真实进程验证 | 默认链仍仅 flush，且运行端点全程持有共享事务（已登记缺陷）；默认链工具迁移、版本迁移与 DB 服务故障验证 |
| R02 | 人工中断与精确恢复 | S2 | 内存行为基线 + 真实 PostgreSQL 跨进程批准/竞争/重放验证 | 平台审批路由和多租户集成、编辑/拒绝的全量持久化门禁 |
| R03 | 跨实例调度/租约 | S1 | PostgreSQL 会话锁，真实进程竞争与持锁进程退出接管通过 | 队列调度、租约 TTL、网络分区 fencing、容量与平台接入 |
| R04 | 重试/幂等/副作用 | S1 | 持久工具账本；已记录结果重放；未知结果停止并经有审计核对恢复；业务事务已提交而账本未记录的窗口、失败调用回滚均经真实进程验证 | 外部服务幂等、补偿、核对权限/UI；不保证 exactly-once |
| R05 | 取消/超时/预算 | S1 | AbortSignal 与局部步数预算 | 统一 deadline、取消传播、重试/子调用成本累计 |
| R06 | 流式事件与观测 | S1 | SSE 与外层生命周期事件 | 统一事件序列、持久重放、OTel/树形关联 |
| R07 | 状态历史/分叉 | S1 | 原生路径已提供范围绑定的历史读取，内存图差分通过 | 默认链、inspect/update/fork、安全分叉与副作用边界 |
| H01 | 高码组装与工具范围 | S2 | 示例、严格引用/冲突回归 | 声明式完整 schema 与兼容适配 |
| H02 | 规划与受控委派 | S1 | 一级委派、Plan Runtime | 子任务生命周期、并行/预算、上游行为对照 |
| H03 | 上下文压缩/卸载 | S1 | 长工具结果归档读取 | token 预算、摘要质量、tool pair 完整性、多模态 |
| H04 | Skills 渐进加载 | S1 | 宿主授权的内容字典读取 | 标准 Skill 来源/schema/版本与真实执行关联 |
| H05 | 长期记忆 | S1 | 本轮宿主文本/状态内容 | 跨会话 Store、namespace/权限、保留策略 |
| H06 | 文件系统/沙箱 backend | S0 | Mock；已有平台工具，不等于完整 backend | 统一环境接口、配额、文件/网络隔离、供应商适配 |
| H07 | Package/CLI/开发生命周期 | S0 | Python 内部示例 | init/validate/eval、包迁移、发布/回滚/兼容 |
| Q01 | 上游差分行为基准 | S1 | 固定八项：默认链 5 一致/3 未支持，原生路径 7 一致/1 未支持；另有 10 组边界检查 | 扩展全矩阵、审批编辑、状态更新、真实故障用例；边界回归不计上游差分覆盖 |
| Q02 | 真实持久化与故障注入 | S1 | 用户本地 PostgreSQL 16.15，真实子进程退出/提交窗口/竞争；独立事务验证副作用次数；十项用例扩至十三项（新增平台工具事务四场景），门禁改在专用数据库 qianzhi_alignment 运行以隔离开发流量 | DB 宕机/主从切换、网络分区、外部服务与完整多租户门禁 |
| Q03 | 并发/长稳/性能基准 | S0 | 无可用测量报告 | 固定硬件/负载、吞吐/延迟/内存/24h 长稳 |
| Q04 | 真实任务质量与发布门禁 | S0 | 无上游对照数据集 | 同模型/工具的固定任务集、置信区间、回滚证据 |

当前分布：S0=4，S1=17，S2=3，S3=0，S4=0；不换算百分比。本批未提升等级：持久路径的平台工具事务契约补齐了 R01/R04 的关键行为证据，但默认链迁移未完成，能力项保持 S1。真实数据库验证已经开始，但默认链迁移、平台事务和全量故障范围尚不完整，不将整个能力项提升为 S3。

## 4. 实施批次与依赖

| 批次 | 当前状态 | 交付/退出条件 |
| --- | --- | --- |
| A0 基线与证据 | 首批局部闭环 | 最新源码、固定发行包隔离环境、完整依赖 lock 和 8 项差分 runner 已具备；全矩阵差分集仍需扩展 |
| A1 生命周期可靠性 | 本批局部闭环 | 规划/汇总 hooks、全部清理器执行、失败不伪装成功；4 项新增回归 + 101 项基线通过，F03 整项仍为 S1 |
| A2 可组合 Framework | 首批局部闭环，继续推进 | 原生高码路径、后端依赖、宿主工具/审批/上下文、取消/预算与历史已验证；默认链/provider/状态事件迁移与完整组合未完成 |
| B1 持久执行 | 第二批局部闭环，继续推进 | PostgreSQL saver/账本/进程锁/核对审计与真实客户端故障验证已具备；持久路径平台工具事务契约（session_factory、提交顺序、失败回滚）已验证；门禁隔离至专用数据库；provider/状态事件适配、DB 服务故障及默认链迁移未完成 |
| B2 调度与容量 | 未开始 | 队列/租约/幂等/超时，与固定负载故障测试闭环 |
| C Harness 对齐 | 未开始 | Skills/Store/上下文/backend/委派逐项达到 S3，不绕过平台安全 |
| D 高码与质量闭环 | 未开始 | Package/CLI/兼容迁移，差分/真实任务/长稳/发布验收 |

初始拟定门槛：同模型和同工具；强制安全用例全部通过；可重复行为用例覆盖达到约定 99%；性能基准固定机器与负载后记录 P50/P95、吞吐、错误率、内存与成本，不预先伪造数值。真实任务效果单独按数据集与置信区间评估，不能把 hook 单测通过率称为任务成功率。

## 5. 最新批次闭环记录（B1 第二批）

- 已完成：持久路径的平台工具事务契约落地。`AgentExecutionContext` 新增 `session_factory`；工具适配在持久模式下为每次调用提供独立会话，成功调用提交业务事务、失败调用回滚，业务提交先于账本完成记录。共享 session 与持久模式并存的拒绝保持不变。
- 门禁隔离：真实 PostgreSQL 门禁改在专用数据库 `qianzhi_alignment` 运行（默认派生连接首次自动创建；显式 `QIANZHI_ALIGNMENT_POSTGRES_DSN` 覆盖时不创建）。起因：上游 saver setup 的 `CREATE INDEX CONCURRENTLY` 等待同库全部事务，开发库中的运行长事务曾使本门禁八项全部超时。
- 登记缺陷（未修复）：默认链运行端点（`/agents/runtime/run`、`/runtime/resume`、`/chat`、`/chat/stream`）在整个运行期间持有同一共享会话，只在运行结束后提交；模型调用期间连接处于 `idle in transaction`（实测两个会话分别以工作区绑定/成员解析查询开事务，运行期间持锁超过 4 分钟，运行结束后释放）。它阻塞同库 `CONCURRENTLY` DDL 并长期占用连接池，属于默认链迁移批的必修项；本批仅登记证据并隔离门禁，不宣称修复。
- 真实证据：PostgreSQL 16.15 上 `13 passed in 68.82s`，新增四个平台工具事务场景：独立会话提交对外可见；业务事务已提交而账本未记录时进程退出，须核对后恢复且副作用仅一次；失败调用回滚后无残留副作用；无工厂时持久运行不外借会话。客户端进程在新窗口直接退出；报告含数据库名、用例、源码摘要与 schema 清理，见[机器报告](../../backend/evals/langchain_alignment/postgres-report.json)及[技术方案](../tech/agent/LANGGRAPH_POSTGRES_PERSISTENCE.md)。
- 差分证据：默认路径仍为 5 一致/3 未支持，原生路径仍为 7 一致/1 未支持；数据库测试独立报告，不增加八项行为分母，也不冒充全平台生产完成率。
- 最新实测：`128 passed in 84.06s`，组成是 111 项原链/原生/差分门禁 + 13 项真实 PostgreSQL + 4 项事务顺序单测（新增 `tests/test_agent_langgraph_tool_transactions.py`）；Ruff 通过。本轮测试 schema 已清理。
- 尚存差距：平台 provider/ModelConfig 到上游模型对象的适配、运行状态/事件映射、默认链迁移（含上述共享事务缺陷修复）、DB 服务宕机、网络分区、队列/租约、外部服务幂等、完整核对权限/UI、Deep Agents backend、长稳和真实任务质量未完成。
- 下一步：先做 ModelConfig/provider 到 LangChain 模型对象的适配（依赖锁定与离线差分），再做运行状态事件映射，然后开始默认链迁移评估与 B2 容量治理；继续 B1 的数据库服务故障验证。

每批更新本节的“代码证据、实测结果、尚存差距、下一步”；阶段完成时可归档验收记录，本专项仅在总门槛达成后关闭。

本批复现命令（工作目录 backend）：

```powershell
.venv/Scripts/python.exe -m pytest evals/langchain_alignment/test_postgres_persistence.py evals/langchain_alignment/test_alignment.py evals/langchain_alignment/test_native.py tests/test_agent_langgraph_adapter.py tests/test_agent_langgraph_tool_transactions.py tests/test_agent_lifecycle_reliability.py tests/test_agent_three_layer.py tests/test_agent_harness.py tests/test_agent_approval_resume.py tests/test_plan_runtime.py tests/test_agent_runtime_state_scope.py tests/test_agent_v1_guardrails.py tests/test_super_agent_tool_policy.py tests/test_subagent_execution_strategy.py tests/test_workspace_agent_run_service.py tests/test_agent_model_policy.py tests/test_agent_node_definition_execution.py tests/test_tool_discovery.py tests/test_workspace_agent_approval_persistence.py tests/test_workspace_agent_tool_registry.py tests/test_agent_acceptance.py tests/test_builtin_agent_catalog.py tests/test_workspace_agent_routing.py -q -p no:cacheprovider
```
