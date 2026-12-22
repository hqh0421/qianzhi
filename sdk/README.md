# 千智 Agent SDK / v0.1.0-alpha.1 (private preview)

This is the first **internal** SDK slice; no package has been published and the existing backend is unchanged. It calls the existing v3 server's HTTP API v1. It does not run a second Agent loop, model or tool executor on the client.

| SDK method (Python / TS) | Server endpoint | semantics |
|---|---|---|
| chat / chat | POST /api/v1/agents/chat | workspace_agent, risk_only, explicit operation; returns the result |
| stream_chat / streamChat | POST /api/v1/agents/chat/stream | one SSE submission, filtered progress, terminal done/error/aborted |
| list_events / listEvents | GET /api/v1/agents/events?conversationId=...&after=...&limit=... | existing persisted event-page query, no action replay |
| run_agent / runAgent | POST /api/v1/agents/registry/workspace-agents/{agent_id}/run | invoke published registry agent; no client-side approval or snapshot |

Only a server-issued **user access Bearer token** and an explicit workspace identifier are accepted. Use the backend's normal authentication flow; an Agent/MCP personal token has a different contract and is not assumed to work. The server validates membership and capabilities. All operations except event listing may execute tools or write state; this SDK is not a read-only sandbox, and does not claim arbitrary prompts are dry-runs. Send a real operation only when the user intends it. The client never supplies workspace/actor IDs in the body, full_access, approval credentials, tool invocations or raw resume snapshots. Approval requests are returned for review, not automatically approved or resumed. Inspect existing UI for approvals; future explicit approval API requires server-side scope-bound integration tests. No `cancel` endpoint is invented. Cancelling consumption of a stream closes the connection, but **does not assert cancellation or reversal of side effects**. Unknown/truncated outcomes need authorized event and business-record reconciliation; never blindly re-submit.

No automatic retries/redirects or implicit authentication/resolution requests. Do not use the server's existing global in-memory X-Idempotency-Key cache as proof of idempotency; this slice does not send that header. The companion server security slice rejects explicit X-Idempotency-Key (even empty) with HTTP 400, detail.code=chat_idempotency_unsupported and retryable=false, before execution. The client reports HTTP status without exposing server body and never strips a header to re-submit. The companion security change has been merged into v3 (aa38c95b); existing deployments must be checked separately. It is not yet a replacement for server-managed durable task state or an enterprise permission guarantee. Server HTTPS is required except explicit loopback HTTP for local development. Tokens remain server-side and are never logged by the SDK. Never pass a browser a user/service secret. Treat tool results, citations, and events as untrusted/sensitive data. The SDK suppresses reasoning/activity frames and omits SSE server error payloads. It returns provisional text chunks and chunk:demote; do not treat transient text as a verified final answer. It does not reconstruct hidden reasoning. Unknown SSE event types are ignored; EOF without a terminal frame is a protocol error.

## Use

Python 3.10+, stdlib-only:
```bash
# From repository root, private checkout; no package publication
python -m pip install --no-deps --no-build-isolation ./sdk/python
```
```python
import os
from qianzhi_sdk import QianzhiClient

client = QianzhiClient(
    os.environ["QIANZHI_BASE_URL"],
    os.environ["QIANZHI_ACCESS_TOKEN"],
    os.environ["QIANZHI_WORKSPACE_ID"],
)
# No operation on import or construction. Explicit caller-approved request:
# result = client.chat("...authorized task...")
# for event in client.stream_chat("...authorized task...", conversation_id="known-conversation"):
#     handle_public_event(event)
# page = client.list_events("known-conversation", after=0, limit=100)
```

Node.js 22+ server-side TypeScript/ESM:
```bash
# From a local app; private checkout
npm install /path/to/Qianzhi/sdk/typescript
```
```ts
import { QianzhiClient } from "@qianzhi/sdk";
const client = new QianzhiClient({
  baseUrl: process.env.QIANZHI_BASE_URL!,
  accessToken: process.env.QIANZHI_ACCESS_TOKEN!,
  workspaceId: process.env.QIANZHI_WORKSPACE_ID!,
});
// explicit caller-approved operation only:
// const result = await client.chat("...authorized task...");
```
ESM package is executable JS with TypeScript declarations, no runtime dependencies. It rejects browser construction. Python and Node share the wire fixture in contract/v1.json. Request/response types retain server aliases and status strings; extra response data is preserved where explicitly returned; future API version changes need compatibility tests.

## Offline contract tests
```bash
# From repository root; no model, no outside network
python -m unittest discover -s sdk/python/tests -v
node --test sdk/typescript/test/client.test.js
```
Tests use the shared fixture and a synthetic transport only (no backend writes). The fixture matches the checked-in handler/schema aliases at v3 a1d7834b; this does not prove production auth, long-running resume, cost, real model quality, or OpenAPI contract stability. Next: actual synthetic tenant server contract test, service identity/approval and scoped persistent idempotency, typed error schema, streaming event cursor integration, package build CI, license/secret review, and internal vertical pilot. See doc/product/agent-engine-sdk-roadmap.md.
