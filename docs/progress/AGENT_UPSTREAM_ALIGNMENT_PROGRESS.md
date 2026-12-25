# Agent 对齐 LangChain 系列长期实施进度

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 更新：2026-09-11｜状态：进行中｜目标：架构、执行行为与生产稳定性逐步接近 LangChain / LangGraph / Deep Agents。

## 1. 目标与完成口径

“99%”是长期对齐要求，目前没有证据支持已达到该程度。上一轮[基础改造验收（历史）](../HISTORY.md)仅完成内部基础实现，不是本目标的完成证据。本专项保持进行中，单批测试通过不得关闭总目标。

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

用户已授权更新参考仓库；三者均快进至本次 fetch 的默认分支且工作树干净，详情与更新前 commit 见[上游基线](../reference/UPSTREAM_BASELINE.md)。最初所谓“1.0.8 与 Deep Agents 不兼容”是目录误读，不作为实际兼容性结论保留。

隔离环境已建立在 `backend/evals/upstream_alignment/`，完整传递依赖、下载源和制品哈希固定在 uv.lock；实际导入并运行 LangChain 1.3.18、LangGraph 1.2.11、Deep Agents 0.7.13。发行包与默认分支源码分别记录，不将版本相同当成内容哈希相同。复现与测量边界见[差分说明](../../backend/evals/upstream_alignment/README.md)，完整观察见[机器报告](../../backend/evals/upstream_alignment/latest-report.json)。

首批八项按路径分别记录：当时的 Legacy Runtime 五项一致、三项未支持；新增原生高码路径七项一致、一项未支持。后端随后已将 langchain 依赖提升为生产依赖，并完成 provider、公共状态 API 与 V2 默认 Native 主链迁移。[原生适配](../tech/agent/NATIVE_GRAPH_RUNTIME.md)保留两条路径的差分事实，不因默认值切换合并或重写历史分母。

## 3. 对齐矩阵（24 项，初始盘点）

| ID | 层/能力 | 程度 | 已有证据 | 未完成项/下一验收 |
| --- | --- | --- | --- | --- |
| F01 | 版本化定义与执行上下文 | S2 | 内部定义 round-trip / 高码运行回归 | 完整字段、版本迁移与上游语义对照 |
| F02 | 消息/模型/结构化输出协议 | S1 | 既有 provider 与运行 schema | 多模态 content blocks、统一错误/输出适配 |
| F03 | 节点式生命周期 | S1 | A1 已补规划/汇总 hooks、所有清理器执行、主异常优先与失败终态回归 | 上游节点状态更新/跳转语义、完整模型调用覆盖差分；本批通过不代表整项等效 |
| F04 | wrap middleware/短路/重试 | S1 | 原生高码路径直接复用上游 wrap，短路差分和重试预算检查通过 | 默认链迁移、完整状态命令/重试组合、失败预算持久性 |
| F05 | 策略与图/子图组合 | S1 | ReAct / Plan Runtime | 通用状态转移、reducer、可组合策略与业务解耦 |
| F06 | 上游兼容适配层 | S2 | 原生 Harness/Runtime/tool adapter；ModelConfig/provider bridge、公共状态事件和 V2 默认主链接入通过 | 真实供应商集成与扩展差分；不是生态无缝替代 |
| R01 | 检查点与持久事务 | S2 | 默认 Native 主链接入 PostgreSQL saver；模型等待释放事务，且工具/串行子智能体采用独立 Session 的成功提交、失败回滚契约 | 全端点 PostgreSQL、DB 服务故障与外部副作用门禁 |
| R02 | 人工中断与精确恢复 | S2 | 内存行为基线 + 真实 PostgreSQL 跨进程批准/竞争/重放验证 | 平台审批路由和多租户集成、编辑/拒绝的全量持久化门禁 |
| R03 | 跨实例调度/租约 | S2 | PostgreSQL thread/容量双锁、单调 fencing、可取消有界背压与断连恢复；持久 ticket 的租户公平、取消、过期、claim 重领及 Runtime lease 交接经真实数据库和固定负载验证 | 用户查询/取消 API、优先级、数据库整体宕机/网络分区/主从切换、多实例持续负载 |
| R04 | 重试/幂等/副作用 | S1 | 持久工具账本；已记录结果重放；未知结果停止并经有审计核对恢复；业务事务已提交而账本未记录的窗口、失败调用回滚均经真实进程验证 | 外部服务幂等、补偿、核对权限/UI；不保证 exactly-once |
| R05 | 取消/超时/预算 | S2 | 请求级单调 deadline 与 AbortSignal 统一传播至主 Agent、一级子智能体、模型和工具；稳定超时终态及本地确定性回归 | 跨实例 worker 取消、重试/子调用成本累计、真实故障与长稳门禁 |
| R06 | 流式事件与观测 | S2 | 默认 Native SSE；run/model/tool/approval 有序事件；租户绑定事件表、跨进程幂等、跨连接游标/IDOR、保留任务与前端有界续传通过 | OTel/树形关联与生产流量门禁 |
| R07 | 状态历史/分叉 | S1 | 原生路径已提供范围绑定的历史读取，内存图差分通过 | 默认链、inspect/update/fork、安全分叉与副作用边界 |
| H01 | 高码组装与工具范围 | S2 | 示例、严格引用/冲突回归 | 声明式完整 schema 与兼容适配 |
| H02 | 规划与受控委派 | S2 | 一级委派、Plan Runtime；只读 `research`/`knowledge` 有界 fan-out、独立 Session、失败隔离与确定性聚合回归通过 | 写任务 DAG/资源冲突检测、跨实例预算与完整上游行为对照 |
| H03 | 上下文压缩/卸载 | S1 | 长工具结果归档读取 | token 预算、摘要质量、tool pair 完整性、多模态 |
| H04 | Skills 渐进加载 | S1 | 宿主授权的内容字典读取 | 标准 Skill 来源/schema/版本与真实执行关联 |
| H05 | 长期记忆 | S1 | 本轮宿主文本/状态内容 | 跨会话 Store、namespace/权限、保留策略 |
| H06 | 文件系统/沙箱 backend | S2 | `PlatformEnvironmentBackend` 以 reuse-only 统一注册文件工具、出站防护联网工具与既有代码沙箱；per-run 操作/字节/次数配额在 Runtime 注册表层强制（两条执行链含子智能体）并经 `environmentQuota` 响应字段与终态事件白名单可观测；真实沙箱集成门禁与隔离实证门禁通过 | 跨运行/会话配额治理、前端配额展示、多供应商适配矩阵 |
| H07 | Package/CLI/开发生命周期 | S0 | Python 内部示例 | init/validate/eval、包迁移、发布/回滚/兼容 |
| Q01 | 上游差分行为基准 | S1 | 固定八项：默认链 5 一致/3 未支持，原生路径 7 一致/1 未支持；另有 10 组边界检查 | 扩展全矩阵、审批编辑、状态更新、真实故障用例；边界回归不计上游差分覆盖 |
| Q02 | 真实持久化与故障注入 | S1 | PostgreSQL 17.11 的 18 项真实门禁覆盖子进程退出、提交窗口、竞争、fencing、容量背压、租约断连、持久 ticket 状态机与 lease handoff；专用 qianzhi_alignment 隔离开发流量 | DB 整体宕机/主从切换、真实网络分区、外部服务与完整多租户端到端门禁 |
| Q03 | 并发/长稳/性能基准 | S1 | PostgreSQL 17.11 单机固定突发负载报告，记录准入/拒绝等待、完成吞吐、峰值租约和连接占用 | 多实例固定硬件矩阵、资源/成本、持续吞吐与 24h 长稳 |
| Q04 | 真实任务质量与发布门禁 | S0 | 无上游对照数据集 | 同模型/工具的固定任务集、置信区间、回滚证据 |

