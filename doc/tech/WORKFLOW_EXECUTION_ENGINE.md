# 工作流执行引擎生产化方案与排期

更新时间：2026-07-20（按当前 Registry、独立 Handler、运行记录与 Guardrails 重新校准）

## 当前结论

> 实施状态、测试证据和未完成项统一维护在[工作流生产化进度台账](../progress/WORKFLOW_PRODUCTION_PROGRESS.md)。本文件只维护设计与执行语义。

当前执行引擎已经完成从早期集中式分支向 `WorkflowExecutor + NodeRegistry + NodeHandler` 的迁移，具备可扩展的 MVP 主链；节点生产能力仍需按真实、受限和 stub 分级判断。

已经可复用的部分：

- 工作流从数据库读取，前端节点和连线可以保存到 PostgreSQL。
- 后端已经具备基础 DAG 执行骨架：入口节点、按激活边流转、条件分支、单节点执行、上游依赖收集、模板变量渲染、步骤状态返回。
- 前端已经有单节点执行、调试节点、运行整条流程的入口。

当前风险：

- 前后端仍不是单一代码生成源，新增节点必须同时通过 catalog、registry、handler、前端 schema 和契约测试校验。
- DAG、handle、变量与缺失 handler 已有 Guardrails；复杂循环语义、动态端口和新增节点仍需回归覆盖。
- 部分节点仍是受限实现或显式 stub，不能因出现在节点目录或画布中就标记为生产可用。
- 运行记录、查询 API、Checkpoint 和基础恢复已落地；跨实例确认、完整补偿和长期运行治理仍需补齐。
- 还没有异步 worker、超时、取消、重试、并发控制、幂等键、失败策略和告警。

所以，当前 V1 先围绕三套客户演示场景补齐真实节点和执行体验，并保留 DAG、基础一致保存、base hash、密钥保护和停止行为等最低安全线；并发冲突、完整事务幂等、资源权限、取消/重试/补偿和跨实例恢复进入 V2。版本顺序以[工作流 V1 演示闭环与 V2 生产化进度](../progress/WORKFLOW_GUARDRAILS_PROGRESS.md)为准。

## 参考项目通用做法

### Dify

Dify 的核心思路是“图执行器 + 节点类 + 运行状态 + 事件持久化”：

- 每类节点是独立 class，声明 `node_type`、输入输出和 `_run()`。
- `_run()` 统一返回 `NodeRunResult`，包含状态、输入、输出、错误。
- 图执行过程维护 `GraphRuntimeState` 和变量池。
- 运行事件通过 persistence layer 写入 workflow execution 和 node execution。
- 长任务可交给异步任务队列处理，便于恢复和高可用。

对千智的启发：节点不能继续堆在一个大 switch 里，要拆成可注册、可测试的 handler。

### n8n

n8n 的核心思路是“节点类型契约 + 执行栈 + 运行数据”：

- 每个节点类型实现统一的 `execute()` 契约。
- `WorkflowExecute` 负责构建执行栈、处理 start node、destination node、run node filter、pin data、取消信号和运行数据。
- 节点运行结果写入统一的 execution data。
- 针对单节点执行、禁用节点、目标节点执行、失败分支有大量测试。

对千智的启发：单节点执行和整流执行不应该是两套逻辑，而应该是同一个 executor 的不同执行计划。

### Sim

Sim 的核心思路是“block registry 是 UI 和工具协议的基础”：

- `blocks/registry.ts` 管理 block、subBlocks、工具访问、输入输出、触发器。
- 有测试确保 block 配置完整、工具访问合法、ID 稳定。
- Copilot 通过节点/工具 schema 理解可创建和可编辑的工作流。

对千智的启发：节点库、配置表单、Copilot schema、后端执行 handler 应该围绕同一份节点定义生成或校验，避免前后端漂移。

## 目标架构

```text
api/v1/workflow.py
  -> WorkflowRunService
    -> WorkflowExecutor
      -> GraphPlanner / DAGValidator
      -> NodeRegistry
      -> NodeHandler.execute(context)
      -> WorkflowRunRepository / WorkflowStepRunRepository
      -> EventBus / SSE（后续）
```

建议新增或重构的后端模块：

