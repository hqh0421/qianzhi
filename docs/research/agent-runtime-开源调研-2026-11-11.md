# Agent Runtime 开源调研与千智 v2 融合方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档版本 v2.0｜适用版本：历史 V2（V3 待专项复核）｜状态：调研完成，一期已落地（步数预算 + 缓存度量）｜更新时间：2026-11-11｜上级入口：[V2 产品规划](../prd/modules/README.md)

## 0. 需求锚定

用户提出的三件事，先转成可对照的能力清单：

| 编号 | 诉求原文 | 能力清单 | 不要什么 |
| :--- | :--- | :--- | :--- |
| N1 | 保留一套 native，legacy 不要了 | 单一运行时、可回退路径、无两套语义 | 不要求一次删干净，但不得留两套活链路 |
| N2 | 把步数规划加在 native | 预算分档、软限收敛、停滞早停、未完成可续 | 不要一刀切的全局常数 |
| N3 | runtime 要全世界最先进，稳定与性能 | 生产级稳定性原语、可度量、可回退 | 不追新不稳的 developer preview |
| N4 | dsh 说能最大化模型缓存，把先进技术融进来 | 前缀缓存命中率最大化、可观测 | 不为缓存牺牲正确性 |

关键约束（决定了候选筛选，不可妥协）：

- 技术栈是 **Python 3.12 + LangGraph 1.2.11**，已有 checkpoint、interrupt、持久化租约、执行账本。换语言栈等于重做，不进入候选。
- 平台已有 RSI 自我改进闭环（模块 16），实验对比要求「基线/候选在同一执行器上跑」，运行时语义必须唯一。
- 生产可靠性优先级高于框架新颖度。

## 1. 候选与筛选

| 候选 | 定位 | 语言/栈 | 活跃度 | 许可证 | 结论 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **DeepSeek Harness (dsh)** | 开源 agent runtime，一切皆插件（Cordis 元框架） | TypeScript / Node only | 2026-08-13 预览，48h 破 10 万 star | MIT | **仅借鉴设计**：无 Python SDK，官方明示「THERE WILL BE COMPATIBILITY-BREAKING CHANGES」（rc.7→rc.8 两天 536 commits），不能作生产底座 |
| **dsh-superagent-prototype** | Router/Worker 双层调度原型 | TypeScript | 2026-10-31，单次提交约 3.7 万行 | MIT | **仅借鉴设计**：研究原型，官方声明「与内部版本与设计文章均不完全一致」 |
| **LangGraph** | 图执行 + checkpoint + interrupt | Python | 已在用（1.2.11） | MIT | **整库沿用**：我们的 Native 就是它，收敛方向是把它用对，不是替换 |
| **OpenAI Agents SDK** | Runner 自有循环，`max_turns` 默认 10 | Python | 活跃 | MIT | **借鉴预算语义**：turn = 一次模型调用 + 其触发的工具 |
| **Claude Agent SDK** | `maxTurns`（只计工具轮次）+ `maxBudgetUsd` | Python/TS | 活跃 | 商业 | **借鉴双闸设计**：轮次与金额两本账 |
| **AutoGen** | 终止条件是一等公民，可 `&`/`|` 组合 | Python | 活跃 | MIT | **借鉴条件模型**：多个独立谓词，每轮评估，任一命中即停 |

**为什么没有第二家可替代 dsh 的参照**：论「把前缀缓存做成架构级卖点」并公开给出实测命中率（99%）的，目前只有 dsh 一家把这件事讲透。所以它的价值集中在**工程约束清单**，不在代码。

## 2. 模块级收割

### 2.1 dsh 值得抄的（架构级，非代码级）

| 模块 | 它做对了什么 | 我们对齐方式 |
| :--- | :--- | :--- |
| **Trajectory 只增不改** | 模型看到的一切按顺序写入只增事件日志，前缀天然不乱序，「内容一样但顺序变了」这种缓存失效不会发生 | **已具备**：核查确认我们没有历史消息压缩/重写（无 summar/compact/prune on messages），checkpoint 累积即只增。属已达标项，需守住 |
| **4 层 prompt 布局** | 静态基础锚（>1024 token，字节一致）→ 共享任务锚 → 累积上下文（只增）→ 角色指令（后缀） | **部分不适用**：缓存前缀是 `(tools, system, messages)` 连续字节，子代理工具集各不相同，tools 就分叉了，跨子代理共享不成立。仅同 agent 多轮之间有效 |
| **缓存命中 99% 可见** | Trajectory 状态栏直接显示「缓存命中 99%｜输入 15.4M tok」 | **本次已补**：provider 归一化三家字段 → adapter 透传 → run 事件上报 `cache_hit_rate` |
| **预算护栏与降级** | 超预算不炸父图，转成结构化工具结果 | **本次已改**：原来 Native 直接 `raise`，现在返回无 tool_calls 的 AIMessage 优雅收尾 |

### 2.2 dsh 不能抄的

