import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";

const temp = fs.mkdtempSync(path.join(os.tmpdir(), "qianzhi-rpa-worker-test-"));
process.env.NODE_ENV = "test";
process.env.RPA_WORKER_INTERNAL_TOKEN = "test-token";
process.env.RPA_WORKER_ALLOWED_CDP_HOSTS = "steel-browser,127.0.0.1";
process.env.RPA_WORKER_WORK_DIR = temp;
process.env.AGENT_BROWSER_BIN = process.execPath;
process.env.AGENT_BROWSER_BIN_ARGS = JSON.stringify([path.resolve("fake-agent-browser.mjs")]);
process.env.TEST_AGENT_BROWSER_STATE_DIR = temp;

const { server } = await import("./server.mjs");

function requestRun(base, runId, commands, timeoutMs = 3000) {
  return fetch(`${base}/v1/runs`, {
    method: "POST",
    headers: { authorization: "Bearer test-token", "content-type": "application/json" },
    body: JSON.stringify({
      runId,
      workspaceId: "workspace",
      userId: "user",
      browserSessionId: "steel-session",
      cdpUrl: "http://127.0.0.1:9223?apiKey=scoped-token",
      allowedDomains: ["example.com"],
      timeoutMs,
      commands,
    }),
  });
}

test("HTTP worker executes a scoped command sequence", async (context) => {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  context.after(async () => {
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(temp, { recursive: true, force: true });
  });
  const address = server.address();
  const base = `http://127.0.0.1:${address.port}`;
  const unauthorized = await fetch(`${base}/v1/runs`, { method: "POST", body: "{}" });
  assert.equal(unauthorized.status, 401);

  const response = await requestRun(base, "integration-run", [
    { action: "open", url: "https://example.com/" },
    { action: "snapshot" },
    { action: "close" },
  ]);
  assert.equal(response.status, 200);
  const result = await response.json();
  assert.equal(result.status, "succeeded");
  assert.deepEqual(result.steps.map((step) => step.action), ["open", "snapshot", "close"]);
  assert.equal(result.steps[1].stdout.includes("Example"), true);
  assert.equal(result.steps.some((step) => step.stdout.includes("scoped-token")), false);

  const cancelling = requestRun(base, "cancel-run", [
    { action: "open", url: "https://example.com/slow" },
    { action: "snapshot" },
  ], 15000);
  await new Promise((resolve) => setTimeout(resolve, 150));
  const cancelled = await fetch(`${base}/v1/runs/cancel-run/cancel`, {
    method: "POST",
    headers: { authorization: "Bearer test-token" },
  });
  assert.equal(cancelled.status, 200);
  assert.equal((await cancelled.json()).status, "cancelling");
  const cancelledResult = await (await cancelling).json();
  assert.equal(cancelledResult.status, "cancelled");
  assert.equal(cancelledResult.steps[0].signal.length > 0, true);

  const timedOut = await requestRun(base, "timeout-run", [
    { action: "open", url: "https://example.com/slow" },
  ], 5000);
  const timedOutResult = await timedOut.json();
  assert.equal(timedOutResult.status, "failed");
  assert.equal(timedOutResult.steps[0].timedOut, true);
  assert.equal(timedOutResult.steps[0].stderr, "command_timeout");
});

test("HTTP worker returns inline screenshot payloads and never fails the run on them", async (context) => {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  context.after(async () => {
    await new Promise((resolve) => server.close(resolve));
  });
  const address = server.address();
  const base = `http://127.0.0.1:${address.port}`;

  const response = await requestRun(base, "screenshot-run", [
    { action: "open", url: "https://example.com/" },
    { action: "screenshot" },
  ]);
  assert.equal(response.status, 200);
  const result = await response.json();
  assert.equal(result.status, "succeeded");
  assert.deepEqual(result.steps.map((step) => step.action), ["open", "screenshot"]);
  const shot = result.steps[1];
  assert.equal(shot.ok, true);
  assert.ok(shot.screenshotBase64.length > 0);
  const decoded = Buffer.from(shot.screenshotBase64, "base64");
  assert.deepEqual([...decoded.subarray(0, 4)], [0x89, 0x50, 0x4e, 0x47]);

  const screenshotsDir = path.join(temp, "screenshots");
  const leftovers = fs.existsSync(screenshotsDir) ? fs.readdirSync(screenshotsDir) : [];
  assert.equal(leftovers.length, 0);
});
