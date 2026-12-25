# 动态页面抓取与双路径联网方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

文档性质：技术方案与参考项目采用说明

对应台账：[动态页面抓取进度台账](../../progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md)

参考研究：[参考项目源码调研](../../reference/reference-projects-research.md)

## 1. 目标与边界

本方案解决 JavaScript 动态页面、异步列表、分页公告、懒加载内容和受约束页面交互的公开资料读取问题。

目标：

- 普通联网请求保持低延迟、低资源和稳定结构。
- 只有确定性动态信号或明确交互需求才启动浏览器。
- 优先发现并复现公开数据接口，避免每次依赖页面渲染。
- 浏览器动作可验证、可限流、可取消、可审计。
- 浏览器失败时返回结构化诊断，不把页面标题或应用壳当作正文。

非目标：

- 不绕过登录、CAPTCHA、二次验证、反自动化挑战或访问控制。
- 不执行支付、发布、删除、上传、提交等写操作。
- 不持久化 Cookie、认证头、表单秘密或未脱敏请求体。
- 不用 RPA 替代搜索引擎、静态 HTTP 或公开 API。

## 2. 参考项目结论

| 项目 | 本地参考 | 借鉴内容 | 千智采用边界 |
| :--- | :--- | :--- | :--- |
| Crawl4AI | `reference-projects/crawl4ai` | request/response/console/page error 的结构化采集 | 借鉴事件模型，不引入完整爬虫平台或 LLM 抽取链 |
| scrapy-playwright | `reference-projects/scrapy-playwright` | 按请求升级浏览器、context/page semaphore、异常关闭 | 借鉴路由与生命周期，不引入 Scrapy/Twisted |
| Robot Framework Browser | `reference-projects/robotframework-browser` | 关键词 DSL、显式等待、trace、失败诊断 | 收敛为内部 action 白名单，不引入 Robot Framework/Node side |
| RPA Framework | `reference-projects/rpaframework` | 任务输入输出、秘密隔离、下载与产物模型 | 借鉴治理模型，不安装完整活动库 |
| Browser Use | `reference-projects/browser-use` | 未知页面上的语义定位和 AI 操作 | 仅作末级只读兜底，不作为默认抓取路径 |

当前参考快照：

| 项目 | 提交 | 许可证 |
| :--- | :--- | :--- |
| scrapy-playwright | `14db86a` | BSD-3-Clause |
| Crawl4AI | `7e80152` | Apache-2.0 |
| Robot Framework Browser | `64abc9d` | Apache-2.0 |
| RPA Framework | `2b3d3c4` | Apache-2.0 |
| Browser Use | `f0aa3a8` | MIT |

## 3. 总体架构

联网获取采用“A 简单联网 + B 复杂 RPA”双路径，统一由 `web_retrieve` 编排。

```text
用户请求
   |
   v
web_retrieve
   |
   +-- A 简单联网
   |     web_search / web_fetch / web_site_search / web_api_fetch
   |                         |
   |                         +-- 结果合格：结束
   |                         |
   |                         +-- 确定性动态信号：只升级一次
   |
   +-- B 复杂 RPA
         browser_network_discover
                  |
                  +-- 发现公开接口 -> web_api_fetch
                  +-- 明确步骤 -> browser_workflow_run
                  +-- 均无有效结果 -> browser_use_extract 一次
```

### 3.1 A 路径

适用场景：

- 全网关键词检索。
- 读取静态 HTML、文本或公开 JSON。
- 指定站点关键词搜索。
- 页面启动状态已经公开声明搜索接口或详情规则。

设计要求：

- 不启动浏览器。
- 所有 URL 继续执行 SSRF、重定向、内容类型、响应大小和超时校验。
- 站点适配器只缓存公开端点和规则，不缓存搜索词、请求体、Cookie 或正文。
- HTTP 429、普通超时、DNS 和 5xx 留在 A 路径，不通过浏览器绕过限流或网络故障。

### 3.2 B 路径

适用场景：

- 静态结果被确定为 JavaScript 应用壳。
- 公开站内搜索适配器无法从启动状态发现。
- 数据必须在点击筛选、翻页、展开、滚动或切换标签后出现。
- 公开文件必须由只读页面动作触发。

执行顺序：

1. `browser_network_discover` 做一次确定性渲染和网络观察。
2. 发现同源公开接口后，由 `web_api_fetch` 复现。
3. 用户或规划器提供明确步骤时，由 `browser_workflow_run` 执行动作白名单。
4. 确定性能力无有效结果且仍有预算时，最多调用一次 `browser_use_extract`。

## 4. 路由规则

`web_retrieve` 支持三种模式：

