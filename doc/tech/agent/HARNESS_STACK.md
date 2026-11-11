# Harness 装配与钩子协议

> 文档版本 2.0｜适用版本：V2｜状态：装配点与三个钩子层已落地（模型摘要式压缩待做）｜更新时间：2026-11-11｜上级入口：[Agent 模块文档索引](README.md)

本文件是 Harness 层**唯一**的装配与钩子规范。业务能力（上下文预算、悬空调用修复、将来的压缩与记忆）按这里的协议写一次，就能挂进执行链路。

## 1. 为什么需要这一层

对标 deepagents / Claude Code 一档产品后得到的结论与直觉相反：我们缺的不是中间件数量，是**一个可组合的装配点**。

改造前的实测事实：

- 栈在调用点手写：生产在 `services/workspace_agent/native_runtime_service.py`，RSI 实验在 `services/harness_experiment_executor.py`，两处内容与顺序都不同；
- `ContextMiddleware`（上下文预算）、`PatchToolCallsMiddleware`（悬空调用）、`FilesystemMiddleware`（文件系统）三个文件都在，全仓**无一处实例化**；
- 同一个概念存在两套基类（`framework.middleware.AgentMiddleware` 字典式 / `engine.hooks.GraphMiddleware` 图内），能力只能长在其中一边；
- `FilesystemMiddleware` 是个 15 行空壳，Native 链路的文件能力其实由宿主工具提供——它已删除，留着只会让评审误判覆盖率。

## 2. 装配点

`app/core/agent/harness/stack.py::build_harness_stack()` 是**唯一**拼栈入口。调用方只声明「要哪些能力」，顺序由 `LAYER_ORDER` 决定：

| 层 | 职责 | 当前实现 |
| :--- | :--- | :--- |
| `repair` | 修复悬空的工具调用（有 `tool_calls` 无结果） | `PatchToolCallsMiddleware` |
| `structure` | 决定模型这一轮看得见哪些工具 | `RequiredPlanMiddleware`、`DeferredToolMiddleware` |
| `context` | 决定模型看到多少内容（静态记忆、超大结果截断） | `ContextMiddleware` |
| `summarization` | 上下文压缩（超窗口预算时压早期轮次） | `SummarizationMiddleware` |
| `memory` | 长期记忆写回 | 未实现，位置已留 |

顺序不是风格问题，每条相邻关系都有原因：

- **`repair` 最前**：后续每层都假设工具调用与结果成对——上下文层按工具消息做截断，压缩层按工具配对做摘要。历史本身不合法时，先修好再谈别的。
- **`structure` 在 `context` 之前**：上下文层要判断某条结果值不值得留，得先知道这一轮允许调什么。
- **`summarization` 在 `context` 之后**：先靠截断把体积压下去，压完仍然超预算才裁历史——顺序反了会把本该保留的近期内容先裁掉。
- **`memory` 最后**：它要读这一轮所有层处理完的最终形态。

未登记的层名直接抛 `ValueError`，不排到末尾——能力放错层可能几周后才以「偶尔缓存失效」的形式暴露，那时已经很难回溯到装配顺序。

## 3. 钩子协议

定义在 `app/core/agent/engine/hooks.py`，**零上游依赖**，Phase 3 换掉执行循环后仍然有效。

```python
call = ModelCall(messages=(...报文视图...), tools=(...))
patch = hook.before_model(call)   # -> HookPatch | None
```

三个设计决定，都来自踩过的坑：

**① 钩子看报文视图，不看消息对象。** 前缀缓存按连续字节匹配，「该不该卸载这条结果」必须在即将发出的字节上判断。视图由 `engine.wire.messages_to_openai` 生成，与消息列表严格一一对应，适配层会断言长度相等。

**② 钩子不改消息，只提交补丁。** `HookPatch` 有三种操作，全部按**原始下标**寻址：

| 字段 | 语义 |
| :--- | :--- |
| `drop` | 丢弃这些下标的消（压缩用） |
| `contents` | 把该下标的 `content` 换成新字符串，其余字段（含 `tool_call_id`）原样保留 |
| `inserts` | 在原始下标之前插入一条消息；`len(messages)` 表示追加到末尾 |

早期实现让钩子重建整个消息列表，一重建就把 `usage_metadata` 丢干净，缓存命中率随之归零。现在补丁作用在原始对象上（`model_copy`），计费元数据、`tool_call_id`、消息 id 一个都不丢。

**③ 补丁越界即报错。** 下标错位在上下文压缩里是灾难性的（会把工具结果配到另一个 `tool_call_id` 上），宁可抛异常也不猜。

插入角色有白名单：`system` / `user` / `tool`，其中 `tool` 必须带非空 `tool_call_id`。补一条缺失的工具结果是合法修复，凭空造 `assistant` 消息是伪造模型行为，禁止。

## 4. 适配层

`app/core/agent/harness/graph_hooks.py::HookMiddleware` 把规范钩子挂进图内中间件栈，是协议与上游之间**唯一**的桥。多个钩子按传入顺序执行，后一个看到的是前一个改完之后重新投影的视图——补丁下标永远相对于当前消息列表，两层补丁不会互相错位。

换执行循环时删掉这一个文件即可，业务能力零改动。

## 5. 已落地的两层

### `PatchToolCallsMiddleware`（repair）

有 `tool_calls` 却没有对应结果时，补一条「这次调用没有产出」的工具结果。内容刻意写成「没跑完」而不是编一个空结果：模型必须知道调用没发生，否则会把「空」当成事实继续推理，这比 provider 400 更难查。

修复只作用在本次请求上，图状态一字不改。两条原因：审计要看到真实的「这次调用没跑完」；改写状态会让同一 thread 的历史每轮变化，前缀缓存反复失效。

