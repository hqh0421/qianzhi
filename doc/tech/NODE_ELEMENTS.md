# 千智工作流工具技术文档

版本：v0.6
日期：2026-07-31（按当前 catalog、registry、handlers 与前端 schema 校准）
用途：替代原“节点体系梳理”，统一记录工作流里的能力来源、注册方式、运行边界与参考实现。  

对照来源：

- `reference-projects/sim/apps/sim/blocks/registry.ts`
- `reference-projects/sim/apps/sim/tools/registry.ts`
- `reference-projects/sim/apps/sim/lib/copilot/chat/workspace-context.ts`
- `reference-projects/sim/apps/sim/lib/workflows/custom-tools/operations.ts`
- `reference-projects/sim/apps/sim/lib/workflows/skills/operations.ts`
- `reference-projects/sim/apps/sim/lib/mcp/workflow-tool-schema.ts`
- `reference-projects/sim/apps/sim/lib/mcp/orchestration/workflow-mcp-lifecycle.ts`
- `reference-projects/dify/api/core/workflow/node_factory.py`
- `reference-projects/dify/api/core/workflow/node_runtime.py`
- `reference-projects/dify/web/app/components/workflow/nodes/components.ts`
- `backend/app/core/nodes/catalog.py`
- `backend/app/core/agent/tools/edit_workflow/`

## 画布控制流端口与运行时输入（强制规范）

工作流节点有两类彼此独立的接口，新增或修改节点时不得混用：

| 接口 | 用途 | 定义位置 | 是否影响画布连线 |
| --- | --- | --- | --- |
| 控制流端口 | 决定节点的前后执行顺序与边连接 | 公共画布节点渲染器 | 是 |
| `runtimeInputs` | 决定“执行当前节点 / 调试当前节点”弹窗向用户收集哪些参数 | 前端 BlockConfig | 否 |
| 开始节点 `variables` | 决定完整工作流运行、发布为工具时的入口参数 | 开始节点配置 | 否 |

### 控制流端口规则

- 普通节点（包括没有用户输入的日期时间、等待、通知等节点）固定拥有一个控制流入端口 `input` 和至少一个控制流出端口。
- `start` 与 `webhook` 是入口节点：不渲染控制流入端口。
- `end` 是终点节点：不渲染控制流出端口。
- 条件、循环等节点可以拥有多个带语义的**出**端口；其入端口仍是独立且固定的控制流端口。
- 不得再通过 `BlockConfig.inputs` 的数量决定是否渲染左侧连接点。
- 控制流出口同样不得由节点 `outputs`（数据字段）推导：普通节点固定只有 `output` 一个出口；只有 `condition`、`classifier`、`router` 与 legacy `loop` 等显式控制流节点按分支配置渲染多个出口。数据映射与变量选择使用独立的数据输出列表。

### 可失败节点与 error 控制流端口（后续阶段）

错误恢复分支属于显式控制流能力，不应因节点“可能失败”而自动在画布上增加连接点。当前 V1 普通节点只显示默认控制出口；第 4 项动态错误分支完成后，只有用户显式配置恢复分支的节点才会渲染 `error` 出口。

- 规范来源是 `backend/app/core/nodes/catalog.py` 的 `FALLIBLE_NODE_TYPES` 与 `ERROR_HANDLE`；`_normalize_node_definition` 为这些节点标记 `fallible: true`。`error` 是控制流端口，**不**写入节点的数据 `outputs`，也不参与 `dataBindings`。
- 当前可失败节点：`llm`、`agent`、`api`、`tool`、`code`、`knowledge`、`search`、`table`、`file`、`file_parser`、`classifier`、`router`、`evaluator`、`translate`、`iteration`。纯逻辑/直通节点（`condition`、`template`、`variable`、`start`、`end` 等）不可失败，不暴露 `error` 端口。
- 前端 `apps/web/components/workflow/dynamic-outputs.ts` 依据 `FALLIBLE_BLOCK_TYPES` 为可失败节点追加 `error` 端口；`workflow-edge.tsx` 把 `sourceHandle == "error"` 的连线渲染为红色虚线，与正常控制流边区分。
- 执行语义与运行状态判定见 [执行引擎](WORKFLOW_EXECUTION_ENGINE.md)“错误分支与失败恢复执行语义”：失败节点只激活 `error` 出边；被接住的失败不计入运行失败。

### 分类器/路由器动态分支端口

分类器和路由器是动态分支节点：它们的控制流出端口不写在 catalog 的静态 `outputs` 里，而是按节点配置实时生成，与条件节点的 `ifElseConfig` 分支端口同构。

- 分类器：`categories`（兼容历史 `classes`）每项 `{id, name, keywords?, pattern?}` 生成一个出端口，端口 id 为分类 `id`（无 id 时用 `name`）。`ClassifierNodeHandler` 命中分类后用同一 id 作为 `selected_handles`，激活对应分支。
- 路由器：`routes` 每项 `{id, name, description?}` 生成一个出端口，端口 id 为 `router-{route_id}`（与 Copilot 编辑校验 `validate_router_handle` 归一化后的句柄一致）。`RouterNodeHandler` 在系统提示中列出可用分支 id 约束模型回复，并据此设置 `selected_handles`。
- 端口来源单一：前端 `dynamic-outputs.ts` 的 `buildClassifierPorts` / `buildRouterPorts` 与后端 `GraphPlanner._get_classifier_source_handles` / `_get_router_source_handles` 读取同一份配置字段、使用同一套 id 规则。动态端口节点（含此前未注册的 `classifier`）不再依赖 registry 静态 `outputs` 即可渲染端口。
- 严格性与兼容：声明分支后，出边 `sourceHandle` 必须命中已声明分支（或 `error`），否则保存/整流被拒；未声明任何分支时退化为直通节点，允许默认出边，兼容存量连法。
- 可达性诊断：`lint_workflow` 的 `unconnectedBranches` 列出已声明但未连线的分支（非阻断），提示该分支运行时永远不会被选中。设计细节见 [执行引擎](WORKFLOW_EXECUTION_ENGINE.md)“动态分支与可达性诊断”。

### 单节点测试规则

- 完整流程运行只收集开始节点 `variables`。
- 单节点执行或调试只收集当前节点 `runtimeInputs`；未声明时为兼容已有节点，暂回退读取 `inputs`。
- `runtimeInputs: []` 表示该节点可直接执行，不显示必填输入；这不会移除其控制流连接点。
- 新节点应显式声明 `runtimeInputs`，避免依赖兼容回退。

规范来源是 `backend/app/core/nodes/catalog.py`：它同时供节点 schema API 和工作流智能体读取。`apps/web/blocks/registry.ts` 是客户端展示投影，只保留图标、配色和专用字段控件，并在启动时以 `/workflows/node-schemas` 返回的规范 schema 覆盖端口、输出与 `runtimeInputs`。`apps/web/components/workflow/workflow-block.tsx` 统一渲染控制流端口；`apps/web/app/page.tsx` 根据 `runtimeInputs` 生成单节点执行弹窗。

节点间的值传递统一使用 `dataBindings`：`sourceNodeId` 指向上游节点，`sourceOutput` 指向 schema 中声明的输出字段（或通用 `output`），`targetField` 是当前节点配置路径。保存与完整运行会校验来源节点存在、已启用且位于上游路径；单节点调试不套用该图级校验。

单节点调试可携带临时 `pinnedStepOutputs`，以来源节点 ID 为键提供其模拟输出。节点面板只会为当前节点 `dataBindings` 中引用的来源展示该输入；该数据仅用于本次目标节点执行，进入与正常上游输出相同的映射解析链路，不会保存至工作流，也不会传给完整流程运行。需要具名 `sourceOutput` 时，模拟值应填写包含对应字段的 JSON。

`iteration` 使用专用的容器配置，而不是通用 JSON 键值表：可配置列表输入、最大迭代数、并发数和失败策略，并可初始化一个处理 `{{iteration.item}}` 的模板子图。该基础表单用于生成可执行的容器契约；完整的子图嵌套画布编辑仍在后续阶段。

