# 动态页面抓取专项进度

更新时间：2026-08-28

状态：已提升为 V2-A 首批 P0；优先修复 URL 获取与 `web_fetch` 失败主链，再完成降级、展示和生产治理。

技术方案：[动态页面抓取与双路径联网](../tech/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md)

V2 优先计划：[联网获取与 Skill 执行可靠性专项](../prd/v2/10-web-and-skill-reliability.md)

超级智能体 RPA：[产品规划](../prd/v2/11-super-agent-rpa.md)、[技术架构](../tech/SUPER_AGENT_RPA_ARCHITECTURE.md)

## 当前基线

- `web_fetch` 可清洗静态正文并识别 JS 应用壳。
- `web_site_search` 可从公开启动状态发现站内搜索接口和详情规则，并使用有界 TTL 缓存。
- `browser_network_discover` 可采集脱敏网络事件、可见正文和候选公开 API；`web_api_fetch` 受 SSRF、凭据、大小和超时门禁保护。
- `web_retrieve` 支持 `auto/simple/rpa`、固定原因码、硬预算和单向升级。
- `browser_workflow_run` 具备只读 action 白名单、同源限制、并发预算、取消与资源回收；AI 浏览器只作一次末级只读兜底。
- 浙江政府采购网已验证无浏览器搜索、公开接口复现和确定性 DOM 提取。

## 未闭环项

| 范围 | 状态 | 验收条件 |
| :--- | :--- | :--- |
| Docker 浏览器环境 | 待验收 | Chromium 依赖、代理、并发限制、取消和资源回收在部署镜像通过冒烟 |
| RPA 产物治理 | 部分完成 | trace/下载产物具有 TTL、鉴权访问、持久任务审计和一致清理 |
| 小流量试点 | 进行中 | 覆盖筛选、翻页和公开文件下载，并保留结构漂移失败样本 |
| 聚合指标 | 部分完成 | A/B 命中率、升级率、成功率、P50/P95、浏览器启动数、模型调用数和单位成功成本可查询 |
| 结构漂移治理 | 部分完成 | 失败率告警、适配器驱逐/重发现和回归样本形成闭环 |
| 超级智能体 RPA | V2-B1进行中 | 已完成内置Skill/Agent、高层Tool、轻量Worker、远程CDP实际冒烟、`partial/waiting_login/succeeded/failed/cancelled/timed_out`契约、Live View与步骤展示；待Docker环境运行Steel全链冒烟 |

## 下一步

1. 收集当前 fetch 报错样本，建立稳定原因码、请求阶段 trace 和站点回归矩阵。
2. 统一搜索结果到 URL 详情抓取契约，修复代理、超时、DNS/TLS、重定向、403/429、编码和内容类型处理。
3. 完成正文质量门槛与站内 API/浏览器/RPA 的确定性降级，前端展示来源、阶段和失败原因。
4. 完成 Docker 部署冒烟、RPA 产物 TTL/鉴权及质量、延迟、成本聚合指标。
5. 按超级智能体 RPA 规划依次完成agent-browser远程CDP POC、轻量RPA Worker、Tool/UI接入、登录恢复和安全门禁；通过内部预览后再做加密Profile与受控写操作。

## 维护边界

路由原则、组件契约、安全边界和参考项目归技术方案；本文只保留未完成门禁和最新可引用证据。
