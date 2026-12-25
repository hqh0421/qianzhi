# 工作流执行引擎架构

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

更新时间：2026-08-23

产品范围：[V1 工作流自动化（历史）](../../HISTORY.md)、[V2 工作流生产化](../../prd/modules/03-workflow-production.md)

当前状态：[工作流生产化进度](../../progress/WORKFLOW_PRODUCTION_PROGRESS.md)

> **语义登记（2026-12-09，v3.0）**：工作流新语义 = **被钉住的计划**（fixed plan）。钉住计划的确定性复跑经触发运行域执行（`trigger_type=pinned_plan`，run 即队列项，执行租约/取消/审批等待均为 03 三件套持久语义）；计划数据结构与三形态见 [PLAN_DATA_MODEL](PLAN_DATA_MODEL.md)，执行编排驱动 agent 会话（risk_only）。画布引擎侧 durable coordinator 留后续批次；存量画布工作流执行路径不变（只读兼容）。

本文只描述当前执行架构和稳定契约，不维护排期或完成度。

运行输入的字段模型、来源、优先级、结构化传输和单节点依赖推导以[工作流节点定义、生成与运行输入统一契约](WORKFLOW_NODE_INPUT_CONTRACT.md)为准。

## 1. 架构边界

```text
API / Agent / Workflow App / Webhook / Schedule
  → 权限、输入 schema、版本解析
  → GraphPlanner：结构、端口、可达性、数据映射校验
  → WorkflowExecutor：按依赖执行节点
  → NodeRegistry：解析真实 Handler
  → workflow_runs / workflow_step_runs / checkpoint / artifacts
  → SSE 与历史查询
```

- Catalog 是节点 schema、端口、默认值和可执行声明的规范来源。
- Registry 是运行时 Handler 的规范来源；没有 Handler 的类型不得作为可执行节点暴露。
- 控制流端口只决定执行路径；`dataBindings` 承载数据依赖，二者不得混用。
- 所有正式调用必须校验工作区、资源和版本；密钥不得进入工作流定义、模型上下文或日志。

## 2. 执行生命周期

1. 入口解析用户、工作区、工作流以及发布 revision。
2. 所有 surface 使用同一输入解析器，按开始节点规范 schema 校验结构化 JSON `inputs`；Workflow App schema 必须由同一入口契约编译，不能形成第二套定义。
3. GraphPlanner 校验入口/终点、边、端口、连通性和映射来源。
4. 执行器生成节点输入快照，调用 Registry 中的 Handler。
5. 节点产生结构化输出、错误、控制流结果和文件产物。
6. Run、Step、审批/checkpoint 和产物写入持久化层。
7. 实时入口发送 SSE；历史入口读取相同的权威运行记录。

运行控制契约：流式客户端断开会取消生产任务并以同一 `runId` 持久化 `cancelled`；普通运行可调用 `POST /workflows/runs/{runId}/cancel` 显式停止当前实例，失败、取消或过期记录可调用 `POST /workflows/runs/{runId}/retry` 从原输入和目标节点重新开始。取消以 `workspaceId + runId` 限定；跨实例协调属于 V2。

运行时必须保存不可变的结构化输入快照。调用方值优先于字段默认值；缺失必填、未知字段和类型错误在进入图执行前失败。字符串拼接协议和 Handler 自行拆分输入不属于正式契约。

## 3. 单节点执行语义

单节点执行不是“给每个数据端口生成一个文本框”。执行前必须根据节点实例解析变量引用、`dataBindings`、prompt/context/vision 等类型专用依赖，并扣除常量、默认值、Pin Data 和可复用上游输出，只显示剩余的未满足依赖。

测试覆盖值作为 `testOverrides` 进入本次执行上下文，不写回工作流定义。`runtimeInputs` 只允许补充无法静态推导的特殊参数，不得替代实例依赖分析。

## 4. 控制流语义

- `start`/`webhook` 没有入边，`end` 没有出边。
- 条件、分类器和路由器使用声明的动态 `sourceHandle`。
- 可失败节点只在存在显式 `error` 出边时走错误分支；未处理错误终止当前运行。
- 循环和迭代使用独立子图与局部变量作用域，结果顺序保持确定性。
- disabled/skipped、取消和审批等待必须形成明确终态，不能显示为成功。

## 5. 可靠性边界

V1 已具备基础节点超时、有限重试、进程内并发/幂等、运行记录、停止、审批和 checkpoint。以下能力属于 V2 生产边界：

- 持久队列和独立 Worker；
- 跨进程取消、恢复和分布式并发；
- 数据库级幂等与外部副作用一致性；
- Durable Wait、补偿事务和故障转移；
- 完整 revision、乐观锁、灰度与回滚；
- 独立模板沙箱、压测、故障注入和生产告警。

这些状态只在[工作流生产化进度](../../progress/WORKFLOW_PRODUCTION_PROGRESS.md)维护。

## 6. Handler 契约

每个 Handler 必须：

- 声明稳定的 `node_type`；
- 接收结构化节点配置、已解析输入和运行上下文；
- 返回结构化输出或结构化错误；
- 遵守取消、超时、重试和副作用策略；
- 不绕过工作区、凭据和资源授权；
- 通过成功、缺参、失败、超时和权限测试。
- 新 Handler 读取结构化 `workflowInputs`、`resolvedConfig`、`portInputs` 和 `upstreamOutputs`；不得新增依赖整段 `user_input` 或 `upstream or user_input` 的隐式真值回退。

新增节点的具体步骤见[节点开发规范](NODE_DEV_STANDARDS.md)。

## 7. 相关架构

- [节点体系](NODE_ELEMENTS.md)：节点、动态工具及 Catalog/Registry 契约。
- [统一输入契约](WORKFLOW_NODE_INPUT_CONTRACT.md)：节点定义、生成同构、入口输入与单节点测试的冻结原则。
- [Workflow-as-Tool](WORKFLOW_AS_TOOL_ARCHITECTURE.md)：发布版本、工具身份和调用 surface。
- [SSE 规范](../platform/SSE_TRANSPORT.md)：浏览器直连与事件传输边界。
- [后端架构](../platform/backend-architecture.md)：API、Service、Repository 和基础设施分层。
