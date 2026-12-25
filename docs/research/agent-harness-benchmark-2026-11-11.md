# Agent Harness 对标调研：deepagents / Claude Code 那一档到底强在哪

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档版本 v2.0｜适用版本：历史 V2（V3 待专项复核）｜状态：调研完成；P0/P1/P2 均已实施（P1 为抽取式，模型摘要待验证）｜更新时间：2026-11-11｜上级入口：[Agent 模块文档索引](../tech/agent/README.md)

## 1. 结论先说

调研了 deepagents、Claude Code、Pi、OpenClaw、Letta、Manus 的公开实现与复盘（来源见 §7），得到一个与直觉相反的结论：

**我们缺的不是中间件数量，而是一个所有能力都必须经过的可组合装配点。**

实测本仓：`ContextMiddleware`（工具结果卸载 + 分页回读）、`PatchToolCallsMiddleware`（悬空工具调用修复）、`FilesystemMiddleware` 三个文件都在，代码质量也不差，但 **`app/` 下没有任何一处实例化它们**（`grep` 全仓只有 `create_agent.py` 里一句"请改用 ContextMiddleware"的报错文案）。它们从未上线过。

对照 deepagents：它的全部力量来自 `create_deep_agent()` 这**一个入口** + 一个**固定顺序**的中间件栈（Filesystem → SubAgent → Summarization → PatchToolCalls → 用户中间件 → Skills → Prompt Caching → Memory → HITL）。顺序不是审美，是正确性：缓存中间件必须排在最后才能让缓存前缀等于真正发出去的字节；Memory 排在缓存之后，才能避免记忆更新击穿缓存。

我们的装配散在 `native_runtime_service.run_native_workspace_agent` 一个函数里，手工拼 `RequiredPlanMiddleware + DeferredToolMiddleware`。结果是：写好的能力挂不上去，挂上去的没法复用，更没法在 RSI 里被单独度量。

这与 [RSI 执行器走 Legacy](../prd/modules/16-agent-harness-self-improvement.md) 是同一个病根：**同一个概念有两套基类**（`framework.middleware.AgentMiddleware` 字典式钩子 vs `hooks.GraphMiddleware` 图内钩子），能力只能长在其中一边。

## 2. 行业已经收敛的六条做法

这些不是某家的品味，是六份独立实现撞出来的同一组答案（Arize 对 Pi / OpenClaw / Claude Code / Letta 的横评里逐条对上了）：

| # | 做法 | 具体口径 | 为什么必须这样 |
| :--- | :--- | :--- | :--- |
| 1 | **超大工具结果卸载到文件** | 超过阈值只留头尾预览 + 指针，全文可回读 | 一次 API 返回几千行就能吃掉半窗；卸载比截断安全，因为原始材料还在 |
| 2 | **文件读取硬上限 + offset/limit 分页** | 六份实现**全部**这么做 | 分页让模型自己决定读多少，比一次性塞满更省并且更准 |
| 3 | **子代理独立上下文窗口** | 只回传结论，不回传探索过程 | 这就是 "deep" 的来源：研究、debug 这类脏活不污染主线 |
| 4 | **LLM 压缩（compaction）由 token 阈值触发** | 常见在**容量 ~80%** 触发，不要更低 | 太低浪费 token，太高来不及；触发前先让模型写状态摘要再裁剪 |
| 5 | **静态前缀必须在动态内容之前** | 系统提示、工具定义、技能文档在前；任务 ID、用户输入、时间戳在后 | 前缀缓存按连续字节匹配，顺序一乱缓存全废（官方给的数量级是缓存命中约为原价 10%） |
| 6 | **失败动作保留在上下文里** | Manus 明确保留自己的错误 | 删掉错误，模型会原样重犯；这是"成功静默、失败大声"的另一面 |

两条补充，同样是共识但容易被忽略：

* **悬空工具调用要修复**：中断或参数畸形后，历史里会留下没有结果的 `tool_call`，下一次请求直接被 provider 拒。deepagents 用 `PatchToolCallsMiddleware` 专门兜这个。
* **规则三条才升级为默认**（LangChain 的 "rule of three"）：某类问题被三拨人用三种方式各解一遍，才值得做成内置。这条对我们有直接约束——见 §6。

## 3. 我们的现状（实测，非推断）

