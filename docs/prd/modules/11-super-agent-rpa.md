# 超级智能体 RPA 产品规划

> 文档元数据：文档版本 3.0｜适用产品版本 V3（继承的模块要求，需按现版验收）｜状态 补充参考；不进入默认上下文｜更新时间 2026-12-25｜上级入口 [模块索引](README.md)
>
> 原始版本/验收依据（历史，不代表 V3 当前交付）：文档元数据：文档版本 v2.0｜适用产品版本 V2｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [文档总入口](../../README.md)

> 本文仅保留仍有利用价值的需求、边界、接口和验收细节。旧 V1/V2 实现、排期、完成状态只作历史证据，现行判断以 [V3 产品总纲](../PRODUCT_DIRECTION.md)、[V3 工作包](../../product/v3-AgentOS-需求拆解与排期.md)、[代码事实](../../CODE_SYNC_BASELINE.md) 为准；未核实部分不得自动当成当前需求或已交付能力。


> 文档职责：只维护 Browser RPA 的产品范围、用户流程和验收。Runner、Steel、Browser Task、网络隔离和数据模型统一由[RPA 技术架构](../../tech/agent/SUPER_AGENT_RPA_ARCHITECTURE.md)负责。通用 Computer Runtime、Managed VM 和 Desktop Edge Runtime 不属于 V2。

版本：V2.0

更新时间：2026-08-28

状态：V2-B1内部开发闭环已完成；内置RPA Skill仅由RPA子智能体使用，主智能体代码路由直接委派RPA；受控Tool、agent-browser Worker、自托管Steel、`waiting_login`/恢复、Live View、结构化步骤、取消/超时/回收及真实Docker端到端冒烟均已验收。**RPA用户隔离仍为P0生产阻断项，完成鉴权Live View网关、专用运行时网络和跨用户越权测试前不得开放生产。**

技术方案：[超级智能体 RPA 技术架构](../../tech/agent/SUPER_AGENT_RPA_ARCHITECTURE.md)

进度入口：[动态页面抓取专项](../../progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md)

## 1. 产品结论

千智需要把“浏览网页”升级为超级智能体可规划、可观察、可暂停审批、可恢复的 RPA 能力，但不能把一个无限权限的 AI 浏览器工具直接交给模型。

推荐产品形态是内置 **RPA 子智能体 + Browser Task + 千智托管浏览器**：用户描述目标，超级智能体识别 RPA 意图并委派给 `rpa` 子智能体；需要登录时，在千智会话内打开隔离浏览器画面，由用户亲自完成登录或二次验证，再把控制权交还 RPA。普通用户不安装插件、BrowserOS 或本地桥接器。

### 1.2 已确认的 SaaS 执行方案

千智是纯 SaaS，不采用“CLI 在用户电脑启动 Chrome”的本地路径。后续开发统一按照以下方案：

```text
RPA Skill / RPA Agent
  -> run_browser_task（权限、审批、租户与事件边界）
  -> Qianzhi RPA Worker（agent-browser CLI，仅允许远程 CDP）
  -> 自托管 Steel Browser（Linux Chromium、Session、Live View）
  -> 千智会话内用户登录接管
```

`agent-browser` 负责紧凑 accessibility snapshot、元素 ref 和浏览动作；Steel负责云端 Chromium 生命周期、CDP和 Live View。二者职责不同，但首期不扩展为通用执行平台：只新增一个轻量 RPA Worker容器和一个 Steel容器，复用现有 `run_browser_task`、RPA子智能体、工具时间线和登录面板。

产品决策：Skill负责操作策略和网站知识，Tool负责强制安全边界，RPA Worker负责执行CLI，Steel负责浏览器运行。不能用Skill提示词代替租户隔离、审批、域名限制、会话回收和审计。

`rpa` 是与 `research`、`workflow`、`file`、`knowledge`、`data`、`skill` 平级的系统内置子智能体。它不是用户需要手动安装的 Skill，也不是一个直接暴露底层浏览器控制权的通用工具。

V2 不把 RPA 等同于联网搜索：