| 项 | 原因 |
| :--- | :--- |
| Cordis 插件内核 | 换栈，且它自己都在天天破坏兼容 |
| 内置沙箱 | 官方明示「不是 Docker/K8s 级隔离，有后果的场景要自己造执行边界」。我们已有隔离设计，不需要它的弱沙箱 |
| Node-only 生态 | 无 Python SDK |
| Router/Worker 双层 | 原型未实现看门狗等设计文章里的能力；我们已有 RSI 的候选/基线隔离，解决的是同一个问题但更贴合自己场景 |

### 2.3 步数预算：三家 runtime 的语义对照（决定性输入）

| Runtime | 计数单位 | 默认值 | 超限后果 | 我们应当学哪一点 |
| :--- | :--- | :--- | :--- | :--- |
| LangGraph | graph super-step | `recursion_limit=25` | `GraphRecursionError` | 用 `RemainingSteps` 在异常前降级 |
| OpenAI Agents SDK | turn（模型调用 + 工具） | `max_turns=10` | `MaxTurnsExceeded` | 单位要跟花费挂钩 |
| Claude Agent SDK | 仅工具轮次（末轮纯文本不计） | 无限制 | `error_max_turns` / `error_max_budget_usd` | 两本账：轮次 + 金额 |

行业共识（多来源一致）：

1. **单一全局常数是错的**。容得下浏览器流程（上百步）的常数，会给出单记录抽取 97 步的余量。
2. **上限要按任务类别定，从自己的 trace 分布取 p99 再留 30~50% 余量**。
3. **软限必须先于硬墙**，到 80% 让模型自己收敛；硬墙作为兜底。
4. **「如果上限的单位不跟着花钱，它就不是成本控制」**。
5. **停滞检测比上限更值钱**：同参重复 3 次即停（业界把第 3 次视为「人早该改计划」的校准点）、周期振荡、状态指纹不变。
6. **停止的形状很重要**：抛异常会丢掉整个 run 的历史与已完成工具结果；应返回 partial + stop_reason。

### 2.4 前缀缓存的硬约束（决定我们改法）

- 从**第一个 token 起逐字节匹配**，开头一个动态值（时间戳/UUID/未排序序列化）就让整段缓存归零。
- 常见最小生效长度约 **1024 token**；低于这个量级不值得折腾。
- 顺序应为：工具定义 → system → 参考文档 → 会话历史 → 当次用户输入。
- 缓存按块失效：前缀第一段变了，后面全失效。
- 命中率长期低于 60%（稳定 prompt 场景）说明结构有问题，是**故障信号**而非「正常」。

## 3. 千智现状核查（本次实查，非推断）

| 检查项 | 结论 | 证据 |
| :--- | :--- | :--- |
| 历史消息是否被重写 | **否**，只增不改 | `grep summar/compact/truncat/RemoveMessage/prune` 在 agent 核心无命中 |
| system 是否在最前 | **是** | `create_agent.run` 中 `normalized.insert(0, role="system")` |
| 是否有缓存命中度量 | **完全没有** | 全仓无 `cache_read_input_tokens` / `cached_tokens` / `prompt_cache_hit` |
| 预算耗尽行为 | **抛 RuntimeError，整轮丢失** | `HostModelBoundary` 原实现 |
| 预算口径 | **按 checkpoint 累计**，长会话第 N 轮永久卡死 | `model_calls=snapshot.values.get("qianzhi_model_calls", 0)` |
| 子代理执行模式 | **强制 `react`**，即使定义写了 `plan_and_execute` | `build_native_subagent_specs` 硬编码 `execution_mode="react"` |
| 子代理预算 | `min(definition.max_steps, 20)` 硬截断，超限直接 `ok=false` | 同文件 |
| 工具集是否稳定 | **否**，运行时 `_attach_bound_workspace_agents` / `_attach_harness_releases` 会改 tools | 两处装配点 |

## 4. 组合策略（复用 / 改造 / 自研）

| 能力项 | 策略 | 落地 | 维护归属 |
| :--- | :--- | :--- | :--- |
| 图执行、checkpoint、interrupt | **复用** LangGraph | 不动 | 上游 |
| 预算分档与停滞检测 | **自研**纯归约层 | `app/core/agent/harness/budget.py` | 我方 |
| 预算执行点 | **改造** Native 中间件 | `HostModelBoundary` | 我方 |
| 缓存命中归一化 | **自研**薄适配（三家字段） | `openai_provider._extract_cached_tokens` | 我方 |
| 用量归约 | **自研**共享模块（避免两处各算） | `app/core/agent/usage.py` | 我方 |
| 未完成续传语义 | **复用**既有 `needsContinuation` 约定 | 子代理 payload 增加 `needs_continuation` | 我方 |

不进候选、明确不做的：dsh 插件内核、自带沙箱、Router/Worker 双层、任何 TypeScript 依赖。

## 5. 一期落地内容（本次已实现）

