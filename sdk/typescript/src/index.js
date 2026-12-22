// Server-side ESM runtime. No implicit calls, retries, redirects or raw approval controls.
const MAX_JSON = 8 * 1024 * 1024;
const MAX_EVENT = 1024 * 1024;
const MAX_CURSOR = Number.MAX_SAFE_INTEGER;
const PUBLIC_EVENTS = new Set([
  "route:decided", "route:escalated", "heartbeat", "step:started", "step:updated",
  "step:completed", "tool:started", "tool:completed", "approval:required",
  "approval:rejected", "subagent:started", "subagent:completed",
  "chunk", "chunk:demote", "done", "error", "aborted",
]);
const TERMINAL = new Set(["done", "error", "aborted"]);

export class QianzhiError extends Error {}
export class HttpError extends QianzhiError {
  constructor(status) {
    super(`HTTP ${status}: request not replayed; verify outcome if a write may have occurred`);
    this.status = status;
  }
}
export class ProtocolError extends QianzhiError {}
export class TransportError extends QianzhiError {}

function origin(value) {
  if (typeof value !== "string" || /[\x00-\x20\x7f\\?#]/.test(value)) {
    throw new TypeError("baseUrl must be an HTTP(S) origin without whitespace");
  }
  let parsed;
  try { parsed = new URL(value); } catch { throw new TypeError("invalid baseUrl origin"); }
  // URL normalizes paths, so require the raw input to be a bare origin.
  if (!/^https?:\/\/[^/]+\/?$/.test(value) ||
      !["http:", "https:"].includes(parsed.protocol) || !parsed.hostname ||
      parsed.username || parsed.password || value.includes("@") || parsed.pathname !== "/" ||
      parsed.port === "0") {
    throw new TypeError("baseUrl must be an HTTP(S) origin (no path, credentials, query or fragment)");
  }
  if (parsed.protocol === "http:" && !["127.0.0.1", "[::1]", "localhost"].includes(parsed.hostname)) {
    throw new TypeError("HTTPS required outside loopback");
  }
  return parsed.origin;
}
function ascii(value, name) {
  if (typeof value !== "string" || !/^[\x21-\x7e]+$/.test(value)) {
    throw new TypeError(`${name} must be a nonempty visible ASCII string`);
  }
  return value;
}
function text(value, name, limit) {
  if (typeof value !== "string" || !value.trim() || [...value].length > limit) {
    throw new TypeError(`${name} must contain 1..${limit} characters`);
  }
  return value;
}
function integer(value, name, low, high) {
  if (!Number.isSafeInteger(value) || value < low || value > high) {
    throw new TypeError(`${name} must be an integer in [${low}, ${high}]`);
  }
  return value;
}
function object(value) {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new ProtocolError("Expected JSON object; do not replay the request");
  }
  return value;
}
function json(raw) {
  let result;
  try { result = JSON.parse(raw); } catch {
    throw new ProtocolError("Malformed JSON response; do not replay the request");
  }
  return object(result);
}
function validateResult(value) {
  const obj = object(value);
  if (["conversationId", "status", "content"].some(key => typeof obj[key] !== "string") ||
      ["toolCalls", "approvalRequests", "errors"].some(key => !Array.isArray(obj[key]))) {
    throw new ProtocolError("Missing response contract fields; outcome may be unknown");
  }
  return obj;
}
function chatBody(prompt, { conversationId, maxSteps = 5 } = {}) {
  const body = {
    surface: "workspace_agent", prompt: text(prompt, "prompt", 5000),
    maxSteps: integer(maxSteps, "maxSteps", 1, 20), approvalMode: "risk_only",
  };
  if (conversationId !== undefined) body.conversationId = text(conversationId, "conversationId", 80);
  return body;
}
async function readJson(response) {
  if (!response.body) throw new ProtocolError("Missing response body");
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let raw = "", size = 0;
  try {
    for (;;) {
      let packet;
      try { packet = await reader.read(); } catch {
        throw new TransportError("Read failed; outcome unknown; no retry");
      }
      if (packet.done) break;
      size += packet.value.byteLength;
      if (size > MAX_JSON) throw new ProtocolError("Response exceeds SDK limit; outcome may be unknown");
      try { raw += decoder.decode(packet.value, { stream: true }); } catch {
        throw new ProtocolError("Invalid response encoding");
      }
    }
    try { raw += decoder.decode(); } catch { throw new ProtocolError("Invalid response encoding"); }
    return json(raw);
  } finally {
    try { await reader.cancel(); } catch { /* preserve the original error */ }
    reader.releaseLock();
  }
}
function publicEvent(lines) {
  if (!lines.length) return null;
  const value = json(lines.join("\n"));
  if (typeof value.type !== "string") throw new ProtocolError("Missing event type; outcome may be unknown");
  if (!PUBLIC_EVENTS.has(value.type)) return null;
  let data = object(value.data);
  if (value.type === "error") data = {};
  if (value.type === "done" && (typeof data.conversationId !== "string" || typeof data.status !== "string")) {
    throw new ProtocolError("Malformed terminal event; outcome may be unknown");
  }
  return { type: value.type, data };
}
async function* streamEvents(response) {
  if (response.headers.get("content-type")?.split(";", 1)[0].trim().toLowerCase() !== "text/event-stream") {
    try { await response.body?.cancel(); } catch {}
    throw new ProtocolError("Expected SSE response; outcome may be unknown");
  }
  if (!response.body) throw new ProtocolError("Missing SSE body");
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let buffer = "", lines = [], size = 0;
  try {
    for (;;) {
      let packet;
      try { packet = await reader.read(); } catch {
        throw new TransportError("Stream interrupted; outcome unknown; no retry");
      }
      if (packet.done) throw new ProtocolError("Stream ended before terminal event; outcome unknown; no retry");
      try { buffer += decoder.decode(packet.value, { stream: true }); } catch {
        throw new ProtocolError("Invalid SSE encoding; outcome may be unknown");
      }
      let end;
      while ((end = buffer.indexOf("\n")) !== -1) {
        const line = buffer.slice(0, end).replace(/\r$/, "");
        buffer = buffer.slice(end + 1);
        size += new TextEncoder().encode(line).byteLength + 1;
        if (size > MAX_EVENT) throw new ProtocolError("SSE frame exceeds SDK limit");
        if (!line) {
          const event = publicEvent(lines);
          lines = [];
          size = 0;
          if (event) {
            yield event;
            if (TERMINAL.has(event.type)) return;
          }
        } else if (line.startsWith("data:")) {
          lines.push(line.slice(5).replace(/^ /, ""));
        }
      }
      if (size + new TextEncoder().encode(buffer).byteLength > MAX_EVENT) {
        throw new ProtocolError("SSE frame exceeds SDK limit");
      }
    }
  } finally {
    try { await reader.cancel(); } catch {}
    reader.releaseLock();
  }
}