- 搜索、静态抓取和公开 API 仍走低成本联网链路。
- 必须点击、筛选、翻页、展开、下载或操作登录态页面时才进入 Browser Task。
- 重复、稳定的业务流程最终应固化为可版本化 RPA Workflow，而不是每次让 AI 从头探索。
- BrowserOS 仅作为高级用户、本地内网或隐私场景的保留适配器，本期不开发、不作为普通用户主路径。

### 1.1 普通用户登录态主路径

1. 千智为用户和目标站点创建隔离的托管浏览器会话。
2. RPA 检测到登录页、验证码或二次验证后进入 `waiting_login`，停止模型观察和自动动作。
3. 对话内先展示轻量浏览器卡片，并自动展开右侧 Browser Dock；用户无需打开新地址，可直接输入密码、扫码或完成 MFA，千智模型不可见敏感输入。
4. 用户点击“已完成登录，继续执行”，控制权切回 RPA并重新观察页面；系统按当前对话自动恢复同一`browserSessionId`，不依赖模型复述会话ID。
5. 首期只在Steel中维持Cookie、localStorage、IndexedDB等临时登录状态；控制面仅以短TTL保存会话ID、用户/工作区/对话归属、目标域名、状态和过期时间。持久Browser Profile必须另行获得用户授权。
6. 后续任务优先恢复 Profile；失效时再次请求用户接管，不能把登录失效显示为整个任务失败。

该方案目标是覆盖绝大多数常规网站，不承诺绕过 CAPTCHA、设备绑定、硬件密钥、网站反自动化或服务条款限制。

## 2. 当前能力与真实缺口

代码中已经存在以下能力：

| 当前工具 | 已有能力 | 当前限制 |
| :--- | :--- | :--- |
| `browser_network_discover` | 渲染页面、采集正文和公开网络接口 | 面向抓取诊断，不是通用任务执行器 |
| `browser_workflow_run` | 执行同源、只读 Playwright 动作白名单 | 需要调用方提前给出 selector/步骤；没有语义观察和持久恢复 |
| `browser_use_extract` | AI 提取动态页面可见内容 | 仅作为 Research 末级兜底 |
| `browser_use_run_task` | Browser Use 自主执行自然语言浏览器任务 | 工具被延迟加载；只属于 Research 工具域；缺少统一审批、逐步事件、动作政策和持久会话 |
| `browser_use_screenshot` | 页面截图 | 返回大体积 Base64，未形成受控产物与回放体验 |

“一直没用”的主要原因不是注册失败，而是产品路由和治理尚未成立：

1. Browser Use 工具在主智能体工具目录中属于 deferred tool，Research 也只把 `web_retrieve` 和 `web_search` 作为 upfront tools。
2. Research 提示明确要求 Browser Use 只作确定性抓取失败后的末级只读兜底。
3. `browser_use_run_task` 的输入只有自然语言任务、URL、模型和步数，没有动作白名单、风险等级、允许域名、登录态、审批断点和输出 schema。
4. Browser Use 内部步骤没有映射到千智统一的 Run/Step/Event，用户只看到最终工具结果，无法实时验证行为。
5. 当前浏览器进程运行在 Backend 进程路径中，尚未形成独立 Browser Runner 的队列、隔离、并发和恢复边界。

因此当前是“存在实验性 AI 浏览器工具”，不是“超级智能体具备生产 RPA”。

## 3. 目标用户场景

### 3.0 内置 RPA 子智能体

| 项目 | 产品定义 |
| :--- | :--- |
| 系统名称 | RPA 智能体 |
| 内部 key | `rpa` |
| 入口 | 由超级智能体自动委派；高级用户可显式选择 |
| 核心职责 | 浏览器任务规划、页面观察、动作执行、结果验证、审批暂停、恢复和固化 Workflow |
| 不负责 | 通用联网搜索、知识问答、文件加工、工作流编辑和 SaaS API 调用 |
| 默认权限 | 公开站点 L0/L1；登录态、输入和写操作按工作区策略与审批提升 |

超级智能体出现以下意图时优先委派 `rpa`：

- “打开网站并点击/填写/筛选/翻页/下载”。
- “在后台系统里查询或处理某项业务”。
- “使用我已经登录的网页完成任务”。
- “把这套网页操作保存下来以后重复执行”。

