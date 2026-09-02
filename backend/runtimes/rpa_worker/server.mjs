import http from "node:http";
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { lookup } from "node:dns/promises";
import { createHash } from "node:crypto";

const PORT = boundedInt(process.env.RPA_WORKER_PORT, 18310, 1024, 65535);
const INTERNAL_TOKEN = process.env.RPA_WORKER_INTERNAL_TOKEN || "change-me-rpa-worker";
const MAX_BODY_BYTES = boundedInt(process.env.RPA_WORKER_MAX_BODY_BYTES, 262144, 1024, 1048576);
const MAX_TIMEOUT_MS = boundedInt(process.env.RPA_WORKER_MAX_TIMEOUT_MS, 120000, 5000, 300000);
const MAX_CONCURRENT_RUNS = boundedInt(process.env.RPA_WORKER_MAX_CONCURRENT_RUNS, 2, 1, 16);
const MAX_SCREENSHOT_BYTES = boundedInt(process.env.RPA_WORKER_MAX_SCREENSHOT_BYTES, 4194304, 65536, 16777216);
const ALLOWED_CDP_HOSTS = new Set(
  (process.env.RPA_WORKER_ALLOWED_CDP_HOSTS || "steel-browser,127.0.0.1,localhost")
    .split(",")
    .map((value) => value.trim().toLowerCase())
    .filter(Boolean),
);
const RUN_ID = /^[A-Za-z0-9_-]{1,128}$/;
const REF = /^@e\d+$/;
const SAFE_SELECTOR = /^[^\r\n\0]{1,500}$/;
const active = new Map();
const runningRuns = new Set();
const cancelledRuns = new Set();
const sessionStates = new Map();

function boundedInt(value, fallback, minimum, maximum) {
  const parsed = Number.parseInt(String(value ?? ""), 10);
  return Number.isFinite(parsed) ? Math.max(minimum, Math.min(maximum, parsed)) : fallback;
}

function send(response, status, payload) {
  const body = JSON.stringify(payload);
  response.writeHead(status, { "content-type": "application/json; charset=utf-8" });
  response.end(body);
}

