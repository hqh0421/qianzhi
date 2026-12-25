# v3.0 契约冻结登记：细粒度节点库废弃 + 能力块粒度契约冻结

> 文档版本 v1.0｜对应裁决：[PRODUCT_DIRECTION §画布职责重构](../../prd/PRODUCT_DIRECTION.md)（2026-12-02/12-04 拍板）｜登记时间：2026-12-08｜上级入口：[映射表 v3.0](../../product/00-版本与需求映射.md)

## 冻结内容（2026-12-04 拍板，本文件为执行登记）

1. **细粒度节点库冻结废弃**：代码节点/工具节点等旧维度节点**停止新增能力**（不新增节点类型、不扩展旧节点字段语义）。存量流程**只读兼容**直至自然消化——平台未生产部署，无迁移压力；旧工作流可读、可查看运行历史，不新建编辑入口。
2. **能力插件契约粒度冻结**：新节点粒度 = **能力块**（agent-loop、工具调用、知识召回等能力维度），为能力插件化留缝。本版冻结其**契约粒度声明**：
   - 能力块 = manifest（能力声明）+ 契约测试 + 沙箱执行声明三件套的挂载单元；
   - 约束三分层语义照旧（能力插件自带预算/审批声明；围栏与地基永驻——`constraints.py` 清单语义不变）；
   - 插拔口径 = **安装期插拔**：装新能力包→新计划可用；在跑流程按旧快照跑完。不做运行时热卸载（版本/状态迁移/沙箱三重复杂度，不进本期）；
   - 边界不变（核心决策 7）：委派即工具调用、无自由 handoff、无共享内存——能力插件不是图内自由协作，Actor 监督树语义照旧。
3. **对内不对外**：能力插件化是引擎架构增量（可安装/可迁移/ISV 可贡献行业节点），"插件化低代码"不作为对外定位与获客卖点（§1.1 纪律延续）。

## 与 v3.0 各形态的关系

| 形态 | 契约落点 |
| --- | --- |
| 计划（一等数据结构） | 计划步骤引用能力块契约（`agent_plans.steps`），细粒度节点不出现在新计划里 |
| 钉住计划（fixed plan） | 钉住的是「一次批准的计划」（能力块编排），不是旧节点图 |
| 审计视图 | 事件流投影按计划版本对照执行，不按旧节点图 |

## 后续排期

- 能力插件 manifest + 契约测试 + 沙箱执行声明的**完整规格**与可迁移包 A1 合并评估（v3.0 之后独立立项，走模块级需求评审——PRODUCT_DIRECTION §立项与排期含义）；
- 存量细粒度流程只读兼容的退役时间点随生产部署节奏另定。

## 冻结清单定稿（V30-WP-FRZ-1，2026-12-09）

> 机械口径：`app/core/nodes/catalog.py` 的 `FROZEN_NODE_TYPES`（快照守卫 `tests/test_node_catalog_freeze.py`）。逐类评审结论如下。

| 类别 | 节点 | 结论 | 理由 |
| :--- | :--- | :--- | :--- |
| 冻结 | agent、llm、classifier、router、evaluator、param-extract | ✅ replacedBy=`agent-loop` | 语义/AI 单步节点，由 agent-loop 能力块承载 |
| 冻结 | code、tool、api、search、file、template、variable、calculator、datetime、json、list、table、translate、file_parser、var-agg | ✅ replacedBy=`tool-call` | 旧维度功能/数据操作单步节点，由 tool-call 承载（search 功能本体经 agent 工具链继续存在，冻结的是节点粒度非功能） |
| 冻结 | knowledge | ✅ replacedBy=`knowledge-recall` | 知识检索单步节点 |
| 冻结 | human_approval | ✅ replacedBy=`human-approval` | 审批单步节点（durable approval 语义随能力块） |
| 冻结 | wait | ✅ replacedBy=`wait-trigger` | 等待单步节点（PRD 03 §3.2 的 Durable Wait 需求池随新语义并入能力块） |
| 保留 | start、end、webhook、schedule_trigger | ✅ 保留 | 触发/边界结构，执行容器语义 |
| 保留 | condition、loop、iteration、merge、parallel | ✅ 保留 | 确定性编排结构（存量流程运行必需；新计划由步骤序列承载编排，不依赖新画布） |

存量兼容边界（C6 缺省口径）：可打开、可读、可按原样运行；禁止新增冻结节点；存量冻结节点参数可编辑。交互面（节点库过滤 / legacy 标识 / 保存拒绝）随 V30-WP-FRZ-2 落地。