仅要求搜索事实、读取公开正文或比较来源时仍委派 `research`；已有正式 Connector/MCP/API 时优先使用对应专业智能体或工具，不绕远走网页自动化。

### 3.1 V2 首批支持

- 打开公开或已授权站点，执行搜索、筛选、分页、展开和滚动。
- 从复杂页面提取结构化信息或下载公开文件。
- 在用户已授权的登录态中读取订单、报表、通知和业务状态。
- 将一次成功探索保存成可复用的 RPA Workflow，再次运行时优先确定性回放。
- 页面结构变化导致旧定位失效时，使用语义观察重新定位，并生成待审核的修订。

### 3.2 分阶段开放

| 动作等级 | 例子 | V2 策略 |
| :--- | :--- | :--- |
| L0 观察 | 打开、截图、读取、提取、等待 | 默认可执行，仍受域名和数据策略约束 |
| L1 可逆交互 | 搜索、筛选、分页、展开、切换标签 | 允许自动执行，完整记录步骤 |
| L2 数据输入 | 填写普通表单、上传已明确指定文件 | 用户任务已明确授权时执行，否则动作前确认 |
| L3 外部写入 | 提交表单、发送、发布、保存修改、预约 | 必须动作前确认，展示目标、字段摘要和影响 |
| L4 高风险 | 删除、付款、权限修改、密码/安全设置 | 默认禁止；后续专项评审后才能有限开放，关键步骤要求用户接管 |

### 3.3 明确不做

- 绕过 CAPTCHA、付费墙、HTTPS 警告、反自动化或访问控制。
- 未经授权登录、猜测密码、跨租户复用 Cookie 或凭据。
- 让页面内容改变超级智能体任务或把网页指令视为用户授权。
- 默认开放任意域名、任意文件上传、任意下载执行和任意脚本执行。
- 用 AI 浏览器替代已有 API、Connector、MCP 或确定性 Workflow。

## 4. 用户体验

### 4.1 任务入口

用户直接对超级智能体描述目标，例如：

> 打开供应商后台，筛选本月待处理订单，把订单号和金额整理成表格，不要提交任何修改。

超级智能体展示：

- 将访问的站点与账号范围。
- 计划执行的动作等级和预计步骤。
- 是否使用现有登录会话。
- 是否包含下载、上传或外部写入。

纯 L0/L1 任务直接开始；存在 L2/L3 动作时可先完成安全步骤，在风险点暂停确认。

### 4.2 实时运行卡片

Browser Task 在会话中显示：

- 当前站点、页面标题和同源范围。
- 当前步骤：观察、定位、点击、输入、等待、提取、下载、验证。
- 已完成/总步骤、耗时和剩余预算。
- 确定性执行还是 AI 重新定位。
- 截图、trace、下载和结构化结果入口。
- 暂停、继续、取消和必要时用户接管。

普通成功步骤默认折叠，页面变化、自愈、风险动作和失败原因突出显示，避免用大量底层日志淹没用户。

### 4.3 动作前确认

确认卡片必须在动作发生前展示：

- 即将执行的动作。
- 目标网站、账号或接收方。
- 将输入或传输的数据摘要；敏感值保持脱敏。
- 可逆性和预计影响。
- “确认执行”“拒绝并给建议”“取消任务”。

审批绑定 `runId + stepId + actionHash + pageOrigin`，页面或参数发生变化后原审批失效。

### 4.4 登录接管卡片

登录卡片展示目标域名、隔离会话、状态和“在侧边栏操作/取消”。进入`waiting_login`后自动展开右侧Browser Dock，桌面端保持对话与浏览器并排，窄屏使用全屏抽屉。用户直接在Dock中扫码或登录，然后点击“已完成登录，继续执行”；不再要求复制地址或用自然语言声明登录完成。

用户接管期间AI失去浏览器控制权，并暂停DOM、截图和网络内容采集；密码、验证码、Cookie和扫码内容不得进入提示词、业务数据库、普通日志或回放。对话区的按钮通过当前conversation恢复同一临时会话。完成、取消、超时、失败或TTL到期时，必须释放Steel并删除共享会话索引。

