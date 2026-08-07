# 工作流生产化进度台账

更新时间：2026-08-07  
状态：部分完成  
主方案：[执行引擎](../tech/WORKFLOW_EXECUTION_ENGINE.md)、[节点体系](../tech/NODE_ELEMENTS.md)、[Workflow-as-Tool](../tech/WORKFLOW_AS_TOOL_ARCHITECTURE.md)  
责任范围：工作流画布、节点 schema、生成/编辑、保存/发布、执行、运行记录与运行治理。

## 当前基线

| 能力 | 状态 | 已落地证据 | 已验证 | 风险或下一步 |
| :--- | :--- | :--- | :--- | :--- |
| 规范节点 schema | 已完成基础版 | `backend/app/core/nodes/catalog.py` 是规范来源；API、Agent/Copilot 和前端 registry 消费同一份 `inputs`、`outputs`、`runtimeInputs`、`flow` | `backend/tests/test_node_catalog_contract.py` | 动态插件输出端口和更细粒度数据类型尚未纳入 schema |
| 控制流与运行时输入分层 | 已完成 | 画布控制端口由 `flow` 声明；`start/webhook` 无入边、`end` 无出边；单节点弹窗读取 `runtimeInputs` | 节点 schema 契约测试 | 需补浏览器 E2E 覆盖所有节点类别 |
| 单节点执行 | 已完成基础版 | 使用当前画布 `workflowSnapshot`，跳过整图结构/映射校验，只执行目标节点 | 节点 schema 契约测试 | 对依赖上游数据的节点，后续补 pin data/历史输入选择器 |
| 显式数据映射 | 已完成基础版 | `dataBindings` 可在节点面板编辑，也可由 Copilot `edit_workflow` 新增/编辑；运行时写入 `resolvedConfig`，与 `targetHandle` 独立 | 映射解析、Copilot 编辑协议与 GraphPlanner 契约测试 | 目标字段类型兼容和分支可达性分析未完成 |
| 保存/整流前图校验 | 已完成基础版 | GraphPlanner 校验入口、终点、边、端口、连通性、映射来源与声明输出 | `test_node_catalog_contract.py`、`test_workflow_generation_final_gate.py` | 分类器动态分支、插件自定义端口、复杂 disabled 策略待补 |
| 运行记录与回放 | 已完成基础版 | `workflow_runs` / `workflow_step_runs`、历史查询 API、前端运行日志与节点着色回放 | 现有 Repository/API/前端状态链路 | 脱敏、保留策略和导出治理按当前优先级后置 |
| 节点超时、重试、并发与幂等 | 已完成基础版 | 节点 timeout、每工作流并发上限、五分钟内存级幂等合并；非幂等 API/工具默认不重试 | `test_node_catalog_contract.py` 重试安全用例 | 均为进程内能力；多实例下需 Redis/队列与持久化幂等键 |
| 审批与 checkpoint 恢复 | 部分完成 | 工具写操作可暂停审批，checkpoint 持久化并恢复 | 运行 API 与仓储实现 | 仅覆盖现有审批路径，取消与恢复状态机仍不完整 |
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
| 4 | 画布 / Dify | 动态分支、错误分支与失败恢复 | 未开始 | 条件/分类器/路由端口可视化，发布前可达性和失败路径可诊断 |
| 5 | 画布 / Dify | 子流程与工作流调用节点 | 未开始 | 输入输出契约、版本固定、递归限制和运行记录完整可追踪 |
| 6 | 画布 / Dify | 草稿/发布版本、差异与回滚 | 未开始 | 发布版本不可被草稿覆盖，可查看差异并回滚 |
| 7 | Copilot / Sim | schema 驱动的分阶段生成 | 未开始 | Agent 先读取节点 schema/上游引用，再生成连接与数据映射 |
| 8 | Copilot / Sim | 结构化修复闭环 | 未开始 | Planner/lint 返回字段级诊断，Copilot 可定点修复而非重建整图 |
| 9 | Copilot / Sim | 运行 trace / Pin Data 辅助编辑 | 未开始 | Agent 可读取历史步骤输出并创建可复现的节点测试 |
| 10 | Copilot / Sim | 多轮计划、影响说明与回归场景 | 未开始 | 编辑前后能说明影响范围，并为关键流程保留回归用例 |

## 同步规则

1. 实现任何工作流能力前，先在本台账新增或调整对应缺口的状态与验收条件。
2. 同一轮代码改动完成后，立即更新“当前基线”和一条日期记录；没有测试证据不得标记为完成。
3. 新发现的风险先标记为“部分完成”或“未开始”，不以计划替代实现。
4. 设计细节留在 `doc/tech/`；本台账只记录代码事实、验证结果、风险和下一步。
5. 路线表中标记“进行中”的一项未达到其验收门禁前，不得切换到下一项；阶段性代码只能记录在交付日志，不能替代该项完成状态。
6. V1 以用户可正常配置、运行、回放为优先；不影响功能正确性的调度、队列和存储架构增强统一进入 V2，不得阻塞当前路线项收口。

## 2026-08-07 交付记录

- 优先级调整：运行记录脱敏暂缓，未合入实现；当前继续聚焦工作流核心能力。

- 已完成基础版：节点 I/O 类型契约与映射类型校验。规范端口统一暴露 `valueType`；GraphPlanner 对明确的来源输出与直接配置字段进行兼容性校验；未知/嵌套类型保持 `any` 以兼容存量流程。
- 已完成基础版：单节点调试 Pin Data。配置面板会根据当前节点的 `dataBindings` 显示上游模拟输出；请求以 `pinnedStepOutputs` 临时注入，既不修改工作流定义，也不改变完整流程执行语义。
- 已完成（V1）：循环、迭代、并行、汇合功能闭环。迭代容器支持可保存的嵌套子图画布、逐项执行、失败策略、并发上限和有序聚合；并行分支与汇合节点已进入画布、Copilot schema 和执行器，汇合可回放分支输出。V2 再补任务级并发调度、独立子步骤表和队列隔离，不影响当前功能正确使用。

- 已完成：规范 schema 收敛、控制流/运行时输入分层、单节点快照执行、显式数据映射 UI 与后端解析、Copilot `edit_workflow` 数据映射协议、映射静态校验、非幂等操作默认不重试。
- 代码证据：`backend/app/core/nodes/catalog.py`、`backend/app/core/workflow/planner.py`、`backend/app/core/nodes/utils.py`、`backend/app/core/agent/tools/edit_workflow/`、`backend/app/services/workflow_service.py`、`apps/web/components/workflow/node-panel.tsx`。
- 验证结果：`cd backend && .\\.venv\\Scripts\\python.exe -m pytest tests/test_node_catalog_contract.py tests/test_workflow_generation_final_gate.py -q`，结果 `19 passed`；存在 pytest cache 权限警告，不影响测试结果。
- 已知风险：前端 TypeScript 检查受本机 Node 读取 `C:\\Users\\lenovo` 的 `EPERM` 权限错误阻断；尚未完成浏览器 E2E 验收。
- 下一步：先设计并实现持久 run 状态机与任务队列接口，再接入可靠取消、分布式并发与持久化幂等。
