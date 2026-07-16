# 工作流生成门禁对齐进度

更新时间：2026-07-16（按当前 `edit_workflow`、Registry、DAG/lint 与 checkpoint 代码复核）

## 背景

当前工作流生成正在按 Sim 的工程思路收敛：LLM 负责理解用户意图、选择节点和填写参数；平台代码负责节点注册、结构校验、预览确认、持久化门禁和运行门禁。这样可以减少大模型直接控制拓扑导致的跳线、绕线、无效引用和历史坏图进入执行链路。

## 2026-07-14 edit_workflow 稳定协议（禁止回退）

以下边界是工作流助手的固定架构约束，后续迭代不得重新向模型暴露独立的 `connect`、`disconnect`、`validate` operation：

- 模型只使用 `add`、`edit`、`delete`、`insert_into_subflow`、`extract_from_subflow`；业务拓扑统一通过 `add/edit.params.connections` 描述。
- `params.connections` 仅是模型提供的业务拓扑声明。边 ID、source/target handle 校验、去重、deferred/pending connections 和跨批次挂起边恢复全部由编辑引擎执行。
- 每次 `edit_workflow` 固定执行：operation 预校验 → 应用节点操作 → connections 建边 → pending 恢复 → DAG/schema 校验 → targeted autolayout → lint → 单次持久化。
- DAG/schema 是硬门禁；lint 是代码生成的诊断信息，允许中间编辑态跨批次修复。最终预览确认和普通保存仍使用严格 lint 门禁。
- dry-run 与正式编辑使用同一套建边、校验、lint 和 targeted autolayout 逻辑；区别仅在于 dry-run 不落库，避免预览和确认结果漂移。
- targeted autolayout 只移动新增、尺寸变化、变更边源节点及其下游区域，并用未变化的上游边界节点锚定位置。Copilot API 外层不得再次执行全图布局。
- 前端只负责按照后端返回的 workflow/diff 回放节点和边，不参与 DAG 推导、自动修复或模型校验。

## 已落地

### 2026-07-15 传输、权限与上下文边界同步

- 工作流生成/编辑/运行的 SSE 传输基线已统一为浏览器直连 FastAPI，避免 Next.js rewrite / Route Handler 缓冲导致阶段事件滞后。
- 工作流 Copilot 编辑链路继续使用专用 `edit/stream` 路径，前端仅回放后端返回的 workflow/diff，不在客户端推导 DAG 或自动修复。
- 运行、生成和 Agent 会话侧已逐步绑定当前工作区上下文；工作区级动态工具、Skill/MCP 注册表按 workspace 加载。
- 当前门禁仍聚焦结构正确性和传输实时性，跨工作区 IDOR、统一权限矩阵、审计事件和 E2E 回归仍需与用户管理 P0 一起收口。

### 2026-07-10 Sim 生成链路 P0/P1 对齐

- **P0：已有图不再被空白图覆盖**：带 `workflowId` 的生成请求改为读取已有 workflow 作为 Copilot 编辑基线；只有未提供 `workflowId` 时才创建并保存空白 `start/end` 图。
- **P0：专用编辑流**：后端提供 `POST /workflows/{workflowId}/copilot/edit/stream`；前端已有画布编辑改走该端点，不再依赖 `/workflows/generate/stream` 的兼容分支。
- **P1：生成策略不再写死**：纯生成路径将 `apply`、`dryRun`、`maxSteps` 原样传给 `workflow_copilot`。`dryRun=true` 时返回工具生成的预览和 preview 凭证，不再从数据库回读空白基线，也不会执行最终命名改写或持久化布局。
- **预览确认恢复**：preview 仍保留内存 TTL 快路径，但 assistant 会话消息同时保存 preview snapshot；内存记录丢失后可从会话恢复。对早期已签发但没有 snapshot 的 preview，确认接口在校验会话归属和 base hash 后可使用前端持有的同一预览恢复一次。
- **回归测试**：根目录 `tests/workflow/test_workflow_generation_baseline.py` 使用 backend uv 环境执行，覆盖已有图基线保留、空白图创建和生成策略透传三项。

