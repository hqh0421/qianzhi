# Agentic Browser RPA 市场观察

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 研究资料｜更新时间 2026-09-02｜上级入口 [文档总入口](../../README.md)

日期：2026-09-01；范围：全球技术方案。

## 市场概览

本次研究聚焦技术趋势与产品架构，不做商业市场规模估算。未找到足够权威的一手 TAM、SAM、SOM 和增长率数据，因此全部标记为 Unknown。

## 已验证趋势

1. DOM 与视觉混合：Stagehand 将 Agent 分为 DOM、Hybrid、CUA 三种模式，说明结构化交互仍是默认基础，视觉能力用于补足坐标类界面。
2. 确定性执行加受控自愈：UiPath Healing Agent 在既有 Unified Target 之上按需修复 selector、等待和弹窗，而不是让模型从头接管流程。
3. 持久编排：UiPath Maestro 将 Robot、Agent、API 和人工步骤放进可暂停、恢复、重试的持久流程。
4. 可复现评测：Browser Use 发布任务集、运行脚本和 traces；稳定性竞争正在从 Demo 转向可回归评测。

## 机会

千智已经具备自托管 Steel 与受控 Worker，机会不在于增加更多浏览器框架，而在于把确定性执行、语义 proposal、视觉 proposal、逐步验证和持久任务状态统一到一个控制面。

## 主要来源

- https://docs.stagehand.dev/v3/basics/agent
- https://docs.uipath.com/agents/automation-cloud/latest/user-guide-ha/what-is-healing-agent
- https://docs.uipath.com/maestro/automation-cloud/latest/user-guide/overview
- https://github.com/browser-use/benchmark

详细竞品拆解与迁移建议见 `docs/product/competitive-analysis/rpa-browser-agents-2026-09-01.md`。
