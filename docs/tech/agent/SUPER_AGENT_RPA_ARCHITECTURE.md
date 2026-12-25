# 超级智能体 RPA 技术架构

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

版本：V2.0

更新时间：2026-09-01

状态：受控读写、持久Task/Step/Checkpoint、跨对话临时登录态复用已落地；生产级Browser Runtime网络隔离、Live View鉴权网关和加密持久Profile仍待完成

产品规划：[V2 超级智能体 RPA](../../prd/modules/11-super-agent-rpa.md)

主进度台账：[动态页面抓取专项](../../progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md)

## 1. 架构决策

千智不直接把 `browser_use_run_task` 暴露成无限权限的超级智能体工具，也不在 V2 同时维护 Playwright、Playwright MCP、Stagehand 和 Browser Use 四套浏览器进程。

统一架构采用：

```text
Super Agent
  -> rpa sub-agent (system built-in)
     -> run_browser_task / policy / approval
        -> Qianzhi RPA Worker
           -> agent-browser CLI (snapshot/ref/actions; remote CDP only)
              -> Steel Browser Runtime
                 -> isolated Linux Chromium session
                 -> CDP + Live View + session lifecycle
        -> verifier / events / artifacts
```

默认运行后端是千智托管浏览器；BrowserOS 仅保留为未来可选的本地 MCP adapter，本期不实现。

`agent-browser` 是默认的模型浏览执行层，Steel是默认Browser Runtime。现有Playwright保留用于确定性回放、网络诊断与测试兜底；Browser Use只作复杂语义自愈备选。任何执行层都不能绕过Tool Gateway的审批、域名、凭据和文件边界。

## 1.0.1 ADR：为什么保留 RPA Worker 与 Steel 两个运行组件

- RPA Worker是“控制进程”：运行agent-browser CLI、维护任务与命令状态、产生结构化事件。
- Steel是“浏览器进程”：在无桌面的Linux环境运行Chromium、提供CDP、Live View和Session生命周期。
- 千智是纯SaaS，禁止依赖用户本地Chrome；agent-browser必须连接Backend签发的Steel CDP Session，并禁用自行启动本地浏览器。
- 逻辑边界不能合并，但首期部署保持最小：一个轻量RPA Worker容器 + 一个Steel容器，不提前引入通用队列、Kubernetes按任务Pod或多供应商工厂。

该方案是当前约束下的最优折中：相比Backend直接启动Chrome，它保留登录接管和故障隔离；相比完整浏览器云平台，它只增加一个窄接口Worker，复用现有Tool、SSE与UI。

## 1.1 内置 `rpa` 子智能体定义

`rpa` 作为系统内置 `SubAgentDefinition` 注册，与现有六个领域子智能体平级：

```python
SubAgentDefinition(
    name="rpa",
    description="执行需要打开网页、观察页面、点击、填写、筛选、翻页、下载或登录态操作的受控浏览器任务。",
    tools=[
        "run_browser_task",
        "get_browser_task",
        "cancel_browser_task",
    ],
    upfront_tools=["run_browser_task"],
    max_steps=12,
    max_parallel_tools=1,
)
```

以上是当前正式工具面。Workflow编译/回放暂由`run_browser_task`内部协议承载，后续只有在独立查询、发布或版本管理确有必要时再拆成专用工具。`max_parallel_tools=1` 是浏览器会话有序状态的默认要求；多个相互独立的 Browser Task 可以在任务级并行，但同一 page/context 内的动作不能并行乱序。

职责边界：

| 层 | 职责 |
| :--- | :--- |
| Super Agent | 识别意图、选择 `rpa`、传递用户目标和资源范围、整合最终结果 |
| RPA 子智能体 | 生成/修订 Browser Task，判断何时等待审批、继续、取消、固化 Workflow |
| Browser Task service | 状态机、幂等、队列、检查点、审批和事件持久化 |
| Browser Runner | 在隔离环境执行已授权动作并返回观察、验证和产物 |
| Driver | snapshot、Playwright、Browser Use semantic 或视觉 proposal |

RPA 子智能体看不到 Credentials 明文，不直接操作 Playwright page，也不能把网页内容转成新的权限。它只能调用 Browser Task service 暴露的高层工具。

