# Agent 对话交互对标调研：Manus / Claude / ChatGPT / dsh 那一档在怎么做

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档版本 v1.0｜适用版本：历史 V2（V3 待专项复核）｜状态：调研完成，方案立项为[模块 20](../prd/modules/20-agent-chat-experience.md)｜更新时间：2026-11-20｜上级入口：[Frontend 模块文档索引](../tech/frontend/README.md)

本报告为千智工作台对话界面改版的外部基准：只回答"主流产品的聊天区交互长什么样、哪些已是 2026 年的事实标准"。内部现状盘点与实施方案见[对话交互改版技术方案](../tech/frontend/AGENT_CHAT_UX_REDESIGN.md)。标注【事实】= 有来源佐证；【推断】= 基于资料的判断。

## 1. 分产品结论

### Manus（Agent UI 事实标杆）

- **布局**【事实】：左对话流 + 右"Manus 的电脑"（虚拟机实时画面）+ 右下 Todo 列表随运行打勾。设计哲学是"渐进式披露 + OS 隐喻"：初始只有输入框，工具随任务浮现；明确批评 Devin 一上来平铺四个标签造成认知过载。来源：[naaln 复盘](https://blog.naaln.com/2025/03/Manus/)、[官方复盘（知乎）](https://zhuanlan.zhihu.com/p/1988971907421324051)
- **过程呈现**【事实】：消息流内增量步骤（搜索→浏览→搜索→浏览）线性叙事；流式推理放**可隐藏面板**；执行前给成本预估；遇验证码出现"前往浏览器"让用户接管。来源：[saasui 实拍](https://www.saasui.design/application/manus)、[setproduct 模式库](https://www.setproduct.com/blog/ai-agent-ui-design-patterns)

### Claude.ai / Claude Code

- **Thinking 折叠块**【事实】：流式展示推理，完成后平滑收起为一行 **"Thought for N seconds"**，点开可回看；已成开源标准组件（Vercel AI Elements 提供 shadcn 版 Reasoning 折叠件）。来源：[zeroshot labs](https://labs.zeroshot.studio/resources/how-to-stream-thinking-blocks-to-user-interfaces)、[ai-sdk.dev/elements](https://ai-sdk.dev/elements)
- **Artifacts 侧栏**【事实】：15 行以上生成物不再内联聊天，开右侧面板随对话迭代、可编辑可回看——聊天是方向盘，右栏是本会话的产品。来源：[Medium 拆解](https://medium.com/@nuno.roberto/claude-artifacts-turning-chat-into-shareable-software-4985fdba94a2)

### ChatGPT

- **无气泡平铺**【事实】：2024-05 去气泡改文档式排版（用户反弹大，但业界跟进）；设计界共识"用户消息可留气泡、AI 长回答走文档式排版"。来源：[社区反弹帖](https://community.openai.com/t/openais-chatgpt-design-changes-are-infuriating/758560)
- **引用三件套**【事实】：正文内 favicon+名称的行内 chip（claim-adjacent、+N 合并）→ hover 弹锚定 popover → 右侧 Sources 面板。来源：[aiuxplayground 拆解](https://aiuxplayground.com/teardowns/chatgpt/citations)
- **Agent 模式**【事实】：纯文字旁白式过程叙述（弱于竞品可视化），可打断/接管/重大动作前请示。来源：[OpenAI 发布](https://openai.com/index/introducing-chatgpt-agent)

### dsh（DeepSeek Harness Web UI）——唯一有硬视觉规格的参照

- **消息流信息架构**【事实】：单条助手回复 = 行内步骤流（"加载技能…/读取…/思考…/写入 xxx +35 −0/工具调用…"），默认折叠、官方文案"按需展开工具调用详情"；消息头部"已思考"标记；思考与正文分离；末行"用时 5分24秒"。来源：[官方 Harness 页](https://www.deepseek.com/zh/harness)
- **视觉规格（照抄级）**【事实】，来源：[ui-radius.md](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/ui-radius.md)、[web-styling.md](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/web-styling.md)：

| 项 | 规格 |
| :--- | :--- |
| 圆角阶梯（按组件角色） | R4 行内代码/keycap → R8 紧凑控件 → R12 按钮/输入行/代码块/diff → R16 大控件/分组 → **R20 独立内容卡/消息气泡/引导卡** → **R28 Composer/对话框/主面板**；胶囊 999px；嵌套"内 R = 外 R − inset" |
| 曲线 | `superellipse(1.5)`（支持 `corner-shape` 的引擎） |
| 描边 | 中性描边统一 **0.5px 发丝线**；浮层（菜单/弹窗/Composer）border:0 + elevation 阴影，禁止两者叠加 |
| 遮罩 | 半透明深色、无 blur |
| 主题 | `--dsw-*` 令牌由 ui-theme 单点持有，功能组件只用 `--dsw-alias-*`；明暗双主题校验 |
| 排版 | 字号必须配对行高、用排版令牌；Thinking 紧凑态用三级文字色 + 点状下划线 |

### OpenHands / Devin / Genspark / Kimi / 豆包（速记）

- **OpenHands**【事实】：聊天 + 工作区标签（终端/文件/编辑器/浏览器）经典 GUI，2026 主推 Agent Canvas。来源：[GitHub](https://github.com/OpenHands/openhands)
- **Devin**【事实】：双栏开山之作，Plan 是一等公民工件；右侧以标签页切换工作区为主。来源：[Cognition](https://cognition.com/blog/introducing-devin)
- **Kimi Code Desktop**【事实】：三栏；agent 打开的网页放右侧面板实时可见可接管；任务进度移到输入框上方。来源：[官方帮助](https://www.kimi.com/help/kimi-code/desktop-interface-and-sessions)
- **豆包工作**【事实】：执行中可随时打断补充细节，无需等整轮跑完；后台小窗并行。来源：[ZOL 报道](https://ai.zol.com.cn/123/12342838.html)

## 2. 共性模式（2026 事实标准，与千智相关项）

依据 [setproduct 16 模式](https://www.setproduct.com/blog/ai-agent-ui-design-patterns)、[brainy.ink 模式库](https://brainy.ink/paper/ai-agent-ui-design-patterns) 及上述实录：

1. **左窄聊天 + 右宽工作区**双栏壳（Devin 首创、Manus 普及、Claude/ChatGPT/Kimi/OpenHands 收敛）——工件型 agent 的终局形态。
2. **消息流内折叠步骤台账**：步骤默认收成一行，状态字形 ○/动画/✓/✗，失败步骤常显。
3. **思考块灰底小字 + 用时摘要行**：流式展开、完成收起一行。行业明文规则：**改了世界 = 工具卡；只改了主意 = 推理折叠**；耗时必须标注。
4. **工具调用 pill + 时长 + diff 统计**，连续同类调用合并成一张卡带计数。
5. **过程/结论视觉分层**：过程低饱和小字折叠，结论全宽文档式排版 + 交付物卡片。
6. **引用三件套**：行内 chip（+N）→ popover → 右侧来源栏。
7. **接管与暂停**：Pause/Take over 放在预览旁边；Pause 而非 Kill。
8. **后台任务 + 导航级进度 pill**；**分级权限门**（读灰/写蓝/破坏红）；**Diff-first 摘要**；流式打字机为默认。

## 3. 对千智的最小结论【推断】

采用"消息流内分层（台账+思考折叠+文档式正文）先行，双栏工作区后行"的两期路径：一期把过程区视觉重量降下来（当前工具大卡常显是"丑"的主因）并按 dsh 规格建 token；二期把已有的右栏碎片（RPA 浏览器 dock、引用抽屉、Skill 产物卡）收敛为统一工作区。完整方案见技术主文件。

## 附：来源索引

Manus：blog.naaln.com/2025/03/Manus/｜zhuanlan.zhihu.com/p/1988971907421324051｜saasui.design/application/manus｜manus.im/docs/features/overview
Claude：labs.zeroshot.studio（thinking 流式）｜ai-sdk.dev/elements｜medium.com/@nuno.roberto（artifacts）
ChatGPT：openai.com/index/introducing-chatgpt-agent｜introducing-deep-research｜aiuxplayground.com/teardowns/chatgpt/citations｜webfx.com（来源折叠动向）
dsh：github.com/deepseek-ai/deepseek-harness（docs/ui-radius.md、docs/web-styling.md、docs/ui-design-review-cases.md）｜deepseek.com/zh/harness
其他：github.com/OpenHands/openhands｜cognition.com/blog/introducing-devin｜genspark.ai｜kimi.com/help/kimi-code｜zhuanlan.zhihu.com/p/920593839（Kimi 探索版）｜ai.zol.com.cn/123/12342838.html（豆包）
模式库：setproduct.com/blog/ai-agent-ui-design-patterns｜brainy.ink/paper/ai-agent-ui-design-patterns｜aydesign.ai/blog/best-ai-agent-ui-examples-2026｜agency.uxplanet.org/blog/ai-product-ui-examples