当前分布：S0=2，S1=12，S2=10，S3=0，S4=0；不换算百分比。R03 已完成真实多进程所有权、fencing、容量准入、单机固定突发负载、持久 ticket 状态机及 Runtime lease handoff，但没有用户排队 API、网络分区或多实例持续负载证据，因此仍为 S2。Q03 因可复现机器报告维持 S1，不代表已建立生产容量阈值。H06 已具备统一环境面、Runtime 层配额、真实沙箱集成与隔离实证门禁，但无多供应商矩阵与跨会话配额治理，保持 S2。H02、R01 和 R05 同样已有局部闭环，仍无完整上游差分和生产故障门禁。R06 的 Native 持久事件、默认链和前端续传已接通，仍缺 OTel 与生产流量门禁；F06 已迁移默认链，但尚无真实供应商和完整扩展差分，均不能提升为 S3。

## 4. 实施批次与依赖

| 批次 | 当前状态 | 交付/退出条件 |
| --- | --- | --- |
| A0 基线与证据 | 首批局部闭环 | 最新源码、固定发行包隔离环境、完整依赖 lock 和 8 项差分 runner 已具备；全矩阵差分集仍需扩展 |
| A1 生命周期可靠性 | 本批局部闭环 | 规划/汇总 hooks、全部清理器执行、失败不伪装成功；4 项新增回归 + 101 项基线通过，F03 整项仍为 S1 |
| A2 可组合 Framework | 默认链闭环，继续扩展 | 原生高码路径、ModelConfig/provider bridge、有序事件、租户绑定持久重放、前端续传及默认 Native 主链已完成；真实供应商和扩展差分仍待验证 |
| B1 持久执行 | 默认链闭环，继续故障治理 | PostgreSQL saver/账本/进程锁/核对审计、真实客户端故障、平台工具事务及默认 Native 接入已验证；DB 服务故障与生产灰度仍未完成 |
| B2 调度与容量 | 第五批第二个局部闭环 | 请求级 deadline、thread/容量准入、fencing、有界背压、断连恢复、持久 admission ticket 及 Native Runtime lease handoff 已完成；用户 API、数据库级故障与持续负载仍待闭环 |
| C Harness 对齐 | 未开始 | Skills/Store/上下文/backend/委派逐项达到 S3，不绕过平台安全 |
| D 高码与质量闭环 | 未开始 | Package/CLI/兼容迁移，差分/真实任务/长稳/发布验收 |

初始拟定门槛：同模型和同工具；强制安全用例全部通过；可重复行为用例覆盖达到约定 99%；性能基准固定机器与负载后记录 P50/P95、吞吐、错误率、内存与成本，不预先伪造数值。真实任务效果单独按数据集与置信区间评估，不能把 hook 单测通过率称为任务成功率。

### 4.1 2026-09-06 V2 Agent 优先级审计

当前缺少真实用户覆盖量、团队容量和工期数据，不使用虚构 RICE 分数；采用适合工程准入对齐的 MoSCoW，以生产阻断和默认链迁移依赖排序：

| Rank | 类别 | 事项 | 依据与完成边界 |
| --- | --- | --- | --- |
| 1 | Must | 租户绑定的持久事件日志与游标重放 | **后端闭环完成**：独立表、复合租户外键、跨进程原子去重、安全白名单、跨连接 `after` 游标/IDOR 及有界保留任务均经真实 PostgreSQL 验证；前端续传随 Rank 2 默认链接入 |
| 2 | Must | 默认 Agent 主链迁移与共享 session 长事务修复 | **本轮闭环完成**：模型等待与工具事务边界、Native 生产依赖/schema/进程资源、公共端点、前端续传、默认值、启动 fail-closed 和 Legacy 回滚均已接通；生产灰度观察归入后续发布运维 |
| 3 | Must | B2 队列、租约、deadline、幂等和容量门禁 | 长任务与跨实例正确性的生产前置条件；须覆盖网络分区、租约 fencing、取消传播和固定负载 |
| 4 | Must | 强隔离 Sandbox/Filesystem Backend | Harness H06 仍为 S0；未完成前不能开放不可信代码、模板或任意文件环境 |
| 5 | Should | Prompt 固定任务集与跨模型发布阈值 | 本批只闭环静态安全/结构门禁；回答质量、工具选择、成本和方差仍须真实模型评测 |
| 6 | Should | Harness Store、Skills 和上下文生产治理 | 当前是宿主内容字典和快照内归档，不是跨会话 Store、标准 Skill 来源或完整 token 治理 |
| 7 | Could | Agent Package/CLI/Git 生命周期 | H07 仍为 S0；应在 Runtime、安全与质量门禁稳定后推进，避免固化未收敛协议 |

结论：三层职责和局部实现已经建立，但整体未完善；Framework/Runtime 多数能力仍为 S1/S2，Harness 的 Backend、Store、Package/CLI 仍有明显缺口。Prompt V2 已完成模块化与可回放结构，本批补齐静态质量门禁和最终运行 Prompt 归因，但尚无证据称真实任务质量已优化。

## 5. 当前闭环目标（H06 第五批：配额可观测展示）

