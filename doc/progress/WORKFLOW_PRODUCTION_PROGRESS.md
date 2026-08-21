# 工作流生产化进度台账

更新时间：2026-08-11
状态：V1 演示封板中；生产级需求已移交 V2
主方案：[执行引擎](../tech/WORKFLOW_EXECUTION_ENGINE.md)、[节点体系](../tech/NODE_ELEMENTS.md)、[Workflow-as-Tool](../tech/WORKFLOW_AS_TOOL_ARCHITECTURE.md)  
责任范围：工作流画布、节点 schema、生成/编辑、保存/发布、执行、运行记录与运行治理。

> 本文是工作流唯一主进度台账。原 `WORKFLOW_GUARDRAILS_PROGRESS.md` 中仍有效的 V1
> 验收结论已合并到本文；旧的阶段排期、Sim 对齐任务和已完成 P0 清单不再作为当前待办。
> 产品范围以 [`prd/v1/03-workflow-automation.md`](../prd/v1/03-workflow-automation.md) 和
> [`prd/v2/03-workflow-production.md`](../prd/v2/03-workflow-production.md) 为准。

## 产品与技术对应

| 层级 | 权威文档 | 边界 |
| :--- | :--- | :--- |
| V1 产品 | [V1 工作流自动化](../prd/v1/03-workflow-automation.md) | 演示闭环、Workflow-as-Tool、基础停止和恢复体验 |
| V2 产品 | [V2 工作流生产化](../prd/v2/03-workflow-production.md) | 多租户生产安全、持久调度、版本治理与故障恢复 |
| 技术架构 | [Workflow-as-Tool](../tech/WORKFLOW_AS_TOOL_ARCHITECTURE.md)、[执行引擎](../tech/WORKFLOW_EXECUTION_ENGINE.md) | 发布调用模型与执行内核 |
| 节点规范 | [节点体系](../tech/NODE_ELEMENTS.md)、[节点开发规范](../tech/NODE_DEV_STANDARDS.md) | 当前节点契约与新增节点准入 |
| 验收 | [Copilot 场景可靠性](COPILOT_SCENARIO_RELIABILITY_TEST.md) | 场景回归和失败复盘 |

## 2026-08-11 V1 封板决策

V1 不再承接生产级架构，也不先建设固定演示路径。剩余工作按通用能力优先级执行：

1. 生成与连续编辑可靠性：不丢图、不重复、不假成功，失败/取消不留下无效流程。
2. 预览、确认、冲突检测和 checkpoint 恢复一致性。
3. 后端目录、Registry、Copilot schema 和前端配置的节点契约一致性。
4. 结构校验、分支/错误路径、超时/重试/停止、运行记录和产物的通用可靠性。
5. 画布、Copilot、运行终端、错误诊断和长操作反馈的交互视觉收口。
6. 建立不依赖特定行业场景的核心节点组合回归和封板检查清单。

任务级并发、持久队列/worker、跨实例恢复、durable wait、完整 revision、补偿事务、企业审批、子工作流、事件触发器、独立模板沙箱、生成后自动试跑/eval、压测告警和灰度发布均已移交 [V2 工作流生产化](../prd/v2/03-workflow-production.md)，不作为 V1 封板条件。

### 通用能力开发进度

| 顺序 | 能力 | 状态 | 当前证据/下一步 |
| :--- | :--- | :--- | :--- |
| 1 | 生成失败清理 | 已完成 | 新建流程在 Copilot 失败、取消、客户端断开或最终 gate 失败时清理预提交空白基线；已有流程不受影响；定向回归覆盖清理成功与清理失败降级 |
| 2 | 生成事务与最终状态 | 已完成基础版 | 自动名称保存显式提交；preview 确认改为 `pending → confirming → confirmed` 两阶段状态，提交失败恢复 pending，重复/并发确认被拒绝，终态保留到 TTL；跨实例持久终态进入 V2 |
| 3 | 节点契约一致性 | 已完成基础版 | Catalog 与运行 Registry 类型集合增加阻断测试；API 保留 category/nodeCategory、混合 options、default/helper；前端所有节点消费后端语义字段，仅保留 rows/condition 等展示提示；后端新增节点自动生成通用前端配置，前端孤立节点自动标记不可执行 |
| 4 | 通用运行可靠性 | 已完成基础版 | 分支/错误、停止、审批、触发、循环/迭代、产物组合回归通过；统一执行器增加节点 started/completed/failed/skipped 回调，流式入口不再只有最终事件 |
| 5 | 日志与交互收口 | 已完成基础版 | SSE 实时更新节点和步骤；skipped 不再误标失败；步骤带稳定 executionOrder；错误详情按超时、连线、授权、资源缺失给出修复建议，历史终态继续统一展示 |

