# 动态页面抓取台账

创建时间：2026-07-29
状态：进行中
责任边界：后端 Agent 工具层、工作流 Search 节点、动态网页浏览能力

## 1. 目的与范围

本台账用于持续解决 JavaScript 动态页面的资料检索与正文读取问题，覆盖单页应用（SPA）、异步列表、分页公告、详情页、懒加载内容与浏览器工具故障诊断。

目标不是绕过登录、验证码或访问控制。仅对公开可访问内容执行合规抓取，遵守站点服务条款、robots 约束、访问频率与数据使用边界。

当前典型案例：`https://zfcg.czt.zj.gov.cn`。静态 HTTP 响应只包含“浙江政府采购网”等极少文字，公告列表由 JavaScript 后续请求加载。

## 2. 当前基线

| 能力 | 当前实现 | 已知问题 | 后续动作 |
| --- | --- | --- | --- |
| 静态正文读取 | `web_fetch` 使用 `httpx` 请求并清洗 HTML | 无法读取 SPA 的应用壳 | 保留为默认路径 |
| 动态页识别 | 正文过短且含框架标记时设置 `quality.requiresBrowser=true` | 仅能识别，不能发现数据接口 | 触发接口发现任务 |
| 无浏览器站内搜索 | `web_site_search` 从公开启动状态发现搜索页、搜索接口和详情页规则 | 仅适用于页面公开声明搜索配置且接口无需认证的站点 | 作为指定站点关键词检索的首选路径 |
| 浏览器提取 | `browser_network_discover` 使用 Playwright 确定性渲染；`browser_use_extract` 保留为末级兜底 | Windows 系统代理可能使 Chrome 导航报 `ERR_CONNECTION_CLOSED` | 默认显式直连；仅通过环境变量启用代理；连接类错误自动兼容重试 |
| 公开接口复现 | `web_api_fetch` 使用 `httpx` 请求 GET/POST JSON | 仅支持公开接口和有限请求头 | 保持 SSRF、凭据、响应大小与重定向限制 |
| 搜索服务 | DuckDuckGo、Google CSE 可用 | 百度、搜狗可能触发 CAPTCHA | 不将搜索引擎作为动态页正文来源 |
| 数据库资源 | 请求中断时出现 `non-checked-in connection` 日志 | 取消路径未稳定归还 `AsyncSession` | 与抓取任务解耦，并补齐 session `finally`/依赖生命周期测试 |

## 3. 处置策略

按以下顺序执行，禁止默认让 LLM 自由操纵浏览器：

1. **HTTP 优先**：`web_fetch` 直接请求页面；成功且质量合格则结束。
2. **站内搜索优先**：用户要求在指定站点内按关键词查找时，调用 `web_site_search`。先以静态 HTTP 读取首页和搜索页启动状态，再复现公开搜索接口，不启动浏览器。
3. **接口发现**：没有公开搜索配置、或任务不是关键词搜索时，用一次确定性的 Playwright 页面加载，监听 `fetch`、`xhr` 和 JSON 响应，记录请求方法、URL、查询参数、必要请求头、请求体、响应类型和状态码。
4. **接口复现**：筛选同源、成功、结构化响应的候选接口；使用 `httpx` 复现列表与详情请求，解析 JSON，而不是持续渲染页面。
5. **站点适配缓存**：按域名保存经验证的接口描述和过期时间；适配失效时再做一次发现。严禁保存 cookie、令牌、授权头或其他凭据。
6. **DOM 兜底**：只有数据未暴露为可复现接口、且公开 DOM 中可见时，使用 Playwright 等待稳定选择器后提取页面内容。
7. **明确降级**：遇到登录、验证码、反自动化拦截、授权接口或连续失败时停止；向用户说明公开数据无法可靠取得，不规避访问控制。

## 4. 拟建设能力

### 4.1 `browser_network_discover`

输入：目标 URL、可选等待选择器、最大等待时间。
输出：页面最终 URL、控制台错误、候选 API 请求，以及按“同源 + fetch/xhr + JSON + 2xx”排序的结果。

实现要求：