- 状态：本批局部闭环完成。第一至四批（reuse-only 统一环境面、按运行配额、真实沙箱集成门禁、Runtime 层配额下沉、隔离实证门禁）结论见文末"上一闭环"。
- 对齐模板：环境后端只复用已注册宿主能力（reuse-only），不打开新的本机路径/URL/数据库入口；代码执行只经既有 `QianzhiCodeSandbox` 服务；资源消耗按运行记账并在副作用前强制；审批与工具所有权语义继承原始定义。
- 本批范围（第五批）：`RunResourceBudget.usage()` 提供消费计数+强制上限的公共观测载荷；legacy `AgentRuntime.run` 在成功与审批暂停响应的 `structured.environmentQuota` 挂载 usage（未启用配额时不出现该字段）；原生 `GraphRuntime` 终态 run completed 事件 detail 携带 `environment` usage 并进入持久白名单（`agent_run_events`，仅计数与整数上限），默认监督链响应同样挂载 `structured.environmentQuota`。前端续传消费 `agent_run_events` 时即可获得每轮配额消耗。
- 上一批范围（第四批）：新增 `tests/test_harness_sandbox_isolation.py` 四项真实沙箱隔离门禁（`QIANZHI_RUN_INTEGRATION_TESTS=1`）：per-request `enable_network=false` 在沙箱 syscall 层被强制阻断（含网络开启的阳性对照，证明负向不空洞）；沙箱自身凭据（API key）不进入代码环境/输出/结果；代码视角的文件系统被掩蔽（`/etc/passwd`、`/proc`、`/dependencies`、`/conf` 挂载均不可见）；被阻断的出网尝试经平台环境后端映射为确定性 Observation 且计入运行配额。已文档化边界：掩蔽文件系统无 CA 存储，沙箱代码对外 HTTPS 会证书校验失败，需网络的代码应面向 HTTP 端点。
- 上一批范围（第三批）：配额从 Harness 包装下沉为 Runtime 注册表域能力——`AgentToolRegistry` 增加运行账本挂载点，`execute` 在副作用前同步检查并预留（写入字节按 payload 预留、读入字节按结果补充），`filtered()` 子视图继承账本；legacy `AgentRuntime.run` 与原生 `create_native_agent`（含子智能体递归与默认监督链）共享 `app/core/agent/environment_quota.py` 的 `EnvironmentQuota`/`RunResourceBudget`，部署开关 `AGENT_ENVIRONMENT_QUOTA_ENABLED`（默认关闭）与上限由配置决定； Harness 后端去重为复用同一共享账本。平台自有工具在两条执行链上从此都受配额治理，且不触碰 legacy 工具防替换边界。
- 上一批范围（第二批）：`QianzhiCodeSandbox.run` 支持按调用 `enable_network` 覆盖（后端只能收紧平台策略、不能放大）；超限代码结果对象整体丢弃、仅保留有界 preview 与 `resultTruncated` 标记，模型上下文不可被结果洪泛；新增 6 项真实沙箱集成门禁（`QIANZHI_RUN_INTEGRATION_TESTS=1`，含真实 python/javascript 执行、后端超时包含失控代码、真实执行配额、服务不可达确定性 Observation、非法输入不触达沙箱）与高码端到端示例 `examples/platform_environment.py`（原生 Harness 路径装配环境后端）。
- 装配边界澄清：legacy 运行时自动装载平台静态注册表，向其注入同名包装工具会触发"工具替换冲突"保护（有意的防替换安全边界）；环境后端面向宿主显式供工具的原生高码路径，示例与文档已同步该约束。
- 本批范围：新增 `harness/backends/platform.py`（`PlatformEnvironmentBackend` + `EnvironmentQuota` + `PlatformEnvironmentMiddleware`）。文件能力包装注册的 file_* 工具定义（同 schema 同审批标记，仅换配额执行器）；联网能力包装出站防护的 `web_fetch`/`web_search`；`run_code` 经沙箱服务执行 python/javascript，输出截断、超时受配额约束；缺工具、禁用沙箱时构造即失败（fail closed）。
- 退出条件：配额（文件操作数/写入字节/联网次数/代码次数）确定性生效且超限返回 ok=False Observation 而非异常；被拒调用不得触达底层工具；每次新运行重置预算、审批恢复保留余量；注册表缺工具或 `code_sandbox_enabled=false` 时构造拒绝；产品、技术与进度文档同步；独立提交并推送 `v2`。
- 验证：第五批新增 3 项观测回归（usage 载荷形状、legacy 响应挂载与未启用不挂载、原生终态事件/持久白名单/无预算不携带）；后端全量 `896 passed, 14 skipped`。第四批真实沙箱隔离门禁 `4 passed`（未开开关时按 4 项 skip）。第三批新增 `tests/test_agent_runtime_resource_quota.py` 8 项（注册表级副作用前拒绝与字节预留、校验阶段仍生效、字节预算、联网/未分类分类、filtered 继承、settings 门控、legacy 全链配额生效、原生工厂账本透传及同轮第二次调用被拒）；后端全量 `893 passed, 10 skipped`；修改范围 Ruff 通过。第二批验证：真实沙箱 `6 passed`（20 秒，覆盖双语言执行、超时、配额、不可达与非法输入）；单元门禁扩至 13 项；全量 `885 passed, 10 skipped`。第一批验证：`tests/test_harness_platform_backend.py` 11 项（fail-closed 构造、reuse-only 包装、操作/字节记账、写入预算副作用前拒绝、联网配额、runtime_context 透传、代码输出截断、失败映射确定性 Observation、非法参数不触达沙箱、中间件重置/恢复语义、底层异常转 Observation）；当时全量 `883 passed, 4 skipped`。
- 边界：Runtime 账本按运行实例挂载；Harness 后端在宿主自供工具的独立路径上仍持自身账本（两条机制共用同一配额定义，勿在同一次运行叠加）；进入执行的调用即消耗操作配额（异常失败同样计数）；沙箱出网行为由沙箱服务自身治理，本批只保证"只能收紧"的传递契约；`file_write` 字节预检只覆盖文本 content，不覆盖二进制路径；逃逸回归与独立容器供应商适配未做。
- 非目标：任意本机路径访问、不可信模板隔离（V2 P0 由工作流域承接）、跨会话记忆。
- 下一闭环：前端会话界面展示每轮配额消耗（消费 `environment` 事件/响应字段），以及独立沙箱供应商适配矩阵；H06 的后端能力面至此闭环（S2 维持，升 S3 需多供应商矩阵与跨会话治理）。

### 上一闭环（H06 第四批：沙箱隔离实证门禁）

### 上一闭环（H06 第一批：平台环境后端）

### 上一闭环（R03/Q02/Q03/B2 第五批之二：ticket → lease handoff）

- 状态：本批局部闭环完成。
- 对齐模板：Runtime 只能领取自己的公平队首票据；等待不持有运行租约连接；claim 有效期内取得 thread/容量锁与 fencing lease 后才完成票据；容量竞争失败退回，异常/超时/取消清理活动票据；相同 thread 并发请求不得共享或取消对方票据；公共超时语义保持兼容。
- 本批范围：新增 `claim_if_next()`、进程级 2 连接短事务池、有界 handoff semaphore 和 `PostgresAgentPersistence.admitted_lease()`；默认 Native `_invoke` 以 `workspace_id` 为租户进入该路径；固定负载 runner 改测真实 ticket→lease 流程。
- 退出条件：真实 PostgreSQL 验证公平队首所有权与单槽释放后的票据交接；同 thread 竞争仍只允许一个执行；固定突发负载不越过容量槽且等待请求不按并发数持有租约连接；产品、技术、进度文档同步；独立提交并推送 `v2`。
- 验证：定向回归 21 项通过；后端全量 `872 passed, 4 skipped`；PostgreSQL 17.11 完整持久化门禁 `18 passed in 198.70s`，随机 schema 已清理；固定负载 2 槽 × 8 并发 × 5 轮，租约持有 300ms、等待 200ms，40 次中 10 完成/30 拒绝/0 异常，峰值活动租约 2，连接从预热基线 3 到峰值 6（增量 3），结构门禁通过且 schema 已清理；修改范围 Ruff 与补丁空白检查通过。
- 边界：内部票据只服务同步请求的有界准入；公共聊天仍在超时后返回 `agent_capacity_exceeded`，没有用户可见的排队状态、查询/取消 API 或断线后继续等待；单机短时数据不是生产 SLA。
- 非目标：公共排队 UI、优先级队列、运行租约 TTL、数据库整体宕机/主从切换、真实网络分区、AIOS 或递归子智能体。
- 下一闭环：补用户范围票据查询/取消与公共状态契约，再做多进程重启/连接占用持续回归；数据库整体与网络故障门禁随后独立推进。

### 上一闭环（R03/Q02/B2 第五批之一：持久 admission ticket 状态机）