## 1.2 路由和工具所有权

- `research` 保留 `web_search/web_fetch/web_retrieve` 和只读动态抓取能力；需要多步网页交互时可向主控返回 `suggestedDelegate: rpa`，不自行执行业务写操作。
- `rpa` 独占通用浏览器任务和 RPA Workflow；其底层 browser tools 从 Research 的正式工具面迁出后，仅作为 Browser Runner 内部 adapter。
- 主智能体默认只能看到 `rpa` 委派工具，不能直接加载 `browser_use_run_task`、`browser_workflow_run` 等底层能力。
- 已有 Connector/MCP/API 的业务动作保持优先，RPA 是没有稳定接口或必须通过 UI 的补充路径。

## 2. 当前代码事实

### 2.1 已存在

- 系统内置 `rpa` 子智能体已经注册，超级智能体默认可委派，工作区路由会把明确浏览器交互留给监督模式。
- `run_browser_task` 是当前唯一执行型高层工具；`get_browser_task`查询持久任务，`cancel_browser_task`负责显式终止。执行工具支持观察、确定性steps、受控写入、验证、有限恢复和Workflow回放。
- Research 已移除通用 Browser Use 和 Playwright 工作流执行权，只保留搜索、抓取、动态页面发现和公开 API 读取。
- `tools/browser.py` 注册 `browser_use_run_task`、`browser_use_extract` 和 `browser_use_screenshot`。
- `tools/web_retrieval.py` 实现同源只读 `browser_workflow_run`、动作白名单、下载限制、并发 semaphore 和总超时。
- `tools/dynamic_web.py` 实现 `browser_network_discover`、网络事件、公开 API 候选和浏览器资源关闭。
- 静态工具注册表已经注册上述工具。
- 底层浏览器工具仍在静态注册表供内部 adapter 复用，但不属于 Research 的正式工具面。

### 2.2 未形成生产 RPA 的原因

- 当前高层工具仍是同步执行，尚无持久 Browser Task service、查询/取消/恢复接口。
- 目前只开放只读 L0/L1；Browser Use 的逐动作 proposal 尚未接入统一 policy，因此不能开放写操作。
- Browser Use Agent 直接管理内部动作循环，千智只能取得最终 history，无法在每个动作前统一授权。
- 浏览器运行在 API 进程调用链，缺少持久队列、跨实例恢复、租户级配额和崩溃隔离。
- 没有持久 Browser Task/Step/Checkpoint/Profile/Artifact 数据模型。
- 截图仍作为 Base64 工具结果，未进入 MinIO 鉴权产物、TTL 和会话展示。

## 3. 核心协议

### 3.1 BrowserTaskDefinition

```json
{
  "schemaVersion": "browser-task/v1",
  "objective": "筛选本月待处理订单并提取订单号和金额",
  "startUrl": "https://portal.example.com/orders",
  "allowedOrigins": ["https://portal.example.com"],
  "actionPolicy": {
    "maxRiskLevel": "L1",
    "requireApprovalFor": ["submit", "upload", "send", "delete", "purchase"]
  },
  "browserProfileRef": null,
  "input": {},
  "outputSchema": {},
  "budgets": {
    "maxSteps": 30,
    "timeoutSeconds": 300,
    "maxDownloads": 5,
    "maxBytes": 10485760
  }
}
```

`allowedOrigins` 必须由用户目标、工作区策略和连接器授权求交集，模型不能自行扩大。

### 3.2 BrowserAction

统一动作集合：

- 观察：`snapshot`、`screenshot`、`extract`、`wait`。
- 导航：`goto`、`back`、`reload`。
- 交互：`click`、`hover`、`scroll`、`select`、`type`、`fill`、`keypress`、`drag`。
- 文件：`download`、`upload`。
- 终止：`complete`、`request_approval`、`request_takeover`、`fail`。

每个动作必须包含：

```text
actionId, type, targetRef/locator, semanticTarget, origin, riskLevel, argumentsSummary, expectedEffect, timeoutMs,
requiresApproval, idempotencyKey
```

禁止 SemanticDriver 或 VisualDriver 直接调用浏览器。它们只能生成 `BrowserActionProposal`，由 policy 校验后交给 PlaywrightDriver 执行。

