# RPA 浏览器智能体方案调研

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 研究资料｜更新时间 2026-09-02｜上级入口 [文档总入口](../../README.md)

日期：2026-09-01  
范围：Browser Use、Stagehand、Playwright MCP、Skyvern、OpenAI Computer Use、UiPath，以及千智现状。

## 结论摘要

千智不应该把默认执行器整体替换成某一个“全自主浏览器 Agent”。更稳定的目标是 **确定性优先、AI 只负责发现与修复、每步执行后验证、失败可恢复** 的混合架构。

建议保留现有 `RPA 子智能体 → run_browser_task → RPA Worker → Steel` 主链，并重点吸收三类设计：

1. **Playwright MCP 的 snapshot/ref 协议**：每次页面变化后刷新可访问性快照，短生命周期 ref 只在当前页面版本有效。
2. **Stagehand / Skyvern 的 observe-act-validate 与缓存回放**：AI 首次发现动作，成功后固化为确定性脚本；重复任务优先无模型回放，失败时才自愈。
3. **UiPath 的 JIT Healing 与持久编排**：把 selector 修复、智能等待、弹窗处理作为受约束的恢复策略；任务状态、重试、人工接管和版本升级由持久控制面管理。

OpenAI Computer Use 或其他视觉模型适合 Canvas、图表、远程桌面等 DOM 不足页面，只应作为末级视觉驱动，不应成为千智默认路径。

## 竞品与方案拆解

| 方案 | 核心执行模型 | 主要工具/能力 | 稳定性设计 | 对千智的价值 | 置信度 |
|---|---|---|---|---|---|
| Playwright MCP | 可访问性快照 → ref 动作 → 新快照 | navigate、snapshot、click、type、storage、network、trace、vision | ref 仅在当前快照有效；动作后自动返回新快照；DOM 优先、视觉补充 | 最高：直接升级当前 snapshot/ref 契约 | 高（官方文档） |
| Stagehand | observe → validate → act → extract；复杂任务用 Agent | `observe`、`act`、`extract`、DOM/hybrid/CUA agent、variables、cache | 执行前可审查候选动作；缓存已发现动作；敏感变量运行时替换；支持 Abort/callback | 高：适合作为语义定位/自愈 adapter，不必替换 Worker | 高（官方文档） |
| Skyvern | screenshot + DOM → LLM 决策 → Playwright 执行 → goal check | task、workflow blocks、act/extract/validate、loops、HTTP、code、files | 复杂流程拆块；首次 AI，后续缓存脚本回放；Run 保存视频/截图/action log | 高：其“探索转工作流”非常适合千智 Workflow | 高（官方仓库/文档） |
| Browser Use | 页面状态 → Agent 多步循环 → 工具动作；另有持久 CLI | Agent、BrowserSession、CLI state/click/input、custom tools、CDP、profiles | 持久 browser session；任务后独立 judge；公开 benchmark 与 trace | 中高：保留为自由探索/语义自愈，避免当默认执行内核 | 高（官方仓库） |
| OpenAI Computer Use | screenshot → computer actions[] → 执行 → screenshot 循环 | click、type、scroll、screenshot；也支持自定义 Playwright/MCP harness | 隔离浏览器、域名/动作 allowlist、高影响动作人工确认 | 中：末级 VisualDriver，特别适合无可访问性树页面 | 高（官方文档） |
| UiPath | 持久业务编排 + 确定性 Robot + AI Agent + Human | Maestro、Orchestrator jobs/queues、Healing Agent、Unified Target | JIT 多策略恢复：selector、智能等待、弹窗；暂停/恢复/重试、身份隔离、版本发布 | 最高（架构层）：千智缺的主要是持久 Task/Step/Checkpoint 与 Healing 层 | 高（官方文档） |

### Browser Use

已验证事实：

