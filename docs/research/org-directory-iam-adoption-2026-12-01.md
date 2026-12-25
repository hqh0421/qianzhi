# 企业组织目录与 IAM 选型调研（2026-12-01）

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 V2+｜状态 研究资料（决策输入，非产品承诺）｜更新时间 2026-12-01｜上级入口 [文档总入口](../../README.md)

调研模式：开源同类调研（tech-research 模式 A）｜调研日期：2026-12-01（官方文档/搜索当日核实）
服务对象：[模块 01 §9](../prd/modules/01-user-workspace.md) 01/FR-V2-3"企业组织目录骨架"的实现策略，及后续 B1~B3 的组件路线。

## 1. 需求锚定（能力清单，来自 01/FR-V2-3 验收判据）

| # | 能力 | 本切口要求 |
| :--- | :--- | :--- |
| F1 | Organization 实体 | 一组织多工作区，存量工作区可挂入 |
| F2 | 部门树 | 层级、手工维护（增删改/停用） |
| F3 | 成员-部门归属 | 一人多部门 |
| F4 | 目录查询接口 | 供 Agent 部门/汇报线映射（01/FR-V2-2）消费 |
| F5 | 目录变更审计 | 变更留痕 |

**明确不要**（本切口边界）：SSO/SCIM/MFA（B2）、IM 通讯录同步（B3 后半截）、自定义角色（B1）、条件访问（B4）。

## 2. 候选与核实结果

### 2.1 Casdoor（已在本栈，v2.9.1 接入登录）——核实[官方文档](https://casdoor.ai/docs/category/organizations)（高）

