import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";

process.env.NODE_ENV = "test";
const { commandArgs, currentUrl, hostnameAllowed, requiresNavigationGuard, snapshotBindingValid, validateRequest } = await import("./server.mjs");

const validPayload = {
  runId: "run-1",
  workspaceId: "workspace-1",
  userId: "user-1",
  browserSessionId: "steel-session-1",
  cdpUrl: "ws://steel-browser:9223/devtools/browser/session-token",
  allowedDomains: ["example.com"],
  commands: [{ action: "open", url: "https://example.com" }, { action: "snapshot" }],
};

test("accepts a scoped Steel CDP run", () => {
  const result = validateRequest(validPayload);
  assert.equal(result.cdpUrl, validPayload.cdpUrl);
  assert.deepEqual(commandArgs(result.commands[1]), ["snapshot", "-i", "-c"]);
});

test("rejects an untrusted CDP host", () => {
  assert.throws(
    () => validateRequest({ ...validPayload, cdpUrl: "wss://attacker.example/cdp" }),
    /cdp_not_allowed/,
  );
});

test("rejects arbitrary CLI actions", () => {
  assert.throws(() => commandArgs({ action: "eval", script: "process.exit()" }), /action_not_allowed/);
});

test("blocks navigation outside the task domain", () => {
  assert.throws(
    () => validateRequest({
      ...validPayload,
      commands: [{ action: "open", url: "https://evil.example" }],
    }),
    /navigation_domain_not_allowed/,
  );
  assert.equal(hostnameAllowed("sub.example.com", ["*.example.com"]), true);
  assert.equal(hostnameAllowed("example.com.evil.test", ["example.com"]), false);
});

test("extracts the current URL from agent-browser JSON", () => {
  assert.equal(currentUrl('{"success":true,"data":{"url":"https://example.com/path"}}'), "https://example.com/path");
});

test("only reconnects for actions that may navigate", () => {
  assert.equal(requiresNavigationGuard("open"), false);
  assert.equal(requiresNavigationGuard("snapshot"), false);
  assert.equal(requiresNavigationGuard("get_text"), false);
  assert.equal(requiresNavigationGuard("click"), true);
  assert.equal(requiresNavigationGuard("press"), true);
});

test("uses element conditions instead of fixed sleeps for deterministic waits", () => {
  assert.deepEqual(commandArgs({ action: "wait_for", selector: "#loaded" }), ["wait", "#loaded"]);
  assert.deepEqual(
    commandArgs({ action: "wait_for", selector: "body", expectedText: "用户分析" }),
    ["wait", "--text", "用户分析"],
  );
  assert.deepEqual(commandArgs({ action: "wait", ms: 250 }), ["wait", "250"]);
  assert.deepEqual(commandArgs({ action: "wait_load", state: "networkidle" }), ["wait", "--load", "networkidle"]);
});

test("binds element refs to the snapshot that exposed them", () => {
  assert.equal(snapshotBindingValid({ action: "click", selector: "@e12", snapshotId: "snap-1" }, "snap-1"), true);
  assert.equal(snapshotBindingValid({ action: "click", selector: "@e12", snapshotId: "snap-old" }, "snap-1"), false);
  assert.equal(snapshotBindingValid({ action: "click", selector: "button.save" }, "snap-1"), true);
});

test("only uploads files staged inside the isolated upload directory", () => {
  const workDir = fs.mkdtempSync(path.join(os.tmpdir(), "qianzhi-rpa-worker-"));
  const uploadDir = path.join(workDir, "uploads");
  fs.mkdirSync(uploadDir);
  const staged = path.join(uploadDir, "cover.png");
  fs.writeFileSync(staged, "fixture");
  assert.deepEqual(commandArgs({ action: "upload", selector: "input[type=file]", filePath: staged }, workDir), ["upload", "input[type=file]", staged]);
  assert.throws(() => commandArgs({ action: "upload", selector: "input", filePath: path.join(workDir, "outside.png") }, workDir), /upload_file_not_staged/);
  fs.rmSync(workDir, { recursive: true, force: true });
});

test("screenshots are staged inside the isolated work directory", () => {
  const workDir = fs.mkdtempSync(path.join(os.tmpdir(), "qianzhi-rpa-worker-"));
  const args = commandArgs({ action: "screenshot" }, workDir);
  assert.equal(args[0], "screenshot");
  assert.ok(args[1].startsWith(path.join(workDir, "screenshots")));
  assert.ok(args[1].endsWith(".png"));
  fs.rmSync(workDir, { recursive: true, force: true });
});