- 开源库支持任意 LLM、custom tools、CDP 与浏览器会话；官方还提供 Cloud browser、profile、memory 和 benchmark。
- Browser Use Cloud 的任务循环会接收页面状态（含截图）、调用工具执行多步动作，并在完成后由独立 strict judge 判定任务是否真正成功。
- 官方公开 BU Bench，V2 包含 200 个基于加权 finding rubric 的网页任务；V1 包含 100 个任务并保存详细 traces。

判断：Browser Use 的优势是自由探索和工具生态，不是生产编排。千智现状已经使用 `agent-browser` 的紧凑 CLI，若整体换成 Browser Use Agent，会重新引入“内部自主循环不可逐动作治理”的问题。更合适的是把 Browser Use 限制在 `SemanticHealingDriver`：接收当前快照与语义目标，只返回候选动作，不直接持有浏览器执行权。

### Stagehand

已验证事实：

- `observe()` 返回结构化候选动作，允许执行前验证 method/target，再交给 `act()`。
- 可缓存 observe/act 结果，重复执行跳过 LLM；官方建议先整体 observe 再逐项执行。
- Agent 支持 DOM、Hybrid、CUA 三种模式；DOM/Hybrid 支持 AbortSignal、step callbacks、structured output 和工具排除。
- variables 只向模型暴露名称和描述，真实值在执行前替换，且不写入日志。

判断：Stagehand 的协议与千智目标高度一致，但没必要引入第二套 Browser Runtime。建议借鉴其 API 形态，在现有 Worker 上实现 `observe_actions`、`execute_action`、`extract_schema` 三个内部接口；后续可做 Stagehand adapter POC，通过现有 Steel CDP 接入。

### Playwright MCP

已验证事实：

- 默认使用 accessibility snapshot，而不是像素截图；交互元素获得 ref。
- ref 只在当前快照生命周期有效，导航或 DOM 更新后必须重新获取。
- 多数动作会自动返回新快照；视觉模式只在 Canvas/图表等结构信息不足时启用。
- 官方文档给出的典型成本是快照约 200–400 tokens，截图约 3000–5000 tokens；该数字仅作为 Playwright 官方说明，不代表千智实测。

判断：这是千智短期最值得迁移的协议。当前 Worker 已有 `snapshot -i -c` 和 `@eN`，但 ref 没有绑定 `navigationVersion`，动作成功也没有强制 postcondition snapshot。应把“快照版本 + ref 指纹 + 动作后快照”做成 Worker 原生契约。

### Skyvern

已验证事实：

- 使用 screenshot、DOM、LLM 和 Playwright 的 perception-action loop；提供 task、workflow、validation、loops、file、HTTP 和 code blocks。
- 代码优先方案允许在一个 Playwright page 上混合确定性 selector、AI act/extract/validate 与完整 Agent。
- 官方 CLI Skill 建议把复杂流程拆成每页/每步骤一个 block；首次使用 AI，后续回放缓存脚本。
- 官方仓库声称 WebBench 64.4% accuracy。该结果来自项目自身评测，不与其他厂商自报数字直接横向比较。

判断：Skyvern 最有价值的不是“视觉模型替代 selector”，而是把一次性探索沉淀为可复用 Workflow。千智应该在成功 run 后生成版本化 workflow draft，保存 locator bundle、输入输出 schema、每步验证条件和失败分支。

### OpenAI Computer Use

已验证事实：

- 官方循环是：模型返回 `computer_call.actions[]`，运行时按顺序执行，回传新截图，直至不再返回 computer call。
- 官方同时建议：已有 Playwright/Selenium/VNC/MCP harness 时，可用自定义工具让模型驱动现有执行层；也支持代码执行 harness 混合视觉与 DOM。
- 官方要求隔离运行、限制域名和动作，并对购买、认证、破坏性或难以撤销动作保留人工确认。

判断：千智不应让 Computer Use 直接执行；应适配成 `VisualProposalDriver`，只输出坐标动作 proposal，由统一 Policy Gateway 校验并交给 Worker 执行。仅在 accessibility/DOM 为空、Canvas 或复杂图形界面时启用。

### UiPath

已验证事实：

