# Agent 高码开发与工具链产品规划

> 文档元数据：文档版本 3.0｜适用产品版本 V3（继承的模块要求，需按现版验收）｜状态 补充参考；不进入默认上下文｜更新时间 2026-12-25｜上级入口 [模块索引](README.md)
>
> 原始版本/验收依据（历史，不代表 V3 当前交付）：文档元数据：文档版本 v2.0｜适用产品版本 V2｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [文档总入口](../../README.md)

> 本文仅保留仍有利用价值的需求、边界、接口和验收细节。旧 V1/V2 实现、排期、完成状态只作历史证据，现行判断以 [V3 产品总纲](../PRODUCT_DIRECTION.md)、[V3 工作包](../../product/v3-AgentOS-需求拆解与排期.md)、[代码事实](../../CODE_SYNC_BASELINE.md) 为准；未核实部分不得自动当成当前需求或已交付能力。


> 文档职责：只维护高码开发的用户范围、交付物和产品验收。Harness、Framework、Runtime、代码目录和接口契约由[Agent 总体架构](../../tech/agent/AGENT_ARCHITECTURE.md)及[Harness 实现](../../tech/agent/AGENT_HARNESS_ARCHITECTURE.md)负责；现存技术段落仅作为待迁移历史记录，不构成第二套架构。

版本：V2.0

更新时间：2026-08-28

状态：三层基础架构与内部 SDK 已启动实施；本文件维护复用 Harness 的 Package、CLI、Git 与发布工具链。

架构来源：[Framework / Runtime / Harness 三层方案](../../tech/agent/AGENT_THREE_LAYER_ARCHITECTURE.md)。
Harness 是全平台 Agent 能力组装层，高码开发直接调用 Harness，不另写执行引擎。基础架构的当前事实以[Harness 实现](../../tech/agent/AGENT_HARNESS_ARCHITECTURE.md)为准；下文完整 Package、迁移链、发布与企业治理仍为产品目标。

前置能力：[V1 智能体库与智能生成（历史）](../../HISTORY.md)

V2 首批优先项：[联网获取与 Skill 执行可靠性](10-web-and-skill-reliability.md)。Skill Runner 的稳定性、统一运行事件和用户可观测展示先于 Agent Package/CLI 扩展落地。

V1 技术基线：[AI 生成子智能体技术方案](../../tech/agent/AI_AGENT_GENERATION_ARCHITECTURE.md)

## 1. 结论

千智已在原内部骨架之上建立三层基础契约和 Harness 高码入口；面向用户、合作方或第三方开发者的完整包安装、发布与兼容标准仍按本文推进。

历史内部方式（迁移兼容来源）是：

1. 在 `backend/app/core/agent/agents/` 下新增 Python 模块。
2. 模块导出一个 `SubAgentDefinition` 类型的 `DEFINITION`。
3. 在 `backend/app/core/agent/agents/__init__.py` 中显式导入并注册。
4. 由 `SubAgentRegistry` 和 `run_subagent()` 加载与执行。

现有 `SubAgentDefinition` 已包含名称、委派描述、系统提示词、工具列表、最大模型步数和工具并行数，
当前支撑 workflow、knowledge、research、file、data、skill 六个系统内置子智能体。

原方式是内部代码骨架。V2 三层基础实现已补内部 AgentDefinition schema v1、可信运行上下文、生命周期事件与结果兼容协议、Harness 组装入口；可注入定义提供器、完整业务校验解耦、Package 清单、CLI、动态安装、版本发布、签名和供应链治理仍属于本规划目标，不能因内部 SDK 基础实现而标记完成。

## 2. V2 产品目标

- 为开发者提供稳定、可版本化的 Agent Package 标准。
- 先把当前内部代码骨架重构为稳定的内部 Agent SDK。
- 让代码创建与 V1 超级智能体生成通过迁移器进入同一个正式 Agent Definition。
- 支持本地开发、校验、测试、发布、同步、停用和回滚。
- 支持引用平台已注册的 Tool、Skill、MCP、Workflow 和 Knowledge 资源。
- 在不修改千智核心代码和不重启主服务的情况下安装或更新受支持的智能体包。
- 对代码执行、依赖、凭据、网络、文件和工作区资源建立清晰边界。
- 为 SaaS、私有化和企业管理员提供一致的治理入口。
- 把 V1 已有的有界 ReAct / Plan-and-Execute 自适应策略升级为可插拔、可持久恢复的正式策略状态机。

