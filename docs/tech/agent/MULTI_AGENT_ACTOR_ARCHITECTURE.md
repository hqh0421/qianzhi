# 多 Agent Actor 架构（技术主文件）

> 文档版本 v1.0｜对应产品规范：[V2 核心产品决策 7 · 执行范式双轨制](../../prd/modules/README.md)｜更新时间：2026-11-18｜上级入口：[Agent 模块文档索引](README.md)

文档职责：定义多 Agent 的执行范式（Actor 模型）、与主流实现的对照、千智的机制细节与演进边界。单 Agent 执行范式（ReAct while + Harness）见[模块 19](../../prd/modules/19-framework-harness-alignment.md)；稳定性工程见[内核稳定性路线](AGENT_KERNEL_STABILITY_ROADMAP.md)。

## 1. 范式判定

多 Agent 采用 **Actor 模型**（层级监督树形态）。这不是追新——主流生产实现已全部收敛到同一形态：

| 实现 | 多 Agent 形态 | Actor 语义对照 |
|---|---|---|
| OpenAI Codex Subagents（2026-03 GA） | 层级 manager/worker：子代理独立线程、独立 LLM 会话，变更以 git worktree 隔离，父编排结果 | 独立状态 + 消息传递 + 层级监督 |
| OpenAI Agents API multi-agent | 任务拆分委派 → 子代理并行 → 各自独立上下文 | 同上 |
| Claude Code Task tool | 子代理独立上下文 + 独立工具集，结果以 summary 回传主代理 | 同上 |
| **千智 Agent Runtime** | supervisor + 专项子代理，独立 runtime/checkpoint/预算，结果回传 | 同构（见 §2 映射） |

行业收敛的理由：多 Agent 生产事故的大头不在能力不足，在**共享状态失控与责任链模糊**（swarm/自由网络/黑板形态的典型故障）。Actor 隔离（私有状态 + 消息传递 + 无共享可变状态）直接消解这两类故障面。

## 2. 千智 Actor 映射（机制 → 代码）

| Actor 标准概念 | 千智对应 | 代码位置 |
|---|---|---|
| Actor 实例（私有状态） | 子代理：独立 `AgentDefinition` + system prompt + 工具集 + 独立 runtime（独立 revision 指纹）+ 独立 checkpoint | `graph_builder.py`（`child_runtimes`） |
| 消息传递（无共享可变状态） | 委派即工具调用：子代理包装为 HostTool，入参 = 任务描述，出参 = summary + 结构化结果；子代理间**无直接通信**，全部经 supervisor 中转 | `adapt_native_subagent` |
| mailbox 串行/受控并发 | `concurrency_mode: "serial" \| "read_only"`（主智能体并发委派的安全契约：只读可并行、副作用强制串行）+ 子代理内 `max_parallel_tools` Semaphore | `subagent.py:138`、`subagent.py:763` |
| 监督树（supervision） | 嵌套审批投影：子代理内部挂起 → `nested_approvals` 投影到父级审批卡，一次批准穿透；错误/取消沿树传播 | `native_response.py`、`graph_runtime.py` |
| 子 Actor 资源预算 | 委派 `max_steps` 预测（钳 1~50、只能收紧、非法回落默认）+ `resource_budget` 附着执行注册表 | 委派行为回归测试锁定 |
| 故障容忍 | 不走 Actor 经典 restart——走平台 durability：子代理运行走与主代理相同的租约/账本/租期语义；崩溃残留由死执行自愈收口 | `postgres_persistence.py`、FR-7 outbox |
| 位置透明 | **不具备（同进程 in-process Actor）**——子代理与 supervisor 同进程 asyncio 调度；跨进程分布式 Actor 是演进项（§6） | — |

**隔离与共享边界**：子代理执行状态彼此独立且与 supervisor 独立（Actor 语义）；**工作区 Memory 是唯一的共享层**（决策 2 的 Memory 组件）——知识共享走 Memory，状态协作走消息回传，两者刻意分开。

## 3. 与单 Agent 范式的分层关系

```text
┌─ Workflow 轨道（强管控流程，模块 03）──────────────┐
│   确定性骨架 + 有边界智能节点（Workflow 内 Agent 节点） │
└──────────────┬───────────────────────────┘
               │ Workflow 内 Agent 节点衔接两轨（决策 7）
┌──────────────▼───────────────────────────┐
│ Agent Runtime（自由探索轨道，模块 02/19）        │
│  ├─ 单 Agent：ReAct while + Harness（模块 19）  │
│  └─ 多 Agent：Actor 监督树（本文件）             │
│      supervisor ──委派──▶ 子代理 Actor ×N        │
│      （嵌套审批投影 / 委派预算 / 并发契约）         │
└──────────────────────────────────┘
```

