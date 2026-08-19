# 智能体页无样式重构清单

更新时间：2026-08-19

适用阶段：FR-070-03

基线提交：`bfd2488`

## 1. 当前体量与职责

- 路由：`frontend/app/agents/page.tsx`，477 行。
- 样式：`frontend/app/agents/page.css`，427 行，当前 blob `8f08b410f64731facc67eccea6538546e369ba61`。
- feature 现状：不存在 `frontend/features/agents`；页面直接依赖综合型 `lib/agent-registry.ts`。
- 状态：19 组 state，覆盖搜索、系统/工作区列表、bindings、错误/loading、草稿生成/编辑、runner 对话和审批恢复。
- 副作用：1 个 mount effect，同时启动 builtin、workspace agents、bindings 三条请求；2 个搜索 memo。
- actions：refresh、save draft、generate draft、edit、publish/disable/restore、binding toggle、trial/published run/approval resume 共 7 组。
- 展示：breadcrumb/header/search、系统智能体、用户智能体草稿表单、用户卡片/actions、runner、六类场景目录。

## 2. 数据与 API 边界

页面当前从 `lib/agent-registry.ts` 使用 4 类 DTO 与 11 个函数：

- GET builtin subagents、workspace agents、workspace bindings；
- POST save/generate draft；
- POST publish、disable、restore、binding；
- POST published run、trial-run，并复用 approval resume payload。

`lib/agent-registry.ts` 同时承载 skills 与 MCP，不能整文件搬入 agents feature。FR-070-03 只迁移智能体 DTO/path/request 到 `features/agents`，综合 lib 暂保兼容 re-export，供尚未进入 FR-070-08 的 node panel 使用；兼容出口只允许在 FR-080 无调用复扫后删除。

必须冻结以下契约：

- 所有 `/agents/registry/**` path、`encodeURIComponent(agentId)`、POST 空对象和 disable 默认 `{ reason: '' }`；
- save draft 的 comma split → trim → filter、category/maxSteps 与 id 更新语义；
- generate 的首轮 `currentDraft: undefined`、history 数组、最近 10 轮截断和字段变更 labels；
- publish/disable/restore 后原位 map，save 后头部 upsert，binding 后头部 upsert；
- published 使用 `/run`，draft 使用 `/trial-run`；approval resume 保留原 prompt、conversationId、单一 approved key 与 resumeSnapshot。

## 3. 副作用与闭包风险

mount effect 的当前时序必须先 characterization，不得在迁移中“顺便修复”：

1. builtin 请求独立 `.then`，只在未 cancelled 时写入；
2. workspace refresh 独立触发并以 workspaceError 接收失败；
3. bindings 请求决定 builtinLoading 的 finally；首个 catch 吞掉 binding error，后续 builtinError catch 通常不可达；
4. cleanup 只设置 cancelled，不 abort 请求；workspace/bindings 成功 setter 没有 cancelled guard。

这些行为存在明显改进空间，但修正会改变请求失败/卸载语义，必须另立功能步骤；controller 迁移只能在测试保护下整体等价搬运。

## 4. DOM 与 CSS 冻结

FR-070-03 禁止修改 `frontend/app/agents/page.css`、public、可见文案、Lucide icon/size、className、DOM 直接子级和响应式行为。重点约束：

- `.agentsPage > .agentsShell` 及 breadcrumb/header/search/三个 section 顺序；
- `.builtinAgentsGrid` / `.scenarioGrid` 的 article 直接子级、card top/meta/footer 顺序；
- builtin card `id=builtin-${agent.id}` 的 `:target` 语义；
- draft form 的 CSS grid、`.wide` 跨列、generate/history/actions 顺序和 button disabled 条件；
- fragment 产生的 draft/published actions 原顺序，不新增 wrapper；
- runner header/transcript/approval/composer 顺序、message role class、approval button key/disabled；
- 900px/640px media queries 与 spin keyframes。

当前没有智能体页专属截图或 CRUD/run characterization tests，不能先拆 JSX。

## 5. 最小迁移顺序