- **Organizations 是核心单位**（"core unit for managing users and applications"），原生多组织；
- **Organization tree**：组织内用户分组与分组层级（树形 groups）——F1/F2/F3 的直接对应物；
- **Syncer 全套**：数据库/Azure AD/AD/Google Workspace/Keycloak/Okta/**SCIM 2.0**/AWS IAM/**WeCom（企微）/DingTalk（钉钉）/Lark（飞书）**——B3 后半截（目录同步）未来零自研；
- **SCIM 2.0 服务端**：可被外部系统按标准协议管理身份；
- **MCP Auth Provider**（官方文档导航在列）：Casdoor 已定位 "IAM for the AI Agent era"（OAuth 2.1 for AI agent authentication）——未来编外 Agent（07/FR-V2-5）的认证可直接评估复用；
- Casbin 权限引擎、Webhooks 齐备；CNCF Landscape 项目；Apache-2.0。

### 2.2 Keycloak 26+ Organizations——核实官方 docs/issues（高）

Organizations 已进核心（26.x API 在列），但：曾长期 preview、[多租户 SaaS 就绪度社区存疑](https://github.com/keycloak/keycloak/discussions/41622)、Organization Groups 仍在路线图无排期（[issue #34013](https://github.com/keycloak/keycloak/issues/34013)）。可用但成熟度低于预期，且千智栈内无 Keycloak——无引入理由。

### 2.3 Microsoft Entra Agent ID——核实 [learn.microsoft](https://learn.microsoft.com/en-us/entra/agent-id/what-is-microsoft-entra-agent-id)（高）

Agent identity = **特殊类型的 service principal**（目录既有对象），加 agent blueprint 定义认证设置并持有凭据；agent registry 正在与 Agent 365 归并；条件访问从用户扩展到 Agent。**范式验证**：微软做 Agent 身份的方式就是"传统目录对象 + 传统 IAM 控制面延伸"，无新发明——用户"这地方没啥创新"的判断在头部厂商处成立。

### 2.4 国内通讯录源（钉钉/企微/飞书）

作为**同步源**成熟（官方开放 API 长期稳定）；但千智不自建对接——Casdoor Syncer 已内置三端 syncer，未来 B3 需要时只做配置。教育行业（院系/班级）通常无 IM 目录，手工维护仍是主路径。

### 2.5 授权引擎（OpenFGA/SpiceDB，Zanzibar 模式）

本次未深查，**列为 B1 资源级 ACL（05/FR-6，v3.2 已排）启动时的评估项**——千智三域 ACL 是业务语义强的自有模型，是否引入关系引擎属技术架构决策，不在本切口范围。

### 2.6 自建（千智库内 org/dept 表）

技术上最简单，但 F5 审计、未来 B2/B3（SSO/SCIM/IM 同步）全要重做，且与已在栈的 Casdoor 能力重复——违反"开源收割"纪律，不推荐。

## 3. 对比矩阵

| 能力 | Casdoor（在栈） | Keycloak 26+ | 自建 | Entra Agent ID（范式参照） |
| :--- | :--- | :--- | :--- | :--- |
| F1 Organization | **[可直接复用]** | [可直接复用]（成熟度存疑） | [需改造] | [仅参考设计] |
| F2 部门树（组织树/groups） | **[可直接复用]** | [需改造]（org groups 未落地） | [需改造] | [仅参考设计] |
| F3 成员归属（多分组） | **[可直接复用]** | [可直接复用]（基础） | [需改造] | [仅参考设计] |
| F4 查询接口（供 Agent 映射） | **[需改造]**（千智经其 OpenAPI 消费 + 本地缓存） | [需改造] | [可直接复用]（自有表） | — |
| F5 变更审计 | **[可直接复用]**（其操作日志）+ 千智调用审计 | [可直接复用] | [需改造] | [仅参考设计] |
| 未来 B2 SSO/MFA | **[可直接复用]**（已接入登录，扩配置） | [可直接复用] | 自研成本高 | — |
| 未来 B3 目录同步（钉钉/企微/飞书/SCIM） | **[可直接复用]**（内置 Syncer） | 部分（LDAP/AD） | 自研成本高 | — |
| 未来编外 Agent 认证 | **[需改造评估]**（MCP auth provider 与 07/FR-V2-4 凭据体系衔接） | 无对应 | 自研 | [仅参考设计] |

## 4. 组合策略（薄切口的实现路径结论）

**01/FR-V2-3 改为"复用 Casdoor 为目录源"，千智不自建目录**：

1. **Casdoor 承载**：Organization + 组织树（groups 层级）承载 F1~F3。**目录管理界面由千智前端自建薄管理页**（2026-12-01 用户拍板：管理体验并入千智，写路径仍走 Casdoor API，千智库内不建部门表——防双写；**不做 Casdoor 前端源码合并**：永久 fork 维护负担，违反模块 18"整件使用 > 移植做法"开源引入纪律），Casdoor 原生控制台保留为平台运营兜底入口；**Casdoor 容器并入千智 bundle compose**（上游 tag pin、health check、数据卷持久化、密钥入 .env、内网不暴露公网），从试点旁路转正为交付标准件，其升级策略纳入交付升级检查（DB 迁移破坏性核对）；
2. **千智消费**：经 Casdoor OpenAPI/SDK 查询目录（F4），供 01/FR-V2-2 的 Agent 映射使用；本地**只缓存不双写**（缓存失效策略与降级口径由技术方案定），避免部门树两处维护；
3. **千智自研只剩**：Agent↔目录映射关系本身（01/FR-V2-2）+ 工作区挂接 Organization 的业务关系——这恰是 Agent 组织化语义所在，不是传统 IAM 范围；
4. **前置验证项**：现网 Casdoor（v2.9.1 试点部署版本）是否已含 organization tree/groups/SCIM 能力——版本不足则先升 Casdoor（网关式外部组件升级，不占千智需求窗口）。

**后续直接可用组件清单（B1~B3 路线）**：

| 阶段 | 需求 | 直接可用组件 | 自研剩余 |
| :--- | :--- | :--- | :--- |
| B1 团队版 | 资源级 ACL（05/FR-6） | 千智三域 ACL 自有模型继续（语义强）；Zanzibar 引擎列为启动时评估项【本次未验证】 | ACL 本体（已排 v3.2） |
| B2 企业身份 | SSO/MFA/SCIM 服务端 | **Casdoor 原生全量**（OIDC/SAML/MFA/SCIM provider） | 零（配置 + 试点扩面） |
| B3 企业目录 | IM/HR 目录同步 | **Casdoor Syncer**（钉钉/企微/飞书/SCIM 2.0/Azure AD） | 零（配置） |
| （前瞻）编外 Agent 认证 | Agent 身份令牌 | **Casdoor MCP auth / OAuth 2.1 for agents** 评估，与 07/FR-V2-4 凭据体系衔接 | 凭据↔AgentID 绑定语义 |

## 5. 风险登记

| 风险 | 等级 | 处置 |
| :--- | :--- | :--- |
| 现网 Casdoor 版本能力漂移（试点版本可能无组织树/SCIM） | 高 | v2.9.5 开工前核对版本，不足先升级 Casdoor（前置条件写入映射表） |
| 目录源外部化 = 运行时依赖 Casdoor 可用性 | 中 | 千智本地缓存 + 降级口径（缓存兜底、只读降级），技术方案定 |
| 双写不一致（千智私自存部门树副本） | 中 | 架构约束：目录唯一事实源在 Casdoor，千智只读+缓存 |
| Casdoor 上游变更（license/功能） | 低 | Apache-2.0 稳定；CNCF Landscape 项目，弃坑风险低 |
| Keycloak 路线 | — | 不引入；若未来多租户 SaaS 需求爆发再评估 |

## 6. 对"没创新可做"判断的回答

**成立，且成立得越彻底越好**：目录、SSO、SCIM、同步全是传统 SaaS 商品件（微软把 Agent 做成 service principal 即为铁证），千智的正确动作是收割（Casdoor）而非发明。创新预算应全部花在传统 IAM **覆盖不到**的 Agent 特有语义上——AgentID 生命周期状态机、责任人失配检测、编外客户端身份——这些恰好已在 01/FR-V2-1~2 与 08/FR-V2-3 里，且是竞品台账之外千智可以做出差异的地方。

## 7. 搜索记录

- 检索词：Casdoor organizations groups departments SCIM support documentation / Casdoor organization groups SCIM support documentation / Microsoft Entra Agent ID agent identity registry learn.microsoft / Microsoft Entra Agent ID agent identity directory learn.microsoft / Keycloak 26 organizations feature release
- 直抓页面：[casdoor.ai/docs/category/organizations](https://casdoor.ai/docs/category/organizations)（2026-12-01 原文，含 Syncer/SCIM/MCP 导航结构）
- 关键来源：[Casdoor SCIM overview](https://casdoor.ai/docs/scim/overview)、[Casdoor Terraform organization](https://registry.terraform.io/providers/casdoor/casdoor/latest/docs/resources/organization)、[Casdoor releases](https://github.com/casdoor/casdoor/releases)、[Entra Agent ID 文档中心](https://learn.microsoft.com/en-us/entra/agent-id)、[Entra agent registry 与 Agent 365 归并](https://learn.microsoft.com/en-us/entra/agent-id/agent-registry-convergence)、[Keycloak orgs 多租户讨论 #41622](https://github.com/keycloak/keycloak/discussions/41622)、[Keycloak issue #34013](https://github.com/keycloak/keycloak/issues/34013)
- 局限：Authentik 未深查（Casdoor 已满足在栈复用，无引入动机）；OpenFGA/SpiceDB 未验证（列后续评估）；现网 Casdoor 具体版本能力未实测（列 v2.9.5 开工前验证项）。

## 8. 修订记录

| 版本 | 日期 | 内容 |
| :--- | :--- | :--- |
| 1.0 | 2026-12-01 | 首版：锚定 F1~F5；候选 5 线核实；结论=复用 Casdoor 目录源、千智自研仅剩 Agent 映射语义；B1~B3 直接可用组件清单 |