分工：**单 Agent 范式解决"一个 agent 怎么把任务做对"**（ReAct while 步进 + harness 护栏）；**多 Agent 范式解决"多个 agent 怎么安全地并行与归拢"**（Actor 隔离 + 监督树 + 消息回传）。两范式正交：子代理内部就是完整的单 Agent ReAct while 循环。

## 4. 混合架构最优性评估（2026-11-18）

**结论：ReAct 单体 × Actor 多体 × Workflow 强管控的三层混合架构是当前企业 Agent 产品的最优组合；不存在范式替换级的更优解，改进空间在 Actor 标准件的补齐（§6）。**

备选形态逐一否决：

| 备选 | 否决理由 |
|---|---|
| swarm / agent 间自由 handoff | 上下文丢失与责任链断裂是生产事故大头；Codex/Claude Code 收敛时同样放弃 |
| 黑板/共享内存多 Agent | 上下文污染；千智"状态隔离 + Memory 共享"已取其利（知识共享）避其害（状态互写） |
| 纯 Actor 无监督树（扁平化） | 失去嵌套审批穿透与错误传播路径；层级监督是企业审批链的架构同构 |
| runtime 内嵌图编排（多 Agent 用 StateGraph 编排） | 违反决策 7：两套调度器/状态模型并存；Workflow 轨道已承担编排 |
| 全部走 Workflow 不留自由探索轨 | 强模型时代自由探索轨的价值恰在"流程定义外的长尾任务"；砍掉等于放弃模型红利 |

保留混合架构的三个支点：①单 Agent ReAct 护栏固定 → 模型升级自动受益；②多 Agent Actor 隔离 → 并行无共享状态故障面；③Workflow 强管控 → 企业审计合规刚需。三层覆盖企业光谱且互不污染。

## 5. 演进项（按价值排序，均需立项评审，不静默加塞）

1. **子代理级断连恢复/时间旅行粒度**：`replay_from` 当前为 supervisor 线程级；子代理内部时点回放待对齐（checkpoint 基础已具备）。
2. **双层 Planner-Executor 成本形态**：规划用强模型、执行用经济模型——子代理已支持指定模型，属配置演进。
3. **结构化结果契约**：子代理回传目前以 summary 文本为主；结构化 schema 契约可提升 supervisor 归拢质量。
4. **跨进程分布式 Actor**：子代理迁出主进程（Celery/独立容器）——`concurrency_mode` 契约与消息形态已兼容，需补位置透明层。
5. **handoff 转交**：真实场景（A 类任务收尾自然转 B 类跟进）出现时按模块级需求评审。

## 5.1 架构 vs 代码对账结论（2026-11-18）

对照 §2 映射表逐项核查：**七项 Actor 机制全部有代码落地**；发现并补齐一处缺口——**并发契约（concurrency_mode）只有声明没有执行者**（serial 子代理在 supervisor 并发委派下未被强制串行），已补 per-spec 锁执行者 + 门禁测试（serial 不重叠）。结构化结果契约确认降级演进（消费者为模型与事件表，文本形态够用）；子代理级回放确认可行（child thread_id 确定性派生，含 call_id），保持演进项登记。代码架构地图：[RUNTIME_CODEBASE_MAP.md](RUNTIME_CODEBASE_MAP.md)。

## 5.2 RSI 生效链对账（2026-11-19）

RSI 采纳→运行时生效链曾存在架构缺口：采纳只写 HarnessRelease 行，**线上 Agent 行为从未被 release 改变**（"生效"段缺失）。本轮补齐模型配比生效链（14/ME-2）：adopt/rollback 同步 modelRolePolicy ↔ workspace.agent_model_policy（与指针切换同事务），ME-1 解析自动生效。

**如实登记残留缺口**：release.spec_override 的 **instructions（system_prompt 覆盖）生效链同样缺失**——runtime 从不消费 release 的 instructions。该缺口超出 16/FR-13 原验收口径（只到指针切换），且生效设计需决策（native 子代理 system_prompt 从 release 读取 vs 会话级绑定），**需单独立项评审，不在本文件内臆造方案**。

## 6. 变更记录

- 2026-11-18 建文：范式判定（多 Agent = Actor 监督树）经主流对照（Codex Subagents GA / OpenAI Agents API / Claude Code Task tool）确认；混合架构最优性评估与演进路线成文。