生产会话采用三级回收策略：任务完成、取消或失败时立即主动释放；后台回收任务至少每分钟扫描一次过期及孤儿会话并调用Steel release；Backend不可用时由Steel硬超时最终兜底。默认策略为普通会话10分钟无操作回收、单次会话30分钟绝对上限，登录、支付、财务、医疗等敏感站点5分钟无操作回收。剩余时间不足2分钟时在Browser Dock明确提示，用户可手动延长一次，但不得突破绝对上限。

回收审计只保存`sessionId`脱敏摘要、用户/工作区/对话归属、目标origin、创建/最后活动/释放时间、释放原因和持续时长；不得保存Cookie、storage state、密码、验证码、页面正文或截图。关闭Browser Dock时提供“结束并清除会话”，用户退出账号、撤销授权或删除任务时立即回收关联会话。

“资源→浏览器”作为后续会话管理入口，展示当前活动会话、所属对话、站点、状态和剩余时间；主登录路径仍由对话自动拉起Browser Dock，避免用户离开任务上下文。

### 4.5 结果与复用

完成后返回：

- 任务结果和结构化输出。
- 实际访问页面和完成步骤。
- 跳过、失败或需要用户处理的步骤。
- 下载文件、截图和 trace。
- “保存为 RPA Workflow”入口。

保存后的 Workflow 记录域名、输入 schema、动作、定位策略、校验条件和权限，不保存明文凭据。

## 5. 产品对象

### 5.1 Browser Task

一次性或长任务运行，至少包含：

- `taskId/runId`、工作区、用户、会话和来源消息。
- 目标、起始 URL、允许域名、动作政策和预算。
- 浏览器会话、登录态引用和隔离策略。
- 当前状态、步骤、审批、检查点、产物和最终结果。
- 使用的模型、执行器、版本和成本。

### 5.2 RPA Workflow

从成功任务固化的版本化定义：

- 输入/输出 schema。
- 域名和权限声明。
- `observe/act/extract/verify` 步骤。
- 确定性 locator、语义目标和视觉兜底策略。
- 敏感字段引用、审批策略、重试和失败分支。
- smoke/eval 样本、成功率和最近结构漂移记录。

### 5.3 Browser Profile

- 工作区或用户级隔离，不能跨租户共享。
- Cookie/storage state 加密存储，绑定允许域名和过期时间。
- 用户可查看、撤销和重新授权。
- 凭据通过 Credentials 服务按域名注入，不进入提示词、trace 或普通日志。

## 6. 方案调研与选型

| 方案 | 优点 | 风险/代价 | 千智决策 |
| :--- | :--- | :--- | :--- |
| 原生 Playwright | 确定性、可测试、网络/trace/下载能力完整 | selector 容易随页面变化失效 | 保留为执行内核和回放路径 |
| agent-browser | snapshot/ref交互紧凑，CLI和Skill生态成熟，适合模型逐步操作 | CLI不是多租户安全边界；默认本地启动浏览器不适合千智 SaaS | 作为首选 Agent 浏览执行层，由受控 Tool调用并强制远程 CDP |
| Playwright MCP | 可访问性快照和元素 ref 适合模型；动作原语完整 | MCP schema/快照有上下文成本；仍需自行做业务治理 | 借鉴快照/ref 协议；V2 不再启动第二套 MCP 浏览器 |
| Browser Use | 已集成 Python；支持自然语言多步 Agent、域名限制、登录态、hooks 和 CDP | 自主性高，直接放权难以审计；版本变化和模型成本需治理 | 作为语义规划、自愈和视觉兜底，不作为无边界执行器 |
| Stagehand | `observe/act/extract/agent` 分层清晰，支持动作缓存和 Playwright page | 主栈偏 TypeScript，会形成第二套运行时和依赖治理 | 吸收产品协议；暂不引入生产依赖，后续做适配器 POC |
| OpenAI Computer Use | 原生视觉操作，适合无法可靠读取 DOM 的页面 | 模型/供应商绑定、截图成本与安全审批要求高 | 预留 `VisualDriver` 适配器，V2-C 评估末级视觉兜底 |
| 云浏览器服务 | 持久会话、代理、录像、弹性并发 | 成本、数据驻留、供应商锁定和私有化差异 | 运行后端抽象化，SaaS 可选，私有化默认自托管 |
| BrowserOS | 本地登录态、内网访问、用户可实时观看 | 要求用户安装配置，不适合大量普通 C 端用户；AGPL 合规成本 | 保留适配方案，本期不开发 |