- 状态：本批局部闭环完成。
- 对齐模板：票据状态持久且租户绑定；同一 thread 只有一个活动票据；调度兼顾租户当前占用和 FIFO；取消/任务过期可终止；claim 失效后可重领；旧 token 不能完成；所有等待操作只用短连接；claim TTL 与运行租约严格分离。
- 本批范围：新增 `PostgresAdmissionQueue`、Alembic `20260911_0062`、活动 thread 部分唯一索引和调度索引；实现幂等入队、租户范围读取/取消、短事务领取、完成、退回、任务过期和过期 claim 恢复。`PostgresAgentPersistence` 初始化/启动校验同步票据表。
- 退出条件：真实 PostgreSQL 验证 A 租户连续入队后 B 租户不会饥饿；两个并发领取不重复；错误或过期 token 不能完成；Worker claim 失效后新 Worker 获得新 token；取消和任务 deadline 形成终态；0062 唯一 head 及真实迁移通过；产品、技术和进度文档同步；独立提交并推送 `v2`。
- 验证：定向单元门禁 13 项通过；后端全量 `872 passed, 4 skipped`；PostgreSQL 17.11 完整持久化门禁 `17 passed in 191.74s`，机器报告含新状态机场景和源码哈希，随机 schema 已清理；Alembic 唯一 head 为 `20260911_0062`，在空测试库模拟 0061 schema 后真实升级至 0062，表及 4 个索引核对通过，测试库已删除；修改范围 Ruff 与补丁空白检查通过。
- 边界：公共 Runtime 尚未消费票据，聊天仍返回既有容量拒绝，前端不展示“排队中”；完整历史迁移链在本机临时 PostgreSQL 因缺少既有 `pgvector` 扩展未执行，0061→0062 已独立真实验证；claim TTL 不能抢占正在运行的 Agent。
- 非目标：公共排队 API/UI、运行租约 TTL、优先级队列、生产 SLA、数据库整体宕机/主从切换、AIOS 或递归子智能体。
- 下一闭环：票据与租约交接已由当前批完成；用户范围查询/取消和断线等待仍进入下一闭环。

### 上一闭环（R03/Q03/B2 第四批：固定负载容量基线）

- 状态：本批闭环完成。
- 对齐模板：固定输入参数、真实数据库、环境与源码可追溯；同时记录准入等待、连接占用、完成吞吐和拒绝率；结构门禁与机器性能结论分离；测试 schema 必须清理。
- 本批范围：新增 `benchmark_agent_capacity.py`、单元门禁和机器报告；默认 2 槽 × 8 并发 × 5 轮，已准入租约持有 250ms，容量等待 100ms，每 10ms 采样带标签 PostgreSQL 连接。
- 退出条件：全部尝试完成记账；峰值活动租约不得越过槽数；已准入任务全部完成且无未知异常；报告包含配置、环境、源码哈希和 schema 清理状态；依据连接占用决定队列优先级；产品、技术和进度文档同步；独立提交并推送 `v2`。
- 验证：PostgreSQL 17.11 上 40 次尝试中 10 次完成、30 次容量拒绝、异常 0，峰值活动租约 2，完成吞吐 5.345 次/秒，准入等待 P50/P95 109.422/136.37ms，拒绝等待 P50/P95 109/125ms，数据库连接由基线 1 升至峰值 9，结构门禁通过且随机 schema 已清理；后端全量 `866 passed, 4 skipped`，修改范围 Ruff、报告 JSON 与补丁空白检查通过。
- 结论：当前有界 polling 能保护活动运行槽，但突发等待按请求放大数据库连接；下一优先级是等待期间不占租约连接的持久、公平、可取消 admission ticket/队列。单机短时结果不能设为生产 SLA，也不能证明需要 TTL 接管。
- 非目标：生产容量阈值、24h 长稳、多实例网络负载、数据库整体宕机/主从切换、TTL 强制接管、AIOS 或递归子智能体。
- 下一闭环：进入 B2 第五批，先固定持久 admission ticket 的租户公平、取消、超时和重启恢复契约，再实现 PostgreSQL 队列最小闭环；继续保持 Core 固定、Profile 不得绕过容量策略。状态机原语已由当前闭环完成，Runtime 接入进入下一闭环。

### 上一闭环（R03/Q02/B2 第三批：有界背压与租约断连恢复）

- 状态：本批闭环完成。
- 对齐模板：容量等待有硬上限、服从请求 deadline/取消、无槽位不进入模型/工具、数据库连接断开统一失权、新 owner 使用更高 fencing epoch、拒绝结果可安全重试。
- 本批范围：新增 `AGENT_NATIVE_CAPACITY_WAIT_SECONDS`（默认 1 秒、最大 30 秒）；容量槽按 50ms 有界重试；公开 `capacityWaitMs/retryAfterSeconds`；psycopg 租约连接断开映射 `RunLeaseLostError`；真实数据库主动断连后重新接管。
- 退出条件：容量等待不能无限持续；更早 deadline 能中断准入；容量释放前稳定拒绝、释放后成功；数据库终止旧连接后旧 Worker 不得成功，新 Worker token 必须递增；产品、技术、部署和进度文档同步；独立提交并推送 `v2`。
- 验证：后端全量 `862 passed, 4 skipped`；PostgreSQL 17.11 真实门禁 `16 passed in 178.33s`，新增约 200ms 有界背压/重试提示和 `pg_terminate_backend` 断连/更高 epoch 恢复；本地相关回归 21 项通过；修改范围 Ruff、Compose YAML 解析与补丁空白检查通过。
- 非目标：持久 FIFO/优先级队列、基于 TTL 的强制接管、数据库整体宕机或主从切换、任意外部服务 exactly-once、AIOS 或递归子智能体。
- 下一闭环：进入 B2 第四批，建立固定负载容量基准，记录准入等待、连接占用、吞吐和拒绝率；随后再决定是否需要独立持久队列及 TTL 租约。该项已由当前闭环完成，并确认持久公平队列优先、TTL 暂不引入。

### 上一闭环（R03/B2 第二批：跨实例所有权、fencing 与容量准入）

- 状态：本批闭环完成。
- 本批范围：PostgreSQL session advisory thread 锁与容量槽；持久 lease owner/token/slot 审计；工具账本完成记录绑定 token；默认 32 槽的统一部署配置；容量满、重复运行和失权的公共响应。
- 验证：后端全量 `858 passed, 4 skipped`；PostgreSQL 17.11 真实多进程门禁 `15 passed in 174.34s`；Alembic 唯一 head 为 `20260910_0061`；极短 deadline 提前唤醒竞态同步修复。

### 上一闭环（R05/B2 第一批：请求级 deadline 与取消传播）

- 状态：本批闭环完成。
- 本批范围：Workspace 入口统一设置可部署 deadline；Legacy/Native 主链、一级子智能体、规划/复核模型和工具调用共享信号；Native 图任务竞速取消；事件与公共响应保留脱敏 `deadline_exceeded` 原因。
- 验证：后端全量 `851 passed, 4 skipped`，修改范围 Ruff 与补丁空白检查通过；新增 deadline、Native/Legacy 终态、父子信号继承、事件白名单和公共响应回归。

### 上一闭环（F06/R01/R06：Native 默认主链发布）