| 步骤 | 迁移单元 | 允许范围 | 主要门禁 |
| :--- | :--- | :--- | :--- |
| FR-070-03-01 | 页面审计 | 本清单与进度台账 | 只改文档 |
| FR-070-03-02 | 智能体页冻结基线 | mock、桌面截图、搜索/draft/status/binding/run/approval 交互 | TypeScript、智能体页与完整视觉/交互 |
| FR-070-03-03 | 纯 model/types | DTO、draft factory/序列化、filter、generated changes、run payload helper | 纯函数测试、API/视觉 |
| FR-070-03-04 | agents API 门面 | 11 个智能体请求与兼容 re-export；不动 state/JSX | path/body 契约、mock 次数/参数 |
| FR-070-03-05 | Header/Search/Builtin section | 只搬运 breadcrumb/header/search 与 builtin 展示分支 | DOM、搜索/loading/error/截图 |
| FR-070-03-06 | Draft form | 只接收值/setters/actions；保持 grid、disabled、trace | create/generate payload、DOM/视觉 |
| FR-070-03-07 | Workspace agent grid | 只搬运 cards/status/actions；callbacks 注入 | action 条件/顺序、状态迁移 |
| FR-070-03-08 | Runner | transcript/approval/composer 无状态展示 | trial/run/resume payload、disabled |
| FR-070-03-09 | Scenario section | 场景常量与过滤结果展示 | 搜索、grid/footer、视觉 |
| FR-070-03-10-00 | controller 审计 | 复核 19 state、effect/memo/actions 完整闭包 | 只改文档 |
| FR-070-03-10-01 | agents controller | 审计证明等价后整体搬运 | 请求时序、CRUD/run/approval、完整视觉 |
| FR-070-03-11 | 阶段收口 | 职责、依赖、API、CSS/public、全量门禁复扫 | 纯文档提交 |

每步独立提交并推送。若需要改 CSS、增加浏览器 DOM wrapper 或修正 mount/error 行为才能抽离，立即回退并缩小边界。

## 6. 目标所有权

```text
app/agents/page.tsx
  -> features/agents/components/*
  -> features/agents/hooks/use-agents-controller.ts
features/agents/hooks
  -> features/agents/api/agents.ts
  -> features/agents/model/agents.ts
features/agents/components
  -> props + model types/constants
lib/agent-registry.ts
  -> temporary compatibility re-exports + skills/MCP ownership
```

页面最终只组合 feature 展示与 controller。该阶段不改后端、不引入依赖、不合并智能体 chat hooks，也不提前触碰 node panel。

## 7. 迁移记录

- FR-070-03-02：已新增稳定 auth/agent registry mock、1440×900 `agents-page` 截图及 5 项 characterization tests。覆盖 builtin/scenario 搜索、generate/save payload、publish/disable/restore/binding，以及 draft trial、approval resume 和 published run；智能体专项 `5 passed`、联合完整视觉/交互 `22 passed`，生产 TS/TSX、CSS/public 零改动。
- FR-070-03-03：5 类 DTO、空/编辑/生成草稿映射、comma 序列化、生成差异/history、搜索/scenario 与 run/resume payload 已迁入 207 行纯 model；综合 lib 保留 type re-export，页面降至 407 行且 state/effect/API/JSX 不变。model `6 passed`、联合视觉/交互 `22 passed`，CSS/public 零改动。
- FR-070-03-04：11 个智能体请求与 10 类 path/payload 规则已迁入 90 行 agents API；页面仅切换 import，综合 lib 以兼容 re-export 服务 node panel 并继续持有 skills/MCP。model/API `10 passed`、联合视觉/交互 `22 passed`，CSS/public 零改动。
- FR-070-03-05：breadcrumb/header/search/builtin section 已以 Fragment 原样迁入 98 行无状态组件；四个根仍为 agentsShell 直接子级，card id/icon/meta/footer 与 loading/error/empty 条件不变。页面降至 334 行，model/API `10 passed`、联合视觉/交互 `22 passed`，CSS/public 零改动。
- FR-070-03-06：`agentDraftForm` 已原样迁入 60 行无状态受控组件；grid/.wide、generate/history/fields/actions、disabled 和 reset callback 顺序不变。页面降至 326 行，model/API `10 passed`、联合视觉/交互 `22 passed`，CSS/public 零改动。
- FR-070-03-07：workspace error/grid/empty 与 card status/actions 已以 Fragment 原样迁入 46 行无状态组件；按钮条件/顺序、icon/size 和 run-open 重置语义不变。页面降至 303 行，model/API `10 passed`、联合视觉/交互 `22 passed`，CSS/public 零改动。
- FR-070-03-08：runner header/transcript/approval/composer 已原样迁入 37 行无状态组件；agent null、消息 role/key、approval 与 composer disabled、trial/published 文案不变。页面降至 296 行，model/API `10 passed`、联合视觉/交互 `22 passed`，CSS/public 零改动。
- FR-070-03-09：Scenario icon 映射与 section/grid/card/footer/empty 已整体迁入 58 行无状态组件；页面只注入搜索过滤结果，六类 icon、keys、层级与文案不变。页面降至 243 行，model/API `10 passed`、联合视觉/交互 `22 passed`，CSS/public 零改动。

