# 动态页面抓取专项进度

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [文档总入口](../README.md)

更新时间：2026-08-31

状态：已提升为 V2-A 首批 P0；优先修复 URL 获取与 `web_fetch` 失败主链，再完成降级、展示和生产治理。

技术方案：[动态页面抓取与双路径联网](../tech/integrations/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md)

V2 优先计划：[联网获取与 Skill 执行可靠性专项](../prd/modules/10-web-and-skill-reliability.md)

超级智能体 RPA：[产品规划](../prd/modules/11-super-agent-rpa.md)、[技术架构](../tech/agent/SUPER_AGENT_RPA_ARCHITECTURE.md)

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
| Docker 浏览器环境 | RPA闭环已验收 | Steel Session、远程CDP、agent-browser快照/关闭、取消与资源回收已在部署镜像通过真实冒烟；生产网络防火墙仍为发布门禁 |
| RPA 产物治理 | 部分完成 | trace/下载产物具有 TTL、鉴权访问、持久任务审计和一致清理 |
| 小流量试点 | 进行中 | 覆盖筛选、翻页和公开文件下载，并保留结构漂移失败样本 |
| 聚合指标 | 部分完成 | A/B 命中率、升级率、成功率、P50/P95、浏览器启动数、模型调用数和单位成功成本可查询 |
| 结构漂移治理 | 部分完成 | 失败率告警、适配器驱逐/重发现和回归样本形成闭环 |
| 超级智能体 RPA | V2-B1内部闭环完成，P0用户隔离阻断生产 | 主对话Browser Dock、登录恢复及回收已接入；生产前必须完成鉴权Live View网关、workspace/user Redis命名空间、RPA专用internal network、强服务密钥和双用户IDOR测试；同时完成10分钟idle/30分钟absolute双期限、敏感站点5分钟、后台Reaper、到期提醒和脱敏释放审计 |

## 下一步

1. ✅ 稳定原因码已建立（2026-11-25，10/W1）：fetch_errors 25 码 + web_fetch/web_api_fetch 全失败出口带 errorCode/stage/recoverable/outcome；站点回归矩阵随 W3 固定站点矩阵一并做。
2. ✅ URL 契约已统一（2026-11-25，10/W2）；超时/DNS/TLS/重定向/403/429/编码/内容类型处理已收敛（10/W3：可重试类有界自动重试、DNS 移出事件循环、模拟站点回归矩阵 10 场景全过）。代理仍为显式禁用（fetch 直连口径不变）。
3. ✅ 正文质量门槛与确定性降级链已完成（2026-11-25，10/W4）：`content_quality` 统一质量评分（static/rendered/json 三源同口径）；web_retrieve 按 站内 API → 浏览器网络发现 → 只读 RPA 定序升级，`route.escalations` 留痕每次升级原因与证据，全败以稳定码 `content_extraction_failed` 收口，空壳页面不再标成功；web_fetch 静态启动状态输出站内 API 候选（免浏览器复现）。
4. ✅ 前端失败态展示已完成（2026-11-25，10/W5）：会话工具台账内新增联网抓取状态块（阶段·稳定原因·来源·下一步动作 + escalations 升级轨迹 + JS 壳提示），W1~W4 的 errorCode/stage/route 契约直接被前端消费，未登记新码原样透出；Playwright 网页实测四类状态渲染通过。
5. ✅ Skill 执行稳定性已完成（2026-11-25，10/P0-2）：稳定失败原因码 22 个（validate/run/persist 三阶段）+ Run 生命周期持久化（workspace_skill_runs 表 + 查询端点）+ 15 场景故障注入回归矩阵（MockTransport 离线可回归）；真实 Runner 容器 E2E 留待部署后采样。
6. 完成 Docker 部署冒烟、RPA 产物 TTL/鉴权及质量、延迟、成本聚合指标。
5. 优先完成RPA P0用户隔离：鉴权Viewer网关、租户化Redis索引、专用运行时网络、强服务密钥及双用户IDOR测试；未完成前生产关闭Live View。随后完成idle/absolute双期限、后台Reaper、到期提醒和脱敏释放审计，再考虑加密Profile与受控写操作。

## 维护边界

路由原则、组件契约、安全边界和参考项目归技术方案；本文只保留未完成门禁和最新可引用证据。