- Maestro 将 RPA Robot、AI Agent、API 和人工任务放在一个持久编排引擎中，支持监控、暂停、恢复和重试。
- Healing Agent 在 UI 失败时进行 JIT 分析，可级联尝试新 selector、智能等待和处理意外弹窗；它是既有 Unified Target 的补充。
- 父子流程作为独立 Orchestrator job 运行，可按 folder/identity 做执行身份隔离和版本发布。

判断：UiPath 给出的核心教训是：稳定性来自 durable orchestration + deterministic robot + bounded healing，而不是让一个 Agent 从头到尾自由操作。千智现有同步 `run_browser_task` 应升级为持久 Browser Task service。

## 千智当前差距

依据现有代码：

| 能力 | 当前状态 | 差距 |
|---|---|---|
| 浏览器隔离与 Live View | Steel Session + 独立 Worker 已有 | 生产 Viewer 鉴权、专网和 Reaper 仍是 P0 |
| Snapshot/ref | `agent-browser snapshot -i -c`、`@eN` 已有 | 无 page/navigation version；旧 ref 未形成服务端强失效契约 |
| 执行循环 | RPA Agent 多轮调用 `run_browser_task` | 控制循环仍依赖 LLM 对 partial 结果的理解，没有持久 Task/Step 状态机 |
| 动作后验证 | click/press 后仅校验当前 URL | 未验证目标元素状态、页面业务结果或结构化 postcondition |
| 重试与恢复 | 命令失败即退出；Prompt 仅允许有限修正 | 没有错误分类、策略化 retry、checkpoint 和 crash resume |
| 自愈 | Browser Use 仅作为无 steps 时的整任务路径 | 没有受控 locator healing proposal，也没有修订草稿与审批 |
| 重复任务 | 每次重新规划/快照 | 没有成功轨迹到 deterministic workflow 的编译与缓存 |
| 结果验证 | 最后一步是 extract 即视为 completed | “执行完成”不等于“业务目标完成”，缺少独立 verifier/judge |
| 可观测性 | Worker 返回 stdout/stderr steps | 缺少稳定的 Run/Step/Event/Artifact schema 与按失败类型统计 |

## 推荐目标架构

```text
Super Agent
  -> RPA Task API（持久 task/run，幂等、预算、审批）
      -> Planner（只生成短计划和成功条件）
      -> Observe Service
          1. Accessibility snapshot + versioned refs
          2. DOM/文本摘要
          3. Screenshot（按需）
      -> Action Policy Gateway
          origin / risk / approval / idempotency / secret substitution
      -> Deterministic Executor（Playwright 或 agent-browser）
      -> Step Verifier（每步 postcondition）
      -> Healing Router（仅失败时）
          selector fallback -> smart wait -> popup handler
          -> Semantic proposal -> Visual proposal
      -> Checkpoint / Workflow Compiler
      -> Independent Task Verifier
      -> Steel Browser Runtime
```

关键规则：

1. 模型不能直接点击；所有模型只产生 proposal。
2. 每个动作必须附带 `expectedEffect`，执行后强制验证。
3. 重试只针对可证明无副作用的瞬时错误；写动作必须用 idempotency key。
4. 同一个失败点最多执行有限 healing ladder，不能无限 Agent 循环。
5. 成功轨迹编译成 workflow draft；下次优先确定性回放，漂移时局部自愈。
6. task 是否成功由独立 verifier 根据输出 schema 和成功条件判定，不能由执行 Agent 自报。

## 迁移建议

### P0：先把稳定性变成可测量对象（1–2 周）

- 建立 30–50 个固定场景的 golden task set，覆盖登录、筛选、分页、动态加载、下载、弹窗、iframe、结构漂移和超时。
- 定义失败分类：`element_not_found`、`stale_ref`、`page_not_ready`、`unexpected_popup`、`navigation_changed`、`verification_failed`、`session_lost`、`site_blocked`。
- 为每个步骤记录 observation hash、action proposal、执行结果、postcondition 和 artifact；禁止记录凭据。
- 增加独立 verifier，避免“最后是 extract 就算成功”。

