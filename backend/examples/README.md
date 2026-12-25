# Harness 高码开发

自研内核（零上游，Phase 1b/2/4/5 落地）的最小示例：直接运行 `python -m examples.graph_harness`，覆盖原生执行循环、工具审批挂起/恢复与状态历史；`platform_environment` 演示按运行配额装配环境后端。内核实现见 `app/core/agent/engine/`，技术路线见[内核稳定性路线](../../docs/tech/agent/AGENT_KERNEL_STABILITY_ROADMAP.md)。

从 backend 目录运行离线示例：

```powershell
.venv/Scripts/python.exe -m examples.harness_agent
```

示例只替换模型调用边界，实际运行 Harness → Framework 契约 → AgentRuntime → 工具 → 结果。无网络、凭据或数据库依赖；它不代表真实模型质量评测。

已有平台资源通过名字引用：

```python
from app.core.agent.harness import AgentExecutionContext, create_agent
from app.core.agent.harness.middleware import ContextMiddleware

agent = create_agent(
    name="workspace-assistant",
    tool_refs=["file", "skill"],  # 引用平台专业子智能体，保持领域工具所有权
    middleware=[ContextMiddleware(
        memory="用中文回答，交付时说明产物和来源。",
        skills={"report-guide": "宿主已经鉴权并读取的报告编写规范"},
    )],
)

# 以下对象由已认证的宿主服务提供，不接受模型或包内自定义身份。
context = AgentExecutionContext(
    workspace_id=workspace_id,
    conversation_id=conversation_id,
    actor_user_id=actor_user_id,
    session=session,
    model_config=model_config,
    progress_callback=progress_callback,
    abort_signal=abort_signal,
)
result = await agent.run([{"role": "user", "content": "整理工作区报告"}], context=context)
```

写操作返回 `waiting_approval` 时，由宿主展示真实审批请求，确认后传原 `approval_state_id` 和对应 `approved_tool_call_keys` 恢复，禁止自动批准。普通失败恢复沿用 `resume_state_id=conversation_id`；定义、middleware 配置或工具 schema 改变后必须显式创建新运行。

`permissions=[{"tool": "工具名", "effect": "deny"}]` 禁止执行；`require_approval` 收紧审批。`interrupt_on` 也只能收紧。工具可见性不是权限校验。

middleware 必须是可信、无共享运行状态的扩展，恢复相关配置提供稳定 `configuration_key`。外部代码仅通过现有受控 Tool/Skill 接入；传递任意 `skills`/`memory` 文件路径和自定义 `state_schema` 会明确报错。

完整范围与限制见[Harness 技术实现](../../docs/tech/agent/AGENT_HARNESS_ARCHITECTURE.md)。
