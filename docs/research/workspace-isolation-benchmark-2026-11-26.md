# 工作区隔离对标调研：企业级与个人级 Agent 平台怎么做

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜状态 调研结论待评审｜调研日期 2026-11-26｜调研人 研发侧
> 上游需求：[模块 12 §4.2 工作区与资源隔离](../prd/modules/12-platform-security.md)
> 触发背景：核查发现 Qianzhi 当前隔离边界只到 workspace，`resource_scope=personal` 仅为标记、Agent 产物无 owner。本文用于确定改造方向。

---

## 0. 结论摘要

**一句话**：业界没有一个平台把「工作区隔离」当成一层，而是当成**四层串联的边界**——租户（谁的数据）→ 工作区（哪个空间）→ 资源（哪份资产）→ 用户（谁创建的、谁被授权）。Qianzhi 目前只做实了第二层，第一层靠部署、第三层缺 ACL、第四层缺归属。

八条可直接吸收的精华：

| # | 原则 | 代表产品 | Qianzhi 现状 |
|---|---|---|---|
| 1 | **两把锁**：RBAC 管「能做什么」，归属校验管「能碰谁的数据」，两者缺一不可 | 全行业（AWS SaaS 指南、Dify、n8n） | 只有第一把（capability），第二把只到 workspace |
| 2 | **私有默认**：新建资源默认仅创建者可见，显式动作才开放 | Dify 知识库默认 `only_me`；Notion private teamspace | 相反：默认 `team`，全员可见 |
| 3 | **产物必须有 owner**：AI 生成的文件也要记 `created_by`，否则永远无法按人隔离 | Coze「本人名下资源」；n8n 资源所有权 | 缺失：Agent 写文件不写 `created_by` |
| 4 | **权限继承 / security trimming**：Agent 只能读「当前用户本来就有权读」的内容 | Microsoft 365 Copilot | 未实现：检索按 workspace，不按用户 |
| 5 | **管理员可见性要显式声明**：是「管理员可看全部」还是「管理员也看不到」必须在产品上写明 | Notion 明示 owner 可看 private 页面；Dify 明示 owner/admin 始终可访问 | 未定义（当前事实是全员可见，等于选了最宽的一档） |
| 6 | **资源级 ACL + 角色例外**：角色给基线权限，单个资源可覆盖 | Dify（角色 + 资源访问 + 个人权限例外） | 无资源级 ACL |
| 7 | **存储隔离三档**（同桶前缀 / 独立桶 / 独立账号），按合规要求选档；云上配 STS 短时凭证，绝不下发长期 Key | AWS SaaS 指南、MinIO AssumeRole | 第一档（单桶前缀 + 共享 AK/SK） |
| 8 | **授权模型随协作复杂度演进**：ACL → RBAC → ABAC → ReBAC（Zanzibar/OpenFGA），层级继承与动态共享必须由模型原生支持 | Google Zanzibar/OpenFGA、Supabase RLS | 模型 = workspace_id 字段 + 硬编码判断 |

---

## 1. 调研范围与方法

- **对象**：4 个企业级 Agent/自动化平台（Dify、扣子 Coze、ChatGPT Enterprise、n8n）、2 个协作型知识产品（Notion、Microsoft 365 Copilot）、1 个个人级产品线（ChatGPT Projects/Claude Projects）、2 个底层技术范式（Zanzibar/ReBAC、Supabase Storage RLS）。
- **方法**：以官方文档为一等来源（Dify Enterprise 文档、Coze 开放文档、OpenAI Help Center、Microsoft Learn、n8n Docs、Supabase Docs、Notion Help），技术博客仅作为实践参考并在文中标注。
- **口径**：只采信能落到"谁在什么条件下能读到哪条数据"的实现描述，不采信营销页的"企业级安全"表述。

---

## 2. 先把四道边界分清

这是全篇最重要的一张图。多数团队把「工作区隔离」和「权限控制」混为一谈，结果两个都没做透。