## 当前基线

| 能力 | 状态 | 已落地证据 | 已验证 | 风险或下一步 |
| :--- | :--- | :--- | :--- | :--- |
| 规范节点 schema | 基础完成 | Catalog 是节点类型规范来源；Start 保存统一写 `key/default`，边界继续读取 `id/name/variable/defaultValue`；重复和非法 key 已阻断 | `test_workflow_input_contract.py`、`test_node_catalog_contract.py` | 补存量数据离线迁移和所有导入 surface 的 E2E |
| 控制流与运行时输入分层 | 部分完成 | 画布控制端口由 `flow` 声明；单节点弹窗已扫描实例中的 `{{start.xxx}}` 并合并特殊 `runtimeInputs` | TypeScript 类型检查、输入契约测试 | 扩展到 Jinja、context/vision、工具参数和结构化选择器的完整依赖 AST |
| 结构化运行输入 | 基础完成 | Web 完整流程与单节点 SSE 已统一发送 JSON `inputs`，后端保留旧 `input` 只作迁移兼容 | `test_workflow_input_contract.py` | 加入完整类型转换/未知字段校验，逐步删除字符串兼容入口 |
| 单节点执行 | 已完成基础版 | 使用当前画布 `workflowSnapshot`，跳过整图结构/映射校验，只执行目标节点 | 节点 schema 契约测试 | 对依赖上游数据的节点，后续补 pin data/历史输入选择器 |
| 显式数据映射 | 已完成基础版 | `dataBindings` 可在节点面板编辑，也可由 Copilot `edit_workflow` 新增/编辑；运行时写入 `resolvedConfig`，与 `targetHandle` 独立 | 映射解析、Copilot 编辑协议与 GraphPlanner 契约测试 | 目标字段类型兼容和分支可达性分析未完成 |
| 保存/整流前图校验 | 已完成基础版 | GraphPlanner 校验入口、终点、边、端口、连通性、映射来源与声明输出 | `test_node_catalog_contract.py`、`test_workflow_generation_final_gate.py` | 分类器动态分支、插件自定义端口、复杂 disabled 策略待补 |
| 运行记录与回放 | 已完成基础版 | `workflow_runs` / `workflow_step_runs`、历史查询 API、前端运行日志与节点着色回放 | 现有 Repository/API/前端状态链路 | 脱敏、保留策略和导出治理按当前优先级后置 |
| 节点超时、重试、并发与幂等 | 已完成基础版 | 节点 timeout、每工作流并发上限、五分钟内存级幂等合并；非幂等 API/工具默认不重试 | `test_node_catalog_contract.py` 重试安全用例 | 均为进程内能力；多实例下需 Redis/队列与持久化幂等键 |
| 审批与 checkpoint 恢复 | 部分完成 | 工具写操作可暂停审批，checkpoint 持久化并恢复 | 运行 API 与仓储实现 | 仅覆盖现有审批路径，取消与恢复状态机仍不完整 |
| 错误分支与失败恢复 | 已完成基础版 | 可失败节点统一暴露 `error` 控制流端口；失败时只路由到显式 `error` 出边，被接住的失败不计入运行失败；`errorBranchTaken`/`unhandledFailures` 随 run 返回并写入 checkpoint | `test_node_catalog_contract.py` 错误分支用例 | 仅进程内 |
| 动态分支与可达性诊断 | 已完成基础版 | 分类器按 `categories`、路由器按 `routes` 生成动态控制流出端口；GraphPlanner 校验 sourceHandle 命中已声明分支；lint 诊断未连线的分支（非阻断）；未声明分支时退化为直通以兼容存量 | `test_node_catalog_contract.py` 动态分支用例 | 浏览器 E2E 与真实租户验收待补 |
| 跨进程执行治理 | 未开始 | 无 | 无 | Celery/Redis 队列、可靠取消、分布式并发、持久化幂等与重试调度 |
| 版本与发布治理 | 部分完成 | 发布为工具、workflow hash、preview base hash、发布 revision 基础能力 | 现有发布 API | 完整 revision、乐观锁、多用户冲突处理与回滚待补 |
| 生产验证 | 未开始 | 单元契约测试已覆盖部分关键路径 | 2026-08-07：`14 passed` | 真实租户 E2E、并发/故障注入、压测、告警与灰度发布待补 |