### 5.1 步数预算（N2）

新增 `app/core/agent/harness/budget.py`，纯函数 + 不可变值对象，无数据库、无 LangGraph 依赖：

- `classify_task` 按工具集分五档：`single_turn / extract / research / code_edit / browser`。刻意不看用户消息正文——关键词分类不稳定也不可解释。
- `plan_step_budget` 把档位与 `definition.max_steps` 合成预算，**永不越过定义层上限**；上限低于该档典型步数时标 `undersized`，这是配置与用例不匹配的信号。
- `BudgetProgress` 提供 `exhausted` / `should_wrap_up`（软限 80%）。
- `detect_stagnation` 两个检测器：同参重复（2 次提示、3 次停）、周期振荡（2/3 步短环）。刻意不做「窗口内动作种类少即判卡死」那一档——短环已被捕获，加这条只会制造误停。
- `wrap_up_nudge` / `budget_exhausted_notice` 文案自带「未完整完成」措辞，不伪装成正常完成。

`HostModelBoundary` 相应改造：

- 软限：**只在消息末尾追加**一条 system 提示，绝不改写 system 开头（改开头会让整个会话缓存失效）。
- 硬限：**不再抛异常**，返回一条无 `tool_calls` 的 `AIMessage`，图按「模型主动结束」收尾，checkpoint 与已完成工具结果全部保留。
- 预算按 `run_model_calls`（单次运行）判定，`model_calls`（跨轮累计）继续持久化用于展示。

### 5.2 子代理未完成语义

`GraphRunResult` 增 `stop_reason`；预算耗尽时子代理返回
`{"ok": false, "reason": "budget_exhausted", "needs_continuation": true, "summary": 部分内容}`。
既保留已产出的部分结果，又明确告诉父代理「没干完、可以续」，而不是让它当成子任务已闭合。

### 5.3 缓存命中度量（N3/N4）

链路：`provider 解析 → ModelResponse.cached_input_tokens → model_adapter 的 input_token_details.cache_read → usage.sum_usage 归约 → run 完成事件上报 cache_hit_rate`。

- 三家字段归一：OpenAI `prompt_tokens_details.cached_tokens`、DeepSeek `prompt_cache_hit_tokens`、Anthropic `cache_read_input_tokens`。
- `cache_hit_rate` 在无输入时返回 `None` 而不是 `0`：`0` 会被读成「缓存完全没命中」，而那是必须排查的故障，不能和「没调用模型」混为一谈。
- 用量归约抽到 `app/core/agent/usage.py` 单点维护，避免响应映射与运行事件两处各算一遍、数字迟早对不上。

## 6. 风险登记

| 风险 | 影响 | 处置 |
| :--- | :--- | :--- |
| `TASK_CLASS_EXPECTED_STEPS` 是经验值不是测量值 | 分档可能偏松或偏紧 | 标注为「起点假设」；接入 trace 后按 p99 校准，季度复算 |
| `max_steps` 定义层上限仅 20 | browser 档（期望 20）没有余量 | 需在定义层放宽上限，属独立变更，本期不动 |
| LangGraph `recursion_limit = max_steps*8+20` 与预算不同步 | 极端工具扇出时可能先撞 recursion | 本期未改；下期统一到同一预算来源 |
| 动态装配会改 tools 集合 | 前缀缓存失效 | 属必要功能（发布采纳、工作区叠加），不做规避；靠命中率度量观测 |
| 业界数字多来自厂商自测合成负载 | 不能直接当我们的预期 | 只用其结构性结论（分档、软硬双限、停滞检测），不引用其倍数 |

## 7. 未做与下一步

明确没做（避免虚报）：

- **没删 legacy**。`subagent.py` 是混合文件，`SubAgentDefinition`/`SubAgentRegistry` 被 15+ 处引用，属 Framework 层定义，不能删；只有 `run_subagent` / `_call_subagent_model` 是 Legacy 执行。迁移面与步骤见 `docs/progress/AGENT_RUNTIME_LEGACY_RETIREMENT.md`。
- **没做子代理 `plan_and_execute`**。Native 主图已支持（`todos` / `qianzhi_plan_replans`），子代理被强制 `react`；放开需要先把 plan 中间件与子代理预算对接，属下一期。
- **没有真实 trace 校准**。`TASK_CLASS_EXPECTED_STEPS` 尚未用生产分布替换。
- **没有端到端跑真实模型**验证缓存命中率——本机无模型环境，度量链路只有单测覆盖。

下一步建议顺序：① 放开子代理 `plan_and_execute` 并与预算接线；② 按 trace p99 校准分档；③ Legacy 迁移（先迁 RSI 实验执行器，见落地文档）。

## 8. 变更记录

| 日期 | 变更 |
| :--- | :--- |
| 2026-11-11 | 建立本文；完成 dsh / superagent / LangGraph / OpenAI Agents SDK / Claude Agent SDK / AutoGen 对照；落地步数预算与缓存度量一期 |