| 边界 | 回答的问题 | 失效后果 | 典型实现 |
|---|---|---|---|
| ① 租户隔离 | 这是哪个客户的数据？ | 跨客户数据泄露（最严重） | 独立库/独立桶/独立账号、tenant_id 强制注入 |
| ② 工作区隔离 | 这是哪个空间的数据？ | 同客户内跨部门串数据 | `workspace_id` 前缀 + 成员表 |
| ③ 资源 ACL | 这份具体资产谁能看？ | 同空间内越权（"personal"形同虚设） | 逐资源访问列表、分享关系 |
| ④ 用户归属 | 这份资产是谁的？ | 无法做个人空间、无法追责、无法清理 | `created_by` / `owner_id` 字段 |

一句来自业界的准确表述：**RBAC 决定「已认证主体被允许做什么」，租户隔离决定「该主体被允许触及哪个租户的资源」。一个用户可能通过认证、角色也正确，但应用仍可能让他操作别人的数据——那不是 RBAC 失败，是隔离失败。**（[RBAC 与租户隔离：两种不同的安全边界](https://stajic.de/zh/blog/rbac-vs-tenant-isolation-two-different-security-boundaries)）

对应到 Qianzhi：①靠部署形态（单租户私有化时不存在，多租户 SaaS 时必须有）；②已有且做得不错；③完全没有；④字段有、数据没写、查询没用。

---

## 3. 企业级平台的具体做法

### 3.1 Dify：角色 + 资源访问 + 个人权限例外（三段式）

Dify 的模型是本文最值得抄的一个，因为它和 Qianzhi 的产品形态最接近（工作区 → 应用/知识库/Agent）。

**三段式**：

1. **角色**（工作空间级）：Owner / Admin / Editor / Normal / Restricted + 自定义角色。角色决定"进入房间后能做什么"，一旦授予在整个工作空间生效。
2. **资源访问**（逐资源）：每个应用、知识库、Agent 单独设置可见范围——"全部成员"或"指定成员"。这决定"谁能进入这个房间"。即使你是 Editor，没被加进某个应用的访问名单，这个应用对你不可见。
3. **个人权限例外**（逐人逐资源）：在某个资源上单独覆盖某人的角色权限，例如让 Editor 在该应用上只能查看。

**两个关键默认值（最值得注意）**：

- 知识库 `permission` 三档：`only_me` / `all_team_members` / `partial_members`，**创建空知识库时默认就是 `only_me`**（[API 文档](https://docs.dify.ai/zh/api-reference/knowledge-bases/create-an-empty-knowledge-base)）。
- 但默认值按资源类型分化：**应用和 Agent 默认对全部成员开放，知识库默认仅对创建者、Owner、Admin 开放**（[角色与权限](https://enterprise-docs.dify.ai/zh/3.13.x/use/workspace/roles-and-permissions)）。
- 创建者在访问名单里带「维护者」标记且不可移除；Owner/Admin 始终可访问全部资源，**且不受个人权限例外影响**。

**精华点**：默认值不是"一刀切私有"，而是**按资源的敏感度分化**——协作型资源（应用）默认开放，数据型资源（知识库）默认私有。这个判断非常实用：协作对象开放能提效，数据对象开放只会制造泄露。

### 3.2 扣子 Coze：个人空间 / 团队空间双容器 + 企业三层结构

Coze 是"个人级与团队级并存"的最清晰样本。

- **个人版**：只有个人空间，不能建工作空间，不能邀请他人，资源完全私有。
- **团队版/企业版**：企业 → 组织 → 工作空间三层；不同工作空间的资源与数据相互隔离，空间内成员共享资源。
- **角色三档**：空间所有者（管成员与空间信息）、空间管理员（邀人、删部分资源）、空间成员。
- **最关键的一句**：**"空间成员默认只拥有本人名下资源的管理权限"**（[工作空间概述](https://www.coze.cn/open/docs/guides/teams)）。协作是显式动作——把别人设为协作者，而不是默认共享。
- 企业版另有"功能访问控制"和"空间资源可见性"，由超级管理员在组织层统一收口。

**精华点**：把"个人空间"做成**一等公民容器**，而不是给资源打一个 `personal` 标签。个人空间有独立的资源生命周期，不与团队空间混在一个命名空间里。

### 3.3 ChatGPT Enterprise：workspace 是管理单元，groups 是授权单元，projects 是协作单元

- **workspace**：管理边界（成员、席位、模型可用性、功能开关、共享策略）。
- **groups**：授权边界。支持自定义角色与 RBAC，把"能力开关"按组下发（[管理工作区设置](https://help.openai.com/zh-hant/articles/8411955)）。
- **projects**：协作边界。项目承载 chat / 文件 / instructions / 上下文；可邀请协作者；**Enterprise 管理员可在 workspace 级管理 shared projects，也可按组用 RBAC 控制可用性**（[Using projects in ChatGPT](https://openai.com/academy/projects/)）。
- 还有"project-only memory"：让某个项目自包含，只能引用本项目内的对话，不能跨出边界。

**精华点**：三层各司其职，不混用。**管理单元 ≠ 授权单元 ≠ 协作单元**。Qianzhi 现在把三者都压在 workspace 一张表上，导致"想按组授权"和"想按项目协作"都无处落脚。

### 3.4 n8n：project 是隔离单元，连凭据和执行历史都在里面

n8n 的做法对"Agent 平台"特别有参考价值，因为它的资源和 Qianzhi 很像（工作流、凭据、变量、执行记录）。

- **project 是隔离容器**：每个 project 有自己的 workflows、credentials、data、variables、execution history（[自定义项目角色](https://docs.n8n.ac.cn/user-management/rbac/custom-roles/)）。
- **同一用户在不同 project 可有不同角色**：实例角色（Owner/Admin/Member）跨全实例，项目角色（Admin/Editor/Viewer/自定义）只在项目内生效。
- **个人凭据可用于团队项目但不共享**：凭据选择器分"可用给你（个人）"和"可用在项目 X"，只有所有者与被直接共享者能运行/发布（[Organize work in projects](https://docs.n8n.io/administer/manage-users-and-access/set-permissions-and-roles-rbac/organize-work-in-projects)）。
- **移动资源会撤销共享**，并提示"目标项目缺凭据会导致工作流停跑"——**隔离边界变化时的连带影响必须显式告知**。

**精华点**：**凭据和产物必须同域**。Qianzhi 的文件按 workspace 存、凭据（模型 Key、连接器 Secret）按 workspace 存，这一点是对齐的；缺的是"个人凭据/个人产物"这一档。

### 3.5 Notion：teamspace 做默认值，页面权限覆盖默认

- 层级：Workspace → Teamspace → Page/DB，**teamspace 权限是默认值，单页权限可以覆盖**（[Teamspace 教学](https://lashiblog.com/blog/notion-teamspace-setup-guide)）。
- 四种空间形态：Default（全员强制加入、全员可见）、Open（可自由加入）、Closed（可见但需审批加入）、Private（仅显式邀请可见，Enterprise 才有）。
- **管理员可见性是产品明示的**：企业版工作区所有者**可以访问成员的所有数据，包括标记为私人的页面**（[工作区所有者可以访问的数据](https://www.notionapp.cn/docs/Notion进阶教程/Notion%20账户安全与隐私/4.工作区所有者可以访问的数据)）。
- 成员被移除后，其私人页面立即隐藏；30 天内重新加入则恢复——**个人资源的生命周期跟随成员身份，而不是被删除**。

**精华点**：两点。一是"默认值 + 逐资源覆盖"的继承模型；二是**"管理员能不能看员工私人内容"是一个必须写进产品文档、写在用户协议里的决策，不能靠实现碰巧决定**。Qianzhi 现在的事实是"全员可看"，但没有任何文档这样声明过——这比"选错了"更危险，因为用户会误以为 personal 是私密的。

### 3.6 Microsoft 365 Copilot：security trimming，权限继承是黄金原则

企业级 Agent 里最硬的一条原则，来自微软：

- **Copilot 只摘要或引用用户已被授权访问的内容**；用户在 SharePoint 上无权查看的文件夹，Copilot 也无法读取来生成回答（[数据保护与审计](https://learn.microsoft.com/zh-tw/microsoft-365-copilot/microsoft-365-copilot-architecture-data-protection-auditing)、[培训模块](https://learn.microsoft.com/zh-cn/training/modules/examine-data-security-microsoft-365-copilot/3-examine-copilot-protects-sensitive-business-data)）。
- 加密内容需要同时具备 **View + Extract** 权限，Copilot 才能摘要；只有 View 没有 Extract 时，只能返回链接，不能摘要。
- **Copilot 不新增权限，但会把"权限过宽"从隐患变成现实**：以前靠"没人知道那份文件在哪"保护的过度共享，在自然语言提问面前失效（[SharePoint permissions decide what Copilot can see](https://theunitegroup.co.uk/2026/10/06/sharepoint-permissions-copilot)）。

**精华点（对 Qianzhi 最重要）**：**检索腿（RAG）必须带上用户身份过滤，不能只带 workspace 过滤。** 现在 Qianzhi 的检索按 workspace 走，知识库 `resource_scope` 不参与过滤，等于对所有成员放开。Agent 一旦能自由检索，personal 标记就彻底失效——这一点和文件列表的问题是同一个根因。

### 3.7 横向对比

| 维度 | Dify | Coze | ChatGPT Enterprise | n8n | Notion | Qianzhi 现状 |
|---|---|---|---|---|---|---|
| 租户/工作区层级 | 工作区（+企业版组织） | 企业→组织→工作空间（+个人空间） | workspace + groups | 实例 + project | workspace + teamspace | workspace（单层） |
| 角色模型 | 5 系统角色 + 自定义 | 3 角色 | 默认角色 + 自定义 + 组 | 实例角色 + 项目角色（可自定义） | 成员/受限成员/访客 + 权限组 | 4 角色（owner/admin/member/viewer 近似） |
| 资源级 ACL | ✅ 逐应用/知识库/Agent | 协作者（部分资源） | 项目共享 | 项目内资源共享 | 逐页面 | ❌ |
| 私有默认 | ✅ 知识库 `only_me` | ✅ 个人空间私有 | 项目默认私有，可共享 | 个人凭据私有 | ✅ private teamspace | ❌ 默认 team |
| 产物 owner | ✅ `created_by` + 维护者 | ✅ 名下资源 | ✅ 项目/文件所有者 | ✅ 资源所有权 | ✅ 页面创建者 | ❌ Agent 产物无 owner |
| 管理员可见性 | 明示：始终可访问全部 | 明示：超管统一管理 | 明示：管理员管 shared projects | 明示：实例管理员 | 明示：owner 可看 private | ❌ 未声明 |
| 检索权限继承 | 按知识库权限 | 按空间 | ✅ security trimming | — | Notion AI 按权限 | ❌ 仅 workspace |

---

## 4. 个人级产品怎么做

个人级产品的共性只有三条，但这三条正是 Qianzhi 缺的：

1. **默认全私有**：ChatGPT 的每个对话、每个项目默认只有自己可见；分享是显式动作（shared projects 需要主动邀请）。
2. **"项目"是新一层容器**：ChatGPT Projects 把 chat / 文件 / instructions 收进一个自包含空间，并有 project-only memory 让上下文不越界（[Using projects](https://openai.com/academy/projects/)）。个人用户不需要"权限系统"，但需要"上下文边界"。
3. **个人空间与团队空间物理分离**：Coze 个人版与团队版是两套账号体系、独立积分、部分数据不互通（[从零搭建扣子团队](https://www.coze.cn/open/docs/guides/build_a_new_coze_team)）。**不是给团队资源打个"个人"标签，而是两套容器。**

**精华点**：个人级不需要 RBAC，需要的是"边界默认关闭 + 显式分享"。企业级才需要"角色 + 例外"。Qianzhi 想同时服务两种场景，就必须把这两套语义分开实现，不能用一个 `resource_scope` 字段兼做两件事。

---

## 5. 底层技术范式

### 5.1 授权模型：ACL → RBAC → ABAC → ReBAC

| 模型 | 表达 | 能否做层级继承 | 能否做动态共享 | 管理成本 |
|---|---|---|---|---|
| ACL | 资源上挂人名单 | ❌ | ✅ | 高（每资源维护） |
| RBAC | 人 → 角色 → 权限 | ❌ | ❌ | 低，但角色会爆炸 |
| ABAC | 属性 + 策略 | 需编码 | 需编码 | 中 |
| ReBAC | 主体-关系-客体三元组 | ✅ 原生 | ✅ 原生 | 低（规则只写一次） |

Google Zanzibar 的核心思想：**一切权限都是关系**。三元组 `document:readme#editor@user:alice`，关系可组合、可继承（文件夹 viewer 自动继承到文件）、可反向查询（"这份文档谁能看"）。OpenFGA / SpiceDB / Permify 是开源实现（[RBAC 到 OpenFGA](http://walterfan.github.io/2026-03-05-rbac-openfga-authorization.html)、[Casbin ReBAC](https://casbin.org/zh/docs/rebac)）。

**对 Qianzhi 的判断**：现在不需要上 OpenFGA。Qianzhi 的层级只有两级（workspace → 资源），用 `workspace_id + created_by + resource_scope + 显式授权表` 就能覆盖。但**如果后续要做"文件夹继承 + 单文件覆盖 + 对外分享"**，硬编码会迅速失控，那时应该评估 ReBAC，而不是继续加字段。

### 5.2 对象存储隔离三档

| 档位 | 做法 | 隔离强度 | 适用 |
|---|---|---|---|
| 弱 | 同一 bucket，不同前缀（`tenant_x/...`） | 逻辑隔离，IAM 误配即穿透 | 起步期 |
| 中 | 每租户独立 bucket | 桶级 IAM，跨桶需显式授权 | **多数 SaaS 的默认推荐** |
| 强 | 独立账号 / 独立云项目 | 网络与审计也隔离 | 强合规 |

配套两条硬要求：**云上必须用 STS 短时凭证（如 15 分钟 TTL），绝不下发长期 Access Key**；**关闭匿名访问与桶列举权限**。MinIO 可用 `AssumeRoleWithJWT` 给每个租户签发时效性 Token（[多租户文件存储实践](https://zhxin.blog.csdn.net/article/details/148164311)；[多租户隔离](https://wangyong9999.github.io/lakehouse-wiki/ops/multi-tenancy)）。注意后两条来源是技术博客，属于实践参考而非厂商标配。

**Qianzhi 现状**：单 bucket + 应用层前缀 + 共享 AK/SK，属于"弱"档。私有化单租户部署可接受；**多租户 SaaS 上线前必须升档或至少加 STS**。

### 5.3 Supabase RLS：把授权写进存储层

Supabase 的做法是把策略写在 `storage.objects` 表上，用路径第一层做归属判断：

```sql
create policy "Users manage own folder"
on storage.objects for all to authenticated
using ( bucket_id = 'my_bucket'
        and (storage.foldername(name)) = (select auth.uid()::text) );
```

即：**对象键第一层 = user_id，数据库策略直接比对登录用户**。配套认知是：`service key` 会完全绕过 RLS，所以只能服务端持有（[Storage Access Control](https://supabase.com/docs/guides/storage/access-control)）。

**精华点**：这是"归属字段进对象键"的最简实现。Qianzhi 的键是 `workspace/{ws}/{category}/...`，如果要做个人隔离，可以演进为 `workspace/{ws}/users/{user_id}/...`（个人域）与 `workspace/{ws}/shared/...`（团队域）**两段物理分开**——这样即使查询层漏了过滤，前缀本身就构成第二道防线。

### 5.4 分享链接（signed URL）的边界治理

所有平台都有这个旁路：预签名 URL 在有效期内无需登录即可访问。业界做法是**把它当成独立能力治理**，而不是当成"下载"的一个实现：

- 显式产品入口（"分享"按钮），有审计事件；
- 有效期可配、可撤销；
- 对外分享与企业内分享分档（Notion/SharePoint 都有 tenant 级的"禁止 Anyone 链接"开关）。

**Qianzhi 现状**：`file_manage_sharing` 可生成 24h 直链，无审计、无撤销、无租户开关。

---

## 6. 九条精华（可直接落到需求）

1. **两把锁**：每个读写入口同时校验 capability（能做什么）和归属（这条数据是谁的）。
2. **私有默认，按资源敏感度分化**：数据型资源（知识库/文件）默认私有；协作型资源（应用/Agent）默认空间内可见。
3. **产物必须记 owner**：AI 生成的每一份文件都要写 `created_by`，否则隔离无从谈起。
4. **检索带身份**：RAG 检索必须用"当前用户可见集合"过滤，不能只用 workspace。
5. **管理员可见性显式化**：写进产品文档与用户协议，不能靠实现默认值。
6. **拒绝不泄露存在性**：越权访问统一返回 404，不暴露资源是否存在（Qianzhi PRD 已要求，代码需落实）。
7. **个人域与团队域物理分前缀**：让存储层成为第二道防线，而不是唯一一道。
8. **边界变化要告知影响**：资源移动/共享撤销/成员移除时，提示连带影响（n8n 的做法）。
9. **存储按合规档位选，凭据短时化**：多租户前升到独立桶或 STS，长期 Key 不下发。

---

## 7. Qianzhi 现状差距矩阵

| 能力 | 业界基线 | Qianzhi 现状（代码事实） | 差距等级 |
|---|---|---|---|
| 工作区前缀隔离 | 必备 | ✅ `workspace/{ws}/{category}/...`，`_safe_object_segment` 拒绝穿越（`object_storage_service.py:18,34`） | 达标 |
| 读取时归属校验 | 必备 | ⚠️ 部分：`object_belongs_to_workspace()` 只在 file_parser / attachment 用（`_file_parser.py:66`） | 中 |
| 文件列表按用户过滤 | 必备 | ❌ `list_files` 只过滤 `workspace_id + deleted_at + folder_id`（`core/file_system/service.py:133`） | 高 |
| 下载/预览归属校验 | 必备 | ❌ 只按 workspace 取文件（`api/v1/file.py:468,524`） | 高 |
| 产物 owner | 必备 | ❌ Agent 文件工具直接建记录，不写 `created_by`（`core/agent/tools/file/file_write.py:57`） | 高 |
| 资源级 ACL | 企业级必备 | ❌ 无表、无接口 | 高 |
| 知识库按权限检索 | 企业级必备 | ❌ `list_kbs` 只按 workspace（`knowledge_service.py:363`），`resource_scope` 不参与 | 高 |
| 管理员可见性声明 | 必备 | ❌ 文档未声明，实现事实=全员可见 | 中 |
| 分享链接治理 | 企业级必备 | ⚠️ 24h 直链，无审计/撤销/开关（`file_manage_sharing.py:45`） | 中 |
| 存储凭证隔离 | 多租户必备 | ❌ 单桶 + 共享 AK/SK（`object_storage_service.py:79`） | 中（私有化可接受） |
| 越权统一 404 | 必备 | ⚠️ 部分接口返回 403/404 不一致 | 低 |

---

## 8. 建议方案（分三阶段）

### P0：把"个人"从标记变成边界（2～3 天，改动可控）

1. **补归属写入**：所有创建文件的路径（`file_write` / `file_append` / `file_fetch` / `file_generate_docx` / `file_compress` / `file_decompress`）写入 `created_by = 当前 actor`，并把 `resource_scope` 显式落库（不要依赖 DB 默认值）。
2. **读路径加归属断言**：`list_files` / `get_file` / `download` / `preview` / `impact` 增加 `viewer_user_id` 参数；`resource_scope=personal` 时限定 `created_by = viewer`。
3. **统一拒绝**：越权返回 404（与 PRD §4.2「不泄露资源是否存在」一致），并在审计里记一条 `access.denied`。
4. **回归测试**：A 的 personal 文件，B 的 list/download/preview/delete 全部拒绝；A 自己全部通过；admin 行为按决策点确定。

### P1：资源级 ACL + 默认值分化（1 周）

5. 新增 `resource_grants`（resource_type, resource_id, subject_type, subject_id, permission），先覆盖文件与知识库。
6. 默认值按类型分化：知识库/文件默认 `personal`（或 `team` 但仅限创建时显式选择），应用/Agent 默认 `team`。
7. 知识库检索腿接入同一套可见性过滤（与文件共享一个 `visibility_resolver`，避免两处逻辑漂移）。
8. 分享链接：加审计事件、可撤销、租户级开关（默认关闭对外分享）。

### P2：存储与授权模型升档（按合规触发）

9. 多租户上线前：独立 bucket 或 MinIO `AssumeRoleWithJWT` 短时 Token，替代共享 AK/SK。
10. 若出现"文件夹继承 + 单文件覆盖 + 对外分享"需求，评估 OpenFGA/ReBAC，而不是继续加字段。

---

## 9. 待拍板的决策点

| # | 决策 | 选项 | 建议 |
|---|---|---|---|
| 1 | personal 文件对 owner/admin 是否可见 | A 可见（Notion 式）/ B 不可见（严格私有） | **A**，但必须在产品文档明示；Dify 与 Notion 都选了 A，企业场景需要可治理性 |
| 2 | Agent 产物默认归属 | A 会话发起者（personal）/ B 工作区（team） | **B 为默认 + 记录 owner**：产物通常是协作资产；但"个人模式会话"应落 personal |
| 3 | 默认值策略 | A 全部默认 team / B 数据类默认 personal、协作类默认 team | **B**，抄 Dify 的分化默认值 |
| 4 | 是否本版就做资源级 ACL | A 只做 P0 / B 连 P1 一起 | **A**，先把边界补对，ACL 单独排期 |
| 5 | 存储升档时点 | A 现在就做 / B 多租户开放前 | **B**，与 §12 的"开放即前置门禁"一致 |

---

## 10. 参考来源

**厂商官方文档**
- Dify Enterprise｜[角色与权限（3.13）](https://enterprise-docs.dify.ai/zh/3.13.x/use/workspace/roles-and-permissions)、[知识库 API：permission 三档](https://docs.dify.ai/zh/api-reference/knowledge-bases/create-an-empty-knowledge-base)
- 扣子 Coze｜[工作空间概述](https://www.coze.cn/open/docs/guides/teams)、[从零搭建扣子团队](https://www.coze.cn/open/docs/guides/build_a_new_coze_team)
- OpenAI｜[ChatGPT Enterprise 管理工作区设置](https://help.openai.com/zh-hant/articles/8411955)、[Using projects in ChatGPT](https://openai.com/academy/projects/)
- n8n｜[Organize work in projects](https://docs.n8n.io/administer/~/revisions/Kb1WKbzvnTpsM8jReWXF/manage-users-and-access/set-permissions-and-roles-rbac/organize-work-in-projects)、[自定义项目角色](https://docs.n8n.ac.cn/user-management/rbac/custom-roles/)
- Notion｜[工作空间成员一览](https://www.notion.com/zh-tw/help/whos-who-in-a-workspace)、[Teamspace 教学](https://lashiblog.com/blog/notion-teamspace-setup-guide)
- Microsoft｜[Copilot 数据保护与审计](https://learn.microsoft.com/zh-tw/microsoft-365-copilot/microsoft-365-copilot-architecture-data-protection-auditing)、[Copilot 如何保护敏感业务数据](https://learn.microsoft.com/zh-cn/training/modules/examine-data-security-microsoft-365-copilot/3-examine-copilot-protects-sensitive-business-data)
- Supabase｜[Storage Access Control（RLS）](https://supabase.com/docs/guides/storage/access-control)
- AWS｜[多租户 SaaS 授权和 API 访问控制](https://docs.aws.amazon.com/zh_cn/prescriptive-guidance/latest/saas-multitenant-api-access-authorization/saas-multitenant-api-access-authorization.pdf)

**技术博客/实践参考（非权威，仅作模式佐证）**
- [RBAC 与租户隔离：两种不同的安全边界](https://stajic.de/zh/blog/rbac-vs-tenant-isolation-two-different-security-boundaries)
- [从 RBAC 到 OpenFGA：细粒度授权的架构、落地与取舍](http://walterfan.github.io/2026-03-05-rbac-openfga-authorization.html)
- [Casbin：什么是 ReBAC](https://casbin.org/zh/docs/rebac)
- [多租户文件存储与权限校验机制实践](https://zhxin.blog.csdn.net/article/details/148164311)
- [多租户隔离（Lakehouse Handbook）](https://wangyong9999.github.io/lakehouse-wiki/ops/multi-tenancy)
- [SharePoint permissions decide what Copilot can see](https://theunitegroup.co.uk/2026/10/06/sharepoint-permissions-copilot)

---

## 附：本文与既有多租户原则的一致点

- 「所有数据、缓存、文件、向量索引…都有明确 workspace 与 user 归属」——[模块 12 §1 原则 5](../prd/modules/12-platform-security.md)，本次调研的结论是**该原则已在文档中，但代码只落实了 workspace 一半**。
- 「用户级资源还必须绑定用户」「只能得到统一拒绝结果」——[模块 12 §4.2](../prd/modules/12-platform-security.md)，与本文 P0 建议完全同向，不需要新增需求，只需补实现与测试证据。