### P1：版本化 snapshot/ref + action verifier（2–3 周）

- 在 Worker 返回 `pageId/navigationVersion/snapshotId`。
- ref 绑定 snapshotId；快照失效后拒绝执行旧 ref，而不是盲点。
- 每次 act 后自动 snapshot，并验证 URL、目标状态、预期文本/数量/下载等 postcondition。
- 加入确定性等待：DOM ready、network quiet、目标元素 stable，而非固定 sleep。

### P2：受控 Healing Router（2–4 周）

- 恢复顺序固定为：重新快照 → locator bundle fallback → smart wait → popup handler → Stagehand/Browser Use 语义 proposal → 视觉 proposal。
- 每种策略有独立预算与停止条件；不得由模型自由无限重试。
- 自愈成功只生成 workflow revision draft，不静默覆盖生产流程。

### P3：成功轨迹编译与确定性回放（3–5 周）

- 保存多重定位：test id/业务属性 → role+name → label/text+structure → CSS/XPath。
- 保存输入输出 schema、每步成功条件、允许 origin、动作风险和版本。
- 重复运行默认 replay；仅发生结构漂移时重新调用模型。

### P4：持久 Browser Task service（4–6 周）

- 将同步工具升级为 `create/get/cancel/resume`，持久化 Task/Step/Checkpoint/Artifact。
- Worker 崩溃后从最近安全 checkpoint 恢复；有副作用步骤必须人工确认。
- 加入 per-site circuit breaker、退避、容量隔离、会话 Reaper 和 SLO dashboard。

## 建议的上线门槛

- Golden tasks 总成功率 ≥ 90%，同场景连续 20 次运行无随机失败。
- 确定性回放成功率 ≥ 95%。
- 轻微 DOM 漂移后的 bounded healing 成功率 ≥ 80%。
- 任何步骤只有通过 postcondition 才能标记完成。
- 取消、超时和 Worker 崩溃后的会话回收率 100%。
- 写动作审批覆盖率、跨域阻断率、旧 ref 拒绝率均为 100%。

这些是千智建议目标，不是外部市场统计；上线前需由内部评测验证。

## 风险与明确不建议

- 不建议把 Browser Use、Skyvern 或 CUA 整体替换为默认执行器；自由 Agent 循环难以稳定复现和审计。
- 不建议同时维护 agent-browser、Playwright MCP、Stagehand、Browser Use 四套完整执行栈；应统一 Worker 和 Policy，只把它们适配为 proposal driver。
- 不建议以公开 benchmark 排名直接选型；不同任务集、浏览器基础设施、模型和 judge 不可直接比较。
- 不建议把 CAPTCHA 绕过视为稳定性能力；登录、MFA 和高风险步骤继续使用人工接管。

## 来源与搜索记录

主要来源：

- Browser Use 官方仓库与 benchmark：https://github.com/browser-use/browser-use 、https://github.com/browser-use/benchmark
- Stagehand observe/agent：https://docs.stagehand.dev/v3/basics/observe 、https://docs.stagehand.dev/v3/basics/agent
- Playwright MCP snapshot：https://playwright.dev/mcp/snapshots
- Skyvern 官方仓库与文档：https://github.com/Skyvern-AI/skyvern 、https://www.skyvern.com/docs/developers/getting-started/introduction
- OpenAI Computer Use：https://developers.openai.com/api/docs/guides/tools-computer-use
- UiPath Healing Agent 与 Maestro：https://docs.uipath.com/agents/automation-cloud/latest/user-guide-ha/what-is-healing-agent 、https://docs.uipath.com/maestro/automation-cloud/latest/user-guide/overview

搜索词记录：

- `browser-use agent browser hooks planner validation memory 2026`
- `Stagehand v3 observe act extract cache agent hybrid CUA`
- `Playwright MCP accessibility snapshot tools 2026`
- `OpenAI computer use tool safety browser 2026`
- `Skyvern architecture workflow browser automation verification`
- `UiPath Healing Agent Maestro agentic orchestration official`
