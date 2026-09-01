import assert from "node:assert/strict";
import test from "node:test";

process.env.NODE_ENV = "test";
const { commandArgs, currentUrl, hostnameAllowed, requiresNavigationGuard, validateRequest } = await import("./server.mjs");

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