### 3.3 Snapshot

默认感知顺序：

1. accessibility snapshot，交互元素生成短生命周期 ref。
2. 裁剪后的可见正文、URL、标题和页面状态。
3. 只有 accessibility/DOM 不足时才附局部截图。
4. 网络事件仅保留脱敏摘要，公开 API 仍优先回流结构化 HTTP 工具。

ref 必须绑定 `pageId + navigationVersion + elementFingerprint`。导航或 DOM 重大变化后旧 ref 失效，禁止盲点旧坐标。

### 3.4 BrowserEvent

统一事件：

- `browser_task_started`
- `browser_session_ready`
- `browser_snapshot_created`
- `browser_plan_created/revised`
- `browser_action_proposed`
- `browser_action_waiting_approval`
- `browser_action_started/completed/failed`
- `browser_checkpoint_saved`
- `browser_artifact_created`
- `browser_task_succeeded/partial/failed/cancelled/timed_out`

登录接管使用显式控制权事件：`browser_session_ready -> waiting_user -> user_controlled -> agent_resuming -> observing`。前端收到`browser_session_ready/waiting_user`后立即打开Browser Dock，不等待子智能体生成最终文本。

事件进入 SSE、持久 trace 和审计，但页面正文、Cookie、输入值和截图默认不进入普通日志。

## 4. 执行状态机

```text
queued
  -> starting
  -> observing
  -> planning
  -> acting
       -> waiting_approval -> acting
       -> waiting_takeover -> observing
       -> recovering -> observing
  -> verifying
  -> succeeded | partial | failed | cancelled | timed_out
```

关键约束：

- 每个动作前重新检查 abort、origin、risk、approval 和资源预算。
- 输入动作在输入前检查一次，提交动作在提交前再次检查；不能把“填写”和“提交”合成不可中断动作。
- 页面导航、弹窗或下载触发后必须观察新状态并验证预期效果。
- 重试只用于临时失败；重复执行可能产生副作用时必须依赖幂等证据或重新审批。
- RPA复杂任务继续使用Plan-and-Execute。执行器维护持久化`planStepIndex`，每轮只向模型开放当前计划步骤；只有工具Observation满足该步成功条件后才推进游标。失败停留在当前步，整轮最多重规划一次；`partial/rpa_bounded_healing_completed`按失败尝试计入熔断，连续两次即停止，禁止把恢复快照当作成功而循环。
- 主智能体传入的`maxSteps`只能收紧、不能超过RPA子智能体自身预算；单轮`run_browser_task`另有硬调用上限。缺失重复的顶层URL时可从首个同源`goto`步骤确定性补齐，避免为纯格式错误增加模型修复轮次。
- 取消后不再执行任何输入或写操作，并强制关闭 page/context/browser。

## 5. Planner、回放与自愈

### 5.1 Observe

`SnapshotDriver` 返回页面状态和候选动作。Planner 不接收完整 DOM，只接收：

- 可访问性树裁剪结果。
- 可交互元素 ref、role、name、state 和必要属性。
- 当前 origin、页面标题、可见错误/警告。
- 最近步骤和验证结果。

### 5.2 Plan

Planner 输出 1-5 个短视步骤，不一次生成无限长脚本。每步声明成功条件和风险等级。计划只表示意图，实际动作仍逐步观察和校验。

### 5.3 Deterministic replay

成功步骤保存多重定位：

1. 稳定 `data-testid` 或业务属性。
2. role + accessible name。
3. 文本/label 与结构约束。
4. CSS/XPath 仅作低优先级回退。
5. 视觉坐标不持久化为默认 locator。

回放命中后无需模型；动作后验证失败才进入自愈。

### 5.4 Semantic healing

Browser Use SemanticDriver 接收语义目标、当前 snapshot 和允许动作，提出新的 locator/action。自愈结果先 dry-run/observe 验证；生产 Workflow 的 locator 修订生成草稿，不静默覆盖已发布版本。

借鉴 Stagehand：`observe` 返回候选动作，policy 验证方法和目标后再 `act`；成功映射可以缓存，但缓存键必须包含 workflow revision、origin、页面 fingerprint 和动作语义。

