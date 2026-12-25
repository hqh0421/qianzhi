# 对话交互改版技术方案（模块 20 技术主文件）

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 生效（一期排期 v2.9，未开工）｜更新时间 2026-11-20｜上级入口 [Frontend 模块文档索引](README.md)

产品口径（做什么/验收/边界）见[模块 20 PRD](../../prd/modules/20-agent-chat-experience.md)；外部基准见[对话交互对标调研](../../research/agent-chat-ux-benchmark-2026-11-20.md)。本文回答"改哪里、怎么改、与现有架构如何对齐"。

## 0. 分期与决策记录

- **一期（v2.9）**：消息流交互改造（折叠台账 + 思考块对齐 + 排版分层）+ **chat CSS 抽离与覆盖层消灭** + dsh 规格局部 token 化 + 死交互清理。用户 2026-11-20 拍板："先做一期消灭两千行覆盖层；主流设计另行单独排期"。
- **二期（v3.1 占位）**：Manus 式右宽工作区、行内引用 chip、暗色模式。
- 视觉基准：**dsh 规格**（圆角阶梯 + 0.5px 发丝线 + 灰底思考块），理由：唯一有官方硬数字可照抄的参照，且克制企业风与千智定位一致。

## 1. 现状架构盘点（2026-11-20 实测）

### 1.1 结构事实

| 项 | 现状 | 证据 |
| :--- | :--- | :--- |
| 技术栈 | Next.js 15 + React 19 + zustand 5 + react-markdown；**无 Tailwind/CSS Modules/clsx** | `frontend/package.json` |
| 样式 | 全站单文件 `frontend/app/page.css` **15258 行**；`globals.css` 48 行 12 个根 token 几乎无人引用（`var()` 仅 37 处，其中 30 处是聊天列宽局部变量）；**1708 处硬编码 hex** | page.css 全文扫描 |
| 对话区 CSS | 约 5500–6000 行（近 40%），其中 **~2000 行为后置覆盖层**：`chatLanding` 出现 283 次、`.chatView:not(.chatLanding)` 68 次、`withReferences` 42 次；同一选择器（chatInputArea/chatSendCircle 等）在 6–8 处被重定义，生效的永远在文件尾 | page.css 6869/10613/10988/12336/14281/15033/15251 区段 |
| 双气泡体系 | `BasicMessageBubble`（chatMessage*，主页）与 `WorkflowMessageBubble`（messageBubble*，Copilot 侧）两套外壳，子组件已 80% 复用 | `chat-shared.tsx:730/906` |
| 滚动模型 | 经三次反转的产物：**chatMainColumn 单滚动 + inputArea sticky**（14977–15258 最终态） | page.css 日期注释 08-19~08-24 |
| 死交互 | chat-view.tsx:441 "工具"按钮、:445 语音按钮、AssistantMessageActions "更多"均无 onClick；赞/踩仅本地 state | 代码实测 |
| 已收敛的死码 | 组件 2 个（editor-panel/conversation-history 零引用）；CSS 组 5 组（thinkingLine/thinkingStep*/旧 citation*/copilotReviewToggle*/citationDrawerLayer） | 盘点报告 |

### 1.2 组件树（改版涉及面）

```
ChatView (chat-view.tsx)
└─ chatMainColumn（唯一滚动容器）
   ├─ chatMessages
   │  └─ BasicMessageBubble ×N (chat-shared.tsx:730)
   │     ├─ GenerationThinkingPanel (:990)   生成中：头部+步骤条+reasoningDraftBlock+ActivityFeed
   │     ├─ CompletedThinkingPanel (:595)    完成态："已思考 Ns"（2026-11-20 已默认收起）
   │     ├─ ToolTimeline (:440)              工具大卡列表 ← 一期主改对象
   │     │  └─ HostedBrowserView (:487)      RPA 浏览器 dock（fixed 右侧）
   │     ├─ MarkdownRenderer / SkillArtifactPanel / AgentApprovalCards / CitationPanel
   │     └─ AssistantMessageActions (:357)
   ├─ chatGreeting + chatSuggestions（chatLanding 空态，283 处覆盖的根源）
   └─ chatInputArea（sticky；附件/@资源/composer/审批模式下拉/占位假按钮）
CopilotPanel (copilot-panel.tsx) → WorkflowMessageBubble（第二套外壳，共用上述子件）
```

### 1.3 已对齐项（本轮之前已完成，无需重做）

