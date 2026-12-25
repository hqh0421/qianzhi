# 主流 Agent 工具调用形态调研（2026-07）

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 跨版本｜状态 参考资料｜更新时间 2026-09-02｜上级入口 [文档总入口](../README.md)

更新时间：2026-07-16（确认作为行业调研保留，不作为实现完成度依据）

> 本文描述 2026-07 调研快照。千智已经实现的工具、MCP 和 Skill 边界以[代码事实基线](../CODE_SYNC_BASELINE.md)及插件技术文档为准。

## 1. 这篇文档回答什么

本调研只回答一个问题：

- 现在主流 Agent 的工具调用，主流形态到底是 `CLI + skill`、`MCP`，还是两者并存。

同时把这个问题放回千智当前文档体系里，方便和已有实现文档一起看：

- 内部实现：`docs/tech/agent/AGENT_TECH_IMPLEMENTATION.md`
- 工作流能力来源：`docs/tech/workflow/NODE_ELEMENTS.md`
- 参考项目总览：`docs/reference/reference-projects-research.md`

## 2. 结论摘要

一句话结论：

- **不是二选一，而是分层并存。**

更准确地说：

1. **`MCP` 正在成为外部工具接入的主流协议层。**
2. **`CLI + skill/subagent` 仍然是很多 coding agent 的主要运行形态和编排层。**
3. **领先产品通常同时具备两者：**
   - `CLI/IDE + skill/subagent` 负责本地运行、工作流组织、权限、文件系统、shell、任务拆分。
   - `MCP` 负责把外部系统、第三方服务、内部平台能力接入成可调用工具。

因此，如果问题是：

- “**主流外部工具接入协议是什么**”  
  当前答案更偏 **`MCP`**。
- “**主流 coding agent 实际怎么跑**”  
  当前答案更偏 **`CLI/IDE + skill/subagent + MCP` 的组合**。

## 3. 为什么不能把 `CLI + skill` 和 `MCP` 当成同一层能力

这两者经常被拿来比较，但严格来说不是一个层级：

| 维度 | `CLI + skill` | `MCP` |
| :--- | :--- | :--- |
| 本质 | Agent 运行与编排形态 | 工具/上下文接入协议 |
| 主要解决问题 | 如何组织任务、提示、权限、子智能体、本地执行 | 如何把外部系统标准化暴露给 Agent |
| 常见载体 | Claude Code、Codex、Cursor、CLI/IDE agent | MCP server / MCP tool / registry / transport |
| 是否替代关系 | 否 | 否 |
| 更常见关系 | 上层 | 下层 |

可以把它理解成：

- `CLI + skill` 更像“Agent 操作系统”
- `MCP` 更像“Agent 的工具总线或驱动协议”

所以行业真实状态通常不是“只要 skill，不要 MCP”，也不是“只要 MCP，不要本地 agent 框架”，而是：

- **用 skill/subagent 管理行为**
- **用 MCP 统一接工具**

## 4. 主流产品观察

## 4.1 Anthropic / Claude Code

从官方文档看，Claude Code 明显是“两层并存”：

- 有 `Skills`
- 有 `Subagents`
- 也有 `MCP`

这说明在 Claude Code 体系里：

- `skills` 用来扩展任务说明、流程、约束和复用工作方式
- `subagents` 用来做任务分工和上下文隔离
- `MCP` 用来接外部工具和服务

这不是二选一，而是产品层面明确三者共存。

参考：

