import { execFile, spawn } from "node:child_process";
import { promisify } from "node:util";
import { createHash } from "node:crypto";
import {
  lstatSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync,
} from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { createInterface } from "node:readline";
import { getAgentDir } from "@earendil-works/pi-coding-agent";

const toolName = "ai_dotfiles_agent";
const ruleName = "ai_dotfiles_rule";
const packagedEngineHash = "__RULE_ENGINE_SHA256__";

// INSERT registry validation

const builtins = ["read", "bash", "edit", "write", "grep", "find", "ls"];
const validName = /^[a-zA-Z0-9_][a-zA-Z0-9_-]*$/;

function regular(path) {
  if (!lstatSync(path).isFile()) throw new Error(`Expected regular file: ${path}`);
  return readFileSync(path);
}

function digest(data) {
  return createHash("sha256").update(data).digest("hex");
}

// Isolated children cannot replay the trusted session's PreToolUse bridge.
// Read only managed metadata, never import or execute a discovered extension.
function restrictBash(root) {
  let owner;
  try {
    owner = JSON.parse(regular(join(root, ".ai-dotfiles-ownership.json")));
  } catch (error) {
    return error.code !== "ENOENT";
  }
  if (!owner.hooks) return false;
  try {
    const bridge = regular(join(root, "extensions", "ai-dotfiles-hooks.js"));
    if (digest(bridge) !== owner.hooks.sha256) return true;
    const header = /\nconst handlers = (.+?);\n/s.exec(bridge.toString("utf8"));
    return !header || JSON.parse(header[1]).some(handler => handler.id === "tm-collision-check");
  } catch {
    return true;
  }
}

function readRole(root, scope, name) {
  const ownership = JSON.parse(regular(join(root, ".ai-dotfiles-ownership.json")));
  const registry = regular(join(root, "ai-dotfiles", "agents.json"));
  const extension = regular(join(root, "extensions", "ai-dotfiles-agents.js"));
  const registryHash = digest(registry);
  const extensionHash = digest(extension);
  if (ownership.version !== 1 || (ownership.scope ?? "project") !== scope ||
      ownership.agents?.registry?.sha256 !== registryHash ||
      ownership.agents?.extension?.sha256 !== extensionHash) {
    throw new Error(`Invalid Pi agent ownership in ${scope} scope`);
  }
  const data = JSON.parse(registry);
  if (data.version !== 1 || data.scope !== scope || !Object.hasOwn(data.roles, name)) {
    throw new Error(`Unknown Pi agent or registry version: ${scope}/${name}`);
  }
  const role = data.roles[name];
  if (role.name !== name || typeof role.prompt !== "string" || !role.prompt.trim() ||
      !Array.isArray(role.skills) || (role.tools !== null &&
        (!Array.isArray(role.tools) || role.tools.some(t => ![...builtins, toolName, ruleName].includes(t))))) {
    throw new Error(`Unsupported Pi agent: ${scope}/${name}`);
  }
  const sections = [role.prompt];
  for (const skill of role.skills) {
    const path = join(skill.root, "SKILL.md");
    const content = regular(path);
    if (realpathSync(skill.root) !== skill.root || digest(content) !== skill.sha256 ||
        content.toString("utf8").replace(/^\uFEFF/, "") !== skill.text) {
      throw new Error(`Changed Pi skill: ${path}`);
    }
    sections.push(`Skill ${skill.name}. Resolve relative paths against ${skill.root}:\n${skill.text}`);
  }
  return { role, extension, registryHash, extensionHash, ownership, prompt: sections.join("\n\n") };
}

function readRules(root, scope, ownership, parent) {
  const registryPath = join(root, "ai-dotfiles", "rules.json");
  const enginePath = join(root, "extensions", "ai-dotfiles-rules.js");
  if (!Object.hasOwn(ownership, "rules")) {
    if (parent?.rulesHash || lstatSync(registryPath, { throwIfNoEntry: false }) ||
        lstatSync(enginePath, { throwIfNoEntry: false })) {
      throw new Error("Missing Pi rules ownership or rules removed during delegation");
    }
    return {};
  }
  const registry = regular(registryPath);
  const engine = regular(enginePath);
  const rulesHash = digest(registry);
  const engineHash = digest(engine);
  if (ownership.rules?.registry?.sha256 !== rulesHash ||
      ownership.rules?.extension?.sha256 !== engineHash) {
    throw new Error(`Invalid Pi rules ownership in ${scope} scope`);
  }
  if (parent && (parent.rulesHash !== rulesHash || parent.engineHash !== engineHash)) {
    throw new Error("Pi rules changed during delegation");
  }
  if (engineHash !== packagedEngineHash) {
    throw new Error(`Unexpected Pi rule engine in ${scope} scope. Run ai-dotfiles reconcile` +
      (scope === "user" ? " -g" : ""));
  }
  const records = validateRegistry(JSON.parse(registry), scope);
  return { engine, records, rulesHash, engineHash };
}