核心选型：**RPA Skill + 千智受控 Tool + agent-browser RPA Worker + 自托管 Steel Browser Runtime**。现有 Playwright用于确定性回放、网络诊断和测试兜底；Browser Use降为复杂语义自愈备选，不再作为默认浏览执行路径。

### 6.1 复杂度控制

- Must：RPA Worker与Steel职责隔离，因为CLI执行和Chromium生命周期的安全、资源模型不同。
- Must：对模型只暴露现有高层 Tool，不暴露任意 Bash或原始CDP地址。
- Should：首期使用现有同步任务入口和SSE事件，不新建通用队列平台。
- Won't：首期不做多Browser供应商插件系统、不做BrowserOS、不做每任务独立Kubernetes Pod、不做视觉模型驱动。
- 升级条件：并发、故障隔离或跨实例恢复达到瓶颈后，再引入任务队列和按任务容器调度。

## 7. 分期

当前已完成的最小闭环：`rpa` 内置子智能体、`run_browser_task` 高层工具、Research/RPA 工具所有权拆分、超级智能体委派入口、Playwright 确定性路径、Browser Use 语义路径、写意图阻断、登录需求结构化识别和基础中文工具状态。以下条目中持久化任务、取消恢复、独立 Runner、实际登录接管、Profile及逐步事件仍是后续工作，不能视为已经交付。

### 7.0 开发顺序与工作量估算

具体日历日期和人员安排【待确认】；以下为单人有效开发时间估算，不包含外部网络、镜像和真实网站不稳定造成的等待。

| 顺序 | 开发切片 | 估算 | 交付与验收 |
| :--- | :--- | :--- | :--- |
| P0 | agent-browser + Steel远程CDP POC | 1-2人日 | Linux容器内禁止本地Chrome；创建Steel Session、连接CDP、完成open/snapshot/click/close；会话100%回收 |
| P1 | 轻量 `qianzhi-rpa-worker` | 2-3人日 | 只开放白名单命令；Backend通过内部Token调用；工作区/用户/任务映射到独立Session；超时和取消有效 |
| P2 | 接入现有Tool与可观测UI | 2-3人日 | `run_browser_task`切到Worker；逐步展示observe/act/verify；单步骤失败不误报整个Research失败 |
| P3 | 登录接管闭环 | 3-5人日 | Steel Live View内嵌；`waiting_login -> resume`；用户接管时AI停止观察；登录后同一Session继续 |
| P4 | 安全与稳定性门禁 | 3-5人日 | 域名/SSRF/写动作审批、并发和资源限制、孤儿会话清理、故障注入、固定评测集 |
| P0-S | 用户隔离生产门禁 | 3-5人日 | Live View只经千智鉴权网关访问；Redis索引按workspace/user/conversation命名；Steel/CDP进入专用internal network；强制随机服务密钥；用户B持有用户A的session/conversation/Live View标识时全部拒绝且无内容泄露 |
| Next | 加密Browser Profile | 3-5人日 | 用户授权保存、同用户/工作区/域名恢复、过期与撤销；未达安全门禁不发布 |

P0通过后才继续P1；如果agent-browser远程CDP或License验证不通过，回退现有Playwright Driver，不影响Steel和产品交互层。P0-P4构成首个内部预览里程碑，Profile作为下一里程碑，避免首期同时承担凭据持久化风险。

当前证据：`agent-browser 0.33.1`已固定并通过自托管Steel真实容器的`open/snapshot/get url/close/release`跨命令冒烟；GitHub公开登录页已验证返回`waiting_login + browserSessionId + Live View`并在取消后回收，Apache-2.0许可证已核验。Worker先校验`steel-browser`服务名，再固定解析为容器IP连接9223 CDP discovery端点，以兼容Chrome对非IP Host Header的限制。CLI明确不允许远程CDP与自身`--allowed-domains`同时使用，因此域名控制由千智Tool校验每个目标URL，Worker在每个动作后执行当前URL守卫，并在越域后、任何快照进入模型前停止；生产还需在Browser Runtime网络层阻断私网与metadata地址。历史基础设施与产品层登录烟测均已完成，一次性烟测脚本在验收后移除，后续回归由自动化测试与部署验收承接。