`edit_workflow` 的 `add` 和 `edit` 操作均可传入顶层 `dataBindings`。编辑引擎先校验映射结构并规范化默认 `sourceOutput: "output"`，再在整批操作完成后由 `GraphPlanner` 校验来源节点、上游可达性和具名输出字段；因此工作流智能体可以生产与 UI 完全等价的数据流定义。

端口 schema 统一携带 `valueType`（`string`、`number`、`boolean`、`object`、`array`、`file`、`any`）。当前目录以渐进推断方式为已知输出和直接配置字段提供类型；当映射两端类型都明确且不兼容时，保存与完整运行会阻断。未知、动态或嵌套字段保持 `any`，后续再逐步扩展为完整的结构化类型系统。

## 一、文档目标

本节以"工具能力如何进入工作流"为中心，回答四件事：

1. 工作流里的能力来源有哪些。
2. 每类能力是静态注册还是动态发现。
3. `sim` 和 `dify` 如何处理用户新增的 `skill`、`custom tool`、`MCP` 工具。
4. 千智后续应如何把"节点库"收敛成"核心节点 + 动态工具生态"。

一句话结论：

- `sim` 和 `dify` 都不是"所有节点都动态注册"。
- 两者的共同模式都是"固定节点壳 + 动态能力源"。
- 千智不应继续把所有外部能力做成新的核心节点类型，而应把它们收敛到统一工具体系。

## 2026-07-06 前端注册节点与 Sim 对齐核查

本节只核查当前**前端仍注册**的节点，不包含已经从前端 palette/registry 拿掉的历史节点。

核查维度：

1. `reference-projects/sim/apps/sim/blocks/blocks` 是否存在同名 block。
2. 千智后端是否有对应 handler。
3. handler 是真实执行、简化执行，还是明确 stub/不支持。

### 1. 同名存在，且后端已有真实或半真实执行

| 千智前端节点 | Sim 同名 block | 当前判断 | 备注 |
| :--- | :--- | :--- | :--- |
| `agent` | `agent` | 部分对齐 | 节点名和多消息配置方向对齐；但 Qianzhi 仍有自己的 runtime 参数和 tool/skill 结构。 |
| `condition` | `condition` | 较高对齐 | IF/ELSE schema、分支输出字段已朝 Sim 兼容；`selectedPath` 仍是占位结构。 |
| `api` | `api` | 部分对齐 | 已有真实 HTTP 执行、重试和认证；但配置字段、输出模式和 Sim 仍有差异。 |
| `router` | `router` | 部分对齐 | 同类能力已接 LLM 路由；但输出结构、分支约束和配置细节未完全对齐。 |
| `wait` | `wait` | 部分对齐 | 有真实等待执行；当前是进程内 sleep，未对齐 Sim 的持久化暂停/恢复语义。 |
| `search` | `search` | 部分对齐 | 已支持 SearXNG 搜索、静态正文和按需动态增强；采用平台三层确定性契约，不等同于 Sim 或 Research Agent 的自主检索抽象。 |
| `translate` | `translate` | 部分对齐 | 已接 LLM 翻译；字段和执行主链可用，但仍偏简化实现。 |
| `evaluator` | `evaluator` | 部分对齐 | 已接 LLM 评分；输出与配置可用，但还不是 Sim 完整评估器能力。 |
| `knowledge` | `knowledge` | 部分对齐 | 已接真实知识库检索；但配置、检索模式和 Sim block 细节尚未完全统一。 |

### 2. 同名存在，但当前执行仍明显简化或不对齐

| 千智前端节点 | Sim 同名 block | 当前判断 | 备注 |
| :--- | :--- | :--- | :--- |
| `parallel` | `parallel` | 未对齐 | 当前 handler 只是静态返回“并行分支已汇合”，没有真实并行编排和汇合语义。 |
| `slack` | `slack` | 未对齐 | 当前只支持 webhook URL 发送，不是 Sim 里的正式集成能力。 |
| `gmail` | `gmail` | 未对齐 | 当前同样复用 webhook-only 通知逻辑，没有 Gmail OAuth / mail send 链路。 |
| `discord` | `discord` | 未对齐 | 当前也是统一 webhook 通知壳，属于能力占位，不是 Sim 那套集成执行。 |

### 3. 同名存在，但后端明确还是 stub / 不支持

| 千智前端节点 | Sim 同名 block | 当前判断 | 备注 |
| :--- | :--- | :--- | :--- |
| `human_in_the_loop` | `human_in_the_loop` | 未对齐 | 后端明确返回“需要持久化等待/恢复机制，当前尚未接入”。 |
| `tts` | `tts` | 未对齐 | 后端明确返回“尚未配置真实语音服务”。 |

### 4. 前端仍保留，但 Sim 里不是同名节点，只能做语义映射

| 千智前端节点 | Sim 中更接近的块 | 当前判断 | 备注 |
| :--- | :--- | :--- | :--- |
| `start` | `start_trigger` / `workflow_input` / `schedule` | 部分对齐 | 千智把多种入口收敛成统一 `start`，不是 Sim 的同名 block。 |
| `webhook` | `generic_webhook` / `webhook_request` | 部分对齐 | 千智是统一入口节点，命名和职责边界不同。 |
| `end` | `response` | 部分对齐 | 千智 `end` 更接近 Dify 风格终点；Sim 常见的是 `response`。 |
| `llm` | 无严格同名核心块 | 未对齐 | Sim 更偏 agent/integration 驱动，没有当前这类独立 `llm` 核心块。 |
| `code` | `function` | 部分对齐 | 能力相近，但命名、配置和返回协议不同。 |
| `template` | `response` / `function` / `variables` | 未对齐 | 当前是千智自定义的文本处理节点。 |
| `variable` | `variables` | 部分对齐 | 语义接近，但字段和执行契约未完全统一。 |
| `loop` | `loops` | 未对齐 | Sim 是 `loops` 复数 block；千智当前 `loop` handler 还是简化版，只直接走 `done`。 |
| `iteration` | 无直接同名块 | 未对齐 | 当前只是复用 loop 简化逻辑，不是独立的 Sim 语义实现。 |
| `datetime` | 无直接同名块 | 特批保留 | 这是千智保留的自有节点，不要求和 Sim 同名对齐。 |

### 当前结论

如果按“前端注册的节点，执行逻辑已经和 Sim 对齐了吗”来判断，可以分三层：

1. **可继续保留并逐步修正**  
   `agent`、`condition`、`api`、`router`、`wait`、`search`、`translate`、`evaluator`、`knowledge`

2. **前端虽然还挂着，但执行逻辑明显只是占位或简化版**  
   `parallel`、`slack`、`gmail`、`discord`、`human_in_the_loop`、`tts`

3. **不是 Sim 同名节点，只能按语义映射处理**  
   `start`、`webhook`、`end`、`llm`、`code`、`template`、`variable`、`loop`、`iteration`、`datetime`

后续如果要进入逐个改造，建议优先顺序是：

1. `parallel`、`human_in_the_loop`、`tts`、`slack/gmail/discord`
2. `loop`、`iteration`
3. `agent`、`api`、`router`、`knowledge`
4. `start` / `webhook` / `end` / `code` / `variable` 的语义映射收口

## 2026-07-06 可继续保留并逐步修正节点的详细对齐项

本节只展开上一节中“可继续保留并逐步修正”的节点：

- `agent`
- `condition`
- `api`
- `router`
- `wait`
- `search`
- `translate`
- `evaluator`
- `knowledge`

写法原则：

1. 只记录当前仓库代码里能直接确认的事实。
2. 每个节点拆成：
   - 当前实现现状
   - 已对齐点
   - 需要对齐点
3. 后续节点改造，以本节为准逐条消项。

### `agent`

#### 当前实现现状