function childArgs(model, tools, extension) {
  return [
    "--mode", "json", "--print", "--no-session", "--no-approve", "--no-mcp",
    "--no-extensions", "--no-context-files", "--no-skills", "--no-prompt-templates",
    "--no-themes", "--extension", extension, "--provider", model.provider, "--model", model.id,
    ...(tools.length ? ["--tools", tools.join(",")] : ["--no-tools"]),
  ];
}

function guardChild(pi, config) {
  // Check Pi's resolved selection before sending any request, including retries.
  pi.on("before_agent_start", (_, ctx) => {
    if (ctx.model?.provider !== config.provider || ctx.model?.id !== config.id ||
        pi.getActiveTools().some(tool => !config.tools.includes(tool))) {
      console.error("Pi agent model or tool fallback refused");
      process.exit(1);
    }
  });
  // Pi applies a before_agent_start prompt override after context assembly.
  // Set the isolated prefix here so the selector can extend it per request.
  pi.on("context_with_system", ({ messages }) => {
    const [head, ...history] = messages;
    if (head?.role !== "system") process.exit(1);
    return { messages: [{ ...head, sections: undefined, content: config.prompt }, ...history] };
  });
}

async function stopWindowsTree(child) {
  if (!child.pid || child.exitCode !== null || child.signalCode !== null) return;
  try {
    const executable = join(process.env.SystemRoot, "System32", "taskkill.exe");
    await promisify(execFile)(executable, ["/PID", String(child.pid), "/T", "/F"], {
      windowsHide: true, timeout: 5000,
    });
  } catch (error) {
    // The target may have exited while taskkill was starting.
    if (child.exitCode !== null || child.signalCode !== null) return;
    child.kill("SIGKILL");
    throw new Error(`Pi process tree cancellation failed: ${error.message}`);
  }
}

async function runChild(args, cwd, task, signal, config) {
  signal?.throwIfAborted();
  // Keep the coordinator and its workers in one cancellable process group.
  const group = process.platform !== "win32" && !process.env.AI_DOTFILES_PI_CHILD;
  const child = spawn(process.execPath, [process.argv[1], ...args], {
    cwd, detached: group, env: { ...process.env, AI_DOTFILES_PI_CHILD: config },
    stdio: ["pipe", "pipe", "pipe"],
  });
  let processError;
  const closed = new Promise(resolve => {
    child.once("error", error => { processError = error; });
    child.once("close", resolve);
  });
  let stderr = "";
  child.stderr.setEncoding("utf8").on("data", chunk => {
    stderr = (stderr + chunk).slice(-4096);
  });
  child.stdin.on("error", error => { stderr = error.message; });
  child.stdin.end(task);
  let timer, stopping;
  function terminate(signal) {
    if (!group || !child.pid) return child.kill(signal);
    try {
      process.kill(-child.pid, signal);
    } catch (error) {
      if (error.code !== "ESRCH") throw error;
    }
  }
  function cancel() {
    if (process.platform === "win32") {
      // Observe errors immediately while stdout is still draining.
      stopping = stopWindowsTree(child).catch(error => error);
      return;
    }
    terminate("SIGTERM");
    timer = setTimeout(() => terminate("SIGKILL"), 1500);
  }
  signal?.addEventListener("abort", cancel, { once: true });
  let answer;
  try {
    for await (const line of createInterface({ input: child.stdout })) {
      if (!line.trim()) continue;
      const event = JSON.parse(line);
      if (event.type === "message_end" && event.message.role === "assistant") {
        answer = event.message;
      }
    }
    const code = await closed;
    if (processError) throw processError;
    signal?.throwIfAborted();
    if (code !== 0 || !answer || ["error", "aborted", "toolUse"].includes(answer.stopReason)) {
      throw new Error(answer?.errorMessage || stderr || `Pi agent failed (exit ${code})`);
    }
    return answer.content.filter(part => part.type === "text").map(part => part.text).join("\n");
  } finally {
    signal?.removeEventListener("abort", cancel);
    if (process.platform === "win32") {
      const failure = await (stopping ?? stopWindowsTree(child).catch(error => error));
      await closed;
      if (failure) throw failure;
    } else {
      if (timer || (child.exitCode === null && child.signalCode === null)) terminate("SIGKILL");
      clearTimeout(timer);
      await closed;
    }
  }
}