- 状态：本批闭环完成。
- 本批范围：代码、环境示例和 Compose 默认值切到 Native；Native schema 不可用时启动失败；显式 Legacy 模式完全跳过 Native 存储。
- 验证：后端全量 `844 passed, 4 skipped`，Ruff、前端 TypeScript、SSE 直连门禁、7 项续传状态回归及 Chromium 工作区聊天主路径通过；Next.js 编译和静态页面生成成功，standalone 最终复制因本机 Windows 符号链接权限 EPERM 未计为生产构建通过。

### 上一闭环（R06：前端 SSE 断线游标续传）

- 状态：本批闭环完成。
- 对齐基线：千智既有浏览器直连 FastAPI SSE 拓扑与 LangGraph durable event replay；持久事件恢复运行进度，持久会话消息恢复用户可见正文，两类来源不混用。
- 本批范围：按 workspace/conversation 保存 `after` 高水位；正常 `done` 后推进游标，异常 EOF/网络错误最多三次有界重放；只投影最新 run；分页重叠 ID 去重；合并前绑定原 `contextKey + conversationId + isGenerating`。
- 验证：重放投影/游标 5 项、相邻 conversation store 2 项共 `7 passed`；TypeScript `--noEmit`、Next.js 15.5.24 生产构建与 SSE transport guard 通过。

### 上一闭环（F06/R01/R02/R06：真实 PostgreSQL 端点组合验收）

- 状态：本批闭环完成。
- 对齐基线：LangGraph PostgreSQL durable execution、范围绑定 checkpoint 与千智既有 FastAPI/Starlette 公共端点协议。
- 本批范围：真实 Handler、事务、saver、event store 与跨连接读取覆盖同步审批、SSE、事件分页重放和公共批准恢复；恢复重建当前 Profile。
- 验证：PostgreSQL 17.11 端点组合 `1 passed in 31.96s`；既有可用性 + 12 个跨进程/事务场景全部通过；普通后端 `840 passed, 4 skipped`，Ruff 与补丁检查通过。

### 上一闭环（F06/R01/R06：Native 公共 API/SSE 适配）

- 状态：本批闭环完成。
- 对齐基线：LangGraph durable execution 的脱敏持久事件与千智既有 FastAPI/Starlette SSE 公共协议；内部 Runtime envelope 与产品协议分层，不要求前端感知执行内核。
- 本批范围：同步 `/agents/chat` 对 `waiting_approval` 提交而非回滚；Native model/tool 事件映射到既有步骤与活动事件；完整作用域审批凭证形成后发布一次，并与 Legacy 事件去重。
- 验证：公共契约与相邻回归 `24 passed`，Ruff 通过；当批 PostgreSQL 服务未启动，真实组合门禁由当前闭环补齐。

### 上一闭环（F05/H02：Native Plan-and-Execute 完成门禁）

- 状态：本批闭环完成。
- 对齐基线：LangChain 1.3.18 `TodoListMiddleware` / `PlanningState` / `write_todos` Command，叠加千智固定 Core 对复杂任务的计划所有权和确定性完成判定。
- 本批范围：Native 工作区路径接收现有 `react|plan_and_execute` 策略；计划模式首轮只开放计划工具；按当前用户轮次隔离计划与执行证据；成功 Observation 才能完成步骤；已完成步骤冻结；结构性重规划最多一次；未建立或未完成计划禁止成功收尾；审批恢复沿用原 checkpoint 计划。
- 验证：本批新增 9 项计划状态机回归；相邻联合回归 `72 passed`；Ruff 与补丁检查通过。

### 上一闭环（F04/H01：Native middleware-owned tools）

- 状态：本批闭环完成。
- 对齐基线：LangChain AgentMiddleware 工具组合与官方 `TodoListMiddleware.write_todos` 状态扩展；Middleware 可提供工具，但平台 Definition 继续掌握可执行能力清单。
- 本批范围：识别 middleware tools，将宿主/子智能体/middleware 三类来源做互斥校验；要求名称精确匹配 `AgentDefinition.tools`；由上游 create_agent 注册 middleware 工具；Schema/描述进入 binding。
- 退出条件：官方 Todo 工具真实图执行并写入 checkpoint state；未声明和跨来源冲突拒绝；契约变化拒绝旧 checkpoint；技术、产品与进度文档同步；独立提交并推送 `v2`。
- 验证：middleware tools 与 workspace/Native 相邻能力联合回归 `57 passed`；Ruff 定向检查和 `git diff --check` 通过。
- 非目标：仅凭 Todo 工具可用宣称 Native Plan-and-Execute 完成；强制初始计划、步骤完成验证、有限重规划、默认值切换仍属后续。

### 上一闭环（F04/F06：Native deferred tool loading）

- 状态：本批闭环完成。
- 对齐基线：LangChain `AgentMiddleware.awrap_model_call` / `ModelRequest.override(tools=...)` 动态工具可见性，结合平台既有 `search_tools → load_tool_detail` 协议。
- 本批范围：deferred tools 全量预注册在宿主授权 ToolNode；首轮模型仅见稳定入口；成功加载后从 checkpoint ToolMessage 重建 allowlist 内精确工具集合；审批恢复继续保持可见性。
- 安全边界：middleware 只收窄模型视图，不注册工具；加载结果中的越权/未知名称忽略；Schema、身份、审批、账本仍由既有 Native adapters 执行。
- 退出条件：真实 Native 图证明加载前隐藏、加载后可见并执行、越权名无效、审批暂停/恢复保持加载状态；workspace 组装、产品/技术/进度同步；独立提交并推送 `v2`。
- 验证：workspace 路由/审批与 Native deferred/subagent/schema/响应/事件/事务联合回归 `57 passed`；Ruff 定向检查和 `git diff --check` 通过。
- 非目标：Provider server-side tool search、Plan-and-Execute、默认值切换、真实端点 PostgreSQL 和前端断线续传。

### 上一闭环（F06/R01：Workspace Native 灰度入口）

- 状态：本批闭环完成。
- 对齐基线：Strangler/feature-toggle 渐进迁移与 LangGraph 持久 thread 语义；执行内核按部署选择，同一请求不跨内核静默回退，checkpoint 不混用。
- 本批范围：增加默认 `legacy` 的 `AGENT_RUNTIME_BACKEND`；Native 监督路径组装固定超级 Agent Profile、请求级子 Profile、直接 discovery tools、进程级 saver、独立工具 Session、持久事件、公共响应和审批恢复。
- 安全门禁：仅 `react + risk_only + 显式 ModelConfig`；身份不完整、未解析工具和当时不能静态绑定的主 Agent deferred tools fail closed；deferred tools 已由后续批次补齐。
- 退出条件：选择器确实绕开 Legacy；Profile/身份/会话/响应组装回归；不支持能力拒绝；产品/技术/进度同步；独立提交并推送 `v2`。
- 验证：workspace 路由/审批与 Native 子智能体、响应、事件、事务联合回归 `57 passed`；Ruff 定向检查和 `git diff --check` 通过。
- 非目标：把开关默认值改为 Native、Plan-and-Execute、动态主工具注入、真实端点 PostgreSQL 门禁和前端断线续传；动态主工具注入已由后续批次补齐。

### 上一闭环（R02/H02：Native 子智能体审批传播）