- 直接使用 Playwright，不经过 Browser Use Agent，也不调用 `go_to_url` 类 action。
- 在导航前注册 `page.on("request")`、`page.on("response")`、`page.on("requestfailed")` 和 `page.on("pageerror")`。
- 仅保留诊断所需字段；对 `Cookie`、`Authorization`、`Proxy-Authorization` 与疑似密钥字段脱敏。
- 限制单页超时、最大响应数量、最大元数据大小与同域访问；始终在 `finally` 关闭 page/context/browser。
- 不读取或存储浏览器响应正文；通过 `Content-Type: application/json` 与请求特征发现候选接口。需要解析时由后续 HTTP 工具重新请求。
- 默认向 Chromium 传入 `--no-proxy-server`，不继承可能失效的系统代理；仅在运维设置 `BROWSER_PROXY_SERVER` 时使用显式代理。
- 对代理、隧道、HTTP/2、QUIC、连接关闭或重置类错误自动执行一次兼容模式重试，并返回浏览器版本、代理模式、尝试次数、导航状态和网络空闲状态等诊断字段。
- `DOMContentLoaded` 后继续短暂等待 `networkidle`，让首屏异步接口完成；候选接口标记 `sameOrigin`，优先复现同源、成功、结构化响应。
- 浏览器导航失败时，静态读取公开 HTML，解析 `window.__INITIAL_STATE__` 中的组件接口配置；只输出可复现请求提示，不执行页面脚本。

### 4.2 `web_api_fetch`

输入：已验证的接口描述、分页/筛选参数。
输出：保留原始字段的结构化 JSON、可用于回答的文本摘要、数据质量和来源 URL。

实现要求：

- 只允许来自发现结果或白名单适配器的 HTTPS 端点，并复用现有 SSRF 地址校验。
- 使用有限的请求头，不复制浏览器敏感状态；限制分页深度、响应体大小、重试次数与域名并发。
- 对 HTTP 状态、JSON 结构、字段覆盖率、重复项和最新时间建立质量评分。

### 4.3 `web_site_search`

输入：站点首页或搜索页 URL、关键词、标题/全文模式、分页，以及可选栏目、区划和发布日期。
输出：搜索总数、标题、清洗后的摘要、发布日期、栏目、区划、项目字段和可点击详情链接。

实现要求：

- 仅使用静态 HTTP 读取公开 HTML，不调用 Playwright、Browser Use 或页面 action。
- 从 `window.__INITIAL_STATE__` 递归发现 `searchUrl`、`postSearchUrl` 和 `noticeArticleUrl`，不在执行逻辑中写死域名或接口。
- 搜索页、接口和详情页必须与输入页面同源；继续执行 SSRF、重定向、凭据、响应大小、超时和分页限制。
- 将搜索接口的 `<em>`、`<mark>` 等高亮标签清洗为纯文本；详情参数使用 URL 编码，不拼接未经处理的文章标识。
- 没有发现公开搜索配置时返回 `search_adapter_not_found`，再由 Agent 判断是否需要浏览器接口发现；不得把浏览器失败当成站内搜索的最终结论。

### 4.4 站点适配器

对多次验证成功的站点，可维护一个非秘密的适配器：列表端点、详情端点、请求方法、公开参数、JSON 路径、公告字段映射与 TTL。适配器失效不得阻塞通用发现流程。

`zfcg.czt.zj.gov.cn` 已验证公开首页在 `window.__INITIAL_STATE__` 中声明 `/site/search`，
搜索页继续声明 `POST /portal/all` 与 `/site/detail`；首页公告列表使用 `POST /portal/searchHome`。
当前实现均通过通用启动状态解析发现，没有在代码中写死该域名或 endpoint。

## 5. 实施台账

| 编号 | 工作项 | 状态 | 验收条件 |
| --- | --- | --- | --- |
| DPC-001 | 静态抓取与 JS shell 识别 | 已完成 | SPA 返回 `requiresBrowser=true` 且不伪造成功 |
| DPC-002 | 明确 Browser Use 故障来源 | 已完成 | 已确认 Windows Chrome 继承系统代理导致 `ERR_CONNECTION_CLOSED`；默认直连后 Browser Use 截图和 Playwright 渲染均成功 |
| DPC-003 | Playwright 浏览器运行时与健康检查 | 部分完成 | Windows 已验证真实动态页面、兼容重试和资源关闭；Docker 仍需部署环境冒烟测试 |
| DPC-004 | `browser_network_discover` | 已完成 | 支持脱敏网络事件、控制台错误、可见正文及内嵌启动状态接口提示 |
| DPC-005 | `web_api_fetch` | 已完成 | 已通过公开 JSON endpoint、SSRF、凭据、大小、超时与有限请求头测试 |
| DPC-006 | 站点适配器缓存 | 待办 | 命中缓存不启动浏览器；失效后回退一次重新发现 |
| DPC-007 | 浙江政府采购网验证 | 已完成 | 已发现并复现 `POST /portal/searchHome`，取得公开采购意向公告列表 |
| DPC-008 | 会话取消资源回收 | 已完成 | SSE 客户端断开时在 shield cancel scope 内等待 Agent 子任务，并显式 rollback/close `AsyncSession`；取消作用域回归测试通过 |
| DPC-009 | 无浏览器站内搜索 `web_site_search` | 已完成 | 浏览器工具均不可用时，仍可从启动状态发现 `/site/search`、`POST /portal/all` 和详情链接规则；关键词、分页、标题/全文模式可用 |