- 抽出核心工作流 lint：`backend/app/core/workflow/lint.py` 统一提供结构检查和 diff。
- `edit_workflow` 兼容层已收敛为 wrapper，避免工具侧维护一份重复 lint 逻辑。
- 持久化门禁已接入 `save_workflow_db`，保存前会执行 GraphPlanner 校验和 lint 校验。
- 预览确认链路已接入同一套门禁，确认应用前会校验 preview workflow。
- 运行入口已接入同一套门禁，历史坏图或绕过预览的坏图不会继续进入执行计划。
- lint 已覆盖孤儿节点、死路节点、悬挂边、重复/旁路边、模板引用不存在、自引用、引用非上游节点。
- 模板引用支持 `{{node.output.xxx}}` 这类深层字段。
- 条件/输入选择器类字段支持 `variable_selector`、`variableSelector`、`source_selector`、`sourceSelector`、`input_selector`、`inputSelector` 的上游引用校验。
- `edit_workflow` 的 `connections` 已按 Sim 出边语义执行：当前节点的 `sourceHandle` 指向下游节点；add/edit 均会延迟解析连线，并在后续节点出现后解析 `pendingConnections`。
- `edit_workflow` 的模型协议已收敛为 `add / edit / delete / insert / extract + params.connections`；输入字段和 source/target handle 会由代码按节点 schema 校验，非法项作为诊断返回。
- lint、DAG、跳过项和操作冲突是 ReAct 的可恢复 Observation：工具会保存可应用的变更并以 `ok=true` 返回诊断，workflow 子智能体可继续修复；只有执行异常才是工具失败。
- 工作流子智能体的 `edit_workflow` Observation 不会写入 `all_errors`，避免模型已收到错误并重试时，控制面仍把整个子任务提前标记失败。
- 前端在生成前仍会尝试保存当前画布，以便服务端读取最新上下文；该保存已降为静默、非阻塞同步。保存失败会保留真实服务端错误给手动保存，且不会中断生成请求。
- 前端保存时在 React Flow 暂时未暴露边而持久化 workflow 仍有边的情况下复用已持久化边，避免误提交空边图；本地 workflow 状态仅在服务端保存成功后更新。

## 当前边界

- 当前门禁可以阻断明显错误拓扑和无效引用，但不能保证 LLM 生成的业务流程一定符合用户真实意图。
- 冗余边校验会阻断 `A -> C` 与 `A -> B -> C` 同时存在的旁路结构；如果未来确实需要“并行直连 + 汇总”的语义，需要引入显式 parallel/join 节点，而不是让普通边表达隐式汇合。
- 预览态仍未独立建表；当前以内存 TTL + 会话快照恢复为过渡方案，后续应迁移到 workflow preview 表或 Redis，补多实例、权限、幂等确认和审计事件。
- LLM 仍可以提出节点拓扑，平台只是做结果门禁；下一步应继续把“模板化骨架生成”和“节点能力目录选择”往平台侧迁移。
- 非阻塞预保存不能替代最终门禁：若当前服务端版本本身是不合法图，生成链路仍需通过 ReAct 修复或最终保存门禁返回明确诊断。

## 下一步

- 增加平台侧 workflow plan 结构：LLM 输出 intent、steps、requiredInputs、expectedOutputs，平台根据 plan 生成合法骨架。
- 对齐 Sim 的 block registry 思路，把可创建节点、可连线规则、默认参数和 UI schema 统一从 registry 派生。
- 增加显式 branch/join/parallel 语义，禁止用普通旁路边表达隐式汇合。
- 将 preview confirm 的人工审核开关产品化：开启后固定 dryRun + confirm，关闭后允许直接应用但仍保留 checkpoint。
- 补端到端测试：生成预览、确认应用、保存、运行、坏图阻断、历史坏图运行阻断。
- 补生成失败回归：开始节点到结束节点缺路径、工具返回 DAG 诊断后自动二次调用、预保存 400 后仍可发起生成。