**诚实的价值定位**：在 Native 链路上，「中途死亡」的线程已由 `GraphRuntime._clear_dead_execution` 清空（见 `tests/test_native_dead_execution_autorecover.py`），等待审批的线程又会被 `run()` 拒绝，所以这条路径今天是**兜底而非主修复**。它的意义是把「工具调用必须成对」从一条隐含依赖变成可断言的不变量，并覆盖清理路径覆盖不到的边角（外部导入历史、恢复语义演进）。历史合法时它返回 `None`，零成本。

### `ContextMiddleware`（context）

两件事，都在报文字节上：

1. **静态记忆注入**：`memory` / `skills` 排在系统消息之后，逐字节不变，属于缓存前缀的一部分；
2. **超大工具结果截断**：超过 `AGENT_HARNESS_TOOL_RESULT_MAX_CHARS`（默认 8000，0 表示关闭）就留头留尾、中间标注省略量，并提示用更窄的参数重新调用该工具。

**为什么不再做「卸载到文件 + 分页回读」**：早期版本把超大结果存进运行期工件表、正文换成指针，再提供一个 `read_agent_context` 分页回读工具。这条路有三处成本——工件表要么进 checkpoint（历史每轮变化，缓存反复失效），要么活不过中断恢复；回读工具必须进 `AgentDefinition.tools`，等于给每个智能体永久加一个工具，而工具定义位于前缀最前端；**每个工具本来就自带窄化参数**（`maxChars` 等，默认 12000–20000 可调），再叠一层分页是把同一件事做第二遍。所以只保留确定性截断：纯函数，同一份输入永远同一份字节。

图状态保留完整工具结果——审计看真实产出，被压缩的只是发给模型的那一份（`tests/test_harness_stack.py` 对这一点有断言）。

### `SummarizationMiddleware`（summarization）

估算输入 token 超过预算时，把中段历史换成一份**确定性摘录**（带工具名 + 每条被裁消息的
前 160 字），并明确告诉模型「需要完整数据就用相同或更窄的参数重新调用工具」。

**为什么先做抽取式而不是模型摘要式**：摘要要额外调一次模型——要计入预算、要处理它自己
失败、还要保证摘要不引入幻觉事实。在证明它确实更好之前就上，等于把一个未验证的质量假设
变成链路里多一个失败点。抽取式是纯函数（同一份历史永远同一份字节，缓存稳定）、零成本、
可解释。模型摘要作为下一步增强，用 RSI 成对盲评与这一版对比，证明有效再替换。

预算来自模型配置而不是写死：`(context_window - max_tokens) × AGENT_HARNESS_COMPACTION_RATIO`
（默认 0.8，0 关闭）。不同 provider 的窗口差一个数量级，写死会让小窗口模型在触发之前就被
顶回来；配置缺失时该层自动关闭——宁可不压，也不按错误预算误裁历史。

边界规则有三条，每条都对应一种真实故障：

| 规则 | 不这么做会怎样 |
| :--- | :--- |
| 起点落在工具结果上时向后跳过 | 结果被裁掉、调用还留着 → 悬空调用，provider 400 |
| 终点落在工具结果前时向后吞掉整段 | 尾部以一个没有调用方的结果开头 → provider 400 |
| 窗口终点硬性截在「最近一次工具调用」之前 | 历史仍然合法，但模型看不到自己刚做过什么，把同一个调用原样重发 → **无限重试直到步数预算耗尽**（离线端到端实测踩到过） |

第三条是这一层最反直觉的地方：合法性检查能过，`keep_tail` 也不会报错，但模型的行为会退化。
所以 `keep_tail` 只是下限，真正的硬边界是最后一次工具调用轮次。

## 6. 尚未落地

| 能力 | 状态 | 说明 |
| :--- | :--- | :--- |
| 模型摘要式压缩 | 未做 | 在抽取式基础上加一次摘要调用。要先解决它的计量与失败降级，再用 RSI 证明优于当前实现 |
| 长期记忆写回 | 未做 | 需要先定记忆文件的存放与授权边界 |
| 文件系统层 | 不做 | Native 链路的文件能力由宿主工具提供，再加一层属重复 |

## 7. 如何新增一层

1. 在 `LAYER_ORDER` 里登记层名，并写清它与相邻层的原因；
2. 实现一个带 `name` / `harness_layer` / `before_model(call) -> HookPatch | None` 的类；
3. `before_model` 必须是**纯函数**：同一份输入永远返回同一份补丁，不许读时钟、随机数或数据库；
4. 把它加进 `build_harness_stack(hooks=...)` 的调用点——只有一处需要改。

## 8. 验证深度

- 全量后端 **1244 passed / 14 skipped**（装配改造前 1215）；
- `tests/test_harness_stack.py`（14 项）：补丁语义与越界、角色白名单、层顺序、未知层拒绝、钩子串联、悬空调用补齐与幂等、`usage_metadata` 不丢、超大结果的端到端截断、压缩在真实图里触发且工具配对完整；
- `tests/test_harness_compaction.py`（14 项）：token 估算口径、预算推导、触发与关闭、头尾保留、三条边界规则、摘录内容与上限、确定性；
- 装配顺序由 `tests/test_workspace_agent_native_backend.py` 对生产调用点断言；
- **未跑真实模型**：截断比例（头 70% / 尾 30%）与提示文案的有效性需要真实任务验证，当前只有单元与离线端到端覆盖。

## 9. 变更影响提示

装配栈变化会改变 checkpoint 绑定，生产 `revision` 已由 `workspace-supervisor-native-v3` 升到 `-v4`：**升级前建立的会话线程会在校验时被判为配置不一致**，需要新开会话。这是刻意的——让旧栈跑出的历史在新栈下静默继续，比直接报错更危险。