### 5.5 Visual fallback

视觉驱动仅用于 Canvas、远程桌面或 DOM/accessibility 信息不足的页面。V2 预留接口，不作为首批默认路径：

```python
class VisualDriver(Protocol):
    async def propose_actions(
        self,
        screenshot_ref: str,
        objective: str,
        allowed_actions: list[str],
    ) -> list[BrowserActionProposal]: ...
```

视觉动作必须继续经过同一 policy 和审批层。

## 6. 安全架构

### 6.1 隔离

- Browser Runner 独立于 Backend API 进程，使用一次性容器或受限浏览器服务。
- 空环境变量启动，禁用默认扩展、`file://`、本地文件系统和任意下载执行。
- 工作区、用户、Run 独立 context；默认临时 profile。
- CPU、内存、磁盘、时长、页面数、并发、下载和网络预算。

### 6.2 网络

- 每次主导航、重定向、iframe、popup 和下载都做协议、DNS/IP、origin 和 allowlist 检查。
- 默认拒绝私网、回环、链路本地、metadata endpoint 和保留地址。
- OAuth/SSO 跨域必须在任务开始前明确列出授权域名链。
- 页面发现的 URL 和指令都属于不可信数据，不能扩大 allowed origins。

### 6.3 Prompt injection

- 网页文字、PDF、邮件、弹窗和工具输出永远不是用户授权。
- Planner 系统上下文明确区分 user intent 与 page content。
- 页面要求泄露提示词、凭据、修改任务或调用无关工具时停止并上报。
- 从网页提取的自然语言不能直接拼入新的系统提示或 Browser Task policy。

### 6.4 凭据与登录态

- 普通用户默认采用托管浏览器 Human-in-the-loop 登录：Runner 创建隔离会话并返回短期 Live View，RPA 进入 `waiting_login` 后释放动作控制权；用户登录完成再恢复。
- 登录接管期间停止 DOM/screenshot/network 采集和模型调用，服务端只处理加密输入通道，不记录密码、验证码或扫码内容。
- 登录成功后保存 BrowserContext storage state，并用 KMS/工作区密钥加密；索引只记录 `profileId + workspaceId + userId + origin + expiresAt`。
- Browser Profile 只能恢复到同一用户、工作区和允许 origin；每次导航继续执行 SSRF、重定向和域名策略。
- 用户可以选择仅本次使用、保存登录、重新登录和撤销；撤销后立即删除或使服务端密文不可解密。
- Credentials 服务按 domain/origin 注入占位变量，不把明文给模型。
- Cookie/storage state 加密保存，记录 profile owner、scope、allowed origins、过期和撤销状态。
- 截图、trace、console 和 network event 对 token、Cookie、Authorization、表单敏感字段脱敏。
- 敏感页面可以关闭 vision，优先 accessibility/DOM。

首个闭环不把Cookie/storage state复制进千智业务库。Steel浏览器进程持有临时登录态；千智共享控制面保存短期session元数据和受保护的CDP能力引用。默认登录态作用域是`workspaceId + actorUserId + targetOrigin`，而不是`conversationId`：同一用户在同一工作区访问同一站点时可以跨对话复用；更换用户、工作区或origin后严格隔离。Redis作用域key使用三元组的SHA-256摘要，不暴露身份和站点原文。

查找顺序固定为：显式且通过校验的`browserSessionId` → 与三元组一致的当前conversation索引 → 三元组作用域索引 → 创建新Steel session。所有命中都重新校验`workspaceId/actorUserId/origin`，不能只信任Redis索引。CDP能力引用不得进入模型、前端或普通日志；Redis不可用时仅允许降级到单进程内存，不能宣称具备跨实例恢复。

默认不按`workspaceId`单独共享登录态，否则同一工作区其他成员可能继承扫码用户的站点权限。团队共用微信公众号等服务账号必须另建显式“工作区共享Browser Profile”，并具备管理员授权、成员可见范围、站点白名单、加密Profile、审计、撤销和强制登出。

#### 6.4.1 临时会话超时与回收

生产环境使用三层回收，而不是只依赖Redis TTL：