- 状态：本批闭环完成。
- 对齐模板：LangGraph interrupt/resume 与 LangChain supervisor `subagents as tools` 组合语义；子图暂停不绕过主会话授权，恢复精确回到原子 checkpoint。
- 本批范围：开放带副作用一级子智能体；稳定派生父子 thread scope；把子 Agent 当前全部工具 interrupts 聚合为父线程审批，展示实际子工具/参数；批准或拒绝重新核对聚合 key 后映射回子 interrupts。
- 退出条件：审批前零副作用、批准一次执行、拒绝零执行、父 Agent 恢复综合、父工具重放复用已完成子 checkpoint、产品/技术/进度同步、独立提交并推送 `v2`。
- 验证：Native 子智能体及相邻响应、事件、事务回归 `35 passed`；Ruff 定向检查和 `git diff --check` 通过。
- 非目标：审批编辑、部分批准、递归子智能体、跨实例 fan-out、默认 API 切换和前端断线续传。

### 上一闭环（H02/F05：Native Supervisor 只读子智能体）

- 状态：本批闭环完成。
- 对齐模板：LangChain `subagents as tools` / supervisor 模式；中心 Agent 控制主流程、向隔离子 Agent 传递有界任务，并统一综合最终结果。
- 本批范围：把一级 `read_only` 专业 Agent 编译为 Native StructuredTool；父子使用相同认证宿主但隔离 checkpoint thread scope；子工具严格白名单；真实 conversation ID 保持事件归属；结果只回传主 Agent。
- 退出条件：真实离线 Native 父子图完成委派、工具执行与综合；父子 thread 隔离且事件同属真实会话；写/审批子智能体和缺失工具 fail closed；产品/技术/进度同步；独立提交并推送 `v2`。
- 验证：Native 相关回归 `28 passed`；Ruff 定向检查和 `git diff --check` 通过。
- 非目标：带副作用的 `workflow/file/data/skill/rpa` 子智能体、父子审批传播、递归委派、跨实例 fan-out、默认 API 切换和前端断线续传。

### 上一闭环（R02：Native 公共审批恢复）

- 状态：本批闭环完成。
- 对齐基线：LangGraph interrupt/resume 恢复语义与平台现有 `approvalId + approvalKeys + decision + feedback` 产品协议。
- 本批范围：从认证 workspace/conversation/actor 确定性派生 Native approval ID；批准必须精确匹配当前全部 pending keys；拒绝反馈进入 ToolMessage 供模型重规划且不执行真实工具；内部 interrupt IDs 不由客户端自行指定。
- 退出条件：跨 thread 拒绝、过期 key 拒绝、批准执行一次、拒绝零执行和反馈保留回归通过；产品/技术/进度同步；独立提交并推送 `v2`。
- 验证：Native 相关回归 `21 passed`；Ruff 定向检查通过。
- 非目标：把 Native runtime 接入默认 API 选择器、审批编辑/部分批准和前端断线续传；带副作用子智能体审批已由后续批次补齐。

## 6. 历史批次闭环记录（F02/F06：Native 公共响应兼容）

- 状态：本批闭环完成。
- 对齐基线：LangChain 标准消息协议——`AIMessage.tool_calls`、配对的 `ToolMessage.tool_call_id`、`AIMessage.usage_metadata` 与 content blocks；输出继续使用平台唯一 `AgentRuntimeRunResponse`。
- 本批范围：映射成功正文、工具参数/结果、引用、Token、工具错误；将 Native approvals 投影为现有审批卡片字段并保留 thread/run/interrupt 不透明标识；禁止输出完整 graph state。
- 退出条件：成功、失败工具、审批暂停和真实 Native 图结果投影回归通过；产品、总架构、实现说明和专项进度同步；独立提交并推送 `v2`。
- 验证：Native 相关回归 `19 passed`；Ruff 定向检查通过。
- 非目标：Native resume API 路由、带副作用子智能体、默认入口灰度开关和前端断线续传；前两项已由后续批次补齐。

## 7. 历史批次闭环记录（F06：Native 动态工具 Schema 兼容）

- 状态：本批闭环完成。
- 对齐基线：LangChain `StructuredTool` 的 Pydantic 运行入参与模型可见 JSON Schema 分层契约；继续复用平台 `AgentToolDefinition.input_model + input_schema_override`，不复制动态工具定义。
- 本批范围：Native adapter 接受对象型 JSON Schema override，向模型保留描述、约束和 required；运行侧继续通过 Pydantic 注入隐藏 call ID 并拒绝额外参数；宿主身份由 ContextVar 注入；override 变化进入 checkpoint binding。
- 安全边界：非对象 schema、`additionalProperties=true`、顶层宿主保留字段和无 override 的 `extra=allow` 输入均 fail closed。
- 退出条件：schema 保真、安全拒绝、真实 Native 图工具执行、产品/技术/进度同步、独立提交并推送 `v2`。
- 验证：Native 相关回归 `18 passed`；Ruff 定向检查通过。
- 非目标：子智能体 Native 委派、旧响应完整映射、默认入口切换和前端事件续传；其中一级只读委派已由后续批次补齐。

## 8. 历史批次闭环记录（R01：默认 Runtime 工具独立事务）

- 状态：本批闭环完成。
- 对齐基线：仓库 Native LangGraph 工具适配已经验证的 `session_factory + success commit / failure rollback / finally close` 契约；默认 Runtime 复用同一事务语义，不创建第二套规则。
- 本批范围：`workspace_agent` 与 Workflow Copilot 为每次普通工具和串行子智能体调用创建独立 Session；成功结果提交；失败、异常和审批暂停回滚；并发只读 Worker 保持独立 Session 且只回滚。
- 退出条件：提交、失败、异常、连接关闭与并发 Session 隔离回归通过；产品、总架构、实现说明和进度台账同步；独立提交并推送 `v2`。
- 验证：相关 Agent 回归 `56 passed`；Ruff 定向检查与 `git diff --check` 通过。
- 非目标：把默认主链迁移为 Native LangGraph、外部系统 exactly-once、跨实例队列和数据库故障注入。

## 9. 历史批次闭环记录（H02：Supervisor–Workers 受控异步并发）

- 状态：本批闭环完成。
- 对齐模板：LangGraph Orchestrator–Worker / `Send` fan-out 语义；主节点拆分和综合，Worker 使用独立状态执行，结果统一聚合。
- 本批范围：主 Runtime 对同批 `read_only` 子智能体进行有界异步 fan-out；首批仅 `research`、`knowledge`；每个 Worker 独立数据库 Session；按委派顺序汇总；失败隔离；写操作、审批、恢复、混合批次和未声明能力继续串行。
- 退出条件：并发资格、串行降级和 Session 隔离回归通过；产品、总架构、实现说明和进度台账同步；独立提交并推送 `v2`。
- 验证：相关 Agent 回归 `49 passed`；Ruff 定向检查通过；`git diff --check` 通过。
- 非目标：跨实例队列/租约/deadline、写任务并行、递归子智能体和 AI OS；这些不因本批本地异步调度而视为完成。

## 10. 历史批次闭环记录（Rank 2 第二批：Native 生产依赖与持久资源）