| 能力 | 我们有什么 | 是否在产线生效 |
| :--- | :--- | :--- |
| 工具结果卸载 + 分页回读 | `ContextMiddleware`（`max_tool_chars` + `read_agent_context` 带 offset/limit） | ❌ 无一处实例化 |
| 悬空工具调用修复 | `PatchToolCallsMiddleware` | ❌ 无一处实例化 |
| 虚拟文件系统 | `FilesystemMiddleware`（15 行）+ mock/platform backend | ❌ Native 未挂 |
| 子代理上下文隔离 | `framework/native_subagents.py`，每子代理独立 thread + 独立 checkpointer 作用域 | ✅ 且在这一点上比对标更严（有审批聚合与预算降级） |
| 步数预算 + 停滞检测 | `harness/budget.py`（分档、软限 80%、同参重复/周期振荡） | ✅ 对标普遍**没有**这一层 |
| 缓存命中可观测 | `usage.py` 单点归约 + run 完成事件上报 | ✅ 对标普遍只依赖 provider 账单 |
| 审批挂起/恢复 | `request_approval` + `approval_key` 绑定具体调用 | ✅ 强于对标（绑定到调用指纹，重放后失效） |
| **上下文压缩（compaction）** | **无** | ❌ 真缺 |
| **长期记忆文件化** | 无（`ContextMiddleware.memory` 是注入字符串，非可写文件） | ❌ 真缺 |
| **中间件顺序契约** | 靠注释与人工纪律（"软限只追加末尾"） | ⚠️ 无强制 |

**净结论**：对标里最贵的六条，我们**四条写好了却没接线**，一条是真缺，一条只有弱约束。这比"从零补课"乐观得多——不需要重写，需要接线 + 一个装配点。

## 4. 三条改进，按 ROI 排序

### P0：统一钩子协议，把装配点收敛成一个 —— ✅ 2026-11-11 完成

现在两套基类并存，是"写好的能力挂不上去"的直接原因。做法：

1. 把 `framework/middleware.AgentMiddleware`（字典式）与 `hooks.GraphMiddleware`（图内）合并为**一套**钩子协议，至少让同一个对象能同时提供给两条链路；
2. 新增单一入口（暂名 `build_harness_stack()`），把中间件顺序写成显式契约而不是散落在调用处；
3. 顺序按 §2 的结论固定：`Filesystem → SubAgent → Summarization → PatchToolCalls → 宿主中间件 → 缓存保护 → 记忆`。

**为什么最先做**：后面每一条改进都要挂在这个栈上；不先统一，做完还是挂不上去。而且它是去 LangGraph 的 Phase 3（自研循环）的前置——钩子协议不定，循环的插入点就定不下来。

**实施结论（与本节原设想有三处不同，都以实现为准）**

- 协议落在 `engine/hooks.py`，形态是**报文视图 + 补丁**（`ModelCall` / `HookPatch`），不是"合并两套基类"。合并基类会让两条链路互相迁就；而钩子真正需要判断的是"即将发出的字节"，视图正好是那个东西，且零上游依赖，Phase 3 之后仍然有效。
- **顺序改了**：`repair`（悬空调用）必须最先，不能排在 Summarization 之后。原因是压缩要按工具配对做摘要——历史本身不合法时，先修好再谈压缩。`Filesystem` 层直接删除（空壳且与宿主工具重复），未实现的两层（压缩、记忆）位置先留出来。
- `ContextMiddleware` 的"卸载到文件 + 分页回读"改成**确定性截断**：工件表要么进 checkpoint（历史每轮变化，缓存反复失效）要么活不过中断恢复；回读工具还要永久占据工具定义的前缀位置。而每个工具本就有 `maxChars` 窄化参数，再叠一层是把同一件事做两遍。

详见 [Harness 装配与钩子协议](../../tech/agent/HARNESS_STACK.md)。

### P1：补 compaction（唯一真缺的核心能力） —— ✅ 2026-11-11 完成（抽取式，模型摘要留作下一步）

按 §2 第 4 条的通用口径实现：token 估算 → 到 80% 阈值 → 先让模型写状态摘要 → 裁掉早期轮次但**保留原始材料指针** → 压缩后校验工具调用/结果边界完整（不能让半边 `tool_call` 被裁掉）。

**实施结论**：第一版做的是**抽取式**压缩而不是模型摘要——摘要要额外调一次模型（计量、失败降级、幻觉事实三个问题都得先解），在 RSI 证明它更好之前不宜进链路。当前实现：确定性 token 估算 → 超预算 → 中段换成带工具名的摘录 + 「怎么把数据拿回来」的说明。三个边界规则都有测试，其中「当前工具轮次不能裁」是离线端到端实测踩出来的：裁掉后历史仍然合法，但模型会原样重发同一个调用，退化成无限重试直到预算耗尽。详见 [Harness 装配与钩子协议](../../tech/agent/HARNESS_STACK.md)。