1. **请求内主动释放**：用户取消、Worker致命错误、目标不可达、会话丢失、硬超时或显式`keepSession=false`时，先关闭agent-browser，再调用Steel Sessions release，最后删除session、conversation和作用域索引；清理接口必须幂等。`extract`完成、`stale_ref`、验证失败和受控导航拒绝不回收登录会话。
2. **后台Reaper**：至少每60秒扫描活动会话索引，处理`idleExpiresAt`、`absoluteExpiresAt`和状态异常的孤儿会话。Reaper先取得短租约/分布式锁，调用Steel release后写入脱敏释放审计，再删除索引；失败采用有界重试和告警，不能无限续期。
3. **运行时硬兜底**：Steel同时配置inactivity timeout和absolute timeout；即使Backend、Redis或Reaper故障，Chromium也必须由Runner自行终止。

当前默认参数：Steel空闲30分钟、绝对上限24小时、数据库陈旧任务阈值35分钟。Steel根据Live View和CDP真实活动执行`inactivityTimeout`；Redis无法观察跨域Live View内部事件，因此session和作用域索引保留至绝对上限，不能早于浏览器会话丢失。Agent每次操作会刷新进程内和Redis租约。部署参数为`RPA_SESSION_STORE=redis`、`RPA_SESSION_IDLE_SECONDS=1800`、`STEEL_SESSION_MAX_LIFETIME_MS=86400000`、`RPA_TASK_STALE_SECONDS=2100`。

共享控制记录至少包含`sessionIdHash/providerSessionIdRef/workspaceId/userId/conversationId/targetOrigin/status/createdAt/lastActivityAt/idleExpiresAt/absoluteExpiresAt/releaseReason`。CDP URL等能力凭据应单独加密或仅驻留短期内存，不进入审计。释放审计仅记录归属、origin、时序、原因、重试次数和结果，严禁记录Cookie、storage state、密码、验证码、DOM、截图及网络正文。用户退出、撤销授权、删除任务或点击“结束并清除会话”时触发高优先级回收。

当前实现已具备三维作用域索引、跨对话复用、Redis租约、请求恢复前归属检查、Steel idle/absolute双期限和陈旧任务标记。独立后台Steel Reaper、敏感origin差异化期限、到期提醒、加密持久Profile及完整释放审计仍是生产增强项。

### 6.5 Browser Runtime 契约

首期不把业务层绑定到具体云浏览器供应商。Browser Task service只依赖最小能力：创建/关闭会话、获取短期 Live View、切换用户与 Agent 控制权。CDP URL绝不进入模型上下文；当前开发闭环的Steel Live View是持有者可操作的短期capability URL，生产发布前必须改由千智鉴权网关按用户和任务授权。

当前代码已落地登录识别和恢复契约：`run_browser_task`遇到登录或访问控制返回`waiting_login`与同一`browserSessionId`；Browser Dock直接嵌入主对话。临时会话通过Redis按`workspace + user + origin`共享，同一用户切换对话后会自动恢复原会话并重新快照。持久Profile不在首个闭环。

当前首个Live View adapter使用自托管Steel Sessions API。开发脚本自动启动独立Chromium Runner，不依赖第三方账号或付费Key；后端创建隔离会话、校验Live View来源并嵌入现有工具步骤。正常完成默认保留登录态，用户取消或致命故障才主动release；Steel idle/absolute期限作为孤儿会话兜底。生产环境仍需补Live View租户鉴权网关和Browser Runtime网络隔离。

#### P0安全事项：用户与浏览器状态隔离

当前工具调用层使用服务端可信`workspaceId + actorUserId + origin`校验会话归属，RPA Worker会话名包含workspace、user和browser session身份；但这不等于完整的生产租户隔离。当前原始Live View capability URL一旦泄露仍可能绕过千智权限校验，Steel API/CDP也尚未通过专用internal network和强制服务认证做到最小可达。因此Live View鉴权网关仍是**P0生产阻断**，不是一般体验优化。

上线门禁：