## 8. Controller 闭包审计（FR-070-03-10-00）

单一 `useAgentsController` 可以整体持有当前页面的 19 组 state：

- 搜索/builtin：search、builtinAgents、builtinLoading、builtinError；
- workspace：workspaceAgents、bindings、workspaceError；
- draft/generation：showCreate、saving、generating、generationRequirement、generationHistory、generatedChanges、draft；
- runner：runningAgent、runPrompt、runResult、runMessages、runLoading。

`emptyDraft = createEmptyAgentDraft()` 当前在每次 render 创建，并被 draft 初值、save 成功和 cancel callback 闭包使用。迁移时它与上述 state/actions 一起进入 hook，不使用 module singleton 或 memo 改变数组引用语义。

mount effect 必须原样整体搬运：builtin、workspace agents、bindings 并行启动；builtin success、builtin error 分支与 loading finally 才检查 cancelled；workspace/bindings setter 不检查；bindings 首个 catch 继续吞错，后续 catch 的既有可达性不修正；cleanup 只写 cancelled，不增加 AbortController。

两个 memo 保持为 builtin `[builtinAgents, keyword]` 与 scenario `[keyword]`。refresh/save/generate/edit/transition/toggleBinding/submitRun 和页面现有的 create toggle/cancel/end iteration/open runner/close runner setters 必须由 hook 同一闭包输出，保留头部 upsert、原位 map、history 截断、loading/error finally、approval resume 和消息追加顺序。

hook 无业务参数，依赖仅指向 `features/agents/api/agents.ts` 与 `features/agents/model/agents.ts`；页面解构输出并组合现有四个展示组件。页面仍直接拥有 workspace section heading 的 JSX，controller 步骤不新增组件、不动 DOM/CSS/public。

FR-070-03-10-01 已按上述边界完成：19 组 state、单一 mount effect、两个 memo 与全部动作整体迁入 208 行 `useAgentsController`；页面降至 90 行且不再直连 React 状态/副作用或 agents API。TypeScript、model/API `10 passed`、联合视觉/交互 `22 passed`，CSS/public 零改动。

## 9. 阶段收口（FR-070-03-11）

FR-070-03 十二步全部完成。路由页最终 90 行，只组合既有 DOM heading、5 个无状态 feature 组件和单一 controller；页面无 React state/effect/memo、agents API 或综合 lib 直连。feature 内部依赖单向，11 个 API 契约集中，controller 保留所有冻结时序。

阶段起点 `bfd2488` 与最终代码基线 `803be7c` 的 agents CSS blob 同为 `8f08b410f64731facc67eccea6538546e369ba61`，CSS/public 零变化；最终门禁为 TypeScript、model/API `10 passed`、联合视觉/交互 `22 passed`。兼容 re-export 留待 FR-080，下一步进入 FR-070-04 模型设置页审计。
