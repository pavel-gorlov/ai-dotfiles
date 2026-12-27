// Catalog Markdown stays in a data file, separate from executable extensions.
import { createHash } from "node:crypto";
import { lstatSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export default function (pi) {
  const path = fileURLToPath(new URL("../ai-dotfiles/rules.json", import.meta.url));
  const owner = fileURLToPath(new URL("../.ai-dotfiles-ownership.json", import.meta.url));
  if (!lstatSync(path).isFile() || !lstatSync(owner).isFile()) {
    throw new Error("Expected regular Pi rule data and ownership files");
  }
  const registry = readFileSync(path);
  const ownership = JSON.parse(readFileSync(owner, "utf8"));
  const { version, scope, prompt } = JSON.parse(registry);
  const hash = createHash("sha256").update(registry).digest("hex");
  if (version !== 1 || ownership.version !== 1 || typeof prompt !== "string" ||
      !["project", "user"].includes(scope) || (ownership.scope ?? "project") !== scope ||
      ownership.rules?.registry?.sha256 !== hash) {
    throw new Error("Invalid Pi rule registry. Run ai-dotfiles status to check ownership.");
  }
  pi.on("before_agent_start", (event, ctx) => {
    if (scope === "project" && !ctx.isProjectTrusted()) return;
    return { systemPrompt: event.systemPrompt + "\n\n" + prompt };
  });
}