```text
backend/app/core/workflow/executor.py       # 执行器，统一处理整流/单节点/调试
backend/app/core/workflow/planner.py        # DAG 校验、拓扑排序、目标节点执行计划
backend/app/core/workflow/context.py        # 变量池、输入输出、运行上下文
backend/app/core/workflow/events.py         # 运行事件，后续推送 SSE / 写日志
backend/app/core/nodes/base.py              # NodeHandler 抽象契约
backend/app/core/nodes/registry.py          # 节点注册表
backend/app/core/nodes/catalog.py           # 节点 schema（copilot 动态注册提示词的数据源）
backend/app/core/nodes/handlers/            # 所有节点 handler（每个节点一个文件）
backend/app/core/nodes/handlers/__init__.py # 统一导出
backend/app/core/nodes/handlers/_base.py    # BaseNodeHandler 基类
backend/app/core/nodes/handlers/_xxx.py     # 每类节点一个 handler 文件
backend/app/models/workflow_run.py          # workflow_runs / workflow_step_runs ORM
backend/app/repositories/workflow_run_repository.py
```

建议的节点 handler 契约：

```python
class NodeHandler(Protocol):
    node_type: str

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        ...
```

统一结果结构：

```python
class NodeExecutionResult:
    status: Literal["succeeded", "failed", "skipped"]
    inputs: dict
    outputs: dict
    error: str | None
    metrics: dict
    activated_outputs: list[str]
```

## 新增节点的生产化准入标准

新增节点必须同时满足：

- 节点定义注册到 `NodeRegistry`。
- 前端配置表单由节点 schema 渲染，不手写孤立 JSON。
- 后端有对应 `NodeHandler`。
- handler 输入输出结构明确。
- 至少有单元测试覆盖成功、失败、缺参三种情况。
- 如果节点会访问外部服务，必须有 timeout、错误映射和重试策略。
- 如果节点涉及凭证，必须走 credentials/secret 管理，不允许明文塞在 workflow config。

没有 handler 的节点允许出现在节点库，但运行前必须明确报错，不能静默跳过或伪成功。

## 排期

### P0-1：执行核心抽象（已完成基础版）

- 已新增 `NodeHandler`、`NodeRegistry`、`NodeExecutionContext`、`NodeExecutionResult`。
- 已把当前 `starter/end/template/variable/condition/llm/api` 等执行逻辑从 `WorkflowService` 拆到 handler。
- 保持现有 API 不变，前端不用改调用方式。
- 当前交付：当前能跑通的工作流仍能跑通，新增节点如果没有 handler 会返回明确错误。

### P0-2：DAG 校验和执行计划（端口/入口基础版已完成）

#### 画布端口与运行时输入分层（2026-08-07）

- 控制流端口由画布公共渲染器统一提供，不再由节点的运行时输入 schema 决定。
- 普通节点可在没有运行时输入的情况下继续接入主路径；`start`/`webhook` 无入边，`end` 无出边。
- 单节点测试读取当前节点 `runtimeInputs`，完整流程运行读取开始节点变量。两类输入均不改变 DAG 的连线合法性。
- `GraphPlanner` 继续负责边、入口、终点和分支 sourceHandle 的执行校验；UI 端口显示不得以 `inputs` 字段为条件。

#### 显式数据绑定（P0，渐进迁移）

- 节点可在顶层声明 `dataBindings`，每项包含 `sourceNodeId`、可选 `sourceOutput` 和 `targetField`。
- 运行时先解析模板，再将绑定值写入当前节点的 `resolvedConfig`；handler 从该配置读取最终参数。
- `dataBindings` 不读取、不修改 `targetHandle`，因此与控制流 edge 完全独立。
- 旧工作流仍保留整体上游输出回退，避免存量流程迁移期间失效；新建/由智能体生成的节点应逐步生成显式绑定。
- 保存和完整流程执行会静态校验每条映射：来源节点必须存在、启用且位于目标节点的上游执行路径；具名 `sourceOutput` 必须由来源节点的规范 schema 声明。`output` 保留为跨节点默认输出信封。
- 单节点执行/调试跳过上述图级映射校验，保持“只测试当前节点”的语义；节点需要的测试输入由 `runtimeInputs` 或直接配置提供。
- 单节点调试还可通过 `pinnedStepOutputs` 为当前节点引用的数据映射来源注入模拟上游输出。该 Pin Data 只在本次目标节点请求中生效，经过同一份 `resolvedConfig` 映射逻辑处理，不会保存到定义，也不用于完整流程运行。