- [Claude Code Skills](https://code.claude.com/docs/en/skills)
- [Claude Code Subagents](https://code.claude.com/docs/en/sub-agents)
- [Claude Code MCP](https://code.claude.com/docs/en/mcp)

## 4.2 OpenAI / Agents SDK

OpenAI 当前公开形态同样不是只押一个方向。

从 Agents SDK 文档看：

- 一方面保留多类 tool 机制：
  - hosted tools
  - function tools
  - agents as tools
  - 本地 runtime tools
- 另一方面单独支持 `HostedMCPTool` 和 MCP transport

这说明在 OpenAI 体系里，`MCP` 已经被纳入正式工具接入层，但不会取代所有本地 tool 机制。

参考：

- [OpenAI Agents SDK Tools](https://openai.github.io/openai-agents-python/tools/)
- [OpenAI Agents SDK MCP](https://openai.github.io/openai-agents-python/mcp/)

## 4.3 Cursor / IDE Agent 形态

Cursor 这一类 IDE agent，本质上仍然偏：

- IDE 内运行
- 强依赖本地代码库、终端、文件系统
- 通过规则、模式、项目级说明和工具能力组织执行

如果它支持 MCP，那也通常是在既有 IDE agent 形态上增加一个标准化工具入口，而不是把产品重写成“纯 MCP 客户端”。

这类产品说明：

- **本地 agent 运行形态不会因为 MCP 出现就消失**
- `MCP` 更像是工具生态层的标准化补充

参考：

- [Cursor MCP 文档](https://docs.cursor.com/context/model-context-protocol)

## 4.4 GitHub Copilot

GitHub Copilot 的官方文档已经把 MCP 作为正式扩展方式之一：

- 支持在 IDE 中配置 MCP server
- 支持通过 MCP 扩展 Copilot Chat 的上下文和工具能力

这进一步说明：

- 对“大模型助手如何接企业内外部工具”这个问题，行业在明显收敛到 MCP
- 但 Copilot 自身仍然是 IDE 内的 agent/assistant 形态，不是“只有 MCP”

参考：

- [GitHub Copilot MCP 文档](https://docs.github.com/en/copilot/how-tos/provide-context/use-mcp-in-your-ide/extend-copilot-chat-with-mcp)

## 4.5 MCP 官方站点

MCP 官方文档把它定义为连接 AI 应用与外部数据源、工具和系统的开放标准。

更关键的是，官方站点直接把 Claude、ChatGPT、VS Code、Cursor、Copilot Studio 等放进生态示例里。这个信号很强：

- **MCP 正在从“某一家厂商特性”变成跨厂商工具协议**

参考：

- [Model Context Protocol 官方介绍](https://modelcontextprotocol.io/docs/getting-started/intro)

## 5. 参考项目与仓库内已有线索

除了外部官方文档，仓库里的参考项目也支持这个判断。

## 5.1 Sim

`reference-projects/sim` 里可以看到几个明显信号：

1. 文档路由把 `mcp` 和 `skills` 都归到 `agents` 下。
2. Copilot/workspace context 会同时暴露 workspace skills 与 MCP servers/tools。
3. skill、custom tool、MCP tool 都不是新的“核心节点类型”，而是能力目录的一部分。
4. workflow 还能进一步发布成 MCP tool。

这说明 Sim 的思路也是：

- 上层是 agent/copilot/workspace context
- 中层是 skills / custom tools / MCP catalog
- 下层才是具体执行器和协议桥接

与千智现有文档里的判断一致：

- `docs/tech/workflow/NODE_ELEMENTS.md` 已明确把 skill 和 MCP 看作动态工具层，而不是新的节点体系。

## 5.2 n8n

`reference-projects/n8n` 的仓库信号也很直接：

- 有 `.claude/plugins/n8n/skills/*`
- skill 文档里明确写了：很多场景优先 CLI / repo commands
- 同时大量使用或接入 MCP
- changelog 里能看到 MCP registry、MCP client tool、MCP workflow builder 等持续演进

这说明 n8n 内部实践本身就是：

- **skill/agent/plugin 体系继续存在**
- **MCP 能力快速增强**
- **CLI 与 MCP 不是互斥，而是按场景取舍**

其中一个很有价值的经验是：

- 当问题本来就能被 `gh`、`git`、`pnpm` 等 CLI 很直接解决时，不一定值得先绕 MCP

这对千智后续设计也有启发：并不是所有工具都该协议化成 MCP。

## 5.3 Dify

`reference-projects/dify` 也出现了大量 MCP provider / authentication / token / tool management 相关实现。

这说明：

- Dify 也在把 MCP 纳入正式工具体系
- 但它并没有因此放弃自己原有的 agent、tool provider、workflow 平台结构

换句话说，Dify 也在走“平台层 + 工具协议层并存”的路线。

## 6. 对千智的直接启发

## 6.1 结论不是“二选一”

千智后续不应该把方向表述成：

- “我们要做 skill 体系，还是做 MCP”

更合理的表述应是：

- “我们在 **AgentRuntime / workspace_agent / 子智能体** 这一层，如何组织能力编排”
- “我们在 **工具接入层**，哪些能力走内置 tool、哪些走 dynamic tool、哪些走 MCP”

## 6.2 推荐的分层表述

结合当前代码和文档，建议继续强化这套分层：

1. **Agent 编排层**
   - `workspace_agent`
   - `workflow_copilot`
   - 子智能体
   - session / trace / lifecycle

2. **能力目录层**
   - builtin tools
   - workspace skills
   - dynamic tools
   - MCP tool catalog

3. **协议与执行层**
   - 本地 Python/HTTP 工具执行器
   - MCP executor
   - skill loader / prompt injection

这和当前文档里的方向是同一条线，而不是推翻重来。

## 6.3 当前阶段的优先级建议

如果目标是尽快对齐主流产品，优先级建议是：

1. **先把千智自己的统一 agent 入口和能力目录做稳**
   - 统一 `workspace_agent`
   - 做好工具发现、按需加载、trace、预算、审计

2. **把 MCP 作为标准化外部工具协议继续补强**
   - server 管理
   - tool discovery
   - auth / credential / policy
   - 可观察性

3. **skill 保持为工作区级能力说明和行为编排资产**
   - 不把 skill 误做成新的执行节点
   - 让它服务于 Copilot / agent 的任务理解、策略约束和能力封装

## 7. 最终判断

截至 **2026-07-09**，更稳妥的行业判断是：

- **主流工具调用协议趋势：`MCP` 更强。**
- **主流 coding agent 产品形态：`CLI/IDE + skill/subagent + MCP` 并存。**
- **不是谁替代谁，而是分层协作。**

对千智来说，最接近主流方向的表达不是：

- “从 skill 切到 MCP”

而是：

- “保留 agent/skill 编排层，同时把 MCP 做成外部工具接入标准层。”

## 8. 可与本调研一起阅读的仓库文档

- `docs/tech/agent/AGENT_TECH_IMPLEMENTATION.md`
- `docs/tech/workflow/NODE_ELEMENTS.md`
- `docs/tech/platform/backend-architecture.md`
- `docs/reference/reference-projects-research.md`

## 9. 外部参考链接

- [Model Context Protocol 官方介绍](https://modelcontextprotocol.io/docs/getting-started/intro)
- [Claude Code Skills](https://code.claude.com/docs/en/skills)
- [Claude Code Subagents](https://code.claude.com/docs/en/sub-agents)
- [Claude Code MCP](https://code.claude.com/docs/en/mcp)
- [OpenAI Agents SDK Tools](https://openai.github.io/openai-agents-python/tools/)
- [OpenAI Agents SDK MCP](https://openai.github.io/openai-agents-python/mcp/)
- [Cursor MCP 文档](https://docs.cursor.com/context/model-context-protocol)
- [GitHub Copilot MCP 文档](https://docs.github.com/en/copilot/how-tos/provide-context/use-mcp-in-your-ide/extend-copilot-chat-with-mcp)
