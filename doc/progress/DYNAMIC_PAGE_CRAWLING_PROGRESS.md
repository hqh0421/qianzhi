# 动态页面抓取进度台账

创建时间：2026-07-29

更新时间：2026-07-30

状态：进行中

技术方案：[动态页面抓取与双路径联网方案](../tech/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md)

参考研究：[参考项目源码调研](../reference/reference-projects-research.md)

## 1. 当前基线

| 能力 | 状态 | 当前事实 | 后续工作 |
| :--- | :--- | :--- | :--- |
| 静态正文与 JS 壳识别 | 已完成 | `web_fetch` 清洗 HTML；SPA 应用壳返回 `requiresBrowser=true` | 持续补充误判样本 |
| 无浏览器站内搜索 | 已完成 | `web_site_search` 从公开启动状态发现搜索接口和详情规则，并使用有界 TTL 缓存 | 扩充站点样本与结构漂移监控 |
| 动态接口发现 | 已完成 | `browser_network_discover` 使用 Playwright 收集脱敏网络事件、可见正文和候选 API | 补 Docker 部署环境冒烟 |
| 公开接口复现 | 已完成 | `web_api_fetch` 支持受限 GET/POST JSON，并执行 SSRF、凭据、大小和超时校验 | 增加更多分页与结构质量样本 |
| A/B 双路径路由 | 已完成 | `web_retrieve` 支持 `auto/simple/rpa`、固定原因码和单向升级 | 建设聚合指标 |
| 受约束 RPA | 已完成 | `browser_workflow_run` 支持只读 action 白名单、同源限制、预算和资源回收 | 补产物治理与更多试点 |
| AI 浏览器兜底 | 已完成 | `browser_use_extract` 仅在确定性路径失败且仍有预算时调用一次 | 统计兜底命中率与成本 |
| 会话取消资源回收 | 已完成 | SSE 断开后等待 Agent 子任务，显式 rollback/close `AsyncSession` | 持续做压力与异常注入 |

当前典型案例：`https://zfcg.czt.zj.gov.cn`。该站静态响应主要是应用壳，公告数据由 JavaScript 后续请求加载。

## 2. 实施台账

| 编号 | 工作项 | 状态 | 验收结果或剩余条件 |
| :--- | :--- | :--- | :--- |
| DPC-001 | 静态抓取与 JS shell 识别 | 已完成 | SPA 返回 `requiresBrowser=true`，不伪造成成功正文 |
| DPC-002 | Browser Use 故障定位 | 已完成 | 确认 Windows Chrome 继承系统代理会导致 `ERR_CONNECTION_CLOSED`；默认直连后可用 |
| DPC-003 | Playwright 运行时与健康检查 | 部分完成 | Windows 真实页面、兼容重试和资源关闭已验证；Docker 环境仍需冒烟 |
| DPC-004 | `browser_network_discover` | 已完成 | 支持脱敏网络事件、控制台错误、可见正文和启动状态接口提示 |
| DPC-005 | `web_api_fetch` | 已完成 | 公开 JSON、SSRF、凭据、响应大小、超时和有限请求头测试通过 |
| DPC-006 | 站点适配器缓存 | 已完成 | origin 隔离、有界 TTL、过期淘汰和失败后单次刷新测试通过 |
| DPC-007 | 浙江政府采购网验证 | 已完成 | 已发现并复现 `POST /portal/searchHome` 和 `POST /portal/all` |
| DPC-008 | 会话取消资源回收 | 已完成 | SSE 断开时 shield 等待子任务，并显式 rollback/close `AsyncSession` |
| DPC-009 | 无浏览器站内搜索 `web_site_search` | 已完成 | 关键词、标题/全文、分页、筛选、详情链接和缓存可用 |
| DPC-010 | RPA 适用性与技术选型 | 已完成 | 完成许可证、维护状态、运行时和千智适配性比较 |
| DPC-011 | `browser_workflow_run` | 已完成 | action 白名单、同源、只读、预算、取消回收和结构化结果测试通过 |
| DPC-012 | RPA 隔离、审计与产物治理 | 部分完成 | 已有独立 context、全局并发、输入脱敏、trace 和下载限制；缺 TTL 清理、鉴权下载和持久化任务审计 |
| DPC-013 | RPA 小流量试点与效果评估 | 进行中 | 浙江站接口发现和 DOM 提取已验证；缺筛选翻页、公开下载试点及批量指标 |
| DPC-014 | 双路径 `web_retrieve` | 已完成 | `auto/simple/rpa`、固定原因码、单向升级、访问控制停止和硬总预算测试通过 |
| DPC-015 | 双路径指标与路由复盘 | 部分完成 | 已输出 route、原因、预算、嵌套工具调用和步骤耗时；缺命中率、P50/P95 与单位成功成本 |

