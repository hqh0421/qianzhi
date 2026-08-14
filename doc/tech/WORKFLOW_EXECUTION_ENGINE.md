# 工作流执行引擎架构

更新时间：2026-08-14

产品范围：[V1 工作流自动化](../prd/v1/03-workflow-automation.md)、[V2 工作流生产化](../prd/v2/03-workflow-production.md)

当前状态：[工作流生产化进度](../progress/WORKFLOW_PRODUCTION_PROGRESS.md)

本文只描述当前执行架构和稳定契约，不维护排期或完成度。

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
2. 输入按开始节点或 Workflow App schema 校验。
3. GraphPlanner 校验入口/终点、边、端口、连通性和映射来源。
4. 执行器生成节点输入快照，调用 Registry 中的 Handler。
5. 节点产生结构化输出、错误、控制流结果和文件产物。
6. Run、Step、审批/checkpoint 和产物写入持久化层。
7. 实时入口发送 SSE；历史入口读取相同的权威运行记录。

## 3. 控制流语义

- `start`/`webhook` 没有入边，`end` 没有出边。
- 条件、分类器和路由器使用声明的动态 `sourceHandle`。
- 可失败节点只在存在显式 `error` 出边时走错误分支；未处理错误终止当前运行。
- 循环和迭代使用独立子图与局部变量作用域，结果顺序保持确定性。
- disabled/skipped、取消和审批等待必须形成明确终态，不能显示为成功。

## 4. 可靠性边界

V1 已具备基础节点超时、有限重试、进程内并发/幂等、运行记录、停止、审批和 checkpoint。以下能力属于 V2 生产边界：

- 持久队列和独立 Worker；
- 跨进程取消、恢复和分布式并发；
- 数据库级幂等与外部副作用一致性；
- Durable Wait、补偿事务和故障转移；
- 完整 revision、乐观锁、灰度与回滚；
- 独立模板沙箱、压测、故障注入和生产告警。

这些状态只在[工作流生产化进度](../progress/WORKFLOW_PRODUCTION_PROGRESS.md)维护。

## 5. Handler 契约

每个 Handler 必须：

- 声明稳定的 `node_type`；
- 接收结构化节点配置、已解析输入和运行上下文；
- 返回结构化输出或结构化错误；
- 遵守取消、超时、重试和副作用策略；
- 不绕过工作区、凭据和资源授权；
- 通过成功、缺参、失败、超时和权限测试。

新增节点的具体步骤见[节点开发规范](NODE_DEV_STANDARDS.md)。

## 6. 相关架构

- [节点体系](NODE_ELEMENTS.md)：节点、动态工具及 Catalog/Registry 契约。
- [Workflow-as-Tool](WORKFLOW_AS_TOOL_ARCHITECTURE.md)：发布版本、工具身份和调用 surface。
- [SSE 规范](SSE_TRANSPORT.md)：浏览器直连与事件传输边界。
- [后端架构](backend-architecture.md)：API、Service、Repository 和基础设施分层。
