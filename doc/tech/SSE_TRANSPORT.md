# SSE 流式传输规范

状态：当前强制基线
生效日期：2026-07-14
代码复核：2026-07-16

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

前端统一通过 `apps/web/lib/api-config.ts` 的 `directStreamApiUrl()` 构造地址。本地默认连接 `http://localhost:18080`，部署环境使用浏览器可访问的 `NEXT_PUBLIC_API_BASE`。

## 实现约束

1. SSE 必须使用 `directStreamApiUrl()`，不得使用 `publicApiUrl()`。
2. 不得增加同源 Next.js fallback。
3. 请求头包含 `Accept: text/event-stream`。
4. 使用 `response.body.getReader()` 增量读取。
5. FastAPI 返回 `Content-Type: text/event-stream` 和 `X-Accel-Buffering: no`。
6. Agent/Copilot 心跳保持约 5 秒，禁止 100ms 级高频心跳。
7. `model_text_chunk` 必须实时转发为 `chunk`。

## 验收清单

- 浏览器 Network 中 Request URL 的 origin 是 FastAPI。
- 请求仍处于 Pending 时，步骤、活动或文本已持续更新。
- FastAPI 不可达时明确报错，不会改走 Next.js。
- 停止生成能够中断连接和后端任务。

## 后续研究边界

如需重新启用 Next.js SSE 代理，必须先专项验证首包延迟、持续分片、压缩、缓存、超时和取消传播，验证完成前不得修改当前直连基线。
