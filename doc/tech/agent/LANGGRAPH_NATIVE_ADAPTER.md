# LangChain / LangGraph 原生高码适配

> 2026-09-03｜状态：可选高码路径已实现并验证；平台默认 Runtime 尚未迁移。

`create_langgraph_agent()` 直接使用 LangChain `create_agent()` 与 LangGraph 编译图，避免重新实现 wrap、图状态和检查点历史。现有 `create_agent()` 继续提供平台当前行为；两者的结果及恢复协议目前不同，不能当作无缝替换。迁移目标仍是统一执行路径，先守住工具所有权、身份、审批与状态迁移边界。

## 职责和代码入口

| 层 | 当前实现 | 所有权 |
| --- | --- | --- |
| Framework | `backend/app/core/agent/framework/langchain_tools.py` | 将 AgentToolDefinition 转为 StructuredTool，隐藏调用 ID，验证最终参数及宿主权限 |
| Runtime | `backend/app/core/agent/langgraph_runtime.py` | 原生图执行、上下文绑定、审批恢复、失败任务重试、取消、模型预算、历史读取 |
| Harness | `backend/app/core/agent/harness/langgraph.py` | 从版本化定义与宿主提供的模型、工具、checkpointer、middleware 组装原生执行对象 |

后端新增 `langchain` 可选依赖组：LangChain 1.3.18、LangGraph 1.2.11。已完成完整后端 lock、安装和运行验证；版本集合核对没有升级或删除旧包。uv 同时将旧镜像制品地址规范为当前默认的 PyPI 官方地址，因此锁文件文本变更较大。Deep Agents 仍只安装在独立评测环境，未声称其完整后端依赖与能力已接入。

## 使用

仓库根目录安装：

```powershell
uv sync --frozen --project backend --extra dev --extra langchain
```

从 backend 运行[离线示例](../../../backend/examples/langgraph_harness.py)：

```powershell
.venv/Scripts/python.exe -m examples.langgraph_harness
```

高码宿主调用：

```python
from app.core.agent.harness import create_langgraph_agent

agent = create_langgraph_agent(
    definition, model=host_chat_model, tools=host_tools,
    checkpointer=host_checkpointer, revision="agent-code-v1",
    middleware=trusted_langchain_middleware,
)
result = await agent.run(messages, context=authenticated_context)
if result.status == "waiting_approval":
    # 宿主展示 result.interrupts，等待真实用户选择；不自动批准。
    result = await agent.resume(decisions_by_interrupt_id, context=authenticated_context)
history = await agent.history(context=authenticated_context)
# 模型等节点失败且没有待审批项时，宿主可显式重试：
result = await agent.retry(context=authenticated_context)
```

`model` 是宿主构造的 LangChain 模型对象；尚未自动转换现有 ModelConfig/provider。`checkpointer` 必须显式提供，示例采用 InMemorySaver。结果保留原生消息、状态与 interrupts，不伪装为旧 AgentRuntimeRunResponse。当前支持 react/function_calling；其他 execution_mode 明确拒绝。

## 权限和恢复约束

- 必须由已认证宿主传入 workspace、conversation、actor。内部 thread_id 从三者及 Agent 名称生成；调用者不能传任意 LangGraph config/Command 读取另一范围。
- 工具集合必须与定义完全一致；重复、未解析工具、自带工具的 middleware 均拒绝。仅支持类型化 input_model；schema override、允许任意 extra、声明宿主保留字段的工具需要先迁移。
- 输入 schema 不暴露注入的 call ID。身份与 session 来自请求局部 ContextVar，执行时覆盖为宿主值；模型不能指定。
- deny 优先；写工具使用现有 requires_confirmation 分类及 requires_approval 元数据。中断发生在实际工具入口、最终参数校验之后，批准绑定具体参数、调用 ID、thread 与配置指纹。
- resume 仅接受当前全部 interrupt ID 的 approve/reject 决策。审批之后 middleware 改写参数会导致指纹不匹配并拒绝执行。编辑、部分批准、自定义中断恢复尚未提供。
- checkpoint 中保存定义指纹；schema/策略或 revision 改变拒绝读取和恢复。工具实现、模型配置或 middleware 配置变化必须由宿主提升 revision。
- 基础模式在同进程相同 thread 上互斥；传入 PostgresAgentPersistence 后增加数据库 session advisory lock 和工具结果账本，并已验证真实进程竞争。基础模式串行访问宿主 AsyncSession；持久模式拒绝共享 session，平台式工具经 context.session_factory 获得每次调用独立的会话，成功调用提交、失败调用回滚，业务提交先于账本完成记录，真实崩溃窗口已验证。容量与网络分区治理尚未完成。
- 模型包装最内层执行预算校验；成功模型节点的计数进入图状态，审批恢复保留累计计数，外层重试不能在同次 invocation 绕过预算。模型失败后的尝试次数尚无独立持久账本，不代表全局成本精确记账。
- AbortSignal.wait 将取消传播至运行中的图任务。Python 任务取消不能撤销外部副作用，工具幂等仍需 B1/B2 完成。

middleware 和工具实现是可信 Python 扩展，上述措施不是任意恶意 Python 的隔离沙箱。原生返回/历史包含状态，宿主仍需按平台要求脱敏和控制暴露。

## 验证与下一步

A2 阶段快照：联合回归 **111 passed in 25.43s**：105 项原链基线、2 项真实后端环境集成、4 项差分/原生门禁。当前累计口径见[长期进度](../../progress/AGENT_LANGCHAIN_ALIGNMENT_PROGRESS.md)。门禁内部执行固定八项：旧 Runtime 五项一致、三项未支持；原生高码路径七项一致、一项 Deep Agents backend 未支持。十组原生边界检查涵盖跨范围/配置恢复拒绝、批准/拒绝、参数篡改、多审批、并发重复恢复、恢复预算、middleware 重试预算、运行中取消、工具 schema、模型失败后不重复已完成工具。全部使用确定性模型与内存 checkpointer。

后续 B1 已接入[真实 PostgreSQL 持久执行](LANGGRAPH_POSTGRES_PERSISTENCE.md)，具备检查点、工具账本、进程互斥和核对记录；已验证客户端进程退出、工具提交窗口和审批竞争。持久路径的平台工具事务契约（session_factory、提交顺序、失败回滚）也已验证；默认链仍是整次运行共享事务，其端点级缺陷已登记在[长期进度](../../progress/AGENT_LANGCHAIN_ALIGNMENT_PROGRESS.md)。下一步补既有模型/provider 与平台状态/事件 API 适配，以及数据库断连/网络分区故障，再决定默认链切换。流式事件、状态编辑/分叉、通用子图、Deep Agents backend/Store/Skills、长稳与真实任务质量仍有差距，见[长期进度](../../progress/AGENT_LANGCHAIN_ALIGNMENT_PROGRESS.md)。