async function readJson(request) {
  const chunks = [];
  let size = 0;
  for await (const chunk of request) {
    size += chunk.length;
    if (size > MAX_BODY_BYTES) throw new Error("request_too_large");
    chunks.push(chunk);
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
}

function validateRequest(payload) {
  for (const field of ["runId", "workspaceId", "userId", "browserSessionId"]) {
    if (!RUN_ID.test(String(payload[field] || ""))) throw new Error(`invalid_${field}`);
  }
  const cdp = new URL(String(payload.cdpUrl || ""));
  if (!["http:", "https:", "ws:", "wss:"].includes(cdp.protocol) || !ALLOWED_CDP_HOSTS.has(cdp.hostname.toLowerCase())) {
    throw new Error("cdp_not_allowed");
  }
  if (!Array.isArray(payload.allowedDomains) || payload.allowedDomains.length === 0) {
    throw new Error("allowed_domains_required");
  }
  const domains = payload.allowedDomains.map((domain) => String(domain).trim().toLowerCase());
  if (domains.some((domain) => !/^(\*\.)?[a-z0-9.-]+$/.test(domain))) throw new Error("invalid_allowed_domain");
  if (!Array.isArray(payload.commands) || payload.commands.length < 1 || payload.commands.length > 20) {
    throw new Error("invalid_commands");
  }
  for (const command of payload.commands) {
    if (command?.action !== "open") continue;
    const target = new URL(String(command.url || ""));
    if (!hostnameAllowed(target.hostname, domains)) throw new Error("navigation_domain_not_allowed");
  }
  return { ...payload, cdpUrl: cdp.toString(), allowedDomains: domains };
}

async function resolveCdpUrl(cdpUrl) {
  const resolved = new URL(cdpUrl);
  const address = await lookup(resolved.hostname, { family: 4 });
  resolved.hostname = address.address;
  return resolved.toString();
}

function hostnameAllowed(hostname, domains) {
  const normalized = String(hostname || "").toLowerCase();
  return domains.some((domain) => (
    domain.startsWith("*.")
      ? normalized.endsWith(domain.slice(1)) && normalized !== domain.slice(2)
      : normalized === domain
  ));
}

function findHttpUrl(value) {
  if (typeof value === "string") return /^https?:\/\//i.test(value) ? value : "";
  if (Array.isArray(value)) {
    for (const item of value) {
      const found = findHttpUrl(item);
      if (found) return found;
    }
  } else if (value && typeof value === "object") {
    for (const [key, item] of Object.entries(value)) {
      if (key.toLowerCase().includes("url")) {
        const found = findHttpUrl(item);
        if (found) return found;
      }
    }
  }
  return "";
}

function currentUrl(stdout) {
  try {
    const found = findHttpUrl(JSON.parse(stdout));
    if (found) return found;
  } catch {}
  return stdout.match(/https?:\/\/[^\s"\\]+/i)?.[0] || "";
}

function requiresNavigationGuard(action) {
  // `open` returns the authoritative final URL in its own JSON result. Read-only
  // actions cannot navigate and must not reconnect to CDP just to re-discover a
  // tab: with multi-target Chromium that extra connection can select about:blank
  // and falsely fail an otherwise successful run.
  return action === "click" || action === "press";
}

function snapshotBindingValid(command, currentSnapshotId) {
  const target = String(command?.ref || command?.selector || "");
  return !REF.test(target) || Boolean(command.snapshotId && command.snapshotId === currentSnapshotId);
}

function commandArgs(command, workDir = process.env.RPA_WORKER_WORK_DIR || "/tmp/qianzhi-rpa") {
  const action = String(command?.action || "");
  const target = String(command.ref || command.selector || "");
  if (action === "open") {
    const target = new URL(String(command.url || ""));
    if (!["http:", "https:"].includes(target.protocol)) throw new Error("invalid_open_url");
    return ["open", target.toString()];
  }
  if (action === "snapshot") return ["snapshot", "-i", "-c"];
  if (action === "click" && (REF.test(target) || SAFE_SELECTOR.test(target))) return ["click", target];
  if (action === "fill" && (REF.test(target) || SAFE_SELECTOR.test(target)) && String(command.value || "").length <= 1000) {
    return ["fill", target, String(command.value || "")];
  }
  if (action === "upload" && (REF.test(target) || SAFE_SELECTOR.test(target))) {
    const uploadRoot = path.resolve(workDir, "uploads");
    const filePath = path.resolve(String(command.filePath || ""));
    if (!filePath.startsWith(`${uploadRoot}${path.sep}`) || !fs.existsSync(filePath) || !fs.statSync(filePath).isFile()) {
      throw new Error("upload_file_not_staged");
    }
    return ["upload", target, filePath];
  }
  if (action === "select" && (REF.test(target) || SAFE_SELECTOR.test(target)) && String(command.value || "").length <= 500) {
    return ["select", target, String(command.value || "")];
  }
  if (action === "get_text" && (REF.test(target) || SAFE_SELECTOR.test(target))) return ["get", "text", target];
  if (action === "scroll") {
    const distance = boundedInt(Math.abs(Number(command.distance || 300)), 300, 1, 5000);
    return ["scroll", Number(command.distance || 300) < 0 ? "up" : "down", String(distance)];
  }
  if (action === "press" && /^(Enter|Tab|Escape|ArrowUp|ArrowDown|PageUp|PageDown)$/.test(String(command.key || ""))) {
    return ["press", String(command.key)];
  }
  if (action === "wait") return ["wait", String(boundedInt(command.ms, 500, 0, 5000))];
  if (action === "wait_for" && String(command.expectedText || "")) {
    return ["wait", "--text", String(command.expectedText).slice(0, 500)];
  }
  if (action === "wait_for" && (REF.test(target) || SAFE_SELECTOR.test(target))) return ["wait", target];
  if (action === "wait_load" && ["load", "domcontentloaded", "networkidle"].includes(String(command.state || ""))) {
    return ["wait", "--load", String(command.state)];
  }
  if (action === "screenshot") {
    const screenshotsDir = path.resolve(workDir, "screenshots");
    fs.mkdirSync(screenshotsDir, { recursive: true, mode: 0o700 });
    const file = path.join(screenshotsDir, `shot-${Date.now()}-${Math.floor(Math.random() * 1e10)}.png`);
    return ["screenshot", file];
  }
  if (action === "close") return ["close"];
  throw new Error(`action_not_allowed:${action}`);
}

function runCommand(runId, baseArgs, args, timeoutMs) {
  return new Promise((resolve) => {
    const started = Date.now();
    let prefix = [];
    try { prefix = JSON.parse(process.env.AGENT_BROWSER_BIN_ARGS || "[]"); } catch {}
    if (!Array.isArray(prefix) || prefix.some((value) => typeof value !== "string")) prefix = [];
    const workDir = process.env.RPA_WORKER_WORK_DIR || "/tmp/qianzhi-rpa";
    fs.mkdirSync(workDir, { recursive: true, mode: 0o700 });
    const childEnv = {
      PATH: process.env.PATH,
      HOME: workDir,
      AGENT_BROWSER_CONTENT_BOUNDARIES: "1",
      AGENT_BROWSER_MAX_OUTPUT: "30000",
    };
    if (process.env.NODE_ENV === "test" && process.env.TEST_AGENT_BROWSER_STATE_DIR) {
      childEnv.TEST_AGENT_BROWSER_STATE_DIR = process.env.TEST_AGENT_BROWSER_STATE_DIR;
    }
    const child = spawn(process.env.AGENT_BROWSER_BIN || "/app/node_modules/.bin/agent-browser", [...prefix, ...baseArgs, ...args], {
      cwd: workDir,
      env: childEnv,
      stdio: ["ignore", "pipe", "pipe"],
    });
    active.set(runId, child);
    let stdout = "";
    let stderr = "";
    let timedOut = false;
    const append = (current, chunk) => (current + chunk.toString("utf8")).slice(-65536);
    child.stdout.on("data", (chunk) => { stdout = append(stdout, chunk); });
    child.stderr.on("data", (chunk) => { stderr = append(stderr, chunk); });
    const timer = setTimeout(() => {
      timedOut = true;
      child.kill("SIGKILL");
    }, timeoutMs);
    child.on("error", (error) => {
      clearTimeout(timer);
      active.delete(runId);
      resolve({ ok: false, exitCode: -1, durationMs: Date.now() - started, stdout, stderr: error.message });
    });
    child.on("close", (code, signal) => {
      clearTimeout(timer);
      active.delete(runId);
      resolve({
        ok: code === 0 && !timedOut,
        exitCode: code ?? -1,
        signal: signal || "",
        timedOut,
        durationMs: Date.now() - started,
        stdout,
        stderr: timedOut ? "command_timeout" : stderr,
      });
    });
  });
}

async function execute(payload) {
  runningRuns.add(payload.runId);
  const sessionIdentity = `${payload.workspaceId}\0${payload.userId}\0${payload.browserSessionId}`;
  const session = `qz-${createHash("sha256").update(sessionIdentity).digest("hex").slice(0, 32)}`;
  const state = sessionStates.get(session) || {
    navigationVersion: 0,
    snapshotSequence: 0,
    currentSnapshotId: "",
    currentUrl: "",
    completedIdempotencyKeys: new Set(),
  };
  sessionStates.set(session, state);
  const timeoutMs = boundedInt(payload.timeoutMs, 60000, 5000, MAX_TIMEOUT_MS);
  let runtimeCdpUrl;
  try {
    runtimeCdpUrl = await resolveCdpUrl(payload.cdpUrl);
  } catch (error) {
    runningRuns.delete(payload.runId);
    throw new Error(`cdp_resolution_failed:${error?.code || "unknown"}`);
  }
  const baseArgs = [
    "--session", session,
    "--cdp", runtimeCdpUrl,
    "--json",
  ];
  const steps = [];
  const recordSnapshot = (result) => {
    state.snapshotSequence += 1;
    state.currentSnapshotId = createHash("sha256")
      .update(`${session}\0${state.navigationVersion}\0${state.snapshotSequence}`)
      .digest("hex")
      .slice(0, 24);
    result.snapshotId = state.currentSnapshotId;
    result.navigationVersion = state.navigationVersion;
    return result;
  };
  try {
    for (let index = 0; index < payload.commands.length; index += 1) {
      if (cancelledRuns.has(payload.runId)) break;
      const command = payload.commands[index];
      const target = String(command.ref || command.selector || "");
      if (!snapshotBindingValid(command, state.currentSnapshotId)) {
        steps.push({
          sequence: index + 1,
          action: command.action,
          semanticAction: command.semanticAction || "",
          ok: false,
          failureCode: "stale_ref",
          snapshotId: state.currentSnapshotId,
          navigationVersion: state.navigationVersion,
          stderr: "stale_ref",
          stdout: "",
        });
        break;
      }
      const idempotencyKey = String(command.idempotencyKey || "");
      if (idempotencyKey && state.completedIdempotencyKeys.has(idempotencyKey)) {
        steps.push({
          sequence: index + 1,
          action: command.action,
          semanticAction: command.semanticAction || "",
          ok: true,
          deduplicated: true,
          idempotencyKey,
          snapshotId: state.currentSnapshotId,
          navigationVersion: state.navigationVersion,
          stdout: "idempotent_replay_skipped",
          stderr: "",
        });
        continue;
      }
      const args = commandArgs(command);
      const result = await runCommand(payload.runId, baseArgs, args, timeoutMs);
      result.stdout = result.stdout.replaceAll(payload.cdpUrl, "[REDACTED_CDP_URL]");
      result.stderr = result.stderr.replaceAll(payload.cdpUrl, "[REDACTED_CDP_URL]");
      result.stdout = result.stdout.replaceAll(runtimeCdpUrl, "[REDACTED_CDP_URL]");
      result.stderr = result.stderr.replaceAll(runtimeCdpUrl, "[REDACTED_CDP_URL]");
      const action = command.action;
      if (action === "screenshot") {
        // Observational aid for backend login detection: never fails the run.
        let screenshotBase64 = "";
        const filePath = args[1];
        if (result.ok && filePath) {
          try {
            const buffer = fs.readFileSync(filePath);
            if (buffer.byteLength <= MAX_SCREENSHOT_BYTES) screenshotBase64 = buffer.toString("base64");
          } catch {}
          try { fs.unlinkSync(filePath); } catch {}
        }
        steps.push({
          sequence: index + 1,
          action,
          semanticAction: command.semanticAction || "",
          ok: true,
          exitCode: result.exitCode,
          durationMs: result.durationMs,
          stdout: "",
          stderr: result.ok ? "" : String(result.stderr || "screenshot_failed").slice(0, 200),
          screenshotBase64,
        });
        continue;
      }
      if (result.ok && action === "open") {
        const openedUrl = currentUrl(result.stdout);
        state.navigationVersion += 1;
        state.currentUrl = openedUrl;
        state.currentSnapshotId = "";
      }
      if (result.ok && action === "snapshot") recordSnapshot(result);
      steps.push({ sequence: index + 1, action, semanticAction: command.semanticAction || "", ...result });
      if (!result.ok || cancelledRuns.has(payload.runId)) break;
      if (action === "close") continue;
      if (action === "open") {
        const openedUrl = currentUrl(result.stdout);
        if (!openedUrl || !hostnameAllowed(new URL(openedUrl).hostname, payload.allowedDomains)) {
          steps.push({
            sequence: index + 1,
            action: "navigation_guard",
            ok: false,
            exitCode: result.exitCode,
            durationMs: result.durationMs,
            stdout: "",
            stderr: openedUrl ? "navigation_domain_not_allowed" : "failed_to_verify_current_url",
          });
          break;
        }
        continue;
      }
      let pageUrl = state.currentUrl;
      if (requiresNavigationGuard(action)) {
        const guard = await runCommand(payload.runId, baseArgs, ["get", "url"], timeoutMs);
        pageUrl = currentUrl(guard.stdout);
        if (!guard.ok || !pageUrl || !hostnameAllowed(new URL(pageUrl).hostname, payload.allowedDomains)) {
          steps.push({
            sequence: index + 1,
            action: "navigation_guard",
            ok: false,
            exitCode: guard.exitCode,
            durationMs: guard.durationMs,
            stdout: "",
            stderr: !guard.ok ? "failed_to_verify_current_url" : "navigation_domain_not_allowed",
          });
          break;
        }
      }
      if (pageUrl && pageUrl !== state.currentUrl) state.navigationVersion += 1;
      if (["click", "fill", "select", "upload", "press", "wait_for"].includes(action)) {
        state.currentUrl = pageUrl || state.currentUrl;
        if (action !== "wait_for") state.navigationVersion += 1;
        const observation = recordSnapshot(await runCommand(payload.runId, baseArgs, ["snapshot", "-i", "-c"], timeoutMs));
        const expectedText = String(command.expectedText || "");
        const textEvidence = expectedText
          ? await runCommand(payload.runId, baseArgs, ["get", "text", "body"], timeoutMs)
          : { ok: true, stdout: "", stderr: "" };
        const postconditionPassed = observation.ok && textEvidence.ok && (!expectedText || textEvidence.stdout.includes(expectedText));
        const currentStep = steps[steps.length - 1];
        currentStep.snapshotId = observation.snapshotId;
        currentStep.navigationVersion = observation.navigationVersion;
        currentStep.postcondition = {
          passed: postconditionPassed,
          expectedText,
          evidence: (expectedText ? textEvidence.stdout : observation.stdout).slice(0, 30000),
        };
        if (!postconditionPassed) {
          currentStep.ok = false;
          currentStep.failureCode = "verification_failed";
          currentStep.stderr = expectedText ? "expected_text_not_found" : "post_action_snapshot_failed";
          break;
        }
      }
      if (idempotencyKey) state.completedIdempotencyKeys.add(idempotencyKey);
      if (requiresNavigationGuard(action) && (!pageUrl || !hostnameAllowed(new URL(pageUrl).hostname, payload.allowedDomains))) {
        steps.push({
          sequence: index + 1,
          action: "navigation_guard",
          ok: false,
          exitCode: guard.exitCode,
          durationMs: guard.durationMs,
          stdout: "",
          stderr: "navigation_domain_not_allowed",
        });
        break;
      }
    }
  } finally {
    runningRuns.delete(payload.runId);
  }
  if (cancelledRuns.delete(payload.runId)) return { runId: payload.runId, status: "cancelled", session, steps };
  const commandSteps = steps.filter((step) => step.action !== "navigation_guard");
  const succeeded = commandSteps.length === payload.commands.length && steps.every((step) => step.ok);
  return { runId: payload.runId, status: succeeded ? "succeeded" : "failed", session, steps };
}

const server = http.createServer(async (request, response) => {
  if (request.method === "GET" && request.url === "/health") return send(response, 200, { status: "ok" });
  if (request.headers.authorization !== `Bearer ${INTERNAL_TOKEN}`) return send(response, 401, { error: "unauthorized" });
  const cancelMatch = request.url?.match(/^\/v1\/runs\/([A-Za-z0-9_-]+)\/cancel$/);
  if (request.method === "POST" && cancelMatch) {
    const exists = runningRuns.has(cancelMatch[1]);
    if (exists) cancelledRuns.add(cancelMatch[1]);
    const child = active.get(cancelMatch[1]);
    if (child) child.kill("SIGKILL");
    return send(response, 200, { runId: cancelMatch[1], status: exists ? "cancelling" : "not_running" });
  }
  if (request.method !== "POST" || request.url !== "/v1/runs") return send(response, 404, { error: "not_found" });
  try {
    const payload = validateRequest(await readJson(request));
    if (runningRuns.has(payload.runId)) return send(response, 409, { error: "run_already_active" });
    if (runningRuns.size >= MAX_CONCURRENT_RUNS) return send(response, 429, { error: "worker_capacity_exhausted" });
    return send(response, 200, await execute(payload));
  } catch (error) {
    const code = error?.message === "request_too_large" ? 413 : 400;
    return send(response, code, { error: String(error?.message || error) });
  }
});

if (process.env.NODE_ENV !== "test") server.listen(PORT, "0.0.0.0");

export { commandArgs, currentUrl, hostnameAllowed, requiresNavigationGuard, resolveCdpUrl, snapshotBindingValid, validateRequest };
export { server };