- 助手正文无气泡文档式排版 ✓（现状即是）
- 思考/正文通道分离 ✓（reasoning_content 独立通道，2026-11-20 落地：provider `reasoning_delta` → 引擎 reasoning sink → SSE `reasoning` 帧 → `reasoningDraftBlock`；完成后折叠为活动）
- 工具轮叙述降级 ✓（`chunk:demote` 协议，2026-11-20）
- 完成态思考面板默认收起 ✓（2026-11-20）
- 工具摘要 >160 字折叠 ✓（ToolStepStatusText，2026-11-20——但这是临时止血，一期台账化后该组件并入台账详情）

## 2. 架构对齐点（设计模式 ↔ 现有架构映射）

| 目标模式（调研结论） | 落点组件 | 数据/协议缺口 | 结论 |
| :--- | :--- | :--- | :--- |
| 折叠步骤台账（默认一行、状态字形、合并计数） | `ToolTimeline` 重构为 `ToolLedger` | `tool_completed` SSE 事件**无 duration 字段**（subagent_completed 有 durationMs，tool 类没有） | **后端补一个字段**：`_normalize_native_progress_event` 的 tool completed detail 透传耗时（内核 host_tools 处已有计时，加入 detail 即可）；前端按 name 合并连续同类调用纯展示层实现 |
| 思考块"已思考 Ns"灰底小字 | `CompletedThinkingPanel` / `GenerationThinkingPanel` | 无（activities 已带 timestamp，时长可算；reasoning 原文已有） | 纯视觉改造 |
| 过程/结论分层排版 | 上述两组件 + `.markdown-body` 密度调整 | 无 | 纯 CSS |
| dsh 圆角/描边/令牌 | 新建 `--chat-*` 局部 token 块 | 无 | CSS 变量 + 逐区替换（见 §4） |
| 引用行内 chip + popover | `CitationPanel`（现为 pill→右抽屉） | citations 数据结构够用 | **二期**（右抽屉先保留） |
| 右宽工作区（产物/浏览器/引用同栏 tabs） | `HostedBrowserView` dock + `CitationDrawer` + `SkillArtifactPanel` 收敛 | 需要右栏容器与 tab 状态管理（store 扩展） | **二期**，架构预留：一期台账化时把这三者的宿主标记为 `data-workspace-candidate`，避免二期返工 |
| 暗色模式 | token 层 | 前置条件：hex 清零（一期只做对话区） | 二期 |

## 3. 一期实施清单（文件级，v2.9）

### 3.1 CSS 抽离与覆盖层消灭（先做，其余改版都落在新地基上）

1. 新建 `frontend/app/chat.css`，从 page.css 抽出对话区全部规则（§1.1 所列前缀 + chatLanding 覆盖层 + withReferences 覆盖层），page.tsx 或 app 层引入；工作台其余模块样式留在 page.css。
2. **只保留最终态**：抽离时按"文件尾生效规则"合并同名选择器的 6–8 重定义，删除中间历史层（含 16 条日期注释与四轮"设计稿对齐"块）。**执行结论（2026-11-20）**：等价抽离后脚本实 Measurement——chat.css 617 条规则内**零完全相同选择器**：所谓"重定义层"实为不同作用域前缀的叠加（`.chatLanding .x` / `.chatView:not(.chatLanding) .x` / media 变体），级联等价的串联合并对其无收益；真正的语义合并并入 FR-4 令牌化重写（触碰即收敛到 token 版规则）。验收改用：跨文件重复选择器 = 0（脚本 chat_css_verify_dedupe）+ 对话区净降 ≥30%（实测 39%：6000→3669）。
3. 同步删除盘点确认的死码组（thinkingLine、thinkingStep*、旧 citation*、copilotReviewToggle*、citationDrawerLayer 及两个死组件文件）。
4. 验收口径：`grep -c chatLanding` 从 283 降至 <10；同一 class 无重复权威定义（脚本化检查）；关键页面（空态/会话态/引用开/审批/RPA）截图前后对比无回归。
5. 风险控制：纯搬移+合并，不改值；分两步提交（先抽离等价搬移 → 再合并去重），每步全量 type-check + 手工过 5 个关键态。**执行记录（2026-11-20）**：初版解析器被多行选择器列表（`.a,\n.b {`）拆散导致 web 构建语法错误，已修复解析器（自由行挂靠下一块、选择器全文分类）并从原版 page.css 重新生成；Next 构建为 CSS 语法门，已通过。

### 3.5 补充：ComposerSurface 抽取结论（2026-11-20 实测）

拖拽/粘贴/发送中止逻辑**已在共享 hook `useFileUpload` 中**（chat-view 与 copilot-panel 共用，`frontend/hooks/use-file-upload.ts`），"双实现"只是两套 JSX 外壳类名不同。一期不再做 DOM 级组件抽取（视觉回归风险大于收益），逻辑收敛判定为已满足；外壳统一归二期。

### 3.2 ToolLedger（工具过程折叠台账）