## 当前验收门禁

- 功能门禁：完整流程必须通过图结构和数据映射校验；单节点测试不得因其他未完成节点阻断。
- 数据门禁：控制流端口不承载数据映射；`dataBindings` 只能引用已启用的上游节点及其 schema 输出。
- 副作用门禁：HTTP 写方法和通用工具默认不重试，必须显式开启 `retryNonIdempotent`。
- 质量门禁：每次变更至少补/更新相关契约测试，并记录测试命令和结果。
- 上线门禁：未完成队列、可靠取消、持久幂等、E2E 与压测前，不宣称支持多实例生产级长任务执行。

## 风险与下一步

| 优先级 | 缺口 | 处理方式 | 验收条件 |
| :--- | :--- | :--- | :--- |
| P0 | 长任务没有跨进程可靠取消与恢复 | 引入任务队列和 run 状态机；API 创建 run，worker 执行 | 取消、超时、重启后查询/恢复均可复现 |
| P0 | 幂等与并发仅进程内有效 | Redis 锁/去重键与数据库唯一约束 | 多实例重复请求只产生一次副作用 |
| P1 | 数据映射只校验字段名，不校验类型和分支保证 | 扩展 schema 的类型契约和静态可达性分析 | 发布前给出具体节点/字段诊断 |
| P1 | 节点执行能力覆盖不均 | 按真实场景完善节点 handler、错误语义与 E2E | 目录中标记为可执行的节点均有真实验收 |
| P1 | 运行记录缺脱敏、保留和导出治理 | 增加敏感字段策略、保留周期、审计导出 | 租户可安全检索并导出指定范围日志 |
| P2 | 完整协作与版本治理 | revision、乐观锁、回滚和冲突 UI | 多用户编辑不会静默覆盖 |

## 架构能力路线（Dify 画布 / Sim Copilot）

| 顺序 | 方向 | 能力 | 状态 | 验收条件 |
| :--- | :--- | :--- | :--- | :--- |
| 1 | 共同基础 | 节点 I/O 类型契约与显式映射类型校验 | 已完成基础版 | schema 已声明 `valueType`；保存/整流会拒绝已知来源、目标类型不兼容的映射 |
| 2 | 画布 / Dify | 单节点调试 Pin Data | 已完成基础版 | 可为当前节点的数据映射来源录入模拟输出，独立测试有依赖的节点 |
| 3 | 画布 / Dify | 循环、迭代、并行、汇合的功能闭环（V1） | 已完成 | 嵌套子图可视化编辑可保存；迭代逐项、失败策略、有序聚合可运行；并行分支/汇合可在画布创建、连接、执行、回放。任务级并发调度和独立子步骤存储移入 V2 |
| 4 | 画布 / Dify | 动态分支、错误分支与失败恢复 | 已完成基础版 | 条件/分类器/路由端口可视化，发布前可达性和失败路径可诊断。错误分支、分类器/路由器动态分支端口与可达性诊断均已落地并通过契约测试（2026-08-09） |
| 5 | 画布 / Dify | 子流程与工作流调用节点 | 移入 V2 | 输入输出契约、版本固定、递归限制、父子运行和取消传播统一在下一期完成 |
| 6 | 画布 / Dify | 草稿/发布版本、差异与回滚 | 移入 V2 | V1 保留发布快照和基础激活能力；完整 revision、diff、并发冲突、灰度与企业回滚下一期完成 |
| 7 | Copilot / Sim | schema 驱动的分阶段生成 | V1 封板验证 | 只保证三套演示场景先读取节点 schema/上游引用并生成合法连接与数据映射；通用化进入 V2 |
| 8 | Copilot / Sim | 结构化修复闭环 | V1 封板验证 | 三套演示场景中 Planner/lint 可定点修复且不假成功；错误预算、自动试跑和生产 eval 进入 V2 |
| 9 | Copilot / Sim | 运行 trace / Pin Data 辅助编辑 | 移入 V2 | 历史步骤 Pin Data、可复现节点测试和运行驱动编辑下一期完成 |
| 10 | Copilot / Sim | 多轮计划、影响说明与回归场景 | V1 最小收口 | V1 只保留演示所需影响说明和金路径回归；完整需求澄清、风险成本和自动断言进入 V2 |

## 同步规则

