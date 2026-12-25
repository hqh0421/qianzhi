# Workflow 模块文档索引

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档版本 2.0｜适用版本：历史 V2（V3 待专项复核）｜状态：模块导航｜更新时间：2026-09-07｜上级入口：[技术架构总入口](../README.md)

| 类型 | 文件 | 唯一职责 |
| :--- | :--- | :--- |
| 主架构 | [工作流执行引擎](WORKFLOW_EXECUTION_ENGINE.md) | DAG、状态机、节点执行、重试和恢复 |
| 专项规范 | [Workflow-as-Tool](WORKFLOW_AS_TOOL_ARCHITECTURE.md) | 发布、版本、注册、调用和嵌套边界 |
| 专项规范 | [节点输入契约](WORKFLOW_NODE_INPUT_CONTRACT.md) | 定义、生成、运行和单节点测试输入 |
| 专项规范 | [节点体系](NODE_ELEMENTS.md) | 节点类型、能力来源和工具映射 |
| 开发规范 | [节点开发规范](NODE_DEV_STANDARDS.md) | 节点目录、Schema 和开发门禁 |
| 专项规范 | [联网查询节点](WORKFLOW_SEARCH_NODE.md) | 搜索节点的输入输出与失败语义 |

产品范围见[工作流生产化](../../prd/modules/03-workflow-production.md)，状态见[工作流进度](../../progress/WORKFLOW_PRODUCTION_PROGRESS.md)。
