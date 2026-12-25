# Agent 组织形态产品实践调研与对标更换建议（2026-12）

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 V2+｜状态 研究资料（决策输入，非产品承诺）｜更新时间 2026-12-01｜上级入口 [文档总入口](../../README.md)

调研窗口：2026-12-01（当日定向调研）｜地域权重：海外机制为主、国内形态为辅｜前序材料：[Agent 平台竞品追踪 2026-Q4](agent-platforms-2026-Q4.md)（本文不重复其已核实事实，引用处注明）。

调研问题：个人 Agent 盛行时代，千智是否要从"给个人提效"转向"给组织提效"；Agent 协作组织化有哪些产品实践；对标产品是否更换。

## 结论摘要

1. **用户判断方向正确，但要修正一层**："Agent 能力商品化"成立（模型基础能力化已在总纲 §1.1 论证）；但企业买单的不是"Agent 像组织一样自由协作"的蜂群叙事，而是**像管员工一样管 Agent**——身份、台账、入职/停用、权限、绩效、成本。行业已把这件事做成独立收费 SKU：Microsoft Agent 365 单独 $15/用户/月，并打进 $99 的 Microsoft 365 E7 套装（官方原文，高）。
2. **"组织形态"在行业内收敛为三层**，不能混为一谈：
   - **协作结构**（怎么组队）：supervisor/子代理、团队编排——千智 Actor 监督树已有，是既有资产而非新缺口；
   - **组织治理**（像 HR 一样管）：Agent 身份、注册台账、生命周期（无主检测/过期停用/风险拦截）——微软定义了这个范式的产品形态；
   - **绩效经济学**（考核与调优）：按结果归因成本、Agent Optimizer、评测即绩效——千智 RSI 同向但缺对外表达。
3. **对标更换建议**：主对标从个人提效类 Agent 产品换为——组织范式 **Microsoft Agent 365**（海外/机制锚点）、国内形态 **钉钉数字员工**（语言与分发锚点）、机制细节 **LangSmith Fleet/Tool Gateway + Salesforce Agent Optimizer**。个人常驻 Agent（OpenAI Dots、xAI Grok Bot、Claude Cowork、豆包工作伙伴）**确认不做**（与总纲 §1.1/§1.2 一致），转为反面参照与销售切入。
4. **对千智的含义是叙事升级而非路线推翻**：组织化的缺口清单（台账/组织上限/审批送达）与竞品追踪已排期的 A4/A6/A8（v3.2）一一对应；真正的新增立项只有一项——**Agent 级身份与组织关系模型**。

## 1. 术语澄清："组织形态"的两条歧路

讨论前必须区分两个都叫"组织"的东西：

