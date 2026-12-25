# Agent Harness 实现与高码复用

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档版本 2.1｜适用版本：历史 V2（V3 待专项复核）｜状态：专项实现说明｜更新时间：2026-09-07｜上级入口：[Agent 总体架构](AGENT_ARCHITECTURE.md)

本文只负责 Harness 的能力组装、高码入口和上下文实现，不重复定义 Agent Core、Profile 总模型或产品范围。

三层职责以[三层架构与实施方案](AGENT_THREE_LAYER_ARCHITECTURE.md)为准；[高码工具链规划](../../prd/modules/09-agent-code-development.md)维护 Package/CLI/Git/发布范围。

新增 `create_native_agent()` 可选高码入口，直接复用原生 LangChain/LangGraph；其结果、检查点和恢复协议见[原生适配](NATIVE_GRAPH_RUNTIME.md)。下文 `create_agent()` 的当前实现描述仍指既有平台 Runtime，不将两条路径的能力混为一体。

## 1. 定位

Harness 是 Framework 之上的 Agent 能力组装层，复用 Runtime 执行。它服务正式 Agent 能力与高码开发，不限于 Mock 场景，也不另写执行循环。

| 层 | 当前代码 | 职责 |
| --- | --- | --- |
| Framework | `framework/contracts.py`、`framework/middleware.py`、现有工具/子智能体定义 | AgentDefinition、可信执行上下文、生命周期事件、结果兼容协议、扩展协议 |
| Runtime | `runtime.py`、`subagent.py`、`framework/lifecycle.py`、状态服务 | 执行驱动、请求隔离、审批、取消、检查点、恢复 |
| Harness | `harness/create_agent.py`、`middleware/context.py`、`backends/` | 定义解析、能力组合、上下文策略、环境适配 |

`runtime.py` 暂时承载基础 loop 与策略执行，逻辑边界先于物理目录搬迁。Framework 结果协议复用 `AgentRuntimeRunResponse`，不建立第二种返回格式。

## 2. 高码入口

- `create_agent()`：组装可信工具实现、已注册 `tool_refs`、一级子智能体、middleware 和审批约束。
- `create_agent_from_definition()`：将内部 SDK schema v1 的 `AgentDefinition` 与宿主提供的工具实现组装为同一 `HarnessAgent`。
- `HarnessAgent.run(context=AgentExecutionContext(...))`：接收宿主已认证的工作区、会话、执行用户、数据库、模型、事件回调和取消信号。
- `approval_state_id`、`approved_tool_call_keys`、拒绝建议与 `resume_state_id` 传给现有 Runtime。历史 `resume_state_id` 参数实际表示 conversation ID，必须与当前会话一致。

不声明工具的 Harness 不继承全部系统工具或子智能体。新增工具禁止覆盖已注册名字；无效引用和不支持的配置明确失败。

## 3. 生命周期与安全

Runtime 驱动 before-agent、model request/response、tool before/after、after-agent。每次运行以 ContextVar 保存独立状态；子智能体继承策略并建立独立运行状态和父子事件关联。

- before-agent 返回的消息被消费；model request 可调整上下文、收窄工具，不能增加或改写授权工具 schema。
- model response 可调整文本，工具调用与 token 核算仍由 Runtime 持有。
- tool before 得到调用副本，可拒绝，不能在审批后改参数；tool after 可调整摘要，不能伪造执行成功或审批结果。
- after-agent 按逆序执行，终态由 Runtime 确定；主 Agent 可消费返回内容，清理失败不覆盖原异常。

长期对齐 A1 增量：规划与最终汇总模型调用也接入 model request/response；单个 after-agent 失败不会阻止其他清理器执行，清理失败时生命周期终态不报告成功。子智能体同样消费 after-agent 的内容变更。上游节点状态更新/跳转等仍未完整对齐，见[实施程度](../../progress/AGENT_UPSTREAM_ALIGNMENT_PROGRESS.md)。
- middleware 是可信、无共享运行状态的内部 Python 扩展。第三方代码不能通过 middleware 绕过平台沙箱要求。
- `permissions` 支持 `deny` / `require_approval`；旧 `mode: interrupt` 转换为强制审批。`interrupt_on` 只能收紧审批，不能解除工具原有约束。