export class QianzhiClient {
  #origin;
  #token;
  #workspace;
  #timeout;
  get apiVersion() { return "v1"; }

  constructor({ baseUrl, accessToken, workspaceId, timeoutMs = 60000 }) {
    if (typeof window !== "undefined") throw new TypeError("The bearer-token SDK is server-side only");
    this.#origin = origin(baseUrl);
    this.#token = ascii(accessToken, "accessToken");
    this.#workspace = ascii(workspaceId, "workspaceId");
    this.#timeout = integer(timeoutMs, "timeoutMs", 1, 2147483647);
  }

  async #open(path, body, sse = false) {
    const headers = {
      Authorization: `Bearer ${this.#token}`, "X-Workspace-ID": this.#workspace,
      Accept: sse ? "text/event-stream" : "application/json",
    };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    let response;
    try {
      response = await fetch(this.#origin + "/api/v1/agents" + path, {
        method: body === undefined ? "GET" : "POST", headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        redirect: "manual", credentials: "omit", cache: "no-store",
        signal: AbortSignal.timeout(this.#timeout),
      });
    } catch {
      throw new TransportError("Connection failed; outcome unknown; no retry");
    }
    if (!response.ok) {
      try { await response.body?.cancel(); } catch {}
      throw new HttpError(response.status);
    }
    return response;
  }

  async #request(path, body) {
    return readJson(await this.#open(path, body));
  }

  async chat(prompt, options) {
    return validateResult((await this.#request("/chat", chatBody(prompt, options))).result);
  }
  async *streamChat(prompt, options) {
    yield* streamEvents(await this.#open("/chat/stream", chatBody(prompt, options), true));
  }
  async listEvents(conversationId, { after = 0, limit = 100 } = {}) {
    integer(after, "after", 0, MAX_CURSOR);
    const query = new URLSearchParams({
      conversationId: text(conversationId, "conversationId", 80),
      after: String(after), limit: String(integer(limit, "limit", 1, 500)),
    });
    const result = await this.#request("/events?" + query);
    if (!Array.isArray(result.events) || typeof result.hasMore !== "boolean" || !("nextCursor" in result)) {
      throw new ProtocolError("Malformed event page");
    }
    let previous = after;
    for (const item of result.events) {
      const id = object(item).id;
      if (!Number.isSafeInteger(id) || id <= previous) throw new ProtocolError("Non-monotonic event cursor");
      previous = id;
    }
    if ((result.events.length && result.nextCursor !== previous) ||
        (!result.events.length && (result.nextCursor !== null || result.hasMore))) {
      throw new ProtocolError("Inconsistent event cursor");
    }
    return result;
  }
  async runAgent(agentId, prompt, { conversationId } = {}) {
    if (typeof agentId !== "string" || !/^[A-Za-z0-9_-]{1,128}$/.test(agentId)) {
      throw new TypeError("Invalid registry agent id");
    }
    const body = { prompt: text(prompt, "prompt", 5000) };
    if (conversationId !== undefined) body.conversationId = text(conversationId, "conversationId", 80);
    const result = validateResult(await this.#request(`/registry/workspace-agents/${agentId}/run`, body));
    if (typeof result.agentId !== "string" || !Number.isSafeInteger(result.revision)) {
      throw new ProtocolError("Missing registry response identity; outcome may be unknown");
    }
    return result;
  }
}