- 已完成：把已锁定的 LangChain 1.3.18、LangGraph 1.2.11、`langgraph-checkpoint-postgres` 3.1.2 和 psycopg 3 从可选 extra 提升为后端正式依赖；生产镜像既有 `uv sync --frozen --no-dev` 会直接安装，不再出现代码已接入但镜像无法导入。
- 数据库基线：Alembic `20260906_0060` 建立 `qianzhi_agent_runtime` checkpoint、blob、write、上游迁移账本、工具执行账本和人工核对表；结构对应固定 saver 的 migrations 0..9。索引在 Alembic 事务内一次性创建，API 启动不运行机会式 DDL。
- 资源所有权：新增 API 进程级 Native Runtime 资源管理器，在 FastAPI lifespan 中打开一次上游 PostgreSQL saver、关闭时统一释放；请求后续只借用该资源，不各自创建第二套 checkpointer。
- 启动门禁：`PostgresAgentPersistence.open(setup=False)` 会核对上游 migration 版本及工具账本表，未执行 Alembic 或 schema 过旧时 fail closed，并提示先升级数据库。`setup=True` 只保留给显式评测/迁移场景。
- 静态证据：依赖锁重新解析成功，范围内 Ruff 和补丁检查通过；Alembic 只有唯一 head `20260906_0060`，开发 PostgreSQL 已实际从 `0059` 升到 `0060`。按用户要求本批不运行测试。
- 边界：这是默认链切换的生产前置，不宣称 `/chat` 已由 LangGraph 执行；该批次之后已陆续补齐动态 schema、公共响应、公共审批恢复和一级只读子智能体，带副作用子智能体仍待迁移。
- 下一步：通过可回滚配置迁移默认入口并复用 `agent_run_events`/SSE；随后补齐前端断线续传和端点级 PostgreSQL 门禁。

## 11. 历史批次闭环记录（Rank 2 第一批：默认链模型等待事务边界）

- 已完成：新增默认链事务边界助手；活动事务在规划、模型执行、认知复核、重规划和最终总结等外部等待前提交，SQLAlchemy 失败事务改为回滚，避免连接以 `idle in transaction` 占用连接池或阻塞并发 DDL。
- 覆盖范围：主 `AgentRuntime`、`run_subagent()`、knowledge/file 直连聊天、自动标题和长上下文摘要均复用同一助手；不建立第二套数据库或模型抽象。
- 语义边界：Agent 工具和对话写入采用 step-scoped transaction，不再承诺整轮原子回滚；外部写副作用仍须依赖既有幂等、审批、补偿和持久工具账本。
- 已有证据：事务助手与默认 Runtime 生命周期相关回归 `44 passed`；真实 PostgreSQL 通过 `pg_backend_pid()` / `pg_stat_activity` 验证模型回调期间 session 已结束事务且不处于 `idle in transaction`，专项门禁 `1 passed`。后续直连入口补齐后按用户要求未重跑测试。
- 边界：这只关闭 Rank 2 的共享事务第一批，不代表默认 Agent 已迁移到原生 LangGraph；共享工具 session 的彻底隔离、旧新路径差分、前端事件续传和回滚开关仍待闭环。
- 下一步：复用 Rank 1 的 `agent_run_events` 和现有 SSE，把默认主链迁入统一 Native Runtime；迁移期间保持 API/审批/工具所有权兼容，并补齐端点级 PostgreSQL 与断线续传验收。

## 12. 历史批次闭环记录（A2 第四批：持久事件日志与游标重放）

- 已完成：新增 `agent_run_events` 独立追加日志和 Alembic `20260906_0059`；`conversation_id + workspace_id` 复合外键从数据库层阻止跨租户错绑，删除会话级联清理事件。
- 写入契约：`AgentExecutionContext.event_store` 由宿主注入；Native Runtime 在进度回调前等待短事务落库。`run_id + sequence` 唯一约束配合 PostgreSQL `ON CONFLICT DO NOTHING`，重试不会产生重复事件。
- 数据最小化：持久层只保留 prompt hash/字符数、attempt、call_id 和工具结果布尔值；原始 Prompt、工具正文、凭据及审批密钥不落事件表。
- 重放 API：`GET /api/v1/agents/events?conversationId=...&after=...&limit=...` 复用现有工作区上下文与 `workflow.run` 能力；先验证会话属于当前工作区，再按单调数据库 ID 升序分页，越权范围返回 404。
- 保留治理：复用 API 进程现有生命周期调度模式，默认保留 30 天、每 6 小时删除最多 5000 条；`FOR UPDATE SKIP LOCKED` 允许多实例安全协作，参数可由部署环境覆盖。
- 验收证据：事件存储/租户游标/API/迁移/保留回归 `9 passed`；真实 PostgreSQL 由两个独立子进程验证重复投递、跨连接分页、跨租户拒绝、脱敏和过期清理 `1 passed`；Native 事件及 ModelConfig bridge `10 passed`；相关 Agent 回归 `95 passed, 2 skipped`。范围内 Ruff 通过，开发库实际从 `0053` 升至 Alembic 唯一 head `20260906_0059`，测试数据已清理。
- 边界：Rank 1 后端闭环不代表 R06 整项达到 S3；可选 Native 路径尚未切为平台默认链，前端当前也没有消费这套 Native 持久事件。二者必须在 Rank 2 一起接入并验证断线续传。
- 下一步：进入 Rank 2，迁移默认 Agent 主链并消除模型等待期间共享 session 长事务；迁移时复用本批事件存储与现有 SSE，不建立第二套事件协议。

## 13. 历史批次闭环记录（Prompt 静态质量与最终 Manifest）

- 已完成：建立 `validate_prompt_quality()` 固定门禁，校验 Prompt/Manifest 一致性、字符预算、公共协议唯一性、注入防护、审批不可绕过、完成证据和有限恢复；V2 超级智能体在模块加载时、七个内置子智能体在注册时 fail closed。
- 修复事实缺口：子智能体过去先生成领域 V2 Manifest、再用字符串追加公共安全/执行/澄清协议，最终送模 Prompt 与 Manifest 不一致；现在通过四个确定性 block 统一组装，最终 Manifest 覆盖实际完整 Prompt。
- 运行归因：原生 Runtime 的 run started 事件记录 Prompt 内容 hash 和字符数，不记录正文；可将运行结果与 Prompt 版本关联。
- 验收证据：Prompt 门禁、Composer、策略、主/子提示词及 Harness/策略回归 `71 passed`；相关原生运行回归 `15 passed`；Ruff 与补丁检查通过。
- 边界：静态门禁不证明模型回答质量改善，不把测试条数当作任务成功率；固定真实任务集、同模型多 trial、token/延迟/方差和灰度回滚仍未完成，Q04 保持 S0。
- 下一步：Prompt 方向准备固定任务集，但不在没有真实模型对照时宣称优化收益；Runtime 主线按优先级推进持久事件与默认链迁移。

## 14. 历史批次闭环记录（A2 第三批：运行状态与请求内事件映射）

