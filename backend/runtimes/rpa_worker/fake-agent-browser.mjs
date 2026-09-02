import fs from "node:fs";
import path from "node:path";

const args = process.argv.slice(2);
const sessionIndex = args.indexOf("--session");
const session = sessionIndex >= 0 ? args[sessionIndex + 1] : "default";
const commandNames = new Set(["open", "snapshot", "get", "click", "fill", "select", "scroll", "wait", "press", "screenshot", "close"]);
const commandIndex = args.findIndex((value) => commandNames.has(value));
const command = args[commandIndex];
const commandArgs = args.slice(commandIndex + 1);
const root = process.env.TEST_AGENT_BROWSER_STATE_DIR;
const statePath = path.join(root, `${session}.txt`);

if (command === "open") fs.writeFileSync(statePath, commandArgs[0], "utf8");
if (command === "screenshot") {
  const target = commandArgs[0];
  if (target) {
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, Buffer.concat([Buffer.from("89504e470d0a1a0a", "hex"), Buffer.from("fakepng", "utf8")]));
  }
}
if (command === "close") {
  fs.rmSync(statePath, { force: true });
  process.stdout.write(JSON.stringify({ success: true, data: { closed: true } }));
  process.exit(0);
}
const url = fs.existsSync(statePath) ? fs.readFileSync(statePath, "utf8") : "https://example.com/";
if (url.includes("/slow")) await new Promise((resolve) => setTimeout(resolve, 10000));
const data = command === "snapshot"
  ? { url, snapshot: '- heading "Example" [ref=e1]', refs: { e1: { role: "heading", name: "Example" } } }
  : { url };
process.stdout.write(JSON.stringify({ success: true, data }));