## 3. 目标用户

| 用户 | 需求 |
| :--- | :--- |
| 千智内部开发者 | 用标准包替代手工修改注册表，维护系统内置智能体 |
| 高级用户 | 将专业提示词、工具组合和测试用例纳入代码版本管理 |
| 合作方开发者 | 为特定行业交付可安装、可升级的专业智能体 |
| 企业管理员 | 审核智能体权限、版本、来源和部署范围 |

## 4. 统一开发模型

V2 建立正式 Agent Definition 和内部 SDK。V1 的 `Agent Draft Spec V1` 与高码 Agent Package 都必须通过版本化转换进入正式定义，不新增平行运行协议。

```text
V1 Agent Draft Spec / V2 Agent Package
  ↓ 迁移、校验与解析
正式 Agent Definition Draft
  ↓ 测试、审批、发布
Published Agent Revision
  ├── 独立 Agent 会话
  └── 超级智能体一级子智能体
```

代码方式和超级智能体生成方式的差异只在“定义如何产生”：

- 超级智能体生成：由模型生成受约束草稿。
- 高码开发：由开发者在仓库中维护声明文件、提示词、测试和可选扩展代码。

两者进入正式定义后，共享字段校验、权限计算、发布状态、运行时、日志和版本记录。

### 4.1 内部 SDK 标准化

V2 内部 SDK 至少拆分：

- `AgentDefinition`：正式、可序列化、带版本号的定义协议。
- `AgentExecutionContext`：工作区、用户、模型、数据库会话、审批、取消和事件回调。
- `AgentResult`：完成状态、内容、工具调用、错误、审批和恢复快照。
- `AgentEvent`：类型化的 started、model_step、tool、approval、completed、failed 事件。
- `AgentDefinitionProvider`：按工作区合并系统和用户已发布定义。
- `AgentRegistry`：重复、引用、权限和兼容性校验，禁止静默覆盖。
- `AgentRunner`：不直接依赖 Workflow 等业务模块的通用执行器。
- `AgentStrategy`：统一不同运行模式的状态、步骤、检查点、事件和恢复协议。
- `AgentValidatorHook`：由 Workflow、Knowledge 等专业智能体注册自己的结果校验。

V1 草稿通过独立 `DraftSpecV1Migrator` 转换为正式定义。内部 SDK 后续升级时继续按 `schemaVersion` 提供迁移链。

### 4.2 运行策略插件化

V2 的 `AgentStrategy` 不是简单的字符串枚举，而是完整执行协议。首批候选策略：

| 策略 | 适用场景 | 必须实现的能力 |
| :--- | :--- | :--- |
| `react` | 工具探索、信息检索、开放式执行 | 延续 V1 行为，逐步决策、工具调用、步数和并行限制 |
| `plan_and_execute` | 可拆解、步骤依赖清晰的复杂任务 | 显式计划、步骤状态、重规划、断点恢复、计划与执行事件 |
| `evaluator_optimizer` | 对结果质量有明确判据、允许多轮改进 | 生成、评估、改进循环，停止条件、评分和成本上限 |
| `deterministic_workflow` | 强确定性、可审计的固定流程 | 绑定工作流版本、输入输出映射、节点级状态和失败策略 |

每个策略必须提供统一的输入上下文、类型化事件、审批暂停、取消、检查点、恢复、预算核算和 `AgentResult`。只有对应状态机、测试和可观测链路完成后，策略才允许出现在 Agent Definition、UI 或高码 schema 中。

V1 历史草稿迁移时将 `executionStrategy` 映射到正式 `AgentStrategy`；缺失值按 `auto` 兼容，
不触发超级智能体重新生成。V1 的计划与一次重规划事件可迁移为基础 trace，但不伪造逐步骤 checkpoint。

## 5. Agent Package 标准

建议的基础结构：

```text
my-agent/
├── agent.yaml
├── prompt.md
├── README.md
├── icon.png                  # 可选
├── schemas/
│   ├── input.schema.json     # 可选
│   └── output.schema.json    # 可选
├── evals/
│   ├── smoke.yaml
│   └── regression.yaml       # 可选
└── src/                      # 可选，受支持运行时与沙箱规则约束
```

`agent.yaml` 至少声明：