- 已完成：新增冻结的 `NativeAgentEvent` envelope；原生 Runtime 为 run/model/tool/approval 产生连续 sequence 和独立 run_id，并将同一批事件同时送入 `progress_callback` 与 `GraphRunResult.events`。
- 终态规则：成功、审批等待、模型失败、工具失败及预取消均有确定性映射；每次调用固定一个 run started 和一个 run completed，预取消也不会丢失 aborted 终态。
- 验收证据：新增 5 组事件回归（工具成功/失败参数化为两例）；原生事件、ModelConfig bridge、原生入口及工具事务单测合计 `15 passed`，旧 Harness/Runtime 核心 `64 passed`，Ruff 通过。
- 边界：事件当前只保证请求内有序与结果一致，尚未写入独立持久事件日志；不能用 checkpoint history 冒充跨进程游标重放。本批不宣称默认链已迁移。
- 下一步：设计并闭环租户绑定的持久事件存储与游标重放，再开始默认链迁移评估及共享 session 长事务修复。

## 15. 历史批次闭环记录（A2 第二批：ModelConfig/provider bridge）

- 已完成：新增 `QianzhiChatModel`，将工作区 `ModelConfig` 适配为 LangChain `BaseChatModel`，继续复用现有 Qianzhi provider，不另建供应商注册表；覆盖消息转换、工具 schema/调用、temperature/max_tokens、thinking、usage、finish reason 和流式文本。
- Harness 接入：`create_native_agent()` 支持 `model` 或 `model_config` 二选一；配置路径自动构造 bridge，模型和凭据变化的非明文指纹进入 revision/checkpoint binding。
- 安全边界：API key 使用 `SecretStr` 且从 dump/repr 排除；非 LLM 或已停用配置明确拒绝；本批不增加同步调用、stop sequence 或默认链迁移声明。
- 验收证据：新增 4 项离线回归，包括真实 `create_native_agent → GraphRuntime.run` 图执行；适配及既有原生入口 `6 passed`，旧 Harness/Runtime 核心回归 `64 passed`，Ruff 通过。测试未调用真实外部模型。
- 尚存差距：平台运行状态/事件映射、默认链迁移、真实供应商集成门禁、DB 服务故障、网络分区、队列/租约、长稳和真实任务质量未完成。
- 下一步：闭环运行状态/事件映射，定义统一序列、终态和持久重放契约；之后开始默认链迁移评估，并修复共享 session 长事务问题。

## 16. 历史批次闭环记录（B1 第二批）

- 已完成：持久路径的平台工具事务契约落地。`AgentExecutionContext` 新增 `session_factory`；工具适配在持久模式下为每次调用提供独立会话，成功调用提交业务事务、失败调用回滚，业务提交先于账本完成记录。共享 session 与持久模式并存的拒绝保持不变。
- 门禁隔离：真实 PostgreSQL 门禁改在专用数据库 `qianzhi_alignment` 运行（默认派生连接首次自动创建；显式 `QIANZHI_ALIGNMENT_POSTGRES_DSN` 覆盖时不创建）。起因：上游 saver setup 的 `CREATE INDEX CONCURRENTLY` 等待同库全部事务，开发库中的运行长事务曾使本门禁八项全部超时。
- 历史缺陷状态：本批发现的默认链整轮共享事务已在 Rank 2 第一批处理模型等待边界；主 Runtime 的真实 PostgreSQL 门禁证明回调期间不再 `idle in transaction`。默认链原生迁移和工具独立 session 尚未完成，不能将局部修复视为 R01 整项闭环。
- 真实证据：PostgreSQL 16.15 上 `13 passed in 68.82s`，新增四个平台工具事务场景：独立会话提交对外可见；业务事务已提交而账本未记录时进程退出，须核对后恢复且副作用仅一次；失败调用回滚后无残留副作用；无工厂时持久运行不外借会话。客户端进程在新窗口直接退出；报告含数据库名、用例、源码摘要与 schema 清理，见[机器报告](../../backend/evals/upstream_alignment/postgres-report.json)及[技术方案](../tech/agent/POSTGRES_PERSISTENCE.md)。
- 差分证据：默认路径仍为 5 一致/3 未支持，原生路径仍为 7 一致/1 未支持；数据库测试独立报告，不增加八项行为分母，也不冒充全平台生产完成率。
- 最新实测：`128 passed in 84.06s`，组成是 111 项原链/原生/差分门禁 + 13 项真实 PostgreSQL + 4 项事务顺序单测（新增 `tests/test_agent_tool_transactions.py`）；Ruff 通过。本轮测试 schema 已清理。
- 尚存差距：平台 provider/ModelConfig 到上游模型对象的适配、运行状态/事件映射、默认链迁移（含上述共享事务缺陷修复）、DB 服务宕机、网络分区、队列/租约、外部服务幂等、完整核对权限/UI、Deep Agents backend、长稳和真实任务质量未完成。
- 下一步：先做 ModelConfig/provider 到 LangChain 模型对象的适配（依赖锁定与离线差分），再做运行状态事件映射，然后开始默认链迁移评估与 B2 容量治理；继续 B1 的数据库服务故障验证。

每批更新最新批次的“代码证据、实测结果、尚存差距、下一步”；阶段完成时可归档验收记录，本专项仅在总门槛达成后关闭。

本批复现命令（工作目录 backend）：

```powershell
.venv/Scripts/python.exe -m pytest evals/upstream_alignment/test_postgres_persistence.py evals/upstream_alignment/test_alignment.py evals/upstream_alignment/test_native.py tests/test_agent_graph_adapter.py tests/test_agent_tool_transactions.py tests/test_agent_lifecycle_reliability.py tests/test_agent_three_layer.py tests/test_agent_harness.py tests/test_harness_platform_backend.py tests/test_harness_sandbox_isolation.py tests/test_agent_approval_resume.py tests/test_plan_runtime.py tests/test_agent_runtime_state_scope.py tests/test_agent_v1_guardrails.py tests/test_super_agent_tool_policy.py tests/test_subagent_execution_strategy.py tests/test_workspace_agent_run_service.py tests/test_agent_model_policy.py tests/test_agent_node_definition_execution.py tests/test_tool_discovery.py tests/test_workspace_agent_approval_persistence.py tests/test_workspace_agent_tool_registry.py tests/test_agent_acceptance.py tests/test_builtin_agent_catalog.py tests/test_workspace_agent_routing.py -q -p no:cacheprovider
```

## 2026-11-18 模块 18 FR-5~9 + 模块 19 落地小结（缺口回写）

- R03（DB 整体宕机/主从切换/网络分区）：**已补面**——toxiproxy fault-lab + pg_drill 九场景实测，出口语义对照表 [FAULT_INJECTION_EXIT_SEMANTICS.md](../tech/agent/FAULT_INJECTION_EXIT_SEMANTICS.md)。
- Q02/Q03（多实例持续负载与 24h 长稳）：基础设施（Locust 选型、SQL 审计口径）随 FR-6 排期 v2.8 后段；本轮以 FR-5 演练 + FR-3 真实 e2e 前移部分证据。
- R04（提交窗口 exactly-once 不承诺）：FR-7 outbox 自动对账落地——「effect 结果已知」窗口升级为无人工自动收敛，「效应未知」窗口保持人工（at-least-once 口径不变）。
- R06（OTel 生产流量门禁）：FR-9 映射层落地（otel_enabled 默认关），OTLP exporter 与灰度窗口随 v2.9 生产灰度接线。
- 需求版本 v2.2（模块 19 立项）：恢复引导（FR-1 实测缺陷驱动）、压缩口径对照（结论：核心四条达标）、通道韧性（证据补齐 15 项）。