- 前端节点定义在 `apps/web/blocks/registry.ts`，核心字段是：
  - `messages`
  - `model`
  - `tools`
  - `skills`
  - `executionMode`
  - `maxSteps`
  - `reasoningEffort`
  - `verbosity`
  - `thinkingLevel`
  - `memoryType`
  - `conversationId`
  - `slidingWindowSize`
  - `slidingWindowTokens`
  - `temperature`
  - `responseFormat`
  - `previousInteractionId`
- 后端 schema 在 `backend/app/core/nodes/catalog.py`，字段集合基本跟前端一致。
- 执行器在 `backend/app/core/nodes/handlers/_agent.py`：
  - 读取 `messages` 作为主输入。
  - 兼容旧字段 `instruction` / `prompt`。
  - 调用 `AgentRuntimeRunRequest`，把 `conversationId`、`memoryType`、`executionMode` 等传给 runtime。

#### 已对齐点

- 前后端都已经从旧的单 `instruction` 结构切到 `messages` 主结构。
- 已具备 Sim 风格的多角色消息输入，而不是只有单提示词。
- 已支持模型、工具、技能、记忆、推理强度、thinking/verbosity 这类 Agent 运行参数。

#### 需要对齐点

- Sim 的 `agent.ts` 还包含文件输入能力：
  - `attachmentFiles`
  - `files`
  - `normalizeFileInput`
  - 当前千智前端/后端 agent 节点定义里没有这组字段。
- Sim 的 `agent.ts` 是围绕 provider credential / model capability 动态显隐组织的：
  - 例如 `MODELS_WITH_REASONING_EFFORT`
  - `MODELS_WITH_VERBOSITY`
  - `MODELS_WITH_THINKING`
  - 当前千智只是静态渲染这些字段，没有按模型能力做真实动态约束。
- Sim 的 `agent.ts` 使用 `tool-input`，并且工具能力来自 block/tool registry；
  当前千智前端 `tool-selector` 仍是 `node-panel.tsx` 里的静态工具列表，不是从统一 registry 动态生成。
- Sim 的 agent 输出约定是：
  - `content`
  - `model`
  - `tokens`
  - `toolCalls`
  - 以及可选结构化字段
  当前千智后端 `AgentNodeHandler` 返回：
  - `output`
  - `model`
  - `tokens`
  - `toolCalls`
  - `structured`
  字段名还没完全和 Sim 输出约定收口。
- 当前千智后端还保留了 `instruction` / `prompt` 兼容分支；
  后续若继续对齐 Sim，应逐步把它们降级为兼容字段，而不是主写入路径。

### `condition`

#### 当前实现现状

- 前端定义在 `apps/web/blocks/registry.ts`，核心字段是 `ifElseConfig`，编辑器类型是 `condition-builder`。
- 后端 schema 也使用 `ifElseConfig`，并且明确要求 `_targetBranches`、`logical_operator`、`cases`。
- 执行器在 `backend/app/core/nodes/handlers/_condition.py`：
  - 调用 `evaluate_condition_branch(...)`
  - 返回：
    - `conditionResult`
    - `selectedPath`
    - `selectedOption`
    - 兼容字段 `matched`
    - `selectedHandle`

#### 已对齐点

- 输出字段已经朝 Sim `condition.ts` 的结构对齐：
  - `conditionResult`
  - `selectedPath`
  - `selectedOption`
- 分支配置不再是简单 true/false 文本，而是 Dify/Sim 可兼容的结构化条件配置。

#### 需要对齐点

- Sim 的 `condition.ts` 前端输入字段叫 `conditions`，类型是 `condition-input`；
  当前千智前后端统一采用 `ifElseConfig`，字段名仍未对齐到 Sim 命名。
- 当前 `ConditionNodeHandler` 里 `selectedPath` 仍然是占位对象：
  - `blockId: ""`
  - `blockType: ""`
  - `blockTitle: ""`
  还没有填充真实下游节点信息。
- 当前条件执行逻辑的真实判断依赖 `evaluate_condition_branch(...)`；
  文档里后续要把它与 Sim 的 `condition-input` 表达方式做一层稳定映射，否则前端和执行器仍然是“结构相似、实现不同”。

### `api`

#### 当前实现现状

- 前端定义在 `apps/web/blocks/registry.ts`，字段包括：
  - `url`
  - `method`
  - `headers`
  - `params`
  - `pathParams`
  - `body`
  - `formData`
  - `useInput`
  - `cookies`
  - `authentication`
  - `authUsername`
  - `authPassword`
  - `saveTo`
  - `output`
  - `timeout`
  - `retries`
  - `retryDelayMs`
  - `retryMaxDelayMs`
  - `retryNonIdempotent`
- 后端执行器在 `backend/app/core/nodes/handlers/_api.py`，已实现真实 HTTP 请求、路径参数替换、query/header/body/formData、认证、超时、重试。

#### 已对齐点

- 节点能力边界和 Sim 的 `api.ts` 一致，都是“任意 HTTP API 请求”。
- 已支持 URL、Method、Query Params、Headers、Body、Timeout、Retries 等核心能力。
- 已自动附加默认 headers，这一点和 Sim `api.ts` 文档描述一致。

#### 需要对齐点

- Sim 的 `api.ts` 用的是更结构化的输入模型：
  - `params` 是 `table`
  - `headers` 是 `table`
  - `body` 是 `code`
  当前千智前端仍主要是 `textarea` / `input` 风格。
- Sim 的 `api.ts` 输入输出约定是：
  - 输入：`url`、`method`、`headers`、`body`、`params`、`timeout` 等
  - 输出：`data`、`status`、`headers`
  当前千智后端返回：
  - `output`
  - `status`
  - `headers`
  输出主字段名仍与 Sim 的 `data` 不一致。
- 当前千智额外引入了：
  - `pathParams`
  - `useInput`
  - `cookies`
  - `authentication`
  - `authUsername`
  - `authPassword`
  - `saveTo`
  - `output` 选择模式
  这些是千智扩展，不是当前 Sim `api.ts` 的主表单结构。
- Sim 的 `api.ts` 明确通过 `tools.access = ['http_request']` 走统一工具协议；
  千智虽然也标了 `http_request`，但真实执行是直接在 `ApiNodeHandler` 发 `httpx` 请求，不是通过统一 tool registry 执行。

### `router`

#### 当前实现现状

- 前端定义在 `apps/web/blocks/registry.ts`，字段非常少：
  - `systemPrompt`
  - `model`
  - `temperature`
- 后端执行器在 `backend/app/core/nodes/handlers/_router.py`：
  - 用 LLM 分析输入
  - 直接返回模型文本作为 `selectedPath`

#### 已对齐点

- 已有真实 LLM 路由执行，不是纯静态分支。
- 节点用途和 Sim router 一致，都是让模型做路径选择。

#### 需要对齐点

- Sim 有两套 router：
  - `RouterBlock`（legacy）
  - `RouterV2Block`（port-based routing）
  当前千智只有一套极简 router。
- Sim router 至少包含：
  - `prompt` / `context`
  - `routes`
  - `model`
  以及自动生成的系统提示词。
  当前千智前端只有 `systemPrompt`、`model`、`temperature`，没有显式的 route 描述输入。
- Sim router 输出包含：
  - `selectedPath`
  - `selectedRoute`
  - `reasoning`（v2）
  当前千智后端只把模型原始文本塞进 `selectedPath` / `output`，没有结构化 `selectedRoute` 或 `reasoning`。
- 当前 `RouterNodeHandler` 返回的 `selectedPath` 实际是字符串；
  但 Sim 的 `selectedPath` 是一个包含 `blockId` / `blockType` / `blockTitle` 的对象。

### `wait`

#### 当前实现现状

- 前端定义字段：
  - `timeValue`
  - `timeUnit`
- 后端执行器 `backend/app/core/nodes/handlers/_wait.py`：
  - 直接 `asyncio.sleep(seconds)`
  - 最大等待 300 秒
  - 返回 `waitDuration`、`status`

#### 已对齐点