| 模式 | 行为 |
| :--- | :--- |
| `auto` | 默认走 A，仅在确定性信号下单向升级到 B |
| `simple` | 禁止启动浏览器 |
| `rpa` | 允许直接进入 B，但仍执行全部安全校验 |

关键原因码：

| 原因码 | 决策 |
| :--- | :--- |
| `simple_public_retrieval` | 进入 A |
| `simple_quality_sufficient` | A 结果合格并结束 |
| `javascript_render_required` | A 单向升级 B |
| `search_adapter_not_found` | A 单向升级 B |
| `ui_state_required` | A 单向升级 B |
| `interaction_required` | 直接进入 B |
| `download_interaction_required` | 直接进入 B |
| `access_control_blocked` | 停止，不升级或兜底 |
| `write_action_not_allowed` | 拒绝执行 |
| `retrieval_budget_exhausted` | 总预算耗尽并停止 |

路由器输出 `selectedRoute`、`reasonCode`、`escalated`、`attempt`、
`remainingBudgetMs` 和嵌套工具调用，便于审计和指标聚合。

## 5. 组件契约

### 5.1 `web_fetch`

- 使用静态 HTTP 读取并清洗 HTML。
- 正文过短且命中 SPA 框架特征时返回 `requiresBrowser=true`。
- JavaScript 应用壳不是成功结果。

### 5.2 `web_site_search`

- 从公开 `window.__INITIAL_STATE__` 等启动状态发现搜索页、接口和详情规则。
- 搜索页、API 与详情链接必须和入口页面同源。
- 适配器按规范化 origin 使用有界 TTL 缓存；失败或结构漂移时驱逐并只刷新一次。

### 5.3 `browser_network_discover`

- 导航前注册 request、response、requestfailed、console 和 pageerror 监听。
- 只保留诊断字段，并脱敏 Cookie、Authorization、Proxy-Authorization 和秘密参数。
- 优先返回同源、成功、JSON 型候选接口。
- 页面渲染失败时可从公开静态启动状态生成接口提示，但不执行页面脚本。
- page、context、browser 和 playwright 在所有退出路径关闭。

### 5.4 `web_api_fetch`

- 只复现公开 GET/POST JSON 请求。
- 不复制浏览器凭据或敏感状态。
- 限制请求头、重定向、响应大小、分页深度和超时。

### 5.5 `browser_workflow_run`

首版 action 白名单：

- `goto`
- `wait_for`
- `click`
- `fill_search`
- `select`
- `scroll`
- `paginate`
- `extract`
- `download_public_file`

执行约束：

- 每个任务使用独立 BrowserContext，不复用用户浏览器身份。
- 导航和下载默认同源，所有目标必须是公开 HTTP/HTTPS URL。
- 拒绝 submit、file 控件及支付、删除、发布、上传等危险语义。
- 限制步骤数、重复次数、单步超时、总超时、并发和下载大小。
- 输入值在步骤诊断中脱敏。
- 成功、失败、超时和取消均关闭浏览器资源。

## 6. 安全与运行配置

系统级配置：

| 配置 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `BROWSER_DISCOVERY_MAX_CONCURRENCY` | `2` | 接口发现并发 |
| `RPA_MAX_CONCURRENCY` | `1` | 受约束 RPA 全局并发，范围 1-4 |
| `RPA_MAX_DOWNLOAD_BYTES` | `10485760` | 下载上限，最大 50 MiB |
| `RPA_ARTIFACT_DIR` | 系统临时目录 | trace 与下载产物根目录 |
| `SITE_SEARCH_ADAPTER_TTL_SECONDS` | `3600` | 站点适配器 TTL |
| `SITE_SEARCH_ADAPTER_MAX_ENTRIES` | `128` | 单进程缓存上限 |

浏览器默认显式直连，只有运维设置 `BROWSER_PROXY_SERVER` 时才启用代理。
trace 可能包含页面内容，必须位于非 Web 根目录；产物 TTL、鉴权下载和集中审计属于独立治理能力。

## 7. 验收要求

- 静态页面不误判，JS 应用壳明确要求浏览器。
- `simple` 模式永不启动浏览器。
- `auto` 单次调用对同一 URL 最多升级一次。
- 401/403、登录和 CAPTCHA 信号停止，不进入 AI 兜底。
- 未知 action、跨源导航、跨源下载和写操作被拒绝。
- 公开接口发现后优先回流 `web_api_fetch`。
- 成功、失败、超时和取消均释放浏览器资源。
- 工具结果可追踪路由、原因、预算、步骤和脱敏诊断。

实现状态、测试数字、真实站点记录和后续事项只维护在
[动态页面抓取进度台账](../../progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md)。