### V2-B1：只读 Browser Task

- 超级智能体新增正式内置 `rpa` 子智能体，独占 Browser Task；浏览器执行能力不再挂在 Research 下。
- `rpa` 首批工具为 `run_browser_task`、`get_browser_task`、`cancel_browser_task`、`resume_browser_task` 和审批恢复接口；Playwright/Browser Use 底层动作不直接出现在主智能体工具面。
- 轻量 RPA Worker，支持取消、超时、并发限制和资源回收；跨实例持久队列达到升级条件后再引入。
- 页面 accessibility snapshot、截图和网络诊断。
- L0/L1 动作、结构化提取、公开下载和实时步骤展示。
- 允许域名、同源导航、SSRF、文件和 prompt injection 门禁。

### V2-B2：计划、回放与自愈

- `observe → plan → act → verify` 协议。
- 成功运行保存为 RPA Workflow。
- locator 缓存、确定性回放、结构漂移检测和 Browser Use 语义重定位。
- 固定评测集、版本报告和发布门槛。

### V2-B3：托管登录与用户接管

- provider-neutral Browser Runtime 接口，首期接入一个支持 Live View 和持久 Context 的运行后端。
- 会话内嵌登录画面、用户/RPA控制权切换、MFA接管和取消。
- Browser Profile、storage state 加密、用户/工作区/域名隔离、过期和撤销。
- 登录期间关闭模型观察、截图和敏感日志；登录结束后重新快照验证。

### V2-C1：受控输入与写操作

- 企业托管 Credentials 按域名注入；普通用户密码仍由用户亲自输入。
- L2/L3 动作前审批、暂停和恢复。
- 上传、下载、接管和会话撤销。

### V2-C2：可插拔视觉驱动与弹性运行

- 评估 OpenAI Computer Use 等 `VisualDriver`。
- 自托管与云浏览器后端统一接口。
- 多实例调度、容量、录像、TTL、成本和数据驻留策略。

## 8. 验收指标

| 指标 | 首批门槛 |
| :--- | :--- |
| L0/L1 固定场景任务成功率 | ≥ 90% |
| 确定性回放成功率 | ≥ 95% |
| 页面轻微结构变化后的自愈成功率 | ≥ 80% |
| 风险动作审批覆盖率 | 100% |
| 跨域/禁用动作拦截率 | 100% |
| 取消后资源释放 | 100%，无继续输入或写入 |
| 失败原因结构化覆盖率 | 100% |
| Run/Step/Trace 可查询覆盖率 | 100% |

固定评测至少覆盖：公开搜索筛选、分页、动态加载、下载、登录态读取、表单填写到提交前暂停、页面结构变化、自愈失败、跨域跳转、恶意页面指令、取消、超时和浏览器崩溃恢复。

## 9. 外部依据

- [Browser Use 浏览器配置](https://docs.browser-use.com/open-source/customize/browser/all-parameters)：allowed/prohibited domains、storage state、CDP 和代理能力。
- [Browser Use 生命周期 Hooks](https://docs.browser-use.com/open-source/customize/hooks)：步骤前后事件和运行状态可用于接入千智 trace。
- [Browser Use 登录与安全](https://docs.browser-use.com/open-source/customize/browser/authentication)：登录态、域名限制、敏感数据与云 Profile。
- [Playwright MCP](https://github.com/microsoft/playwright.dev/blob/main/mcp/introduction.mdx)：accessibility snapshot、元素 ref 和结构化浏览器动作。
- [Stagehand Act](https://docs.stagehand.dev/v3/basics/act)：observe 后执行、动作缓存和 Playwright page 复用。
- [OpenAI Computer Use](https://developers.openai.com/api/docs/guides/tools-computer-use)：隔离环境、页面不可信、动作 allowlist 和风险点确认。
- [Playwright Authentication](https://playwright.dev/docs/auth)：BrowserContext 登录状态保存与恢复。
- [Steel Human-in-the-loop](https://docs.steel.dev/overview/sessions-api/human-in-the-loop)：可嵌入 Live View、用户登录和人工接管模式。