#### 迭代容器执行模型（P0-3，进行中）

对齐 Dify 的迭代节点，循环不能依赖主画布回边，也不能把循环体节点作为主 DAG 上只执行一次的普通节点。规范模型是：外层 `iteration` 节点引用一个列表输入，内部携带独立的无环 `body` 子图；每个元素使用隔离的局部变量上下文执行该子图，并由显式输出选择器聚合为数组。可选并行模式只限制同一迭代的并发度，不改变结果顺序。

迁移要求如下：

- 外层主画布只保留 `iteration -> 下游` 的控制流边，完成后才激活下游；循环体不会占用或污染外层 `step_outputs`。
- 子图必须有唯一入口和输出节点，且不得引用外层之后的节点；输入选择器、输出选择器、最大迭代数、最大并发数和错误策略均为显式配置。
- 每个元素产生子步骤 trace，父节点输出统一为有序 `items` 数组和统计信息；失败策略区分 fail-fast 与 continue-on-error。当前 trace 已随父步骤输出持久化，并在节点“上次运行”的迭代明细中呈现；后续再拆分为独立子步骤运行记录。
- 旧 `loop` 节点保留兼容读取，但在其仍只有“统计后走 done”的状态下，不能作为生产级迭代能力向用户或 Copilot 推荐。

- 已新增 `GraphPlanner`。
- 已校验缺失节点、重复 ID、孤儿边、环路、自连接、无 handler、目标节点不存在。
- 单节点执行和整流执行已使用同一个 planner。
- 已支持 disabled/skipped 的确定性处理。
- 已补开始节点不能有入边、结束节点不能有出边、整流执行必须有入口和终点、条件/循环节点必须使用合法 sourceHandle。
- 待补：分类器动态分支、插件自定义输出端口、复杂 disabled 分支策略。

### P0-3：运行记录落库（后端基础版已完成，前端绑定待补）

- 已建立 `workflow_runs`、`workflow_step_runs` ORM 和 Repository。
- 已补 `init.sql` 和 Alembic migration。
- 已在工作流执行完成后写入 run 和 step 明细。
- API 已返回 `runId` 和步骤明细。
- 已补运行历史查询 API：`GET /api/v1/workflows/{workflow_id}/runs` 和 `GET /api/v1/workflows/runs/{run_id}/steps`。
- 待补：前端运行日志面板读取真实运行记录。
- 交付标准：刷新页面后仍能看到历史运行结果和节点级输入输出。

### P0-4：P0 节点真实执行（2-3 天）

- LLM 节点接入模型配置和 OpenAI-compatible provider。
- HTTP/API 节点支持 method、url、headers、query、body、timeout。
- 条件、变量、模板、结束节点补齐输入输出协议。
- Code 节点先做安全策略：默认禁用真实执行或只允许受控沙箱，避免直接执行任意代码。
- Webhook/Start 节点支持外部输入。
- 交付标准：P0 节点不再依赖 mock，失败时有明确错误和可复现输入。

### P0-5：高可用执行（2-3 天）

- 接入 Celery/Redis 作为异步执行通道。
- 支持取消、超时、重试、并发限制、幂等键。
- 长任务和外部调用必须在 worker 执行，API 只负责创建 run 和查询状态。
- 运行过程事件写入数据库，后续可推 SSE。
- 交付标准：后端重启后可查询历史运行；重复点击运行不会造成不可控重复执行；失败节点可以定位。

#### 已落实的执行安全策略（2026-08-07）

- 当前进程内执行已提供节点超时、每工作流并发上限和五分钟幂等结果合并；Celery/Redis 的跨进程执行、持久化幂等键与可靠取消仍属于下一阶段。
- 节点重试遵循副作用安全默认值：HTTP 的 `GET`、`HEAD`、`OPTIONS`、`TRACE` 可重试；HTTP 写方法和通用工具调用必须显式配置 `retryNonIdempotent: true` 才会重试，避免网络超时后重复写入第三方系统。

#### 错误分支与失败恢复执行语义（2026-08-09）