## 6. 开源参考与借鉴结论

| 项目 | 本地位置 | 可借鉴点 | 不直接引入的部分 |
| --- | --- | --- | --- |
| Scrapy 官方动态内容指南 | https://docs.scrapy.org/en/latest/topics/dynamic-content.html | 优先找数据源并复现请求；无可复现接口时才使用无头浏览器 | Scrapy 爬虫框架本身；当前服务已有 FastAPI + `httpx` 工具层 |
| scrapy-playwright | `reference-projects/scrapy-playwright` | `handler.py` 只对标记请求启用 Playwright；以 context semaphore 限制 page 并发；为 page 注册 close/crash/request/response 事件，并在失败时关闭页面 | 引入 Scrapy/Twisted 运行时；只借鉴生命周期、路由和指标模式 |
| Playwright Python | https://playwright.dev/python/docs/network | 导航前订阅 request/response，或用 `expect_response` 等待特定接口；支持按资源类型阻止图片等非必要请求 | 不把网络改写/模拟能力用于绕过站点限制 |
| Crawl4AI | `reference-projects/crawl4ai` | `capture_network_requests` 和 `capture_console_messages` 配置；将 request、response、失败事件与 console/page error 结构化返回 | 不接入完整爬虫平台或 LLM 提取链路，避免与现有 Agent 职责重叠 |
| Crawlee | https://crawlee.dev/js/api/playwright-crawler | 静态 HTTP 与浏览器爬取分层；以队列、资源池和失败处理管理浏览器任务 | 不引入 Node 爬虫运行时 |

建议优先参考：

- `reference-projects/scrapy-playwright/scrapy_playwright/handler.py` 的页面上下文、失败回收与事件统计。
- `reference-projects/crawl4ai/docs/md_v2/advanced/network-console-capture.md` 的事件输出格式。
- `reference-projects/crawl4ai/crawl4ai/async_crawler_strategy.py` 的网络采集接入点与结果传递。

## 7. 验证与可观测性

每次发现任务记录：域名、开始/结束时间、浏览器版本、最终 URL、页面文本长度、请求数量、候选 API 数、脱敏失败原因与是否命中适配器。不得持久化完整 cookie、认证头、表单敏感字段、未脱敏请求体或页面中的个人信息。

自动化测试至少覆盖：

- JS 空壳识别与静态页面不误判。
- 网络事件的候选排序和敏感头脱敏。
- 超时、页面崩溃、取消时 browser/context/page 均被关闭。
- `web_api_fetch` 的 SSRF 拒绝、响应大小限制、非 JSON 拒绝和分页预算。
- `web_site_search` 的同源配置发现、空配置拒绝、请求参数映射、高亮清洗和详情 URL 编码。
- 适配器缓存命中、TTL 过期与发现失败时的降级信息。

## 8. 变更记录

| 日期 | 记录 |
| --- | --- |
| 2026-07-29 | 建立台账；引入 `scrapy-playwright` 与 Crawl4AI 的浅克隆作为参考；确定“HTTP -> 接口发现 -> 接口复现 -> DOM 兜底”的技术路线。 |
| 2026-07-29 | 落地 `browser_network_discover` 与 `web_api_fetch`；借鉴 scrapy-playwright 的 page/context 关闭和并发限制，借鉴 Crawl4AI 的 request/response/console 事件结构；增加 Windows Chrome/Edge 定位。 |
| 2026-07-29 | 浙江政府采购网真实验证：Chrome 导航返回 `ERR_CONNECTION_CLOSED` 后，静态启动状态兜底发现 16 个接口配置；复现 `POST /portal/searchHome` 成功返回 8 条采购意向、总数及发布日期。 |
| 2026-07-29 | 定位浏览器失败根因为 Windows Chrome 继承系统代理；默认增加 `--no-proxy-server`，并提供显式代理配置、一次兼容模式重试和结构化诊断。真实站点渲染返回 HTTP 200、可见正文 2776 字符、113 个请求、12 个候选接口，`networkidle` 成功；Browser Use 截图链路同样成功。 |
| 2026-07-29 | 新增无浏览器 `web_site_search`：从首页与搜索页启动状态发现公开搜索配置，站内搜索不再依赖 `browser_use_extract` 或 `browser_network_discover`。浙江政府采购网真实标题搜索“采购”成功发现 `POST /portal/all`，返回总数 2,580,414 及首批详情链接。 |
| 2026-07-29 | 完成会话取消资源回收：SSE 客户端断开后在 shield cancel scope 内等待 Agent 子任务，显式 rollback 并关闭 `AsyncSession`，避免 asyncpg 连接被垃圾回收器强制终止；后端全量测试 118 passed、1 skipped。 |