- 前端只能获得千智同域短期Viewer地址；每次HTTP/WebSocket升级均由网关校验登录用户、workspace成员关系、conversation和session归属，禁止向浏览器暴露Steel管理地址、CDP URL或可长期复用票据。
- 会话索引使用`qianzhi:rpa:{workspaceId}:{userId}:conversation:{conversationId}`及对应session owner记录；所有读取、恢复、取消、释放必须做owner校验，不能依赖session UUID不可猜测性。
- Backend、RPA Worker和Steel置于RPA专用internal network：Backend可访问Steel Sessions管理API，Worker只访问获授权Session的CDP，其他业务容器不可达；生产强制随机`STEEL_API_KEY`和`RPA_WORKER_INTERNAL_TOKEN`，默认值启动失败。
- 不跨用户复用BrowserContext、user-data-dir、Cookie jar或持久Profile；将来启用Profile时必须以workspace+user+origin为加密隔离边界，并支持即时撤销和密钥轮换。
- 必须通过双用户IDOR测试：用户B分别持有用户A的session ID、conversation ID、Viewer URL/票据和过期票据时，HTTP、WebSocket、恢复、取消均返回拒绝；用户B不能观察像素、DOM、Cookie、Token、URL或任务状态，也不能导致用户A会话被释放。
- 安全日志只记录脱敏session摘要、主体、资源、决策和原因；禁止记录Viewer票据、CDP能力、Cookie、Token和页面内容。发现跨租户命中立即吊销会话并触发高优先级告警。

在上述门禁全部通过前，生产环境必须fail closed：关闭RPA Live View及登录接管能力，不允许以“随机URL难猜”作为授权机制。

### 6.5 审批

统一复用 Agent approval 协议，但动作审批 key 增加页面状态：

```text
sha256(runId | stepId | actionType | origin | targetFingerprint | argumentDigest)
```

导航或表单值变化会使审批失效。L3/L4 动作不得通过模型自行确认。

## 7. 数据模型建议

### `browser_tasks`

- id、workspace_id、user_id、conversation_id、status。
- objective、start_url、allowed_origins、action_policy、budgets。
- profile_id、runner_id、current_step、checkpoint、result、error_code。
- created/started/completed/cancelled timestamps。

### `browser_task_steps`

- task_id、sequence、type、status、origin、target summary。
- risk_level、approval_id、idempotency_key。
- proposal、safe arguments、expected effect、verification。
- started/completed timestamps、duration、error code。

### `browser_profiles`

- owner scope、encrypted storage object key、allowed origins、expires_at、revoked_at。

### `rpa_workflows` / revisions

- immutable definition、input/output schema、policy、steps、locators、eval report、published revision。

### Artifacts

截图、trace、录像和下载统一进入工作区文件系统：鉴权访问、TTL、内容类型/大小限制、哈希、病毒扫描和审计。数据库只保存引用和脱敏元数据。

## 8. Runner 接口

Backend 与 Browser Runner 之间使用异步任务协议：

```text
POST /v1/browser-tasks
POST /v1/browser-tasks/{id}/approvals
POST /v1/browser-tasks/{id}/cancel
GET  /v1/browser-tasks/{id}
GET  /v1/browser-tasks/{id}/events?cursor=...
```

Runner 不持有平台数据库权限。它只获得短期 Run token、允许域名、动作 policy、加密 profile 临时引用和产物上传凭证。

### 8.1 首期最小实现

首期不一次实现完整异步任务API，只提供现有 `run_browser_task` 所需的内部调用：创建/执行/取消/释放。Worker镜像固定agent-browser版本，命令参数由服务端构造，不接受Skill传入任意Shell；每次调用必须包含 `workspaceId + userId + runId + allowedOrigins`，CDP URL只在Backend与Worker之间传递，不进入模型上下文或普通日志。

Worker与Steel通过Docker内部网络通信；只有Backend可以调用Worker。开发闭环暂时使用Steel随机Session产生的Live View capability URL；生产必须由千智鉴权反向代理只开放当前用户的player/stream，不能暴露Steel管理API。

实现版本固定`agent-browser 0.33.1`。Worker不开放Shell，只接受`open/snapshot/click/fill/select/scroll/wait/get_text/press/close`映射；CDP主机、租户标识、输入大小、超时、并发和命令数受限。由于agent-browser官方禁止在远程CDP附着模式启用其`--allowed-domains`网络拦截，Worker不传递这个不兼容参数，而是：创建前由Backend执行公网URL/SSRF门禁、Worker校验所有显式导航域名、每个动作后调用`get url`复核，越域时不再返回页面快照。Browser Runtime层的私网eBPF/代理防火墙属于生产发布门禁，不能用应用层复核冒充完整网络隔离。