- 已有真实等待行为，不是占位节点。
- 5 分钟上限与 Sim `wait.ts` 的 in-process 上限方向一致。

#### 需要对齐点

- Sim `wait.ts` 还有 `async` 开关。
- Sim 同时区分：
  - `timeUnit`
  - `timeUnitLong`
  当前千智只有一个 `timeUnit`。
- Sim 长等待可落盘恢复，并返回 `resumeAt`；
  当前千智只有进程内 sleep，没有异步暂停/恢复机制，也没有 `resumeAt` 输出。

### `search`

#### 当前实现现状

- 前端只有一个字段：`query`
- 后端执行器 `backend/app/core/nodes/handlers/_search.py`：
  - 强依赖 `TAVILY_API_KEY` 或节点 `apiKey`
  - 固定请求 `https://api.tavily.com/search`
  - 返回 `results` 和文本 `output`

#### 已对齐点

- 已有真实搜索请求。
- 基本输入就是查询词，这一点和 Sim `search.ts` 一致。

#### 需要对齐点

- Sim `search.ts` 的工具接入是：
  - `tools.access = ['search_tool']`
  - 输出包括：
    - `results`
    - `query`
    - `totalResults`
    - `source`
    - `cost`
- 当前千智后端输出只有：
  - `results`
  - `output`
  缺少 `query`、`totalResults`、`source`、`cost` 这些字段。
- Sim 文档语义是“Search the web ($0.01 per search)”；
  当前千智实现固定绑定 Tavily，但前端和输出层没有把这个 provider/cost 语义显式暴露出来。
- 当前前端 schema 没有 `maxResults` 等参数，但后端实现里实际支持 `maxResults`。
  前后端节点字段仍不完全一致。

### `translate`

#### 当前实现现状

- 前端字段：
  - `text`
  - `targetLanguage`
  - `model`
- 后端执行器 `backend/app/core/nodes/handlers/_translate.py`：
  - 读取 `text`
  - 拼接翻译 prompt
  - 用 LLM 返回译文

#### 已对齐点

- 节点职责与 Sim `translate.ts` 一致，都是通过 LLM 做翻译。
- 目标语言和模型两个核心维度已具备。

#### 需要对齐点

- Sim `translate.ts` 把主文本字段命名为 `context`；
  当前千智前端/后端使用的是 `text`。
- Sim 把系统提示词生成逻辑放到隐藏字段 `systemPrompt`；
  当前千智是在 handler 里直接拼 prompt，没有显式节点字段承载。
- Sim 输出是：
  - `content`
  - `model`
  - `tokens`
  当前千智后端输出只有：
  - `output`
  - `model`
  缺少 `content` / `tokens` 对齐。

### `evaluator`

#### 当前实现现状

- 前端字段：
  - `content`
  - `metrics`
  - `model`
  - `temperature`
- 后端执行器 `backend/app/core/nodes/handlers/_evaluator.py`：
  - 解析 `metrics`
  - 生成评估 prompt
  - 返回原始文本和解析后的 `scores`

#### 已对齐点

- 节点职责与 Sim `evaluator.ts` 一致，都是“按指标评分”。
- 已使用 LLM 执行真实评估，而不是固定规则打分。

#### 需要对齐点

- Sim `evaluator.ts` 的 `metrics` 是专门的 `eval-input` 结构；
  当前千智前端仍让用户直接填 JSON/文本。
- Sim 会根据 metrics 生成严格的结构化 response format；
  当前千智只是让模型返回 JSON，并在后端尝试 `json.loads`，约束力度更弱。
- Sim 输出除了文本，还期望按 metric 名生成结构化字段；
  当前千智后端统一放到 `scores`，没有把各 metric 提升成稳定顶层输出字段。

### `knowledge`

#### 当前实现现状

- 前端字段：
  - `knowledgeBaseId`
  - `query`
  - `retrievalMethod`
  - `topK`
  - `scoreThreshold`
- 后端执行器 `backend/app/core/nodes/handlers/_knowledge.py`：
  - 只做检索
  - 调 `KnowledgeService.retrieve(...)`
  - 返回 `documents`
  - 不包含文档 CRUD

#### 已对齐点

- 已接真实知识库检索。
- 检索主链包含知识库选择、query、topK、scoreThreshold 等核心参数。

#### 需要对齐点

- Sim `knowledge.ts` 不是只有检索，而是统一 `operation` 多操作块：
  - `search`
  - `list_documents`
  - `get_document`
  - `create_document`
  - `upsert_document`
  - `delete_document`
  - `list_chunks`
  - `upload_chunk`
  - `update_chunk`
  - `delete_chunk`
  - `list_tags`
  - `list_connectors`
  - `get_connector`
  - `trigger_sync`
- 当前千智前端/后端知识节点只覆盖了 `search/retrieve` 子集。
- Sim 的字段命名也不同：
  - `knowledgeBaseSelector`
  - `manualKnowledgeBaseId`
  - `operation`
  - `tagFilters`
  - `rerankerEnabled`
  - `rerankerModel`
  等
  当前千智没有这套操作模式和 rerank/tag filter 结构。
- 因此知识节点虽然“方向对齐”，但距离 Sim 的 block 能力面还差一个数量级。

## 二、当前架构（2026-06-28）

### 目录结构

```
backend/app/core/nodes/
├── __init__.py        # 包入口
├── base.py            # NodeContext/NodeResult 数据类
├── utils.py           # 共享工具函数（render_template, evaluate_condition 等）
├── catalog.py         # 节点 schema 定义（copilot 动态注册提示词的数据源）
├── registry.py        # 运行时注册表（handler 实例 → execute 调用）
└── handlers/          # 所有节点 handler（每个节点一个文件）
    ├── __init__.py    # 统一导出（对外接口不变）
    ├── _base.py       # BaseNodeHandler 基类 + 工具函数
    ├── _start.py      # StartNodeHandler, WebhookNodeHandler, Patched 版本
    ├── _agent.py      # AgentNodeHandler
    ├── _llm.py        # LlmNodeHandler
    ├── _api.py        # ApiNodeHandler（HTTP 请求）
    ├── _code.py       # CodeNodeHandler（Docker 沙箱）
    ├── _template.py   # TemplateNodeHandler
    ├── _condition.py  # ConditionNodeHandler
    ├── _loop.py       # LoopNodeHandler, IterationNodeHandler
    ├── _variable.py   # VariableNodeHandler, VarAggNodeHandler, ParamExtractNodeHandler
    ├── _classifier.py # ClassifierNodeHandler
    ├── _datetime.py   # DatetimeNodeHandler
    ├── _calculator.py # CalculatorNodeHandler
    ├── _knowledge.py  # KnowledgeNodeHandler
    ├── _router.py     # RouterNodeHandler（LLM 智能路由）
    ├── _wait.py       # WaitNodeHandler（延迟等待）
    ├── _search.py     # SearchNodeHandler（网络搜索）
    ├── _translate.py  # TranslateNodeHandler（翻译）
    ├── _evaluator.py  # EvaluatorNodeHandler（LLM 评分）
    ├── _notify.py     # NotifyNodeHandler + 5 个渠道子类
    └── _stubs.py      # 10 个 stub handler
```

### 动态注册链路

```
catalog.py (NODE_CATALOG dict)
    ↓
node_catalog.py::build_exposed_node_catalog()  — 读 NODE_CATALOG，生成分类摘要
    ↓
copilot_payload.py::render_node_catalog()  — 渲染为文本写入主智能体 system prompt
    ↓
LLM 看到节点类型列表 → 需要 config 详情时调用 get_block_type_metadata 工具
```

### 新增节点三步走

1. `handlers/_xxx.py` — 写执行逻辑
2. `handlers/__init__.py` — 导出
3. `registry.py` — 注册
4. `catalog.py` — schema（copilot 动态提示词）

前端 `registry.ts` 的 schema 是可选的（用户在画布上手动添加节点时才需要）。

---

