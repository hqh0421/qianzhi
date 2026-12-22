import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { QianzhiClient, HttpError, ProtocolError, TransportError } from "../src/index.js";

const fixture = JSON.parse(fs.readFileSync(new URL("../../contract/v1.json", import.meta.url), "utf8"));
function setup(t, responder) {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push({ url, options });
    return responder(url, options);
  });
  const client = new QianzhiClient(fixture.auth);
  return { client, calls };
}
const respond = value => () => Response.json(value);
const frames = values => values.map(v => "data: " + JSON.stringify(v) + "\r\n\r\n").join("");
function sse(values, split = false) {
  const bytes = new TextEncoder().encode(frames(values));
  // Split every UTF-8 byte on purpose, including multi-byte Chinese text.
  const stream = new ReadableStream({
    start(controller) {
      if (split) {
        for (const b of bytes) controller.enqueue(Uint8Array.of(b));
      } else controller.enqueue(bytes);
      controller.close();
    },
  });
  return new Response(stream, { headers: { "Content-Type": "text/event-stream; charset=utf-8" } });
}
function checkCall(calls, path, body) {
  assert.equal(calls.length, 1);
  const { url, options } = calls[0];
  assert.equal(new URL(url).pathname, path);
  assert.equal(options.method, body === undefined ? "GET" : "POST");
  assert.equal(options.headers.Authorization, "Bearer synthetic-token");
  assert.equal(options.headers["X-Workspace-ID"], "workspace-demo");
  assert.equal(options.headers["X-Idempotency-Key"], undefined);
  assert.equal(options.redirect, "manual");
  assert.equal(options.credentials, "omit");
  if (body !== undefined) assert.deepEqual(JSON.parse(options.body), body);
  else assert.equal(options.body, undefined);
  return new URL(url);
}
async function collect(iterator) {
  const result = [];
  for await (const item of iterator) result.push(item);
  return result;
}

test("chat contract", async t => {
  const c = fixture.chat;
  const { client, calls } = setup(t, respond(c.response));
  assert.deepEqual(await client.chat(c.prompt, c.options), c.response.result);
  checkCall(calls, c.path, c.body);
});
test("stream filters nonpublic frames and handles byte splitting", async t => {
  const c = fixture.chat, s = fixture.stream;
  const { client, calls } = setup(t, () => sse(s.frames, true));
  const result = await collect(client.streamChat(c.prompt, c.options));
  assert.deepEqual(result.map(e => e.type), s.expectedTypes);
  assert.equal(result.at(-1).data.status, "waiting_approval");
  assert.equal(result[1].data.text, c.response.result.content);
  checkCall(calls, s.path, c.body);
});
test("stream truncation is unknown", async t => {
  const { client, calls } = setup(t, () => sse([{type:"chunk",data:{text:"a"}}]));
  await assert.rejects(collect(client.streamChat("synthetic")), /unknown/);
  assert.equal(calls.length, 1);
});
test("SSE errors are terminal and sanitized", async t => {
  const { client } = setup(t, () => sse([{type:"error",data:{error:"secret diag"}}]));
  assert.deepEqual(await collect(client.streamChat("synthetic")), [{type:"error",data:{}}]);
});
test("event replay cursor and URL encoding", async t => {
  const e = fixture.events;
  const { client, calls } = setup(t, respond(e.response));
  assert.deepEqual(await client.listEvents(e.conversationId, {after:e.after,limit:e.limit}), e.response);
  const url = checkCall(calls, e.path);
  assert.deepEqual(Object.fromEntries(url.searchParams), {conversationId:e.conversationId,after:"10",limit:"2"});
});
test("nonmonotonic event cursor is rejected", async t => {
  const {client} = setup(t, respond({events:[{id:3},{id:3}],nextCursor:3,hasMore:false}));
  await assert.rejects(client.listEvents("demo"), ProtocolError);
});
test("explicit registry invocation only; no auto approval or snapshot", async t => {
  const r = fixture.registry;
  const {client,calls} = setup(t,respond(r.response));
  assert.deepEqual(await client.runAgent(r.agentId,r.body.prompt,{conversationId:r.body.conversationId}),r.response);
  checkCall(calls,r.path,r.body);
});
test("HTTP errors never echo server body or retry", async t => {
  const {client,calls}=setup(t,()=>new Response("secret diag",{status:403}));
  await assert.rejects(client.chat("secret prompt"), e=>e instanceof HttpError && e.status===403 && !e.message.includes("secret"));
  assert.equal(calls.length,1);
});
test("nonretryable HTTP 400 is reported without replay", async t => {
  const {client,calls}=setup(t,()=>Response.json({detail:{code:"chat_idempotency_unsupported",retryable:false}},{status:400}));
  await assert.rejects(client.chat("synthetic"),e=>e instanceof HttpError && e.status===400);
  assert.equal(calls.length,1);
});
test("transport error no retry", async t => {
  const {client,calls}=setup(t,()=>{throw new Error("secret diag")});
  await assert.rejects(client.chat("secret prompt"),e=>e instanceof TransportError && !e.message.includes("secret"));
  assert.equal(calls.length,1);
});
test("invalid inputs never call transport", async t => {
  const {client,calls}=setup(t,respond({}));
  await assert.rejects(client.chat(""));
  await assert.rejects(client.chat("demo",{maxSteps:21}));
  await assert.rejects(client.listEvents("demo",{after:2**53}));
  await assert.rejects(client.runAgent("../x","demo"));
  assert.equal(calls.length,0);
});
test("origins, redirect behavior and header input", async t => {
  for (const baseUrl of ["http://outside.invalid","https://a.invalid/private","https://user@a.invalid","https://a.invalid?","https://a.invalid#"])
    assert.throws(()=>new QianzhiClient({...fixture.auth,baseUrl}));
  assert.throws(()=>new QianzhiClient({...fixture.auth,accessToken:"demo\r\nX-Evil: yes"}));
  assert.doesNotThrow(()=>new QianzhiClient({...fixture.auth,baseUrl:"http://127.0.0.1:8765"}));
  const {client,calls}=setup(t,()=>new Response(null,{status:302,headers:{Location:"https://evil.invalid"}}));
  await assert.rejects(client.chat("synthetic"),e=>e instanceof HttpError && e.status===302);
  assert.equal(calls.length,1);
});