模型侧隐藏工具只改变可见性，不代替授权；真正禁止执行必须使用权限策略与平台工具范围。可信 middleware 需要将影响恢复的配置编码到 `configuration_key`，且不能在实例属性保存单次运行状态。

Mock POST/PUT/PATCH/DELETE 路由自动携带 `requires_approval`；恢复或执行子智能体时不重置 Mock backend。Mock 的 URL 仍仅接受受信内部配置，不能将其描述为任意用户 URL 的生产 HTTP backend。

## 4. 上下文能力

`ContextMiddleware(memory=..., skills={名称: 内容}, max_tool_chars=...)` 消费宿主已鉴权的内容：记忆进入上下文，Skills 按名称渐进读取，长工具观察归档到运行 state.extra 并通过 `read_agent_context` 分页读取。保留原始 tool_call_id 和完整归档，不伪造被省略字段。

该机制是确定性长工具结果卸载，不宣称已经实现模型摘要或总 token 预算治理。存储跟随运行快照，不是跨会话长期记忆服务。

`skills=[路径]`、`memory=[路径]` 和自定义 `state_schema` 明确拒绝，不再静默接受无效配置。独立 Workspace/Filesystem/Sandbox backend 前两批已落地：`harness/backends/platform.py` 的 `PlatformEnvironmentBackend` 以 reuse-only 方式统一注册文件工具、出站防护联网工具与既有代码沙箱，按运行强制操作/字节/次数配额，缺工具或禁用沙箱时构造拒绝；`run_code` 网络策略只能相对平台默认收紧，超限结果对象整体丢弃并保留有界 preview；真实沙箱集成门禁（双语言执行、超时、配额、不可达）以 `QIANZHI_RUN_INTEGRATION_TESTS=1` 运行，高码示例见 `examples/platform_environment.py`（原生 Harness 路径；legacy 注入同名包装工具会被防替换冲突拒绝）。Runtime 层配额（`AGENT_ENVIRONMENT_QUOTA_*`）在副作用前检查并预留，legacy 与原生链（含子智能体）平台自有工具统一受治理；每轮消耗经 `structured.environmentQuota` 响应字段与原生终态事件的持久白名单 `environment` 字段可观测（仅计数与整数上限）。隔离实证门禁（`QIANZHI_RUN_INTEGRATION_TESTS=1`）已验证：per-request 网络收紧被沙箱在 syscall 层强制、沙箱凭据不泄漏进代码环境、代码视角文件系统被掩蔽（容器路径与挂载均不可见）；已知边界是掩蔽文件系统无 CA 存储，对外 HTTPS 证书校验失败。任意本机路径仍明确拒绝；跨会话记忆与多供应商适配矩阵仍待实现。

## 5. 恢复边界

已完成工具轮次和计划状态转移沿用 `agent_runtime_state_service` 保存。快照包含生命周期版本、配置指纹和 state.extra；审批重放原始调用，普通恢复还原工具结果与计划状态。缺失/不兼容快照明确失败，不自动开始新任务。

事务由宿主提交。当前不承诺独立事务持久化、进程崩溃后的 exactly-once、跨实例租约或外部副作用回滚；这些属于[生产治理](../../prd/modules/08-production-governance.md)。工具副作用与数据库提交之间仍需业务幂等/补偿。

## 6. 场景与验收

旧场景 loader/runner 保留兼容入口。外汇写场景现在需有效数据库会话与显式审批，不得为通过演示绕过门禁。当前 `run_eval` 尚不是独立质量评分系统。

- 示例：`backend/examples/harness_agent.py`。
- 回归：`backend/tests/test_agent_three_layer.py`、`test_agent_harness.py`、`test_agent_approval_resume.py`。
- 实施证据：[三层架构验收记录（历史）](../../HISTORY.md)。
