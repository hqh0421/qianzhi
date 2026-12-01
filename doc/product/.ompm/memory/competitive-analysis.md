# Competitive analysis memory

> 文档元数据：文档版本 1.0｜适用产品版本 V2｜状态 内部产品记忆｜更新时间 2026-09-02｜上级入口 [文档总入口](../../../README.md)

- 2026-09-01：浏览器 RPA 研究优先使用官方文档与开源仓库。跨厂商自报 benchmark 不直接比较；重点比较执行协议、验证、自愈、持久状态和评测可复现性。
- 千智现有 Steel + agent-browser Worker 具备良好隔离基础，后续优先补 versioned refs、postconditions、bounded healing、workflow replay 和 durable task service。
- 2026-12-01（Agent 组织形态期）："组织形态"须区分蜂群叙事（自由协作，不做）与劳动力叙事（身份/台账/生命周期/绩效，企业买单点）。优质信源：microsoft.com/microsoft-agent-365（组织化范式定义）、docs.agno.com/agent-os（AgentOS 一词主流所指=agno）、langchain.com/blog（Fleet/Tool Gateway）、salesforce.com/agentforce（digital labor/Agent Optimizer）、open.dingtalk.com（个人助理→组织级审批不可逆）。领域基线：Agent 365 $15/席且含于 E7 $99 套装；Dots GA 2026-11-18 默认开启管理员 opt-out；A2A v1.0（2026-03）已入 AAIF。本环境 WebFetch 被网络策略拦、WebSearch 有 429 限流——官方页直抓走 webReader MCP 通道最稳，搜索单条串行发。
- 对标体系（2026-12-01 起）：组织范式主对标 Microsoft Agent 365、国内形态主对标钉钉数字员工、机制对标 LangSmith Fleet/Tool Gateway 与 Agent Optimizer；个人常驻 Agent（Dots/Grok Bot/Claude Cowork）为反面参照不做。千智组织化缺口=Agent 级身份与组织关系模型（唯一无排期覆盖项），台账/组织上限/审批送达对应 A8/A4/A6（v3.2），叙事升级不改执行层路线。