## 3. 最新验证

### 3.1 自动化测试

2026-07-30：

- 双路径与 RPA 定向测试：`34 passed`。
- 后端全量测试：`152 passed, 1 skipped`。
- 本次主体 Ruff 检查通过。
- Pytest 存在 `.pytest_cache` 目录无写权限警告，不影响测试结果。

覆盖范围：

- JS 应用壳识别与静态页面不误判。
- 高质量简单结果、站点适配器缺失、普通网络失败和访问控制的路由选择。
- `simple` 不启动浏览器，`auto` 只升级一次。
- 未知 action、写控件、跨源导航和跨源下载拒绝。
- RPA 成功、失败和取消时的 page/context/browser/playwright 回收。
- 公开 API 候选复现与 AI 浏览器不必要调用的阻断。

### 3.2 真实站点

浙江政府采购网：

| 路径 | 结果 |
| :--- | :--- |
| A：站内搜索 | `web_site_search` 查询“采购”，返回 3 条、总数 2,580,613；`selectedRoute=simple`，未启动浏览器 |
| B：接口发现 | `browser_network_discover -> web_api_fetch` 成功复现公开 JSON；`outcomeCode=public_api_discovered` |
| B：确定性 RPA | `wait_for(body) -> extract(body)` 完成 2 个步骤，返回 2,000 字符 |
| 适配器缓存 | 首次发现约 0.818 秒，后续关键词缓存命中约 0.173 秒，结果未串入缓存 |

## 4. 当前风险

| 风险 | 影响 | 当前措施 | 下一步 |
| :--- | :--- | :--- | :--- |
| 站点结构漂移 | 适配器或 selector 失效 | 失败驱逐缓存并重新发现一次 | 增加失败率告警和样本回归 |
| 浏览器运行环境差异 | Windows 可用但容器可能缺依赖 | 返回浏览器诊断和明确失败原因 | Docker 镜像安装检查与部署冒烟 |
| trace/下载产物滞留 | 占用空间或暴露页面内容 | 限定目录、类型、来源和大小 | 增加 TTL 清理及鉴权下载 |
| RPA 成本不可见 | 难以判断升级收益 | 返回 route、预算和逐步骤耗时 | 聚合成功率、P50/P95 和资源成本 |
| AI 浏览器结果不稳定 | 延迟和可重复性较差 | 只作一次末级只读兜底 | 统计调用率，持续把稳定能力回流确定性路径 |

## 5. 下一阶段

1. 完成 DPC-012：增加 RPA 产物 TTL、鉴权访问和任务级审计。
2. 完成 DPC-013：选取筛选翻页与公开文件下载站点做小流量试点。
3. 完成 DPC-015：聚合 A/B 命中率、升级率、成功率、P50/P95、浏览器启动数和模型调用数。
4. 在 Docker 部署环境验证 Chromium 依赖、代理配置、取消回收和并发限制。

## 6. 变更记录

| 日期 | 记录 |
| :--- | :--- |
| 2026-07-29 | 建立动态页面抓取台账，确定“HTTP -> 接口发现 -> 接口复现 -> DOM 兜底”路线。 |
| 2026-07-29 | 落地 `browser_network_discover` 与 `web_api_fetch`，增加 Windows Chrome/Edge 定位和资源回收。 |
| 2026-07-29 | 浙江政府采购网静态启动状态发现 16 个接口配置，并复现 `POST /portal/searchHome`。 |
| 2026-07-29 | 定位 Windows 系统代理问题，默认增加 `--no-proxy-server` 和一次兼容模式重试。 |
| 2026-07-29 | 新增 `web_site_search`，发现 `/site/search`、`POST /portal/all` 和详情链接规则。 |
| 2026-07-29 | 完成 SSE 取消与 `AsyncSession` 回收修复；当时后端全量测试 118 passed、1 skipped。 |
| 2026-07-30 | 完成站点适配器 TTL 缓存、过期淘汰和失败后单次刷新。 |
| 2026-07-30 | 完成 RPA 选型，补充 Robot Framework Browser、RPA Framework 和 Browser Use 源码参考。 |
| 2026-07-30 | 落地 `web_retrieve` 与 `browser_workflow_run`，浙江政府采购网 A/B 真实冒烟通过；后端全量测试 152 passed、1 skipped。 |
| 2026-07-30 | 文档按“tech 方案、progress 台账”拆分；本文件只维护状态、证据、风险和下一步。 |

## 7. 更新规则

- 架构、路由原则、组件契约和参考项目采用方式更新到
  [技术方案](../tech/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md)。
- 当前状态、测试数字、真实站点证据、风险和待办更新到本台账。
- 跨模块事实变化再同步 [代码事实基线](../CODE_SYNC_BASELINE.md) 和
  [项目总览](PROJECT_STATUS.md)。
