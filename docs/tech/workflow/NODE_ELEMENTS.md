# 工作流节点与工具体系

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

更新时间：2026-08-21

产品范围：[V1 工作流自动化（历史）](../../HISTORY.md)、[V2 工作流生产化](../../prd/modules/03-workflow-production.md)

当前状态：[工作流生产化进度](../../progress/WORKFLOW_PRODUCTION_PROGRESS.md)

本文取代旧的节点分析、节点总结和节点增强计划，只保留当前架构与稳定约束。

节点定义、生成、入口输入和单节点测试的不可变原则以[工作流节点定义、生成与运行输入统一契约](WORKFLOW_NODE_INPUT_CONTRACT.md)为最高规范；本文不得作出与其冲突的解释。

## 1. 核心原则

千智不为每个外部应用增加一种核心节点。工作流能力分为：

1. 核心节点：控制流、AI、数据处理和平台资源操作。
2. `tool` 节点：调用统一 Tool Registry 中的工具。
3. 工作区动态工具：HTTP、MCP、Skill 和 SaaS Connector 动作。
4. Workflow App：已发布工作流以强类型工具形式被 Agent 或其他 surface 调用。

Gmail、飞书、钉钉等能力属于动态工具生态，不进入核心节点类型目录。

## 2. 规范来源

| 层 | 权威来源 | 职责 |
| :--- | :--- | :--- |
| 后端 Catalog | `backend/app/core/nodes/catalog.py` | 名称、类别、配置 schema、输入输出、控制流端口和可执行声明 |
| 后端 Registry | `backend/app/core/nodes/registry.py` | `node_type → Handler` 运行时映射 |
| Handler | `backend/app/core/nodes/handlers/` | 节点真实执行逻辑 |
| 前端 Registry | `frontend/blocks/registry.ts` | 展示组件及少量 UI 元数据，不能另建业务 schema |
| API | `/api/v1/workflows/node-schemas` | 向前端与 Copilot 输出规范节点契约 |

Catalog 与 Registry 类型集合必须由阻断测试保持一致。前端不得把本地静态定义当作后端能力事实。

## 3. 节点契约

每个节点至少声明：

- 稳定 `type`、名称和类别；
- 配置字段及默认值；
- `inputs`、`outputs` 与 `runtimeInputs`；
- 控制流 `flow` 端口；
- 是否有真实 Handler；
- 超时、重试和副作用边界。

其中 `inputs` 是节点数据端口，`runtimeInputs` 只是在无法自动推导时补充单节点测试参数；两者都不是工作流入口输入 schema。工作流入口输入只由 Start 的规范变量契约定义，单节点测试输入必须由节点实例的实际未满足依赖推导。

控制流端口只连接执行路径。节点数据通过显式 `dataBindings` 引用已启用的上游输出；运行时解析结果写入 `resolvedConfig`。

## 4. 核心节点类别

| 类别 | 典型节点 | 约束 |
| :--- | :--- | :--- |
| 入口与出口 | start、webhook、end | 入口无入边，出口无出边；Webhook 正式入口绑定发布版本 |
| AI | llm、agent、classifier、knowledge | 模型和知识库必须校验工作区资源；模型失败不能静默伪造结果 |
| 控制流 | condition、loop、iteration、parallel、join、human_approval | 动态端口、子图作用域、汇合和暂停恢复语义必须明确 |
| 数据处理 | template、variable、var-agg、json、list、param-extract | 输入输出类型必须可校验；不可信模板的独立沙箱属于 V2 红线 |
| 工具与资源 | api、tool、table、file、search | 外部副作用默认不重试；高风险写操作进入审批与审计 |

精确节点列表以运行时 Node Schema API 为准，本文不复制容易漂移的数量和完成度表。

## 5. 单节点测试与整图运行

- 单节点测试使用当前画布快照，只校验目标节点及其直接输入。
- 单节点测试必须扫描目标节点配置中的变量引用、`dataBindings`、类型专用依赖和特殊 `runtimeInputs`，只向用户索取未被常量、默认值或 Pin Data 满足的依赖。
- 依赖上游数据时优先使用显式映射或 Pin Data，不得把上游依赖伪装成新的工作流入口字段。
- 只有推导后的未满足依赖集合为空时，界面才能显示“无需输入”。
- 整图运行必须通过入口、终点、连通性、端口、映射来源和类型检查。
- 整图运行只接受按 Start schema 校验的结构化 JSON `inputs`，不得新增字符串拼接输入协议。
- 节点失败、跳过、取消、审批等待都必须产生可回放状态。

## 6. 新增能力的判断顺序

新增能力前依次判断：

1. 是否可增强现有节点操作；
2. 是否应实现为 Tool Registry 工具；
3. 是否属于 MCP、Skill、Connector 或 Workflow App；
4. 只有出现新的画布控制流或独立配置交互语义时，才新增核心节点类型。

禁止仅因竞品存在某节点就复制节点壳；参考项目内容放入 `docs/reference/`，不能形成当前 P0。

## 7. 变更门禁

新增或修改节点必须同步：

1. Catalog schema；
2. Registry 与 Handler；
3. 前端渲染/配置组件；
4. Copilot 可见 schema；
5. 成功、失败、缺参、端口和数据映射测试；
6. [工作流生产化进度](../../progress/WORKFLOW_PRODUCTION_PROGRESS.md)。
7. [统一输入契约](WORKFLOW_NODE_INPUT_CONTRACT.md)中的生成同构与运行输入验收矩阵。

详细编码规范见[节点开发规范](NODE_DEV_STANDARDS.md)，运行语义见[执行引擎](WORKFLOW_EXECUTION_ENGINE.md)。
