# Intent Decision v1：意图路由 P0 证据契约

本增量以 user request → conservative routing → observed route evidence 为边界，修复否定/限制和解释性问法误进入专业 Agent 的快路由，并收紧 Agent chat handler 的前置持久化 workflow 创建条件：仅在明确正向创建时预创建，否定/限制、疑问、引用或解释性问法不预创建；明确引用已有 workflow 仍保留原 scope。审批恢复请求不创建新 workflow。

## 接口

* POST /agents/chat，surface=workspace_agent：普通 response envelope 的 result.intentDecision；/agents/chat/stream 的终态结果同样通过 AgentChatResponse.by_alias 序列化。底层 runtime 的 structured.intentDecision 和 assistant message metadata.contextMeta.intentDecision 一致。旧 structured.routeDecision 保留；新增字段可为空，兼容旧客户端。
* /agents/registry/workspace-agents/{id}/run 是显式指定 Agent 的另一条入口，不发生上述 supervisor/specialist 路由；**不伪造** intentDecision。老版本、其他入口或缺失证据，测评按 N/A。
* schemaVersion = qianzhi.intent.v1
* initialExecutionMode 和 executionMode 区分首次决策与最终执行路径；targetAgent 是首次选中的专业 Agent（无则 null），fastPath 表示直接走专业 Agent 路径，escalatedFrom / escalationReason 仅实际提升 supervisor 后可用。
* reason 可为 explicit_constraint / conceptual_request / 既有的 single_domain_read_only 等理由。needsReview 表示 supervisor 层复核或监督要求，不等同人审批准。confidence 为老关键词启发式值，新增 confidenceKind=heuristic；非校准概率。
* constraintSignals 是规则识别器可观察到的显式限制信号（explicit_no_network、explicit_no_tools、explicit_restriction），仅作为保守路由弃权条件；**并非实际禁网、禁工具或授权结果**。保留用户原始请求不删改限制。未做语义级否定范围/双重否定理解、跨轮持久约束或完整运行时工具权限审计，不能把本切片宣称为通用意图模型或实际禁止网络。运行中的模型/业务工具仍由原有 Harness 约束。
* 不输出模型隐含思维链，不从最终文本猜测用户意图。

## 验收口径

合成正例/反例、初始及最终路由、前置创建写动作的 mock 拒绝测试、public response/message metadata 同源测试。真实的 no-network/no-tool 行为约束必须另立门禁：覆盖直接、延迟工具、子 Agent、MCP 和实际业务回执，不能以分类正确代替实际执行安全。独立规则评分与行为结果审核由明鉴分别给出。
