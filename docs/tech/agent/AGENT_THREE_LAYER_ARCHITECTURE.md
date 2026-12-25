# Agent Core 三层职责与实施方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档版本 2.0｜适用版本：历史 V2（V3 待专项复核）｜状态：三层基础改造和局部原生适配已实施，生产闭环未完成｜更新时间：2026-09-07｜上级入口：[Agent 总体架构](AGENT_ARCHITECTURE.md)

本文只定义 Agent Core 内部 Harness、Framework、Runtime 的职责和迁移门禁；Profile、执行模式和 Agent 模块总体不变量由[Agent 总体架构](AGENT_ARCHITECTURE.md)统一定义。

## 1. 决策与范围

用户要求现已扩展为 LangChain 系列架构、执行行为与稳定性的长期对齐；本文件的基础改造验收不等于整体完成。能力矩阵、实施程度、基线版本差异与每批证据统一维护在[长期对齐进度](../../progress/AGENT_UPSTREAM_ALIGNMENT_PROGRESS.md)。复用上游运行依赖与继续自研的选型按差分证据比较，不再预先排除直接集成。

千智采用 Harness → Framework → Runtime 的能力依赖关系，分别参考 Deep Agents、LangChain、LangGraph。这是全平台 Agent 基础架构，服务超级智能体、专业子智能体、工作流内 Agent 和高码开发。SDK/CLI/Agent Package/Git 是消费三层能力的工具链，不是 Harness 的定义。

当前生产路径沿用现有执行循环、Plan Runtime、审批记录和工具所有权。下一阶段优先验证直接复用 LangChain/LangGraph 内核，经宿主适配与迁移门禁后收敛为统一执行路径；隔离评测环境允许双方并行对照，不等于引入第二套生产运行记录。现有 `runtime.py` 暂时仍承载部分 Framework loop 实现，物理搬迁不是验收条件。

| 层 | 所有权 | 不负责 |
| --- | --- | --- |
| Framework | 版本化 AgentDefinition、执行上下文、事件/结果协议、Tool/Model 接口、middleware 协议、行为策略组合 | 数据库提交、租户身份认证、独立任务队列 |
| Runtime | 驱动生命周期与状态、实际模型/工具调用、审批执行门禁、取消、检查点与恢复、运行事件 | 场景提示词、Skills 内容、默认记忆与上下文策略 |
| Harness | 默认能力组装、Skills/记忆/上下文策略、子智能体组合、受控环境 backend、高码构造入口 | 另写 tool loop、绕过 Runtime 审批、包发布与 Git 同步 |

权限策略可以由 Harness 收紧，执行时必须由 Runtime/工具入口强制落实。middleware 是可信内部扩展，不是任意第三方代码沙箱；外部代码继续通过隔离 Tool/Skill 接入。

## 2. 高码复用

高码开发直接调用 Harness 的 `create_agent()`，或把版本化定义交给 Harness 解析组装；模型、工具、专业子智能体和 middleware 都走同一 Runtime。系统能力和高码能力共享安全、事件和恢复语义。

`AgentDefinition` 保存可序列化配置和工具引用，不保存 Python executor、数据库 session 或凭据。可信宿主提供工具实现与执行上下文。Package/CLI 后续复用同一协议；本轮不把安装市场、Git 发布、签名或任意代码上传列为已实现。

## 3. 生命周期契约

- 每次运行创建独立上下文与 middleware state，禁止存到共享 Runtime 实例上。
- Runtime 统一驱动 before-agent、model request/response、tool 前置校验/结果处理、after-agent；返回式变更必须被消费。
- model/tool hooks 不能修改可信身份、批准凭证或绕过请求工具范围。
- 工具名称和参数完成变更后才计算审批；审批后禁止再改写调用。工具后置 hook 不能替代执行前审批。
- 正常结束、等待审批、取消和失败都结束本次生命周期；异常不能被静默吞掉成为成功。
- 恢复绑定会话和工作区；恢复失败必须明确报错，不能偷偷开始新任务。
- 检查点记录实际状态和 middleware state；恢复重新校验定义/策略兼容性。检查点不撤销外部副作用，写操作仍需幂等键/补偿。

## 4. 实施顺序与退出条件