- 包 ID、智能体 key、名称、描述和语义版本。
- 最低与最高兼容的千智运行时版本。
- 系统提示词路径和输入输出 schema。
- Tool、Skill、MCP、Workflow 和 Knowledge 引用。
- 模型策略、最大步数、超时、并行数和预算。
- 运行策略及其受 schema 约束的参数；不得由扩展代码绕过统一 Runner。
- 独立运行与子智能体委派开关。
- 审批、写入、网络、文件和数据范围。
- 测试入口、依赖和可选代码运行时。

V2 必须发布正式 JSON Schema，并对字段的弃用、默认值和向后兼容作出承诺。

## 6. SDK 与 CLI

建议提供统一命令：

```text
qianzhi agent init
qianzhi agent validate
qianzhi agent test
qianzhi agent diff
qianzhi agent push
qianzhi agent sync
qianzhi agent rollback
```

SDK/CLI 至少负责：

- 初始化标准目录和示例。
- 本地 schema、提示词和引用校验。
- 使用隔离测试工作区执行 smoke/eval。
- 展示本地定义与远端已发布版本的差异。
- 上传包、创建草稿和发起发布。
- 拉取远端元数据或同步 Git 来源。
- 输出机器可读错误和 CI 退出码。

## 7. 同步与来源

V2 分阶段支持：

1. 本地目录或压缩包上传。
2. CLI 推送。
3. Git 仓库手动同步。
4. 经管理员授权的 webhook 或 CI 自动同步。

每个智能体记录：

- 来源类型和不可变来源标识。
- 仓库、分支、commit SHA 或包摘要。
- 最近同步时间、同步人和同步结果。
- 当前草稿、已发布版本和运行中引用版本。

同步只能产生草稿。自动发布需要独立的工作区策略和审批，默认关闭。

## 8. 可选代码执行

声明式 Agent Package 可以先不包含自定义代码。确需代码扩展时，应满足：

- 在隔离沙箱或独立运行服务中执行，不载入主 API 进程。
- 依赖锁定并生成可复现构建产物。
- 限制 CPU、内存、磁盘、网络、时长和并发。
- 文件、网络和外部服务默认拒绝，按能力显式授权。
- 凭据通过平台运行时注入，不写入包、日志或环境快照。
- 包摘要、依赖、构建结果和安全扫描进入审计记录。
- 代码能力以受控 Tool/Skill 形式暴露给智能体，不能任意访问内部服务对象。

V2 可以先交付纯声明式高码标准，再根据真实需求开放受支持语言和代码沙箱。

## 9. 版本与发布

- 每次发布产生不可变 Agent Revision。
- 新会话默认使用当前已发布版本；运行中的会话继续绑定启动时版本。
- 支持查看 diff、回滚和停用。
- 系统内置智能体与用户智能体采用相同版本协议，但系统包由千智签名。
- 破坏性 schema 变化必须提升主版本并给出迁移说明。
- 删除被超级智能体、工作流或历史会话引用的版本时采用停用或归档，不直接物理删除。

## 10. 权限与供应链治理

发布前至少检查：

- 包 schema、版本和运行时兼容性。
- 工具与资源引用是否存在，发布者是否有授权。
- 权限是否比上一个已发布版本扩大。
- 外发、写入、删除和高成本能力是否触发管理员审核。
- 依赖漏洞、许可证、恶意文件和敏感信息。
- 包签名、摘要和来源完整性。
- smoke/eval 是否达到工作区发布门槛。

运行时权限继续取用户、工作区、Agent Definition、任务资源范围和审批结果的交集。包内容不能自行扩大权限。

## 11. V2 分期

### 11.1 Harness Phase 1 兼容与演进

Harness 位于 Framework 之上，组装 Agent 默认行为、上下文和环境能力，并复用 Runtime。高码开发是它的一个消费入口。V1 验证期已落地内部
Phase 1 骨架：

- `create_agent()` 将额外工具和一级子智能体注入现有 `AgentRuntime`；
- `MockBackend` 将声明式 mock 路由转换为 Agent Tool；
- `ScenarioLoader` / `ScenarioRunner` 加载 `agent.yaml`、`demo.yaml` 和基础断言；
- `agent-scenarios/forex-assistant/` 与 `scripts/run-scenario.py` 提供内部示例。

该骨架不进入 V1 产品验收。V2 将它并入正式 Agent Package，而不是继续发展一套平行定义：

- 接通 model request/response、tool execution、after-agent 等 runtime hooks；
- 实现 skills、memory、permissions、summarization、trace 等治理 middleware；
- 增加 Workspace、Filesystem、Sandbox backend；
- 把场景包 schema、eval 报告、CLI、版本和发布统一到 Agent Definition；
- 演示中心只消费已校验场景包，不另存一份 Agent 配置。

