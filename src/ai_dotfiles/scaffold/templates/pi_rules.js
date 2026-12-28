import { createHash } from "node:crypto";
import { existsSync, lstatSync, readFileSync, readlinkSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, isAbsolute, join, posix, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const lookup = "ai_dotfiles_rule";
const idOf = rule => rule.scope + ":" + rule.source;

// BEGIN registry validation
function validSelector(path) {
  return typeof path === "string" && path.trim() === path &&
    !/[\\:\x00-\x1f\x7f!#{}\[\]()]/.test(path) &&
    !(path.endsWith("/") && /[*?]/.test(path)) &&
    path.replace(/\/$/, "").split("/").every(part =>
      part && part !== "." && part !== ".." && (!part.includes("**") || part === "**"));
}

export function validateRegistry(registry, scope) {
  const hint = "Run ai-dotfiles reconcile" + (scope === "user" ? " -g" : "");
  if (registry?.version !== 2 || registry.scope !== scope ||
      !["user", "project"].includes(scope) || !Array.isArray(registry.rules)) {
    throw new Error(`Invalid ${scope} Pi rules registry. ${hint}`);
  }
  const sources = new Set();
  for (const rule of registry.rules) {
    if (rule?.scope !== scope || typeof rule.source !== "string" ||
        !rule.source.endsWith(".md") || /[\\\0]/.test(rule.source) ||
        rule.source.split("/").some(part => !part || part === "." || part === "..") ||
        sources.has(rule.source) || !Array.isArray(rule.paths) ||
        !rule.paths.every(validSelector) || typeof rule.description !== "string" ||
        typeof rule.always_on !== "boolean" || typeof rule.body !== "string" ||
        !rule.body.trim()) {
      throw new Error(`Invalid ${scope} Pi rule. ${hint}`);
    }
    sources.add(rule.source);
  }
  return registry.rules;
}
// END registry validation

// Check every existing component, including dangling links. A write can create
// a missing suffix, but an inaccessible ancestor cannot establish containment.
// Pi 1.6.1 utils/paths.js: normalizeWindowsShellPath
export function windowsPath(target) {
  if (target.includes("\\")) return target;
  const drive = target.match(/^\/(?:mnt\/|cygdrive\/)?([a-z])(?:\/(.*))?$/i);
  return drive ? drive[1].toUpperCase() + ":\\" + (drive[2] ?? "").replaceAll("/", "\\") : target;
}

// Pi 1.6.1 tools/path-utils.js: resolveReadPathAsync. Writes use the
// requested spelling even when a different Unicode variant exists.
function readPath(path) {
  const nfd = path.normalize("NFD");
  const curly = value => value.replaceAll("'", "’");
  return [path, path.replace(/ (AM|PM)\./gi, "\u202f$1."), nfd, curly(path), curly(nfd)]
    .find(existsSync);
}

function projectPath(cwd, input, reading) {
  if (typeof input !== "string" || !input) return;
  const root = realpathSync(cwd);
  // Match Pi's resolveToCwd before checking links.
  let target = input.replace(/[\u00a0\u2000-\u200a\u202f\u205f\u3000]/g, " ")
    .replace(/^@/, "");
  if (process.platform === "win32") target = windowsPath(target);
  if (target === "~" || target.startsWith("~/") ||
      (sep === "\\" && target.startsWith("~\\"))) {
    target = join(homedir(), target.slice(2));
  }
  if (target.startsWith("file://")) {
    try {
      target = fileURLToPath(target);
    } catch {
      return;
    }
  }
  const absolute = resolve(root, target);
  const actual = reading ? readPath(absolute) : absolute;
  if (!actual) return;
  const path = relative(root, actual);
  if (!path || isAbsolute(path) || path.split(sep)[0] === "..") return;
  return followLinks(root, path.split(sep), 0);
}

function followLinks(root, parts, depth) {
  if (depth > 40) return;
  let canonical = root;
  for (const [index, part] of parts.entries()) {
    if (!part || part === ".") continue;
    if (part === ".." && canonical === root) return;
    canonical = join(canonical, part);
    try {
      if (lstatSync(canonical).isSymbolicLink()) {
        // Preserve .. until preceding links have been followed by the filesystem.
        const target = readlinkSync(canonical);
        let base = dirname(canonical);
        let suffix = target;
        if (isAbsolute(target)) {
          const prefix = root.endsWith(sep) ? root : root + sep;
          if (target !== root && !target.startsWith(prefix)) return;
          base = root;
          suffix = target.slice(prefix.length);
        }
        const prefix = relative(root, base).split(sep);
        const tail = parts.slice(index + 1);
        const linked = followLinks(root,
          [...prefix, ...suffix.split(sep), ...tail], depth + 1);
        // Parent steps before this link are resolved. A later .. can still
        // change meaning when this link is followed, so never collapse it.
        if (!linked || tail.includes("..")) return linked;
        const alias = relative(root, join(canonical, ...tail));
        return [alias.split(sep).join("/"), ...linked];
      }
    } catch (error) {
      if (error.code === "ENOENT") continue;
      return;
    }
    try {
      canonical = realpathSync(canonical);
      const resolved = relative(root, canonical);
      if (isAbsolute(resolved) || resolved.split(sep)[0] === "..") return;
    } catch {
      return;
    }
  }
  return [relative(root, canonical).split(sep).join("/")];
}

function matches(path, selector) {
  if (/[*?]/.test(selector)) return posix.matchesGlob(path, selector);
  const literal = selector.replace(/\/$/, "");
  return path === literal || path.startsWith(literal + "/");
}

export function activateRules(
  pi, records, effectiveTools = () => pi.getActiveTools(), trustedRoot,
) {
  const selected = new Map();
  const delivered = new Set();
  const sections = new Map();
  let report;

  function reset() {
    selected.clear();
    delivered.clear();
    sections.clear();
  }
  pi.on("session_start", () => {
    reset();
    report = undefined;
  });
  let options;
  let forced;
  pi.on("before_agent_start", event => {
    reset();
    options = event.systemPromptOptions;
    forced = undefined;
  });
  // Pi 1.6.1 copies these options before each request and projects a forced
  // prompt after context_with_system. Move that projection into our handler.
  pi.on("agent_start", () => {
    // Automatic retries start another agent without before_agent_start.
    if (!options) return;
    forced = options.forceSystemPrompt;
    if (forced !== undefined) options.forceSystemPrompt = undefined;
    options = undefined;
  });
  pi.on("agent_settled", () => { forced = undefined; });
  pi.on("message_start", ({ message }) => {
    if (message.role === "user") reset();
  });

  function available(ctx) {
    return records.filter(rule => rule.scope === "user" ||
      (trustedRoot ? realpathSync(ctx.cwd) === trustedRoot : ctx.isProjectTrusted()));
  }

  function discoverable(ctx) {
    if (!effectiveTools().includes(lookup)) return [];
    return available(ctx).filter(rule =>
      !rule.paths.length && !rule.always_on && rule.description);
  }

  pi.registerTool({
    name: lookup,
    label: "Load rule",
    description: "Select a listed rule by exact scoped ID for the next request this turn.",
    parameters: {
      type: "object", properties: { id: { type: "string" } }, required: ["id"],
      additionalProperties: false,
    },
    async execute(_, { id }, signal, update, ctx) {
      if (!discoverable(ctx).some(rule => idOf(rule) === id)) {
        throw new Error("Unknown or unavailable rule ID");
      }
      selected.set(id, "description");
      return { content: [{ type: "text", text: "Selected " + id }], details: {} };
    },
  });

  function selectPath(event, ctx) {
    const paths = projectPath(ctx.cwd, event.input.path, event.toolName === "read");
    const pending = [];
    if (!paths) return pending;
    for (const rule of available(ctx)) {
      if (!rule.paths.some(pattern => paths.some(path => matches(path, pattern)))) continue;
      const id = idOf(rule);
      selected.set(id, "paths");
      if (!delivered.has(id)) pending.push(id);
    }
    return pending;
  }
  function builtin(name) {
    const source = pi.getAllTools().find(tool => tool.name === name)?.sourceInfo;
    return source?.source === "builtin" && source.path === "builtin:" + name;
  }

  pi.on("tool_result", (event, ctx) => {
    if (event.toolName === "read" && !event.isError && builtin("read")) selectPath(event, ctx);
  });
  pi.on("tool_call", (event, ctx) => {
    if (!["edit", "write"].includes(event.toolName) || !builtin(event.toolName)) return;
    const pending = selectPath(event, ctx);
    if (pending.length) {
      return { block: true, reason: "Retry after receiving rules " + pending.join(", ") };
    }
  });

  pi.on("context_with_system", ({ messages }, ctx) => {
    delivered.clear();
    sections.clear();
    let head = messages.find(message => message.role === "system");
    if (!head) {
      report = { active: [], bytes: 0 };
      return;
    }
    const history = messages.filter(message => forced === undefined
      ? message !== head : message.role !== "system");
    if (forced !== undefined) {
      // Mirror Pi's getCurrentTools and forced-prompt projection.
      const tools = new Map();
      for (const message of messages) {
        if (message.role !== "system") continue;
        for (const tool of message.toolsRemoved ?? []) tools.delete(tool.name);
        for (const tool of message.toolsAdded ?? []) tools.set(tool.name, tool);
      }
      head = {
        role: "system", content: forced, timestamp: head.timestamp ?? Date.now(),
        ...(tools.size ? { toolsAdded: [...tools.values()] } : {}),
      };
    }
    const index = discoverable(ctx);
    const active = [];
    let suffix = "";
    for (const rule of available(ctx)) {
      const id = idOf(rule);
      const reason = rule.paths.length ? selected.get(id)
        : rule.always_on ? "always_on"
        : rule.description ? index.includes(rule) && selected.get(id) : "ambient";
      if (!reason) continue;
      const section = `\n\nRule ${id}\n${rule.body}`;
      sections.set(id, section);
      suffix += section;
      active.push({ id, reason, bytes: Buffer.byteLength(section) });
    }
    if (index.length) {
      suffix += "\n\nAvailable via ai_dotfiles_rule:\n" +
        index.map(rule => idOf(rule) + " — " + rule.description).join("\n");
    }
    const prefix = head.content;
    const content = Array.isArray(prefix)
      ? suffix ? [...prefix, { type: "text", text: suffix }] : prefix
      : prefix + suffix;
    report = { active, bytes: Buffer.byteLength(suffix) };
    return { messages: [{ ...head, content }, ...history] };
  });
  // Pi has now run every context_with_system handler and serialized the
  // request. Unknown wire formats cannot establish first-write delivery.
  pi.on("before_provider_request", ({ payload }) => {
    delivered.clear();
    function inspect(content) {
      const blocks = Array.isArray(content) ? content : [content];
      for (const block of blocks) {
        const text = typeof block === "string" ? block : block?.text;
        if (typeof text !== "string") continue;
        for (const [id, section] of sections) {
          if (text.includes(section)) delivered.add(id);
        }
      }
    }
    inspect(payload?.system);
    inspect(payload?.instructions);
    inspect(payload?.config?.systemInstruction);
    for (const messages of [payload?.messages, payload?.input]) {
      if (!Array.isArray(messages)) continue;
      for (const message of messages) {
        if (["system", "developer"].includes(message?.role)) inspect(message.content);
      }
    }
  });
  pi.registerCommand("rules", {
    description: "Show active catalog rules in the latest model request",
    async handler(_, ctx) {
      if (!report) {
        ctx.ui.notify("No model request yet.");
        return;
      }
      const lines = report.active.map(({ id, reason, bytes }) =>
        `${id} (${reason}) — ${bytes} bytes`);
      if (!lines.length) lines.push("No active rules.");
      lines.push(`Total including discovery: ${report.bytes} UTF-8 bytes`);
      ctx.ui.notify(lines.join("\n"));
    },
  });
}

export default function (pi) {
  const root = fileURLToPath(new URL("../", import.meta.url));
  const path = join(root, "ai-dotfiles/rules.json");
  const owner = join(root, ".ai-dotfiles-ownership.json");
  if (!lstatSync(path).isFile() || !lstatSync(owner).isFile()) {
    throw new Error("Expected regular Pi rule data and ownership files");
  }
  const registry = readFileSync(path);
  const ownership = JSON.parse(readFileSync(owner, "utf8"));
  const hash = createHash("sha256").update(registry).digest("hex");
  if (ownership.version !== 1 || ownership.rules?.registry?.sha256 !== hash) {
    throw new Error("Invalid Pi rule registry. Run ai-dotfiles status to check ownership.");
  }
  const records = validateRegistry(JSON.parse(registry), ownership.scope ?? "project");
  const channel = "ai-dotfiles:rules";
  const claim = { records, taken: false };
  pi.events.emit(channel, claim);
  if (claim.taken) return;
  pi.events.on(channel, other => {
    other.taken = true;
    records.push(...other.records);
  });
  activateRules(pi, records);
}