## 二、工具能力分层

建议把工作流能力分成 4 层。

### 1. 内置核心节点

这是流程骨架，必须由产品自己维护。

典型类型：

- `starter`
- `webhook`
- `llm`
- `agent`
- `knowledge`
- `condition`
- `template`
- `variable`
- `json`
- `list`
- `code`
- `end`

特点：

- 画布上有固定节点壳。
- 前端配置面板和后端执行器都要长期维护。
- Copilot 必须稳定理解其 schema。

### 2. 内置工具节点

这是“统一外部能力入口”，而不是每个系统一个核心节点。

典型类型：

- `tool`
- `api`
- 后续可扩到 `trigger-plugin`

特点：

- 节点壳是静态的。
- 节点内部挂载的 provider / tool / 参数 schema 可以动态变化。

### 3. Workspace 级动态工具

这是用户或工作区管理员新增的能力，通常存在数据库中。

典型来源：

- `custom tool`
- `skill`
- 工作区级凭据绑定后的 provider 能力

特点：

- 不是新增一个新的节点类型。
- 而是让已有的 `tool` / `agent` / Copilot 在当前 workspace 内感知到新能力。

### 4. MCP 工具 / 外部协议工具

这是通过统一协议接入的能力层。

典型来源：

- 外部 MCP server 暴露的 tools
- 把工作流自身发布成 MCP tool

特点：

- schema 动态发现。
- 权限、预算、缓存、同步要单独治理。

---

## 三、内置节点对照

这一节只看“平台自带、承担流程语义”的节点，不把 Gmail、Slack、Notion 这类集成型工具块混进来。

先给一个判断标准：

- 如果它定义的是流程骨架、分支、循环、结束、LLM 推理、变量传递，这属于内置节点。
- 如果它本质上是在调用某个外部系统能力，即使在画布上表现成 block，也更适合归到工具能力层。

### 3.1 千智当前内置节点

千智当前后端节点目录在 `backend/app/core/nodes/catalog.py`，已经明确写死了一批内置节点。

按能力可分为：

1. 触发入口
- `starter`
- `webhook`

2. AI 推理
- `llm`
- `agent`
- `classifier`
- `param-extract`

3. 流程控制
- `condition`
- `loop`
- `iteration`
- `parallel`
- `error`
- `end`

4. 数据与转换
- `template`
- `code`
- `variable`
- `var-agg`
- `datetime`
- `calculator`

5. 外部能力入口
- `http`
- `tool`

这里最重要的一点是：

- 千智现在其实已经把 `http`、`tool` 单独抽成统一入口了。
- 这个方向是对的，后面不应该再把每个外部系统都做成新的核心 node type。

补充说明：

- 当前代码里的开始节点已统一收敛为 `start`。
- 这里保留“开始节点”这个语义描述，但后续技术实现和注册逻辑都应以 `start` 为准。

### 3.2 Dify 的内置节点

`Dify` 前端固定 node 壳映射在 `reference-projects/dify/web/app/components/workflow/nodes/components.ts`，可视为它当前主工作流支持的内置节点集合。

按能力可分为：

1. 触发入口
- `start`
- `trigger-schedule`
- `trigger-webhook`
- `trigger-plugin`

2. 输出终点
- `end`
- `answer`

3. AI 推理
- `llm`
- `agent`
- `knowledge-retrieval`
- `question-classifier`
- `parameter-extractor`
- `document-extractor`

4. 流程控制
- `if-else`
- `iteration`
- `loop`
- `human-input`

5. 数据与转换
- `code`
- `template-transform`
- `variable-assigner`
- `variable-aggregator`
- `assigner`
- `list-operator`
- `datasource`
- `knowledge-index`

6. 外部能力入口
- `http-request`
- `tool`

`Dify` 的关键特征是：

- 内置节点集合是固定的，前端 UI 壳和配置面板都是代码注册。
- 后端不是手写一个 `if/else` 列表，而是通过 `reference-projects/dify/api/core/workflow/node_factory.py` 统一导入 `graphon.nodes` 和 `core.workflow.nodes`，让节点类自注册。
- 也就是说，`Dify` 是“代码级动态装配”，不是“用户运行时随便新增任意 node type”。

### 3.3 Sim 的内置节点

`Sim` 要比 `Dify` 更容易看花，因为它把“流程节点”和“集成工具块”都放进了 `blocks/registry.ts`。

从 block category 来看，它分成：

- `blocks`
- `tools`
- `triggers`

其中真正该对标“内置节点”的，主要是 `blocks` 和一小部分 `triggers` 里的基础流程块。

可以抽出这几类：

1. 触发入口
- `starter`
- `manual_trigger`
- `input_trigger`
- `api_trigger`
- `chat_trigger`
- `schedule`
- `generic_webhook`

2. AI 与推理
- `agent`
- `knowledge`
- `search`
- `evaluator`
- `image_generator`
- `vision`

3. 流程控制
- `condition`
- `router`
- `response`
- `human_in_the_loop`
- `workflow`
- `wait`

4. 数据与转换
- `function`
- `file`
- `variables`
- `table`
- `translate`
- `thinking`
- `memory`
- `note`
- `logs`

5. 外部能力统一入口
- `api`
- `mcp`
- 以及部分数据库/协议类 block，例如 `postgresql`、`mysql`、`ssh`、`sftp`、`smtp`

这里要特别说明两点：

1. `Sim` 的 `tools` category 不是“内置流程节点”，而是“集成型工具块”
例如 Gmail、Slack、Google Sheets、GitHub、Notion。

2. `Sim` 的 `blocks` category 里也混入了一些“可被视为工具入口”的 block
例如 `api`、`mcp`、数据库类 block。说明它的历史演进里，“节点”和“工具”边界没有完全收敛。

### 3.4 三方对照后的结论

如果只看“值得千智先对接的内置节点能力”，三方交集其实比较清晰。

第一层，最核心、必须优先对齐的内置节点是：

- 开始/触发：`starter` / `start`
- 结束/响应：`end` / `response` / `answer`
- LLM：`llm`
- Agent：`agent`
- 条件分支：`condition` / `if-else` / `router`
- 循环：`loop` / `iteration`
- 代码执行：`code` / `function`
- 模板转换：`template` / `template-transform`
- 变量处理：`variable` / `variable-assigner` / `variable-aggregator`
- 知识检索/知识输入：`knowledge` / `knowledge-retrieval`
- 工具调用入口：`tool` / `http` / `api`

第二层，可以作为增强能力，但不必第一阶段就完全对齐：

- `human-input`
- `document-extractor`
- `list-operator`
- `parallel`
- `error`
- `datetime`
- `calculator`
- `wait`
- `mcp`

第三层，不建议继续作为“核心节点类型”扩张：

- Gmail / Slack / GitHub / Notion / Google Sheets 这类面向具体 SaaS 的 block

这些能力更适合放进：

- `tool` 节点
- `agent.tools`
- MCP 动态工具目录

### 3.5 对千智的直接建议

如果我们现在先做“内置节点能力对接”，推荐先收敛成一套最小稳定集合：

1. 触发与结束
- `start`
- `webhook`
- `end`

2. AI 核心
- `llm`
- `agent`
- `classifier`
- `param-extract`

3. 编排控制
- `condition`
- `loop`
- `iteration`

4. 数据处理
- `template`
- `code`
- `variable`
- `var-agg`

5. 统一外部能力入口
- `http`
- `tool`

这套集合的好处是：

- 能覆盖 `Dify` 和 `Sim` 的主要工作流骨架能力。
- 不会过早把外部集成做成几十个 node type。
- 后续接 `skill`、MCP、custom tool 时，依然可以挂到 `tool` / `agent` 体系，不会推翻节点模型。

### 3.6 内置节点对齐进度（2026-06-28 更新）

| 状态 | 含义 |
| :--- | :--- |
| 已完成 | 定义、注册、执行逻辑、catalog schema、前端 schema 全部就绪 |
| stub | 有 handler + catalog + 前端 schema，但执行逻辑为占位（待实现） |
| 未开始 | 仅调研，尚未实现 |