1. 实现任何工作流能力前，先在本台账新增或调整对应缺口的状态与验收条件。
2. 同一轮代码改动完成后，立即更新“当前基线”和一条日期记录；没有测试证据不得标记为完成。
3. 新发现的风险先标记为“部分完成”或“未开始”，不以计划替代实现。
4. 设计细节留在 `doc/tech/`；本台账只记录代码事实、验证结果、风险和下一步。
5. 路线表中标记“进行中”的一项未达到其验收门禁前，不得切换到下一项；阶段性代码只能记录在交付日志，不能替代该项完成状态。
6. V1 以用户可正常配置、运行、回放为优先；不影响功能正确性的调度、队列和存储架构增强统一进入 V2，不得阻塞当前路线项收口。

## 2026-08-09 交付记录

- 路线项 #4（动态分支、错误分支与失败恢复）收口为“已完成基础版”：错误分支与失败恢复、分类器/路由器动态分支端口与发布前可达性诊断均已落地并通过契约测试。

- 已完成基础版：错误分支与失败恢复。
  - 规范来源 `backend/app/core/nodes/catalog.py` 新增 `FALLIBLE_NODE_TYPES` 与 `ERROR_HANDLE`；`_normalize_node_definition` 为可失败节点标记 `fallible: true`。`error` 是控制流端口，独立于数据输出，不进入节点 `outputs`。
  - 前端 `frontend/components/workflow/dynamic-outputs.ts` 为可失败节点追加 `error` 输出端口；`workflow-edge.tsx` 把 `sourceHandleId === "error"` 的连线渲染为红色虚线，与正常控制流边区分。
  - `GraphPlanner._get_allowed_source_handles` 对已声明严格分支端口的节点（condition/loop/iteration）放行 `error` 出边；`lint.py` 新增 `nodesWithoutErrorBranch` 诊断项（非阻断，不抬高 `hasIssues`），提示可失败节点缺少 error 出边。
  - 执行语义：`workflow_service._run_workflow_with_slot` 在节点失败时只激活显式 `error` 出边、不激活成功出边；`errorBranchTaken` 记录被接住的失败节点，`unhandledFailures` 记录无 error 出边的失败节点；运行状态只在存在未处理失败时判为 `failed`，被接住的失败不影响整次运行结果。`errorBranchTaken` 写入 checkpoint，审批恢复后保留。

- 已完成基础版：分类器/路由器动态分支端口与可达性诊断。
  - 分类器按 `categories`（兼容历史 `classes`）生成动态控制流出端口，端口 id 为分类 id（无 id 时用 name），与 `ClassifierNodeHandler` 的 `selected_handles` 一致；路由器按 `routes` 生成端口，端口 id 为 `router-{route_id}`，与 Copilot 编辑校验 `validate_router_handle` 的归一化句柄一致。未声明分支时两者退化为非严格直通节点，兼容存量连法。
  - `GraphPlanner` 新增 `_get_classifier_source_handles` / `_get_router_source_handles`：声明分支后出边 sourceHandle 必须命中已声明分支（或 `error`），否则保存/整流被拒。
  - `RouterNodeHandler` 重写为分支感知：读取 `routes`，在系统提示中约束模型只回复分支 id，`_match_route_id` 把回复匹配到 route id 并产出 `selected_handles={router-{id}}`；无 routes 时保持直通语义。
  - `lint.py` 新增 `unconnectedBranches` 诊断项（非阻断）：列出分类器/路由器已声明但未连线的分支，提示运行时该分支永远不会被选中。
  - Copilot `edit_workflow` 校验新增分类器分支句柄校验，并在路由器声明 routes 时收紧为按 route id 校验（未声明时仍接受 `source`/`router-` 前缀）。
  - 前端 `dynamic-outputs.ts` 新增 `buildClassifierPorts` / `buildRouterPorts`，动态端口节点不再依赖 registry 静态 outputs（修复分类器此前无输出端口的问题）；`blocks/registry.ts` 为路由器补 `routes` 配置项，并补全 `classifier` 节点注册项（图标/配色/`categories` 配置）。
  - 兜底工作流 `create_fallback_workflow` 的客服场景改用分类器分支边（按意图路由到对应回复节点），并补回缺失的 `_calculate_positions` 网格布局函数（此前为潜在 NameError）。
