# V2 Agent 三层基础架构验收记录

> 2026-09-03｜状态：三层基础改造闭环完成；企业生产化与工具链继续按 V2 专项推进。

目标：按[技术方案](../tech/agent/AGENT_THREE_LAYER_ARCHITECTURE.md)完成契约、运行生命周期、Harness 高码复用与兼容回归闭环。已完成专项归档为验收记录，不保留平行进度台账。

| 事项 | 状态 | 证据 |
| --- | --- | --- |
| 三层职责与高码工具链解耦 | 已完成 | 技术方案、总架构、V2 总规划/高码/生产治理与框架对比已同步 |
| Framework 契约与旧入口兼容 | 已完成 | framework/contracts.py、middleware.py；旧 Harness middleware 导入转发 |
| Runtime 生命周期/工具门禁/恢复 | 已完成基础实现 | 主子独立生命周期、deny/审批、注册冲突、配置指纹、会话范围校验、工具轮次与计划检查点 |
| Harness 能力与高码示例 | 已完成基础实现 | create_agent/from_definition、AgentExecutionContext、ContextMiddleware、backend/examples/harness_agent.py |
| 自动化回归与事实文档 | 已通过 | 101 passed；覆盖受影响主链、审批/失败恢复、并发隔离、取消、模型工具越权与离线示例 |

## 验收证据

在 `backend` 使用现有 Python 3.12 虚拟环境：

```powershell
.venv/Scripts/python.exe -m pytest tests/test_agent_three_layer.py tests/test_agent_harness.py tests/test_agent_approval_resume.py tests/test_plan_runtime.py tests/test_agent_runtime_state_scope.py tests/test_agent_v1_guardrails.py tests/test_super_agent_tool_policy.py tests/test_subagent_execution_strategy.py tests/test_workspace_agent_run_service.py tests/test_agent_model_policy.py tests/test_agent_node_definition_execution.py tests/test_tool_discovery.py tests/test_workspace_agent_approval_persistence.py tests/test_workspace_agent_tool_registry.py tests/test_agent_acceptance.py tests/test_builtin_agent_catalog.py tests/test_workspace_agent_routing.py -q -p no:cacheprovider
```

结果：`101 passed in 3.24s`。模型与数据库边界使用确定性替身；离线示例运行真实 Runtime 循环与本地工具。未声称已验证真实模型质量、生产数据库崩溃恢复或跨实例 exactly-once。

静态验证：修改涉及的 Framework/Harness/Runtime/子智能体/工具安全/状态服务、测试与示例通过 Ruff；`git diff --check` 通过。未新增第三方依赖、数据库迁移或公共 API。

旧审批回归使用 `object()` 作为 session，新增模型职责查询会访问不存在的 `session.get`；测试已补独立模型策略替身，保留原审批断言，没有降低生产鉴权逻辑。

持久队列、跨实例生产恢复、市场/CLI/Git 发布和独立沙箱交付不因本表完成而自动完成；分别跟随现有生产治理与高码工具链规划。