| 节点 | 对齐目标 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| `start` | Sim `start_trigger` / Dify `START` | **已完成** | 支持变量定义、必填校验、默认值回退 |
| `webhook` | Sim `generic_webhook` | **已完成** | 继承 start |
| `end` | Sim `response` / Dify `END` | **已完成** | 支持 outputs 列表、模板渲染 |
| `llm` | Sim `agent`(llm 部分) / Dify `LLM` | **已完成** | 模型调用、多轮对话、视觉、结构化输出 |
| `agent` | Sim `agent` / Dify `AGENT` | **已完成** | 工具调用、runtime、多步骤 |
| `code` | Sim `function` / Dify `CODE` | **已完成** | Docker 沙箱、JS/Python |
| `template` | Dify `TEMPLATE_TRANSFORM` | **已完成** | Jinja2 模板 |
| `api` | Sim `api` / Dify `HTTP_REQUEST` | **已完成** | 对齐 Sim：query params、path params、form data、retry、body 大小限制 |
| `condition` | Sim `condition` / Dify `IF_ELSE` | **已完成** | 多条件比较、嵌套 |
| `variable` | Sim `variables` / Dify `VARIABLE` | **已完成** | 变量读写 |
| `knowledge` | Sim `search` / Dify `KNOWLEDGE_RETRIEVAL` | **已完成** | 检索 API |
| `datetime` | 千智独有 | **已完成** | 时区/格式化 |
| `calculator` | Sim `evaluator` 简化版 | **已完成** | 数学表达式求值 |
| `router` | Sim `router` | **已完成** | LLM 智能路由选分支 |
| `wait` | Sim `wait` | **已完成** | 延迟等待（上限 5 分钟） |
| `search` | Sim `search` | **已完成** | SearXNG 搜索 + 静态正文 + 按需动态增强 |
| `translate` | Sim `translate` | **已完成** | LLM 翻译 |
| `evaluator` | Sim `evaluator` | **已完成** | LLM 按指标评分 |
| `loop` / `iteration` | Sim `condition`(loop) / Dify `ITERATION` | **已完成** | 简化版循环 |
| `classifier` | Dify `QUESTION_CLASSIFIER` | **已完成基础版** | 关键词、示例和正则确定性分类；非 LLM 语义分类 |
| `parallel` | Dify `PARALLEL` | **stub** | 并行分支汇合 |
| `error` | 千智独有 | **stub** | 错误降级 |
| `var-agg` | Dify `VARIABLE_AGGREGATOR` | **已完成基础版** | 分支变量聚合 |
| `param-extract` | Dify `PARAMETER_EXTRACTOR` | **已完成基础版** | 配置参数、正则和标签提取 |
| `tool` | Sim `tool` / Dify `TOOL` | **已完成基础版** | 统一 Agent Tool Registry 调用；后台不加载需要个人可信 actor 的 Connection 动作 |
| `human_in_the_loop` | Sim `human_in_the_loop` / Dify `HUMAN_INPUT` | **stub** | 人工审批 |
| `tts` | Sim `tts` | **stub** | 文本转语音 |
| `json` / `list` | 千智独有 | **已完成基础版** | JSON parse/get/set/stringify 与列表规范化、切片、连接等 |
| `subflow` | 千智独有 | **stub** | 子流程 |
| `file-search` | Sim `file` / Dify `DOCUMENT_EXTRACTOR` | **stub** | 文件检索 |
| `weather` | 千智独有 | **stub** | 天气查询 |
| `notify` (×5) | 千智独有 | **stub** | Slack/Gmail/WeCom/Discord/Email |

### 3.7 已删除节点

| 节点 | 原因 |
| :--- | :--- |
| `http` | 与 `api` 完全重复（`HttpNodeHandler` 直接继承 `ApiNodeHandler`），已删除。前端 `page.tsx` 保留兼容映射。 |

---

## 四、Sim 的实现方式

### 4.1 核心结论

Sim 不是全动态系统。它的核心 block 和核心 tool 仍然是代码注册表，但 workspace 级工具能力是动态扩展的。

可以把它概括成：

- 核心 block：静态注册
- 内置 tool：静态注册
- custom tool：动态入库
- skill：动态入库 + 内置模板混合
- MCP：动态 server / dynamic tool metadata

### 4.2 内置 block：静态注册

Sim 的 block registry 是显式代码注册，不是运行时从数据库自动拼出来。

关键点：

- `reference-projects/sim/apps/sim/blocks/registry.ts`
- `BLOCK_REGISTRY: Record<string, BlockConfig>`

这意味着：

- 新 block 类型必须写代码。
- UI 外观、subBlocks、输入输出、模板、meta 都在代码里定义。
- Copilot 和工作流编辑器围绕这份 registry 工作。

### 4.3 内置 tool：静态注册

Sim 的内置工具同样是显式 import 后进入总 registry。

关键点：

- `reference-projects/sim/apps/sim/tools/registry.ts`

这意味着：

- 一个内置 Gmail/Slack/GitHub 工具不是“运行时发现”的。
- 它先是代码里的 tool definition，然后才被 Copilot 和 runtime 暴露。

### 4.4 Custom Tool：workspace 级动态能力

Sim 对用户手动新增工具的做法，不是创建一个新 block type，而是把工具当作工作区数据。

关键点：

- API：`reference-projects/sim/apps/sim/app/api/tools/custom/route.ts`
- 持久化：`reference-projects/sim/apps/sim/lib/workflows/custom-tools/operations.ts`

存储结构的核心字段：

- `title`
- `schema`
- `code`
- `workspaceId`
- `userId`

这说明 Sim 的 custom tool 本质是：

- 一个动态工具定义
- 附带执行代码
- 附带输入 schema
- 作用域是 workspace

重要含义：

- 用户“手动添加工具”后，不是多了一个新的画布节点类别。
- 而是已有的工具系统在当前 workspace 多了一个可调用项。

### 4.5 Skill：workspace 级动态说明能力

Sim 的 skill 也是动态对象，但它和 custom tool 不一样。

关键点：

- API：`reference-projects/sim/apps/sim/app/api/skills/route.ts`
- 持久化：`reference-projects/sim/apps/sim/lib/workflows/skills/operations.ts`

核心字段：

- `name`
- `description`
- `content`
- `workspaceId`

同时它还有 built-in skill 模板：

- `BUILTIN_SKILLS`
- `listSkills({ includeBuiltins })`

这说明 skill 在 Sim 里的角色不是“新的执行节点”，而是：

- 供 Copilot / agent 读取的一段能力说明或策略说明
- 可以是代码内置模板
- 也可以是 workspace 自定义内容

更关键的是，Copilot 上下文会显式把 workspace skills 暴露出来：

- `reference-projects/sim/apps/sim/lib/copilot/chat/workspace-context.ts`

也就是说：

- skill 的核心用途是进入上下文和能力目录
- 不是直接替代 block registry

### 4.6 MCP：动态 server 和动态 tool metadata

Sim 的 MCP 不是简单“存一个地址就完了”，而是有一套完整的 server/tool 生命周期。

关键点：

- schema 生成：`reference-projects/sim/apps/sim/lib/mcp/workflow-tool-schema.ts`
- 生命周期：`reference-projects/sim/apps/sim/lib/mcp/orchestration/workflow-mcp-lifecycle.ts`

这里至少做了 5 类事情：

1. 把工作流输入格式转成 MCP tool input schema  
2. 校验 workflow 是否可发布为 MCP tool  
3. 限制一个 server 上的 tool 数量和 schema 元数据预算  
4. 用锁避免并发更新 server/tool 时打架  
5. 发布变更事件和审计日志

这说明 Sim 的 MCP 不是一个“节点类型”，而是一种协议化工具来源。

对“用户手动添加 MCP 工具”的处理方式是：