可失败节点（`FALLIBLE_NODE_TYPES`：llm/agent/api/tool/code/knowledge/search/table/file/file_parser/classifier/router/evaluator/translate/iteration）统一暴露一个 `error` 控制流输出端口。`error` 是控制流端口，不进入节点的数据 `outputs`，也不参与 `dataBindings`。

- 端口来源：`backend/app/core/nodes/catalog.py` 的 `FALLIBLE_NODE_TYPES` 与 `ERROR_HANDLE` 是规范来源；`_normalize_node_definition` 为可失败节点标记 `fallible: true`。前端 `dynamic-outputs.ts` 据此追加 `error` 端口，`workflow-edge.tsx` 把 `sourceHandle == "error"` 的边渲染为红色虚线。
- 连线校验：`GraphPlanner._get_allowed_source_handles` 对已声明严格分支端口的节点（condition/loop/iteration）在原有句柄集合上追加 `error`，允许其同时连出正常分支与错误分支；普通可失败节点的 `error` 出边不受严格句柄校验阻断。
- 执行路由：节点失败时执行器只激活显式 `sourceHandle == "error"` 的出边，成功出边一律不激活；没有 error 出边时该分支自然终止。
- 运行状态语义：被 error 分支接住的失败视为已处理，不计入运行失败；只有 `unhandledFailures`（无 error 出边的失败节点）非空时整次运行才判为 `failed`。`errorBranchTaken` 与 `unhandledFailures` 随 run 结果返回，并写入 checkpoint，审批恢复后保留。
- 诊断：`lint_workflow` 的 `nodesWithoutErrorBranch` 列出缺少 error 出边的可失败节点，作为非阻断提示（不抬高 `hasIssues`）；缺 error 分支是合法状态，仅提示该节点失败时会直接终止分支、不会被接住。

#### 动态分支与可达性诊断（2026-08-09）

条件节点之外，分类器和路由器也按配置生成动态控制流分支端口，并在发布前校验可达性。

- 分类器：`categories`（兼容历史 `classes`）每项生成一个出端口，端口 id 为分类 `id`（无 id 时用 `name`），与 `ClassifierNodeHandler` 的 `selected_handles` 一致。`GraphPlanner._get_classifier_source_handles` 读取配置返回该 id 集合。
- 路由器：`routes` 每项生成一个出端口，端口 id 为 `router-{route_id}`，与 Copilot 编辑校验 `validate_router_handle` 的归一化句柄一致。`GraphPlanner._get_router_source_handles` 读取配置返回该集合。`RouterNodeHandler` 在系统提示中约束模型只回复分支 id，`_match_route_id` 把回复匹配到 route id 并产出 `selected_handles={router-{id}}`。
- 严格性：声明分支后，出边 `sourceHandle` 必须命中已声明分支（或 `error`），否则保存/整流被 `GraphPlanner` 拒绝；未声明任何分支时退化为非严格直通节点（允许默认出边），兼容存量连法与 error 分支测试。
- 可达性诊断：`lint_workflow` 的 `unconnectedBranches` 列出分类器/路由器已声明但未连线的分支（非阻断，不抬高 `hasIssues`），提示该分支运行时永远不会被选中。Copilot `edit_workflow` 的 `validate_source_handle_for_block` 同步增加分类器分支句柄校验，并在路由器声明 routes 时收紧为按 route id 校验。
- 端口来源单一：前端 `dynamic-outputs.ts` 的 `buildClassifierPorts` / `buildRouterPorts` 与后端 planner 读取同一份配置字段、使用同一套 id 规则，保证画布端口、保存校验与执行路由三者一致。

### P1：可观测和协作体验（3-5 天）

- SSE/轮询推送节点运行中、成功、失败、跳过状态。
- 前端节点高亮运行状态。
- 运行日志支持搜索、复制、下载。
- 接入 credentials 管理和工具插件权限。
- 增加 executor 单元测试、集成测试、回归用例。

## 最近建议

当前主攻 V1 客户演示版：先固定三套真实场景，只补齐场景需要的节点与执行行为，逐条跑通生成、确认、运行、日志和错误恢复。V1 保留 DAG 门禁、base hash、基础一致保存、密钥保护和停止体验；完整 revision、事务幂等、资源授权、队列恢复、审计和压力测试进入 V2。
