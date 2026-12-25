# V3 默认上下文白名单

> 文档元数据：文档版本 3.0｜适用产品版本 V3｜状态 当前维护｜更新时间 2026-12-25｜上级入口 [文档总入口](README.md)

仅下列文件可作为千智 V3 默认上下文入口，按需要读取；禁止把整个 docs/、旧分支、Git 历史、专项历史记录和外部研究递归导入。列表之外的文档仅用于按需核对专项证据，状态须回到当前代码与验收确认。

| 文件（相对 docs/） | 使用范围 |
| --- | --- |
| [README.md](README.md) | 当前入口与维护规则 |
| [prd/PRODUCT_DIRECTION.md](prd/PRODUCT_DIRECTION.md) | 产品目标、职责与边界 |
| [CODE_SYNC_BASELINE.md](CODE_SYNC_BASELINE.md) | 源码可见事实与未验收界限 |
| [TECH_PROGRESS_MAP.md](TECH_PROGRESS_MAP.md) | 模块导航；不自动展开下级 |
| [progress/PROJECT_STATUS.md](progress/PROJECT_STATUS.md) | 当前状态和下一步 |
| [prd/README.md](prd/README.md) | 当前范围及验收要求 |
| [tech/README.md](tech/README.md) | 当前技术原则和按需契约 |
| [tech/workflow/PLAN_DATA_MODEL.md](tech/workflow/PLAN_DATA_MODEL.md) | 计划实体与语义，具体运行按代码核验 |
| [tech/workflow/CAPABILITY_BLOCK_CONTRACT.md](tech/workflow/CAPABILITY_BLOCK_CONTRACT.md) | 冻结能力块字段及协议 v1，不是产品 V1 |

明确排除：历史导航、所有 prd/modules 专项旧版本描述、进度历史台账、reference、research、竞品资料、旧需求和发布版本映射大表、.ompm 旧研究；需要具体证据时按路径精确读取，不能把研究建议或旧测试结果冒充当前验收。

每次产品边界变动应先更新此索引和总纲，代码/验收变动更新事实和进度；旧内容由 Git 历史追溯。