新增场景的目标是验证可复用标准，不以场景数量作为生产完成度。默认保持一级委派，
不开放无限递归子智能体。

### 11.2 V2-A：三层基础架构与内部 SDK

优先交付版本化契约、Runtime 生命周期/恢复门禁和 Harness 高码复用闭环。内部 SDK schema v1 不等同于完整 Agent Package；历史 Draft Spec 转换、Definition Provider 和发布版本迁移继续按下列目标验收。

- 正式 Agent Definition 与版本策略。
- AgentExecutionContext、类型化事件和结果。
- 可注入 Definition Provider 和严格 Registry。
- 通用 Runner 与 Workflow 专用校验解耦。
- `AgentStrategy` 协议、`react` 兼容实现和 V1 行为回归测试。
- `Agent Draft Spec V1` 迁移器和兼容回归测试。
- 将现有七个内置领域子智能体迁入内部 SDK。

### 11.3 V2-B：Harness 能力与声明式高码标准

先让联网/Skill 主链复用上下文策略与运行治理，再推进工具链。主 Runtime 已有 Plan Runtime，重点是统一策略协议、恢复质量和回归，不重复实现一个 prompt-only 到状态机的迁移。

- 实现并评测 `plan_and_execute`，包括计划状态、重规划和断点恢复。
- 根据真实场景验证后再开放 evaluator-optimizer 与确定性工作流策略。
- Agent Package schema。
- SDK/CLI 初始化、校验、测试和推送。
- 草稿、发布版本和回滚。
- Tool、Skill、MCP、Workflow、Knowledge 引用。
- 本地包和 CLI 来源。

### 11.4 V2-C：仓库同步与团队治理

- Git 手动同步、diff 和 commit 追踪。
- 团队审核、发布策略和签名。
- CI 检查与经授权的自动同步。
- 多环境发布和兼容性报告。

### 11.5 高码专项 D：受控代码扩展（不新增全局 V2-D 波次）

- 独立代码沙箱和受支持语言。
- 依赖构建、扫描、配额和运行审计。
- 自定义 Tool/Skill 的标准接口。
- SaaS 与私有化环境的安装策略。

## 12. 验收场景

| 场景 | 期望结果 |
| :--- | :--- |
| 初始化 | 开发者通过 CLI 生成可运行的标准示例包 |
| 本地校验 | 缺失字段、无效工具引用和不兼容版本能定位到具体文件与字段 |
| 测试 | smoke/eval 在隔离测试范围运行并输出机器可读报告 |
| 发布 | 推送只产生草稿，通过测试和审批后形成不可变发布版本 |
| 同步 | Git 同步记录 commit SHA，并清楚展示与线上版本的差异 |
| 权限扩大 | 新版本增加写入或外发能力时必须重新审核 |
| 回滚 | 新版本异常时可以恢复上一个发布版本，不影响已完成运行记录 |
| 双入口 | 同一高码智能体既可独立使用，也可按绑定关系被超级智能体调用 |
| 代码隔离 | 自定义代码无法直接读取主服务进程、未授权文件、网络或凭据 |

## 13. V2 不直接承诺

- 不经审核的公共智能体市场。
- 任意语言、任意依赖和无限制容器执行。
- 包通过提示词或代码自行申请并获得额外权限。
- 跨租户共享用户凭据和私有资源引用。
- 多级无限递归子智能体。

## 14. 与 V1 的边界

V1 负责：

- 带 `schemaVersion` 的最小 Agent Draft Spec、已发布快照和 Agent Binding。
- 系统与用户智能体展示、独立使用和一级子智能体调用。
- 超级智能体生成、测试并在用户确认后发布智能体。
- 通过轻量适配器把 V1 草稿转换为当前运行时 `SubAgentDefinition`。

V2 负责：

- 内部 Agent SDK 重构和正式 Agent Definition。
- V1 草稿迁移器、兼容适配和历史数据迁移。
- 高码 Agent Package 标准。
- SDK、CLI、Git 和 CI 同步。
- 完整版本、兼容性、签名、供应链和企业审核。
- 可选的受控代码扩展与沙箱。

V2 必须兼容 V1 的版本化草稿和发布快照。标准变化通过迁移器与适配器消化，不能要求超级智能体重新生成历史智能体，也不能重新实现一套平行的高码运行链路。