- 用户注册 server
- server 暴露 tools
- 工作流里的能力目录动态感知这些 tools
- 运行时通过 MCP bridge/metadata 调用

所以 MCP 依旧属于“动态工具层”，不是“新增节点类型”。

### 4.7 Sim 的总模式

Sim 实际上采用的是这套结构：

| 层 | 形式 | 注册方式 |
| :--- | :--- | :--- |
| block | 画布核心节点 | 静态代码注册 |
| builtin tool | 内置工具 | 静态代码注册 |
| custom tool | 工作区级动态工具 | 数据库存储 |
| skill | 工作区级动态说明能力 | 内置模板 + 数据库存储 |
| MCP tool | 协议化动态工具 | server/tool 动态发现 |

---

## 五、Dify 的实现方式

### 5.1 核心结论

Dify 也不是全动态节点系统。它是“静态节点壳 + 动态 provider/plugin”。

### 5.2 前端节点壳：静态注册

关键点：

- `reference-projects/dify/web/app/components/workflow/nodes/components.ts`

这里明确维护了：

- `NodeComponentMap`
- `PanelComponentMap`

说明：

- `llm`
- `tool`
- `data-source`
- `trigger-plugin`
- `http`
- `agent`

这些前端壳都是固定组件，不是运行时自动出现。

### 5.3 后端节点类：注册式发现

关键点：

- `reference-projects/dify/api/core/workflow/node_factory.py`

Dify 的后端比 Sim 更进一步，它不是手写一个大 mapping 常量，而是：

- import `graphon.nodes`
- import `core.workflow.nodes`
- 通过类自注册进入 live registry

但注意，这仍然不是“用户运行时定义任意新节点”。

它只是：

- 代码级节点类通过 import side effect 注册
- factory 运行时读取 live registry

所以 Dify 是“代码模块动态装配”，不是“终端用户动态建新节点类型”。

### 5.4 Dify 真正动态的是 provider/plugin/tool

关键点：

- `reference-projects/dify/api/core/workflow/node_runtime.py`

`tool` 节点运行时会根据：

- `provider_type`
- `provider_id`
- `provider_name`
- `plugin_id`

去解析真正可调用的工具。

这说明：

- `tool` 节点壳固定
- 节点里挂什么 provider/tool 是动态的

同理：

- `trigger-plugin` 是固定节点壳
- 具体触发器来自插件元数据

所以 Dify 的“用户新增插件工具”路径，和 Sim 的总体思路是一致的：

- 固定少量节点壳
- 动态加载壳内可选能力

---

## 六、对千智的直接启发

### 6.1 不要把新增能力等同于新增节点类型

用户新增：

- MCP 工具
- Skill
- Custom tool
- 第三方 SaaS provider

都不应该自动变成一个新的核心节点类型。

更合适的做法是：

- 节点壳仍然由我们控制
- 节点内部可选能力动态发现

### 6.2 千智建议的能力模型

建议把千智工作流能力收敛成下表：

| 类别 | 建议形式 | 注册方式 |
| :--- | :--- | :--- |
| 核心节点 | `starter/llm/agent/condition/...` | 代码注册 |
| 统一工具入口 | `tool` 节点 | 代码注册 |
| 自定义工具 | workspace tool record | DB 动态 |
| skill | workspace skill / builtin skill | 内置模板 + DB 动态 |
| MCP 工具 | MCP server + tool metadata | 动态发现 |
| 外部触发器 | `trigger-plugin` 节点壳 + provider | 节点壳静态，provider 动态 |

---

## 七、千智当前状态

### 7.1 当前已完成

千智当前已经有一个不错的基础：

- 内置节点目录：`backend/app/core/nodes/catalog.py`
- Copilot 编辑协议：`backend/app/core/agent/tools/edit_workflow/`
- 节点配置可写入 `node.config`
- `llm` 节点的 `systemPrompt/model/contextEnabled/contextVariable/visionEnabled/visionVariable/structuredOutputEnabled/responseFormat/temperature/maxTokens` 等字段已在 catalog 中显式定义
- `code` 节点的 `code/language/timeoutSeconds` 字段已按当前 schema 显式定义
- 带输入端口的节点支持 `useUpstreamInput`，用于控制是否把连线上游输出作为当前节点输入；关闭后连线只控制执行顺序，不会自动注入上游输出。
- 运行日志的 `inputs` 只展示节点配置输入和显式启用的上游输入，不展示内部 `userInput`、`variables`、`resolvedConfig` 等执行上下文字段。

这意味着：

- 对已注册节点，Copilot 已经具备稳定编辑能力
- 新节点只要进入 catalog/registry，并沿用 `config` 结构，就能被同一套 edit 引擎修改

### 7.1.1 LLM 节点当前契约

`llm` 是独立文本推理节点，不与 `agent` 节点混用。当前配置采用千智工作流的扁平 `config` 结构：

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `systemPrompt` | `textarea` | 系统提示词，用于设定模型角色、任务要求和输出格式；运行时自动追加用户输入和上游节点输出 |
| `useUpstreamInput` | `switch` | 是否使用上游输入（默认 true）。关闭后连线只控制执行顺序，不会把上游输出作为当前节点输入 |
| `model` | `model-select` | 可选，保存模型配置记录 `id`；为空时使用全局默认 LLM |
| `contextEnabled` | `switch` | 是否启用额外上下文 |
| `contextVariable` | `variable` | 启用上下文后引用的变量，例如 `{{knowledge.documents}}` |
| `visionEnabled` | `switch` | 是否启用视觉输入 |
| `visionVariable` | `variable` | 启用视觉后引用的文件或图片变量 |
| `structuredOutputEnabled` | `switch` | 是否启用结构化输出解析 |
| `responseFormat` | `json/code` | JSON Schema，供结构化输出和后续 Agent 编辑使用 |
| `temperature` | `number` | 节点级采样温度，覆盖所选模型配置默认值。**留空时 fallback 到配置中心** |
| `maxTokens` | `number` | 节点级最大输出 token，覆盖所选模型配置默认值。**留空时 fallback 到配置中心** |

运行时规则：

- 后端读取 `systemPrompt`，并自动追加用户输入和上游节点输出。
- `model` 若为模型配置 `id`，后端按该记录读取 provider、base URL、API key 和 model id。
- `model` 为空或未命中时，回退到全局默认 LLM 配置。
- 旧字段 `messages`、`prompt_template`、`prompt`、`system_prompt` 已移除，不再兼容读取。
- 画布连接点只暴露一个输出端口 `output`；token、结构化结果等作为运行结果数据记录，不作为连接端口。
- 输出包含 `tokens`（估算值 ≈ len/3）、`inputTokens`、`outputTokens`、`structured`。

### 7.1.2 Code 节点当前契约

`code` 是内置代码执行节点，对齐 Sim 的 `function` block 字段结构，但节点类型继续使用千智已有的 `code`。当前配置采用扁平 `config`：

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `code` | `code` | 要执行的 JavaScript 或 Python 代码，必填 |
| `useUpstreamInput` | `switch` | 是否使用上游输入（默认 true）。关闭后连线只控制执行顺序 |
| `language` | `dropdown` | 运行语言，当前支持 `javascript` / `python`，默认 `javascript` |
| `timeoutSeconds` | `number` | 节点执行超时时间，默认 30 秒；传递到沙箱作为 HTTP 读超时 |

运行时规则：

- 后端执行器读取 `language` 和 `code`，交给代码沙箱（`dify-sandbox`）执行。
- `language` 默认 `javascript`。JavaScript 代码按 `async function main(input)` 执行，可使用 `await`，沙箱内包装了 async IIFE + 错误捕获。
- `timeoutSeconds` 同时作用于工作流节点通用超时和沙箱 HTTP 读超时。
- 成功时运行结果输出对齐 Sim 的 `result`、`stdout`。
- 失败时节点状态为 `failed`，错误写入运行结果的 `error` 和 `outputs.error`。
- 画布连接点只暴露一个输出端口 `output`；错误不再作为单独画布出口。
- `displayInputs` 只展示节点配置和显式启用的上游输入，不暴露内部执行上下文。