注意红线：**压缩不得发生在缓存前缀内部**。压缩必然改动消息序列，正确做法是压缩后接受一次缓存重建，而不是为了省钱把压缩做成"在中间挖洞"——挖洞会让前缀从挖洞处开始全部失效，比整体重建更贵。

### P2：接线已有的卸载与修复 —— ✅ 2026-11-11 完成（形态已调整）

`ContextMiddleware` 与 `PatchToolCallsMiddleware` 已重写为规范钩子并挂进新栈，生产与 RSI 实验共用同一装配点。截断上限由 `AGENT_HARNESS_TOOL_RESULT_MAX_CHARS` 控制（默认 8000，0 关闭）。原计划的"分页回读"未采用，理由见 P0 实施结论第三条。

## 5. 与去 LangGraph 的顺序关系

```
统一钩子协议（P0）
      │  ← 必须先行：循环的插入点由它定义
      ▼
Phase 3 自研执行循环 ✅ 2026-11-11 ──> Phase 2 自有 checkpoint ──> Phase 1b 消息类 ──> Phase 4 挂起恢复 ──> Phase 5 摘依赖
      │
      └──> compaction(P1) / 接线(P2) 可并行，但都挂在新栈上
```

如果先做 P1/P2 再做 P0，等于在旧装配点上加东西，之后还得搬一次。**顺序不能颠倒。**

一条实做后修正的认知：Phase 3 并没有像原计划那样把「消息类型 + 模型基类」一起收掉。消息类被上游 checkpointer 的 msgpack 类型白名单锁着，先换等于同时接管序列化。所以 Phase 3 只收回了循环的**控制流**（模型调用、工具派发、钩子顺序、状态回写），调度与持久化仍借上游；消息类改挂到 Phase 2 之后。详见 [解耦文档 §4](../tech/agent/LANGGRAPH_DECOUPLING.md)。

## 6. 明确不做的事

* **不自研沙箱/虚拟机**。对标里 sandbox 是独立基础设施（Modal/Daytona/Runloop），我们当前没有"模型生成代码并执行"的产品场景，接进来是纯成本。
* **不为对齐而对齐中间件数量**。rule of three 反过来用：没有第三例真实需求的模式，不进内核。`FilesystemMiddleware` 现在 15 行空壳，正是"为对齐而建"的产物——要么按真实需求长出来，要么删掉，不要留着当装饰。
* **不把 compaction 做成默认开启**。先做成可开关、可度量；用 RSI 的成对盲评证明它在我们的任务集上确实提升，再默认开启。这是本项目与对标产品最该有的区别：**别人的默认值不是我们的证据**。

## 7. 来源

| 来源 | 用途 |
| :--- | :--- |
| [Context Engineering: How Deep Agents Remember](https://www.langchain.com/blog/context-engineering-deep-agents-remember)（LangChain 官方） | 五种上下文技术、context rot、卸载与摘要口径 |
| [Customize Deep Agents](https://docs.langchain.com/oss/python/deepagents/customization)（官方文档） | 中间件栈的**完整顺序**及每层职责、缓存中间件位置 |
| [How Middleware Lets You Customize Your Agent Harness](https://www.langchain.com/blog/how-middleware-lets-you-customize-your-agent-harness)（LangChain 官方） | 钩子点位（before_agent / wrap_model_call / wrap_tool_call / after_agent） |
| [Context management in agent harnesses](https://arize.com/blog/context-management-in-agent-harnesses)（Arize 横评 Pi / OpenClaw / Claude Code / Letta） | 六份实现的收敛证据与具体阈值 |
| [What Is an AI Agent Harness? 2026 Guide](https://www.taskade.com/blog/agent-harness-explained)（Taskade） | sandbox / gateway 分工、rule of three、失败留痕 |
| [DeepAgents 综述](https://buildrlabs.ai/tool-guide/deepagents) / [评测](https://clawaws.com/blog/deepagents-review) | BackendProtocol、子代理、AGENTS.md 记忆 |
| [Productionizing LLM Agent Harness](https://www.besthub.dev/articles/productionizing-llm-agent-harness-architecture-backend-design-and-optimization-56ca81bd623e) | 静态/动态前缀顺序、压缩阈值 80%、多级缓存 |

> 口径说明：以上为 2026-11-11 检索所得。对标产品的迭代很快，具体阈值（如 80%）应视为**量级参考**，不是可以照抄的常数——我们的任务形状不同，最终值要靠 RSI 在自己的任务集上标定。
