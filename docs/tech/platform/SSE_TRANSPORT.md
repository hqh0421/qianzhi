# SSE 流式传输规范

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

状态：当前强制基线
生效日期：2026-07-14
代码复核：2026-08-21

## 结论

千智当前所有面向浏览器的 SSE 流式请求必须由浏览器直接连接 FastAPI，不经过 Next.js Route Handler、Next.js rewrite 或其他 Next.js API 代理，也不允许在直连失败后静默回退到 Next.js。

普通非流式 API 可以继续使用同源 `/api/v1/*` 并由 Next.js 转发。

## 当前覆盖范围

| 场景 | 接口 |
| :--- | :--- |
| 主页面 Agent 对话 | `POST /api/v1/agents/chat/stream` |
| 工作流 Copilot 新建 | `POST /api/v1/workflows/generate/stream` |
| 工作流 Copilot 编辑 | `POST /api/v1/workflows/{workflowId}/copilot/edit/stream` |
| 工作流运行 | `POST /api/v1/workflows/run/stream` |

前端统一通过 `frontend/lib/api-config.ts` 的 `directStreamApiUrl()` 构造地址。本地默认连接 `http://localhost:18080`，部署环境使用浏览器可访问的 `NEXT_PUBLIC_API_BASE`。

生产同源部署允许经过专门配置为不缓冲的 Nginx/网关，但 `/api/v1/*/stream` 必须由网关直接转发 FastAPI，不能先进入 Next.js。生产前后端不同源时必须在构建阶段设置 `NEXT_PUBLIC_API_BASE`。

## 实现约束

1. SSE 必须使用 `directStreamApiUrl()`，不得使用 `publicApiUrl()`。
2. 不得增加同源 Next.js fallback。
3. 请求头包含 `Accept: text/event-stream`。
4. 使用 `response.body.getReader()` 增量读取。
5. FastAPI 返回 `Content-Type: text/event-stream` 和 `X-Accel-Buffering: no`。
6. Agent/Copilot 心跳保持约 5 秒，禁止 100ms 级高频心跳。
7. `model_text_chunk` 必须实时转发为 `chunk`。
8. 不得为了统一 API 封装、同源化、SSR、部署适配或前端重构而改变 SSE 传输拓扑；相关重构必须运行 `pnpm --filter @qianzhi/frontend test:stream-transport`。
9. `window.location.origin` 只能用于“生产网关直接把流路径转发 FastAPI”的同源部署，开发环境禁止使用它构造流地址。
10. Agent 正常收到 `done` 后必须通过 `GET /agents/events?conversationId=<id>&after=<cursor>` 推进本地事件高水位；非用户主动取消的断流执行最多三次短时有界重放。重放只恢复最新 run 的步骤、活动和终态，正文与审批卡片从持久会话消息恢复。
11. 事件游标必须按 `workspaceId + conversationId` 隔离并仅在完整分页成功后推进；重叠页按持久事件 ID 去重。只有原始 `contextKey` 仍绑定该会话且 `isGenerating=true` 时允许合并重放状态，禁止写入后来切换到的会话。

## 架构决策（不可在普通重构中修改）

Next.js Route Handler 能返回 `ReadableStream`，但端到端实时性还受 Next.js runtime、部署适配器、压缩、缓存、反向代理和取消传播影响。仅在代码层透传 `upstream.body`，不足以证明与浏览器直连 FastAPI 等价。因此本项目不把 Next.js SSE 代理作为受支持的主链路。

任何希望改变此决策的修改，必须作为独立传输专项完成首包延迟、逐块到达、长连接、取消传播、鉴权、开发和生产部署矩阵测试；在专项验收通过前，代码评审不得接受流请求进入 Next.js。该规则优先于前端目录、API facade、请求库和状态管理重构的一致性要求。

## 验收清单

- 浏览器 Network 中 Request URL 的 origin 是 FastAPI。
- 请求仍处于 Pending 时，步骤、活动或文本已持续更新。
- FastAPI 不可达时明确报错，不会改走 Next.js。
- 停止生成能够中断连接和后端任务。
- 模拟流连接在 `done` 前断开后，成功或审批等待终态可由事件游标恢复；失败、取消和仍在运行不会伪装成功。
- 同一游标重复恢复不产生重复活动，后台会话恢复不会污染当前可见会话。

## 后续研究边界

如需重新启用 Next.js SSE 代理，必须先专项验证首包延迟、持续分片、压缩、缓存、超时和取消传播，验证完成前不得修改当前直连基线。
