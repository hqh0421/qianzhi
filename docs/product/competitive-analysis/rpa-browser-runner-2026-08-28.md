# 千智 RPA Browser Runner 竞品与开源选型

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 研究资料｜更新时间 2026-09-02｜上级入口 [文档总入口](../../README.md)

更新时间：2026-08-28

## Overview

结论：千智可以自建 Browser Runner，不需要把 Browserbase 作为商业基础设施。最短且许可证友好的路线是以 Apache-2.0 的 Steel Browser 作为首个自托管执行底座，保留现有 Playwright 和 Browser Use，在 Steel 前增加千智自己的身份、租户、任务、审批和短期 Live View网关。

## Feature Comparison Matrix

| 方案 | 已验证定位 | 登录/接管 | 自托管 | 许可证 | 千智判断 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| ChatGPT Cloud Browser | 独立云端电脑，遇到登录、输入和确认时暂停 | 支持安全登录和确认 | 否 | 商业服务 | 借鉴产品交互，不能集成运行时（high） |
| Manus Cloud Browser | 云端浏览器，用户可主动或被请求接管 | 支持 | 否 | 商业服务 | 借鉴“任务内接管”体验（high） |
| UiPath | Orchestrator调度 attended/unattended robot | 支持交互登录和机器凭据 | 企业部署 | 商业许可 | 借鉴控制面/Robot分层（high） |
| Steel Browser | Agent浏览器 API、CDP、Session、调试UI | 有 Live View和状态 | Docker自托管 | Apache-2.0 | **首选开源底座**（high） |
| Browserless | Browser-as-a-Service、队列、调试器 | 高级能力较完整 | 支持 | SSPL-1.0或商业许可 | 闭源商业产品不采用免费版（high） |
| Browser Use | AI网页规划与执行框架 | Cloud有Profile，开源侧主要是Agent | Agent可自托管 | MIT；Cloud为商业服务 | 继续作为语义层，不当Runner（high） |
| 原生Playwright | 浏览器控制、Context、storage state、trace | 需要自行开发画面与接管 | 完全可自建 | Apache-2.0 | 稳定执行内核和退出路径（high） |

来源：[Steel Browser](https://github.com/steel-dev/steel-browser)、[Browserless](https://github.com/browserless/browserless/blob/main/README.md)、[ChatGPT Cloud Browser](https://help.openai.com/en/articles/20001280-using-cloud-browser-in-chatgpt)、[Manus接管](https://help.manus.im/en/articles/11711218-how-can-i-take-over-manus-browser-or-vs-code)、[UiPath Orchestrator](https://docs.uipath.com/orchestrator/automation-cloud/latest/user-guide/connecting-robots-to-orchestrator)、[Playwright认证](https://playwright.dev/docs/auth)。以上均为官方资料，confidence=high。

## 别人的产品是怎么做的

主流方案不是让Agent直接拥有无限浏览器权限，而是拆成控制面和执行面：任务服务创建隔离浏览器；Agent通过CDP/Playwright操作；用户通过Live View观察或接管；登录和高风险动作时暂停；登录状态保存为独立Profile；任务事件、截图和录像进入审计。ChatGPT和Manus采用云端浏览器+任务内暂停/接管；UiPath采用Orchestrator+Robot，并区分有人值守与无人值守。

## 推荐架构

```text
Qianzhi API / Browser Task Service
  ├─ workspace/user authorization
  ├─ task state + approval + audit
  ├─ signed live-view gateway
  ├─ encrypted profile metadata
  └─ scheduler / quota / cancellation
            ↓ private network
Steel Browser pool (self-hosted Docker/Kubernetes)
  ├─ Chromium session
  ├─ CDP endpoint
  ├─ live player
  └─ lifecycle cleanup
            ↓
Playwright deterministic driver
Browser Use semantic planner/healer
```

浏览器容器不能直接暴露公网。千智签发绑定 `userId + workspaceId + taskId + sessionId` 的短期访问令牌，由网关代理Live View和WebSocket；CDP永远只在私网。Profile的Cookie/storage state加密存储，按用户、工作区和origin隔离。

## Gap Analysis

### Missing Features

- 持久 Browser Task/Step/Event 状态机。
- 用户与Agent控制权原子切换。
- 可撤销的加密 Browser Profile。
- 多租户Runner调度、容量、TTL和崩溃回收。
- Live View短期令牌和WebSocket反向代理。

### Unique Advantages

推断（confidence=medium）：千智已有工作区、Agent审批、工具隔离、SSE与日志体系，把这些治理能力包在开源Runner外，能比直接集成一个通用浏览器MCP更适合企业和C端共用。

## Strategic Recommendations

1. 短期：撤掉Browserbase作为默认路径，增加 `steel` runtime adapter和本地Docker POC。
2. 中期：完成Browser Task持久状态、签名Live View网关和当前会话登录接管。
3. 中期：实现Profile加密、域名绑定、撤销与过期；不保存明文密码。
4. 长期：将单容器升级为Kubernetes浏览器池，并用固定RPA评测集决定是否保留Steel fork或收敛到自研Playwright Runner。

## 风险

- Steel官方将项目标为public beta；仓库存在Live View空白、并发会话定位等公开问题，因此不能原样暴露为多租户生产服务。
- Steel的调试/播放器URL属于能力凭据，必须经过千智网关重新鉴权，不能直接长期下发。
- 自建只消除供应商浏览器小时费，不消除机器、带宽、代理、存储、运维和安全成本。

## Search Record

- Queries：`2026 open source self hosted browser infrastructure AI agents Steel browser`、`self hosted Browserless Playwright license`、`Manus cloud browser takeover`、`Browser Use cloud profiles live view`。
- Accessed：Steel、Browserless、OpenAI、Manus、UiPath、Playwright官方仓库或文档；用途见结构化分析文件。