- **歧路（蜂群叙事）**：一群 Agent 自由协作、互相派活、涌现智能。产品化实践（MetaGPT"软件公司"角色隐喻等学术源流，置信中，[geekan/MetaGPT](https://github.com/geekan/MetaGPT)）证明它适合演示不适合交付：不可审计、不可预测成本、故障面大。千智多 Agent 规范已排除"agent 间自由 handoff/共享内存协作"（V2 README 决策 7），该立场不需要改。
- **正路（劳动力叙事）**：Agent 是组织资产，有身份、有责任人、有权限域、有台账、有绩效、有生命周期，人可以入职/考核/停用它们。企业为**可控**买单，不为**自主**买单。

本文"组织形态"一律指后者。

## 2. 海外实践（机制锚点）

### 2.1 Microsoft Agent 365——组织化范式的定义者

来源：[官方产品页](https://www.microsoft.com/en-us/microsoft-agent-365)（2026-12-01 抓取原文，高）。

定位原话："The Control Plane for Agents"、"Manage agents alongside employees—using the admin tools you already know"。核心能力清单（原文逐条）：

| 分组 | 能力 | 组织化含义 |
| :--- | :--- | :--- |
| 可观测 | **Registry**（全组织 Agent 清单，含生态伙伴与自行注册）、**Agents map**（Agent 与其他 Agent 的连接关系可视化）、**Agent analytics**（性能/速度/质量/业务影响/ROI）、角色分视角（安全负责人/业务负责人） | 台账 + 关系图谱 + 绩效 |
| 治理 | **Agent onboarding**（IT 受控入职流程+安全策略模板）、**Integration management**（最小权限：可用的用户/数据/工具/MCP server）、**Lifecycle management**（规则驱动：过期不活跃自动失效、标记无主 Agent、拦截高风险 Agent）、审计日志、数据合规 | 入职/授权/生命周期——HR 语义 |
| 安全 | **Access control**（Entra 条件访问从用户扩展到 Agent）、数据安全（防过度共享/泄漏）、威胁防护（Defender） | 身份与安全面 |

配套事实：Agent 身份落在 **Entra Agent ID**（FAQ 原文：经 M365 渠道发布且注册 Entra Agent ID 的 Agent 自动进入清单）；定价 **$15.00 user/month**（年付），并包含于 **Microsoft 365 E7（$99.00 user/month，"The Frontier Suite"）**；授权口径"建议所有与 Agent 365 管理的 Agent 交互、拥有、管理或赞助的用户持有许可"。合作伙伴清单含 Adobe、Cognition、**Genspark**、Glean、**Manus**、n8n、ServiceNow、Workday——第三方 Agent 也要进微软的台账，控制面虹吸效应已经启动。

判断：微软没有发明新 Agent 能力，它把既有的 M365 管理面（Entra/Defender/Purview/Intune）**延伸到 Agent**，卖的是"你的 Agent 们归我管"。这是"组织提效"最完整的产品形态，也是必须换上的主对标。

### 2.2 LangChain LangSmith——从框架公司转型治理平台

来源：[官方博客索引](https://www.langchain.com/blog)（2026-12-01 抓取，核实在列篇目）+ [agent-platforms-2026-Q4 §2.6](agent-platforms-2026-Q4.md)（已核实细节，高）。

在列篇目原文标题："We rebuilt LangSmith around the agent"（2026-11-16 Fleet/Governance/Agent Runtime 主文）、"LangSmith Tool Gateway: Secure, governed tool use for agents"（2026-11-19 公测）、"Why agent governance starts with observability"、"LangSmith for Coding Agents: Now track spend by outcome"（按结果追踪支出）。

产品定义：**Fleet**（全公司 Agent 台账）、**Agent Governance**、**Tool Gateway**（每次工具调用的凭据、执行身份、按 Agent 白名单、全量审计）。配合 $300M Series C（2026-11-13，自官方博客，高）与 ISO/IEC 42001 认证（Q4 文档已核实）。

判断：LangChain 用一个季度把"框架公司"叙事整体换成"企业 Agent 治理平台"，验证了治理层的独立商业价值。Tool Gateway 是千智"Connector + 可信执行"对外表达的最好模板（Q4 文档已作此判断，本文维持）。

### 2.3 Salesforce Agentforce——协作编排与绩效闭环

来源：[官方产品页](https://www.salesforce.com/agentforce/)（2026-12-01 抓取原文，高）。

定位原话："always-on digital labor augmenting every employee, department, and business process"——"数字劳动力（digital labor）"是 Salesforce 对组织形态的命名。2026-09 新增能力（官方页列名）：**Purpose-built agents**（岗位化子代理）、**Long-Horizon Runtime**（跨天/周目标）、**Agent Optimizer**（上线后持续评测调优）、**AI Skills in Coworker**（"Teach once, work everywhere"，AI 队友可复用技能）、**Multi-Agent Orchestration**（原话："Turn agents into teams — Route work, share context, and coordinate specialized agents"）。

判断：Salesforce 的增量信息有二——"Agent 团队"被做成产品能力名；"绩效调优"（Optimizer）被做成独立模块。与千智 RSI 的差异：RSI 是内部改进闭环，Agent Optimizer 是对外售卖的绩效产品面。

### 2.4 个人常驻 Agent 三例——反面参照，不是对标

| 产品 | 事实 | 出处（置信） |
| :--- | :--- | :--- |
| OpenAI **Dots** | 2026-11-18 GA（Enterprise/Edu/Healthcare），默认开启、管理员 opt-out、按席计费；每个 dot 一台云电脑持续工作；管理员可设角色准入与浏览站点白名单；**Pro 个人版的 dot 不受工作区管理**，被安全厂商点名为数据治理风险 | [官方 release notes](https://help.openai.com/en/articles/10128477-chatgpt-enterprise-and-edu-release-notes)、[beri.net](https://www.beri.net/article/openai-dots-ga-chatgpt-enterprise-default-on-november-18-billing-admin-opt-out-pilot-group)、[Forcepoint](https://www.forcepoint.com/blog/insights/best-ai-assistants-for-work)（中） |
| xAI **Grok Bot** | 2026-08 上线（早期测试），常驻"AI 队友"，每 Bot 独占持久云 Linux VM，合盖照跑，无 API 直连用户工具，据报道与 Cursor 联合构建 | [DataCamp](https://www.datacamp.com/zh/blog/grok-bot)、[七牛云聚合](https://news.qiniu.com/archives/1786676290169)、[aitags](https://www.aitags.cn/sites/1634.html)（中，二手为主） |
| Anthropic **Claude Cowork** | 2026-01-13 发布，"虚拟同事"，面向普通办公人员的文件型 Agent（在授权文件夹内读写/分析/产文件） | [Fortune](https://fortune.com/2026/01/13/anthropic-claude-cowork-ai-agent-file-managing-threaten-startups)、[CNBC](https://www.cnbc.com/2026/02/24/anthropic-claude-cowork-office-worker.html)（中高） |

判断：三者都是**个人形态的终极版**（常驻 + 云电脑 + 数字同事体验），不是组织形态——没有台账、没有跨 Agent 编排、没有绩效面；企业版管理只是个人产品的附加开关。它们验证了"个人 Agent 会泛滥"，同时暴露的治理空洞（Dots Pro 不受管理）恰是千智 B 端卖点的实证。总纲 §1.1"个人通用 Agent 全能入口不做"的拍板不需要调整。

### 2.5 框架层与协议层

- **agno AgentOS**（[官方文档](https://docs.agno.com/agent-os/introduction)，2026-12-01 抓取原文，高）：三层结构 SDK / AgentOS（FastAPI runtime，"the FastAPI for agents"）/ Control Plane（浏览器直连 runtime 的管理面）；接口面原生含 **MCP、A2A、AG-UI** 与 Slack/Telegram/WhatsApp；RBAC、审批、调度、评测、组件版本内置。开源（[agno-agi/agno](https://github.com/agno-agi/agno)）。判断：它是"Agent OS"一词的主流所指（用户提到"agentos 这类产品"即此）；定位是**基础设施 runtime**，与千智平台层错位，可作机制参照（尤其"一个 runtime 多接口面"）而非对标。
- **CrewAI**（[官方页](https://www.crewai.com/)，2026-12-01 抓取原文，高）：四段式 Discover→Build→Govern→Optimize；Control Plane"位于每条工作流的执行路径上"（可观测/合规/可回滚）、HITL 审批闸门、运行时 PII 脱敏钩子；自报"63% of Fortune 500 在用"（自报口径，未见第三方验证）。判断：多 Agent 角色分工（role/goal）的代表框架，其"治理在执行路径内"的立场与千智一致。
- **A2A 协议**（[项目 README](https://github.com/a2aproject/A2A/blob/main/README.md)，高/中）：v1.0.0 于 2026-03-12 tag，2026-08-17 加入 Linux 基金会 AAIF（与 MCP 同基金会），与 IBM ACP 合并；AgentCard 提供协议级 Agent 身份与能力声明。判断：**组织化的协议地基已中立托管**，千智跨厂商 Agent 互联不需要自研协议（Q4 文档 §5.2 结论维持），接入时机按客户场景定。

## 3. 国内实践（形态锚点）

### 3.1 钉钉——"数字员工"语言的国内范式

- 个人 AI 助理经**管理员审批后可开放为组织级 AI 助理，且开放后不可逆**（[钉钉开放平台文档](https://open.dingtalk.com/document/ai-dev/ai-assistant-faq)，置信中）——个人资产转组织资产有治理闸门，这与千智"资源归属 + 审批"语义同构。
- 大会实践分享《在钉钉上构建数字员工实践》（[msup 课程页](https://a2m.msup.com.cn/course/19457)，置信中）：数字员工的三要素被表述为——**稳定身份、理解组织关系**（汇报线/协作域）、**授权 + 结果记录 + 人工评价持续履职**。这就是"组织形态"的中文产品语言：入职给身份、干活留记录、绩效靠评价。
- IM 原生分发：企微官方长连接机器人、飞书豆包工作伙伴常驻联系人、千问办公把消息/审批/待办做成事件触发器（Q4 文档 §4.2 已核实，高）。

### 3.2 其余国内事实

沿用 Q4 文档已核实结论，不重复：腾讯云 ADP 教育整包与 PU 四维限额（§4.2）、阿里百炼 Security 模块（发现—拦截—审计）与 Managed Agent 沙箱（§4.2）、金融机构封堵外部 Agent（§4.4）、教育部行动计划遴选三要件——能力评估/安全审核/备案（§4.3，原文核对）。要点：**国内"组织化"的买单语言是"数字员工 + 安全备案 + 席位限额"**，与海外"control plane + governance"同构。

## 4. 对千智的映射：差在哪

按第 1 节三层逐一对照（"千智现状"取自代码与文档核对口径，同 Q4 文档方法）：

| 层 | 行业标杆形态 | 千智现状 | 判定 |
| :--- | :--- | :--- | :--- |
| 协作结构 | Agentforce Multi-Agent Orchestration、agno teams、CrewAI crews | Actor 监督树（supervisor+专项子代理、独立状态/预算、审批穿透） | **已有，无差距**；Free handoff 已规范排除，不改 |
| 组织治理 | Agent 365（Entra Agent ID/Registry/Onboarding/Lifecycle）、LangSmith Fleet、Tool Gateway、钉钉组织级助理审批 | 用户身份/资源归属（v2.9.2 ACL）、审批/审计语义完整；**缺**：Agent 级身份对象、全公司台账（A8）、组织级免批上限（A4）、生命周期自动规则、执行身份统一 | **主要缺口层** |
| 绩效经济学 | Agent 365 analytics（ROI）、LangSmith spend by outcome、Agent Optimizer | RSI 评测闭环、配额/成本（模块 06）；缺按结果归因成本 | **部分**，且对外无产品面 |

补充结构性差距：**"组织语言"缺失**——千智的产品语义里没有"部门/汇报线/岗位"这类组织概念，教育行业（家校/教研/院系）恰恰是强组织场景；竞品把组织关系做进了数字员工定义（钉钉实践）。

## 5. 机会在哪与下一步做什么

### 5.1 对标更换建议（本次调研的核心产出）

| 对标位 | 产品 | 用途 |
| :--- | :--- | :--- |
| 组织范式主对标 | Microsoft Agent 365 | 身份/台账/生命周期/绩效的产品形态锚点；同时是"必须避开正面对抗"的警示（E7 捆绑免费发） |
| 国内形态主对标 | 钉钉数字员工 | 中文买单语言（数字员工/组织级助理/安全备案）与 IM 原生分发锚点 |
| 机制对标 | LangSmith Fleet + Tool Gateway | 治理产品定义模板（台账/执行身份/白名单审计） |
| 机制对标 | Salesforce Agent Optimizer + Multi-Agent Orchestration | 绩效产品面 + 团队编排命名参照 |
| 反面参照（不做） | Dots / Grok Bot / Claude Cowork / 豆包工作伙伴 | 个人常驻形态确认不做；其治理空洞作销售切入 |
| 基础设施参照（非对标） | agno AgentOS | "一 runtime 多接口面"（MCP/A2A/AG-UI）机制参照 |

### 5.2 叙事升级路线（不新增窗口即可执行的部分）

产品定位表述升级：**"给个人提效的 Agent 平台" → "给组织提效的 Agent 组织平台（企业 AI 劳动力）"**。V2 README §2"两类使用面"扩为三层：产品智能层（超级智能体）、企业应用层（受约束 AI 应用）、**Agent 组织层（身份/台账/组织关系/绩效）**。

已排期项的重述（窗口不变，验收口径按 Agent 365 能力清单校准）：

| 需求 | 原叙事 | 组织化叙事 | 校准点 |
| :--- | :--- | :--- | :--- |
| A8（08/FR-V2-2） | Agent 台账与成本归因 | **Agent Registry + Analytics** | 补"关系图谱"（Agent↔Agent/工具/数据连接可视化）验收 |
| A4（12/4.1c） | 审批组织级上限 | **Lifecycle/Governance 规则** | 补"无主检测/过期停用/风险拦截"类自动规则的远期位 |
| A6（07/FR-V2-3） | 审批送达企业 IM | **数字员工入职/履职治理面** | 审批表单带身份校验+送达记录（Dify New HITL 已是参照） |

### 5.3 需要立项评估的新增项（唯一一个）

**Agent 级身份与组织关系模型**：独立于用户身份的 Agent 实体（登记人/责任人/权限域/部门映射/状态机：候选→在岗→停用），落点模块 01（用户与工作区）+ 08（生产运行与治理），与 A8 台账互为表里。这是组织化叙事里唯一没有既有排期覆盖的缺口。按纪律走模块级需求评审、升需求版本、先出规格再定窗口；未定稿前不占需求版本。

### 5.4 竞争烈度与差异位（诚实的边界）

1. **不与微软正面打全公司控制面**：Agent 365 以 E7 套装近乎免费发放，$15 独立 SKU 只是锚价。千智的活法是差异位四件套——**行业纵深（教育）+ 开放标准（MCP/A2A/Skills，可迁移）+ 私有化交付 + RSI 成本经济学**。教育行业政策窗口（遴选三要件）与组织化台账+评测天然互为材料。
2. **"组织化"不替代"执行质量"**：Agent 365 的价值前提是企业里已有大量在干活的 Agent；台账治理是放大器不是替代品。千智执行内核（双轨制/Actor/RSI/模型经济学路线）继续按既有路线图推进，组织层叠加其上。换对标改的是**对外叙事与治理层排期**，不是执行层路线。
3. **覆盖面风险**：国内端侧产品 MCP client 支持度、数字员工 RPA 厂商（来也/实在等）动向未在本次覆盖，建议补一轮专项调研（已列入 JSON 建议，优先级中）。

## 6. 方法与局限

- 来源以官方产品页/官方文档/官方博客原文为主（2026-12-01 经 webReader 直抓 5 站：microsoft.com、docs.agno.com、crewai.com、langchain.com、salesforce.com），搜索摘要为辅；Dots 细节、Grok Bot 细节以二手来源为主（置信中），引用时已标注。
- WebFetch 通道受网络策略限制（与 Q4 文档同环境约束），改用 webReader MCP 通道；OpenAI help center 抓取失败一次，改经搜索摘要核实。
- CrewAI "63% Fortune 500"、各产品自报数据未经第三方验证，引用已注明"自报"。
- 本文是决策输入；采纳项进入产品文档后以 PRD 为准，本文不重复需求定义。结构化数据已写入 [competitive-analysis.json](../.ompm/competitive-analysis.json)（analysis id: agent-org-forms-2026-12-01）。

## 7. 修订记录

| 版本 | 日期 | 内容 |
| :--- | :--- | :--- |
| 1.0 | 2026-12-01 | 首版：Agent 组织形态三层框架；海外 6 例（Agent 365/LangSmith/Agentforce/Dots/Grok Bot/Cowork）+ 框架协议层 3 例（agno/CrewAI/A2A）+ 国内钉钉数字员工；对标更换建议与叙事升级路线；新增立项项 1 项（Agent 身份与组织关系） |