**沙箱预装依赖**（`python-requirements.txt`）：

requests, httpx, urllib3, numpy, pandas, openpyxl, xlrd, pyarrow, beautifulsoup4, lxml, regex, jinja2, pyyaml, toml, python-dateutil, pytz, Pillow, sympy, scipy, pydantic, email-validator, cryptography, bcrypt, pymysql, psycopg2-binary, loguru, chardet, defusedxml

### 7.1.3 API/HTTP 节点当前契约

`api`（和别名 `http`）是内置 HTTP 请求节点，对齐 Sim 的 `api` block + `http_request` tool。当前配置采用扁平 `config`：

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `method` | `select` | HTTP 方法：GET/POST/PUT/PATCH/DELETE，默认 GET |
| `url` | `input` | 目标 URL，支持 `{{变量}}` 模板 |
| `headers` | `textarea` | JSON 格式请求头，如 `{"Content-Type": "application/json"}` |
| `body` | `textarea` | 请求体，支持模板变量；JSON 字符串会自动解析 |
| `useInput` | `switch` | 是否将上游输出作为请求体（默认 true） |
| `cookies` | `textarea` | JSON 格式 Cookie |
| `authentication` | `select` | 认证方式：none / basic / bearer / api_key |
| `authUsername` | `input` | Basic Auth 用户名 |
| `authPassword` | `input` | Basic Auth 密码或 Bearer Token |
| `saveTo` | `input` | 保存响应到指定变量名，供后续节点通过 `{{变量名}}` 引用 |
| `output` | `select` | 输出内容：fullResponse（完整响应）/ selectedData（仅 data 字段）/ none |
| `timeout` | `number` | 请求超时秒数，默认 30 |

运行时规则：

- 后端使用 `httpx.AsyncClient` 发送真实 HTTP 请求，支持自动重定向。
- **认证**：basic 使用 `httpx.BasicAuth`；bearer 在 `Authorization` 头加 `Bearer {token}`；api_key 在 `x-api-key` 头传递。
- **Body 编码**：dict/list → JSON；XML Content-Type → 原始字节；其他 → 尝试 JSON 解析，失败则 text/plain。
- **useInput**：开启时，上游节点输出自动作为请求体（覆盖手动填写的 body）。
- **saveTo**：将响应数据保存到全局变量，后续节点可通过 `{{saveTo变量名}}` 引用。
- **output 模式**：`fullResponse` 返回整个响应；`selectedData` 只返回 JSON 响应的 data 字段；`none` 不向下传递数据。
- 输出结构：`{ status: number, headers: object, output: any }`。
- 失败时状态为 `failed`，错误信息包含超时/网络异常详情。

### 7.2 当前缺口

与 Sim/Dify 对比，千智当前的核心缺口不是"没有更多节点"，而是"没有动态工具层"。

主要缺口：

1. 没有 workspace 级 custom tool 存储和发现层  
2. 没有 skill registry 和 skill 注入上下文层  
3. 没有 MCP server/tool discovery 层  
4. `tool` 节点还没有成为真正统一的动态能力入口  
5. Copilot prompt 里还没有系统化暴露 workspace tools / skills / MCP tools

---

## 八、建议的文档化工具分层

后续技术文档和实现都建议按下面结构组织，而不是继续用“节点总表”。

### 8.1 内置核心节点

目标：

- 定义流程骨架
- 保证可运行、可测试、可编辑

建议保留：

- `starter`
- `webhook`
- `schedule`
- `llm`
- `agent`
- `knowledge`
- `classifier`
- `param-extract`
- `condition`
- `loop`
- `iteration`
- `template`
- `variable`
- `json`
- `list`
- `datetime`
- `code`
- `end`

### 8.2 动态工具入口

目标：

- 统一承接外部能力

建议节点壳：

- `tool`
- `trigger-plugin`

这两个壳本身是产品固定资产，但内部 provider/tool/source 动态发现。

### 8.3 Workspace 工具源

目标：

- 让用户或管理员给当前 workspace 添加能力，而不改代码

建议对象：

- `custom_tools`
- `skills`
- `mcp_servers`
- `mcp_tools`

### 8.4 Copilot 上下文源

Copilot 需要感知的不只是 workflow snapshot，还要感知：

- 当前 workspace 可用 custom tools
- 当前 workspace skills
- 当前 workspace MCP servers / tools
- 当前 workflow 的 trigger 和 input schema

这块更接近 Sim 的 `workspace-context.ts` 思路。

---

## 九、建议的后续实现顺序

### P0：先把工具模型定义出来

先定义统一对象，而不是先写执行器。

建议最少有：

- `BuiltinNodeDefinition`
- `BuiltinToolDefinition`
- `WorkspaceCustomTool`
- `WorkspaceSkill`
- `WorkspaceMcpServer`
- `WorkspaceMcpTool`

### P1：让 `tool` 节点接动态目录

优先打通：

- `tool` 节点 UI 选择器
- 后端 tool resolver
- custom tool / MCP tool / builtin tool 的统一调用接口

### P2：让 Copilot 感知 workspace 工具生态

优先打通：

- workspace context builder
- tool catalog builder
- skill catalog builder
- MCP catalog builder

### P3：再考虑是否需要新增节点壳

只有满足下面条件时，才新增新的节点类型：

1. 这个能力不是现有 `tool` 节点能优雅承载的  
2. 它需要独立的运行语义  
3. 它需要专门的变量引用/调试/UI 面板  
4. 它是高频核心路径，而不是边缘扩展

---

## 十、一句话结论

对照 Sim 和 Dify，千智后续不应继续把“节点库”理解成“越来越多的节点类型”，而应改成：

- 少量稳定的核心节点壳
- 一个统一的动态工具层
- workspace 级的 `skill/custom tool/MCP` 目录
- Copilot 基于动态 catalog 理解和编辑工作流

## 2026-07-06 补充：当前“前端有节点，但逻辑还不能真正用”的节点

这一轮按代码实际情况复核后，可以先归为下面几类：

| 节点 | 当前状态 | 本轮已处理 |
| :--- | :--- | :--- |
| `parallel` | 前端仍可放置，但后端没有真实并行调度/汇合，仅是占位能力 | 已把后端结果改为明确失败，不再假装并行已完成 |
| `human_in_the_loop` | Sim 语义是暂停并等待人工恢复；当前仓库没有持久化等待/恢复链路 | 已把前后端字段对齐到 `builderData` / `notification` / `inputFormat` 与 `url` / `resumeEndpoint` 等输出 |
| `tts` | Sim 是完整 TTS 集成；当前仓库没有任何真实语音服务接入 | 已把前后端字段收敛到更接近 Sim 的 provider/model/voice/format 结构，并在后端明确失败 |
| `slack` | 当前仅支持 webhook 形态的简化通知，不是 Sim 的正式 Slack 集成 | 暂未补真实集成，文档保持未对齐结论 |
| `gmail` | 当前只是复用通知壳，不具备 Gmail OAuth、发信/读信等执行链路 | 暂未补真实集成，文档保持未对齐结论 |
| `discord` | 当前只是复用通知壳，不具备 Sim 那套 Discord 操作集 | 暂未补真实集成，文档保持未对齐结论 |

补充说明：

- `parallel` 的特殊点是：当前仓库里的 `parallel` 想表达的是流程并行汇合，但 Sim 代码里查到的 `parallel.ts` 实际是 `parallel_ai` 类型，不是同一种节点语义，所以这里只能先诚实标记为“未实现流程并行”。
- `human_in_the_loop` 和 `tts` 这一轮做的是“字段和输出契约先对齐”，不是“完整能力已打通”。运行时仍然会明确返回失败，避免前端看起来像能用、实际却没有真实执行。

这条路线更贴近参考项目，也更适合千智当前的 AgentRuntime 和 `edit_workflow` 架构。