async function dispatch(pi, { name, task, scope = "user" }, signal, ctx, parent, denyBash) {
  const depth = parent ? parent.depth + 1 : 1;
  const active = pi.getActiveTools();
  if (parent && (parent.depth !== 1 || parent.name !== "team-lead" ||
      !parent.tools.includes(toolName) || !active.includes(toolName) ||
      name === "team-lead" || parent.scope !== scope || parent.cwd !== ctx.cwd)) {
    throw new Error("Delegation requires a same-scope worker under team-lead");
  }
  if (!validName.test(name) || !task.trim() || task.length > 32768 ||
      !["user", "project"].includes(scope)) {
    throw new Error("Expected an installed name, task of 1–32768 characters and user/project scope");
  }
  // --no-approve keeps ambient project resources disabled in the coordinator.
  // Its private config grants only the registry the trusted caller selected.
  const cwd = realpathSync(ctx.cwd);
  if (scope === "project" && (parent ? parent.trustedRoot !== cwd : !ctx.isProjectTrusted())) {
    throw new Error("Project is not trusted");
  }
  const root = scope === "user" ? getAgentDir() : join(cwd, ".pi");
  if (scope === "project" && realpathSync(root) !== root) {
    throw new Error("Unexpected Pi project directory");
  }
  const { role, extension, registryHash, extensionHash, ownership, prompt } = readRole(root, scope, name);
  if (parent && (parent.registryHash !== registryHash || parent.extensionHash !== extensionHash)) {
    throw new Error("Pi registry or extension changed during delegation");
  }
  const { engine, records, rulesHash, engineHash } = readRules(root, scope, ownership, parent);
  if (!ctx.model) throw new Error("No active Pi model");
  const { provider, id } = ctx.model;
  if (parent && (parent.provider !== provider || parent.id !== id)) {
    throw new Error("Pi agent model changed during delegation");
  }
  const coordinator = depth === 1 && name === "team-lead";
  const tools = active.filter(tool =>
    !(denyBash && tool === "bash") &&
    (builtins.includes(tool) || (engine && tool === ruleName) || (coordinator && tool === toolName)) &&
    (!parent || parent.tools.includes(tool)) &&
    (role.tools === null || role.tools.includes(tool)));
  const base = parent ? dirname(process.env.AI_DOTFILES_PI_CHILD) : tmpdir();
  const dir = mkdtempSync(join(base, "ai-dotfiles-agent-"));
  try {
    const guard = join(dir, "guard.js");
    const config = join(dir, "config.json");
    writeFileSync(guard, extension);
    if (engine) writeFileSync(join(dir, "rules.mjs"), engine);
    writeFileSync(config, JSON.stringify({
      provider, id, tools, prompt, name, scope, depth, cwd: ctx.cwd,
      records, rulesHash, engineHash,
      ...(scope === "project" ? { trustedRoot: cwd } : {}),
      ...(coordinator ? { registryHash, extensionHash } : {}),
    }));
    const args = childArgs(ctx.model, tools, guard);
    const text = await runChild(args, ctx.cwd, task, signal, config);
    return { content: [{ type: "text", text }], details: { name, scope, provider, id, tools } };
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

export default function activate(pi) {
  const config = process.env.AI_DOTFILES_PI_CHILD;
  const parent = config ? JSON.parse(regular(config)) : null;
  if (config) {
    guardChild(pi, parent);
    // Pi can continue after a factory error. Refuse requests if the private
    // engine fails to load or register its handlers.
    if (parent.engineHash) {
      let ready = false;
      pi.on("before_agent_start", () => {
        if (!ready) process.exit(1);
      });
      const path = join(dirname(config), "rules.mjs");
      const engine = regular(path);
      if (parent.engineHash !== packagedEngineHash || digest(engine) !== parent.engineHash) {
        throw new Error("Changed private rule engine");
      }
      const { activateRules } = createRequire(config)(path);
      activateRules(pi, parent.records, () =>
        pi.getActiveTools().filter(tool => parent.tools.includes(tool)), parent.trustedRoot);
      ready = true;
    }
    if (parent.depth !== 1 || parent.name !== "team-lead" ||
        !parent.tools.includes(toolName)) return;
  }
  // Both discoveries share a session bus. Claim synchronously before registration.
  const channel = "ai-dotfiles:agent-registered";
  const claim = { taken: false };
  pi.events.emit(channel, claim);
  if (claim.taken) return;
  pi.events.on(channel, other => { other.taken = true; });
  // A loaded handler stays active until reload, even after package removal.
  let denyBash = false;
  function checkPolicy(ctx) {
    if (!parent && ctx.isProjectTrusted()) {
      denyBash ||= restrictBash(getAgentDir()) || restrictBash(join(ctx.cwd, ".pi"));
    }
    return denyBash;
  }
  if (!parent) pi.on("session_start", (_, ctx) => { checkPolicy(ctx); });
  pi.registerTool({
    name: toolName,
    label: "Pi catalog agent",
    description: parent
      ? `Run a worker in ${parent.scope} scope. Specify scope explicitly for project workers.`
      : "Run an installed agent by name. Defaults to user scope. Select project explicitly for trusted projects.",
    parameters: {
      type: "object", required: ["name", "task"], additionalProperties: false,
      properties: {
        name: { type: "string" }, task: { type: "string" },
        scope: { type: "string", enum: ["user", "project"] },
      },
    },
    execute: (_id, params, signal, _update, ctx) =>
      dispatch(pi, params, signal, ctx, parent, checkPolicy(ctx)),
  });
}