1. `ToolTimeline` 重构为 `ToolLedger`：每类连续调用合并为一行（图标 + 中文名 + ×计数 + 总时长 + 状态点），默认收起，点开展开该组每次调用的详情（现 ToolStepStatusText/浏览器步骤并入详情层）；失败组**常显**展开态（行业规则：失败不折叠）。
2. 数据：`toolCalls` 已含 result；新增 duration 消费（依赖 §3.4 后端字段）；无 duration 时前端按活动 timestamp 推算兜底。
3. 生成中形态：台账行随 SSE tool_started/tool_completed 实时增行，替代现在的 ActivityFeed 大量重复条目（ActivityFeed 保留心跳/审批/子代理类，工具类条目让位给台账，去重双写）。**执行口径（2026-11-20）**：新增 `tool:started`/`tool:completed` SSE 帧（协议只增）；台账本体消费 `message.toolCalls`+`metadata.toolDurations` 在完成态渲染，生成中的工具进度仍走思考面板活动条（面板默认收起，无视觉冲突）——"生成中实时台账行"留二期与右栏工作区一并做，验收判据不受影响（判据锚定完成态折叠高度）。

### 3.3 思考块与排版分层

1. `CompletedThinkingPanel` 头部改单行灰底小字（"已思考 Ns · N 个动作 · 耗时 Ns"），展开区灰底小字排版（dsh：三级文字色）。
2. `GenerationThinkingPanel` 生成中默认只显示头部一行 + 台账首行 + reasoning 尾部三行渐隐，完整过程折叠；正文流式区独立于思考面板视觉块（当前混在一个气泡容器内）。
3. `.markdown-body` 排版密度对齐文档式（段落间距/标题层级/表格），过程区统一 `--chat-muted` 低饱和色阶。

### 3.4 dsh 规格局部 token 化

```css
/* chat.css 头部：对话区局部令牌（dsh 规格映射），一期只约束对话区新写/改写规则 */
:root {
  --chat-r-inline: 4px;   /* 行内代码/keycap */
  --chat-r-control: 8px;  /* 紧凑控件（chip/状态点容器） */
  --chat-r-row: 12px;     /* 台账行/按钮/代码块/diff */
  --chat-r-card: 16px;    /* 分组卡/审批卡/产物卡 */
  --chat-r-bubble: 20px;  /* 用户气泡/引导卡 */
  --chat-r-composer: 28px;/* 输入器/浮层 */
  --chat-hairline: 0.5px; /* 中性发丝线 */
  --chat-muted-1/2/3; --chat-surface; --chat-ink; /* 三级文字/底面色，映射既有 globals token */
}
```

规则：对话区**新写与改写**的规则一律用 token；既有 hex 在被触碰时顺手替换，不要求一期全量清零（1708 处全量清零是二期的活，避免一期 diff 爆炸）。

### 3.5 死交互清理

"工具"按钮、语音按钮、"更多"按钮：移除或挂 disabled+title 说明；赞/踩保持本地态但补 title 说明"暂不上报"。输入区双实现（ChatView vs CopilotPanel composer）收敛为共享组件——一期只抽 `ComposerSurface`（拖拽/粘贴/发送中止切换），完整合并留二期。

### 3.6 后端配合（唯一跨端项）

`tool_completed` 事件 detail 增加 `duration_ms`（`agent.py` 桥接层透传 + 内核 host_tools 工具执行计时落 detail），前端台账消费。SSE 协议只增字段不改语义，旧前端兼容。

## 4. 二期方向（v3.1 占位，只记架构决策）

1. **右宽工作区**：新增 `WorkspacePanel` 右栏（tab 化：产物 / 浏览器 / 引用），HostedBrowserView 从 fixed dock 迁入、CitationDrawer 从独立分栏迁入、SkillArtifactPanel 从消息内迁入；消息流保留"打开工作区"的入口卡。store 扩展 `workspacePanel: {tab, payload}`；chatModule 布局从单列变 `chat | workspace` 双列（<1100px 退化为现行为）。这是对既有三个右栏碎片的收敛，不是新发明。
2. **行内引用 chip**：MarkdownRenderer 加引用标注后处理（claim-adjacent chip + popover），citation 数据已够。
3. **暗色模式**：token 全量化后 `data-theme` 双主题，照 dsh ui-theme 单点持有模式。
4. **page.tsx 拆解**：handleChatSend/generateWorkflow 抽 hook（SSE 编排与 UI 解耦），`looksLikeRawJson` 启发式改为后端元数据标记。

## 5. 变更记录

- 2026-11-20 建文：调研结论 + 现状盘点 + 两期方案定稿（用户拍板一期范围=dsh 视觉基准 + 覆盖层消灭；主流双栏设计二期单独排期）。