- 代码证据：`backend/app/core/nodes/catalog.py`、`backend/app/core/workflow/planner.py`、`backend/app/core/workflow/lint.py`、`backend/app/services/workflow_service.py`、`backend/app/core/nodes/handlers/_router.py`、`backend/app/core/agent/tools/edit_workflow/validation.py`、`frontend/components/workflow/dynamic-outputs.ts`、`frontend/components/workflow/workflow-edge.tsx`、`frontend/blocks/registry.ts`。
- 验证结果：`cd backend && .\\.venv\\Scripts\\python.exe -m pytest tests/test_node_catalog_contract.py -q -p no:cacheprovider`，结果 `26 passed`（含错误分支 5 项、动态分支 10 项）。全量 `tests/`（忽略预先损坏的 `test_node_registry_handlers.py`）`331 passed`，3 项失败均为既有问题（SSE 签名、`_IncludedRouter.path`、`_run_specialist_fast_path` 参数），与本次改动无关。前端 `pnpm run type-check` 无新增错误（既有 3 项错误为历史遗留）。
- 设计细节：见 [执行引擎](../tech/WORKFLOW_EXECUTION_ENGINE.md)“错误分支与失败恢复执行语义”“动态分支与可达性诊断”与 [节点体系](../tech/NODE_ELEMENTS.md)“可失败节点与 error 控制流端口”“分类器/路由器动态分支端口”。
- 已知风险：浏览器 E2E 与真实租户验收待补；跨进程队列、可靠取消与持久化幂等仍属 V2。
- 下一步：路线项 #5（子流程与工作流调用节点）。

## 2026-08-07 交付记录

- 优先级调整：运行记录脱敏暂缓，未合入实现；当前继续聚焦工作流核心能力。

- 已完成基础版：节点 I/O 类型契约与映射类型校验。规范端口统一暴露 `valueType`；GraphPlanner 对明确的来源输出与直接配置字段进行兼容性校验；未知/嵌套类型保持 `any` 以兼容存量流程。
- 已完成基础版：单节点调试 Pin Data。配置面板会根据当前节点的 `dataBindings` 显示上游模拟输出；请求以 `pinnedStepOutputs` 临时注入，既不修改工作流定义，也不改变完整流程执行语义。
- 已完成（V1）：循环、迭代、并行、汇合功能闭环。迭代容器支持可保存的嵌套子图画布、逐项执行、失败策略、并发上限和有序聚合；并行分支与汇合节点已进入画布、Copilot schema 和执行器，汇合可回放分支输出。V2 再补任务级并发调度、独立子步骤表和队列隔离，不影响当前功能正确使用。

- 已完成：规范 schema 收敛、控制流/运行时输入分层、单节点快照执行、显式数据映射 UI 与后端解析、Copilot `edit_workflow` 数据映射协议、映射静态校验、非幂等操作默认不重试。
- 代码证据：`backend/app/core/nodes/catalog.py`、`backend/app/core/workflow/planner.py`、`backend/app/core/nodes/utils.py`、`backend/app/core/agent/tools/edit_workflow/`、`backend/app/services/workflow_service.py`、`frontend/components/workflow/node-panel.tsx`。
- 验证结果：`cd backend && .\\.venv\\Scripts\\python.exe -m pytest tests/test_node_catalog_contract.py tests/test_workflow_generation_final_gate.py -q`，结果 `19 passed`；存在 pytest cache 权限警告，不影响测试结果。
- 已知风险：前端 TypeScript 检查受本机 Node 读取 `C:\\Users\\lenovo` 的 `EPERM` 权限错误阻断；尚未完成浏览器 E2E 验收。
- 下一步：先设计并实现持久 run 状态机与任务队列接口，再接入可靠取消、分布式并发与持久化幂等。
## 2026-08-10 V1/V2 边界复核

- V1 已完成请求级可靠取消：客户端停止会取消执行任务，并持久化 `cancelled` 运行、已完成步骤、当前取消节点、token、耗时和取消原因。
- V1 已完成 Checkpoint 前端恢复入口及路由可达性修复。
- V1 已完成人工确认、Webhook、单实例定时触发管理、`schedule_trigger` 画布入口和统一产物交付；V1 不再新增节点，`human_input` 及生产级系统优化统一进入 V2。
- 跨实例取消、分布式活动快照、worker 重启恢复、持久化幂等和故障注入仍属于 V2，本阶段不扩大范围。

## 2026-08-10 schedule_trigger 画布入口

- 新增无上游定时触发节点，配置复用单实例计划服务的按分钟、每天、每周、时区和固定输入契约。
- 保存画布自动同步节点托管计划，通过 `source_node_id` 与手工计划隔离；托管计划只能从画布修改或删除。
- Alembic 单一 head 为 `20260810_0043`；相关后端回归 66 项及前端 TypeScript 类型检查通过。