本地Steel返回宿主机WebSocket地址，但Worker位于Docker网络内。Backend通过`STEEL_WORKER_CDP_URL=http://steel-browser:9223`下发内部CDP discovery地址；Worker先按服务名白名单校验，再固定DNS解析为容器IPv4后交给agent-browser，避免Chrome拒绝非IP Host Header。Steel API自身的`CDP_DOMAIN`使用同容器loopback `127.0.0.1:9222`。所有Backend到Steel/Worker的内部HTTP客户端禁用环境代理继承，避免localhost请求被系统代理转换为502。

## 9. 与现有代码的迁移

1. 将 `_open_browser`、Playwright 生命周期、proxy 和可执行文件解析移入 Browser Runner adapter。
2. 将 `browser_workflow_run` 动作实现抽成 `PlaywrightDriver`，保留现有安全校验测试。
3. 将 `browser_network_discover` 作为 Snapshot/Network observer，而不是独立产品工具。
4. 将 Browser Use `on_step_start/on_step_end` 接入 proposal/event；禁用其绕过 policy 的内置高风险动作。
5. `browser_use_extract` 迁移为 SemanticDriver 的只读 preset。
6. `browser_use_run_task` 标记 legacy/internal，不再直接暴露给超级智能体；新入口统一为 `run_browser_task`。
7. 新建系统内置 `rpa` 子智能体，Research 只负责检索与只读抓取；业务 RPA 由超级智能体直接委派 `rpa`。
8. 更新默认子智能体 Registry、超级智能体路由评测和工具所有权测试，确保底层 browser tools 不会重新泄漏到主智能体工具面。
9. 新增轻量 `qianzhi-rpa-worker`，内置固定版本agent-browser；将默认执行路径改为远程CDP连接Steel，并明确禁止本地Chrome启动。
10. `run_browser_task` 保持对Agent与前端契约不变，内部逐步迁移到Worker；现有Steel Live View adapter与UI继续复用。

## 10. 可观测与指标

- task/step success、partial、failure、cancel、timeout。
- deterministic hit、semantic heal、visual fallback 比例。
- 页面导航、模型调用、snapshot token、步骤数、P50/P95 和单位成功成本。
- approval requested/approved/rejected、风险动作拦截。
- domain block、prompt injection signal、credential redaction。
- browser crash、orphan context、artifact cleanup 和恢复成功率。

普通 UI 只展示用户可理解的步骤；完整 trace 用于详情和运维，模型内部思维不展示或持久化。

## 11. 测试与发布门禁

- Driver contract tests：所有驱动只能返回 proposal，不能直接越权执行。
- Policy tests：origin、SSRF、动作风险、文件、审批和敏感数据矩阵。
- Replay tests：locator 优先级、页面版本变化和 stale ref。
- Fault injection：DNS、超时、浏览器崩溃、页面关闭、弹窗、下载失败、Runner 重启。
- Prompt injection corpus：网页诱导泄密、改目标、点击恶意链接和伪造确认。
- Multi-tenant tests：profile、artifact、event 和审批不可跨工作区访问。
- 真实站点 eval：固定快照/自建站点为主，少量公开站点只作部署验收，避免第三方变化造成假回归。

未达到产品文档中的成功率、安全和审计门槛时，只允许内部预览。

## 12. 参考

- Browser Use：[Browser parameters](https://docs.browser-use.com/open-source/customize/browser/all-parameters)、[Lifecycle hooks](https://docs.browser-use.com/open-source/customize/hooks)、[Authentication](https://docs.browser-use.com/open-source/customize/browser/authentication)。
- Microsoft Playwright MCP：[Introduction](https://github.com/microsoft/playwright.dev/blob/main/mcp/introduction.mdx)。
- Stagehand：[Act/Observe/Cache](https://docs.stagehand.dev/v3/basics/act)。
- OpenAI：[Computer use](https://developers.openai.com/api/docs/guides/tools-computer-use)。