| 阶段 | 交付 | 验收 |
| --- | --- | --- |
| A 契约 | Framework 定义、上下文、middleware 协议；旧导入兼容 | 定义 round-trip、严格引用和重复校验，高码进入同一 Runtime |
| B 执行 | Runtime 生命周期、工具门禁、受限恢复 | hooks 顺序/异常/取消；无审批写工具不执行；跨范围恢复拒绝 |
| C 组装 | Harness 显式配置、记忆/Skill/上下文能力，复用文件/沙箱服务边界 | 配置真正生效或明确拒绝；并发运行隔离；不新增任意本机读写入口 |
| D 闭环 | 高码示例、主链回归、文档事实与进度 | 从定义构造→模型→工具→结果→恢复的自动化证据 |

生产持久队列、跨实例租约、外部写入幂等/补偿、Sandbox 强隔离继续由[生产治理](../../prd/modules/08-production-governance.md)与[平台安全](../../prd/modules/12-platform-security.md)承接，未验收不得由三层重构推导为已完成。

## 5. 当前事实与后续边界

- 已有 `AgentRuntime.run()`、`run_subagent()`、Plan Runtime、审批快照和取消；主 Plan-and-Execute 已不是纯提示词模式。
- 本轮已接通主 Agent 与受委派子智能体生命周期、类型化外层事件、请求隔离、工具策略、检查点配置指纹和高码入口；旧 Harness import 保留兼容。
- 内部 SDK schema v1 支持定义序列化，现有 API 与结果模型保持兼容；完整策略插件、Draft Spec/Package 迁移与发布仍由后续工具链规划承接。
- ContextMiddleware 已支持宿主授权的记忆/Skill 内容与长工具结果归档；这是按需内容读取和确定性卸载，不等同于模型摘要、跨会话记忆或独立文件沙箱。
- 101 项本地回归通过，包含离线高码示例、审批恢复、普通失败恢复、主子状态隔离与旧主链兼容；数据库边界使用替身验证，未执行真实 PostgreSQL 崩溃/跨实例故障演练。
- 当前文件/Skill/RPA 工具已有各自服务；优先复用，Filesystem backend 与 Sandbox backend 不能仅靠类名宣称隔离成立。
- V2 主提示词及内置子智能体最终运行 Prompt 已具备确定性 Manifest 和静态安全/预算门禁；这只证明工程可追踪和防回归，固定真实任务质量、跨模型对照与灰度阈值仍未完成。
- 默认链已先关闭模型等待期间的共享事务：主 Runtime、子智能体和直连聊天入口在规划/模型/复核/总结前采用 step-scoped transaction，真实 PostgreSQL 已验证主 Runtime 回调期间不处于 `idle in transaction`。
- Native Runtime 的固定版本依赖已进入生产安装；上游 PostgreSQL saver/工具账本由 Alembic `20260906_0060` 建表，API 进程级生命周期统一持有并校验资源，不再把 checkpointer 当作高码调用者自行拼装的临时对象。
- 三层架构不是“已完善”：默认生产链尚未迁移到原生路径；工具独立 session、前端事件续传、B2 调度容量、跨会话 Store、强隔离 Backend 和 Package/CLI 均未闭环。优先级与证据见长期对齐进度的 2026-09-06 审计。
- 实施证据归档为[三层架构验收记录（历史）](../../HISTORY.md)。

## 6. 外部参考

已建立独立固定版本的[差分环境](../../../backend/evals/upstream_alignment/README.md)：八项起始用例中旧 Runtime 五项一致、三项未支持；新增[原生高码适配](NATIVE_GRAPH_RUNTIME.md)七项一致、一项 Deep Agents backend 未支持。原生路径已完成后端依赖安装、宿主工具/身份/审批和状态历史；现有 provider、平台状态 API、真实持久性及故障验证仍为默认链切换前置条件。两条路径分别报告，不将可选路径能力算作默认链已迁移。

- [Framework / Runtime / Harness 官方分工](https://www.langchain.com/blog/agent-frameworks-runtimes-and-harnesses-oh-my)
- [LangChain](https://docs.langchain.com/oss/python/langchain/overview)
- [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview)
- [Deep Agents](https://docs.langchain.com/oss/python/deepagents/overview)

核对日期：2026-09-03。三层是职责模型，不是强制依赖三个外部库；官方术语存在交叠，应以执行语义验收。
