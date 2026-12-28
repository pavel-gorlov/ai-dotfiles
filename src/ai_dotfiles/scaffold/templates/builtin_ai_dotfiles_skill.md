---
name: ai-dotfiles
description: Manage Claude Code, Codex, DeepSeek Harness and Pi configuration via ai-dotfiles — install, add or remove catalog packages, reconcile drift, migrate local content to Codex or DSH, and launch managed DSH.
when_to_use: Trigger when the user mentions "ai-dotfiles", "~/.ai-dotfiles/", "AI_DOTFILES_HOME", "ai-dotfiles.json", "global.json", "CODEX_HOME", "DSH_HOME" or "PI_CODING_AGENT_DIR"; manages skills, agents, rules or domains for Claude Code, Codex, DSH or Pi; installs Pi resources in a project or user profile ("enable Pi globally", "настрой Pi в проекте", "включи Pi глобально"); migrates project-local content; launches managed DSH; scaffolds elements; vendors external content (GitHub, paks, npx skills CLI, buildwithclaude, tonsofskills, mattpocock, printingpress); checks target health, provenance or drift; reconciles manifests with the filesystem.
---

# ai-dotfiles

Use this skill to manage Claude Code, Codex, DSH and Pi in both scopes, scaffold
skills/agents/rules, work with domains, or vendor external catalog sources via
the `ai-dotfiles` CLI. Absent manifest targets still mean Claude only.

Use the CLI for lifecycle changes so manifests and owned outputs stay in sync.
Use `install -g --enable-target pi` to select Pi for the user profile.
Edit catalog or local originals to change managed resources.

## Commands

### Setup

- `ai-dotfiles init [--target pi]` — create `ai-dotfiles.json` in the current project. `--target pi` sets `targets` to `["pi"]` for a new manifest. To enable Pi in an existing project, add it to the manifest's `targets` and run `install`. Include `"claude"` explicitly to keep an implicit Claude target alongside Pi.
- `ai-dotfiles init -g` — scaffold global storage at `~/.ai-dotfiles/` (override via `AI_DOTFILES_HOME`). Pre-existing files in `~/.claude/` (`CLAUDE.md`, `settings.json`, hooks, output-styles) are **adopted** — they replace the scaffold templates inside `global/` and are then symlinked back, so your previous config stays authoritative and no backup dir is created.
- `ai-dotfiles init -g --from <git-url>` — clone an existing storage repository. Conflicting local files under `~/.claude/` are moved to `~/.dotfiles-backup/` (the cloned content wins).
- `ai-dotfiles update` — refresh CLI-managed files inside an existing storage. Today: rewrites the built-in `ai-dotfiles` skill (`catalog/skills/ai-dotfiles/SKILL.md`) from the installed CLI's template. User-authored skills/agents/rules/manifests and `global/` content are never touched. Run after upgrading the CLI.
- `ai-dotfiles pull [--rebase]` — if the storage is a git repo, fetch and fast-forward from the configured remote. Refuses on a dirty worktree or on divergence; `--rebase` replays local commits on top of the remote tip. Prints a hint to run `install -g` afterwards so updated global content is re-linked.
- `ai-dotfiles completion install [--shell bash|zsh] [--print]` — install tab completion. Writes the Click-generated script to `~/.ai-dotfiles/completions/ai-dotfiles.<shell>` and patches `~/.bashrc` / `~/.zshrc` with a marker-guarded source block (idempotent — safe to re-run). Auto-detects the shell from `$SHELL`; `--print` emits the script to stdout without touching any files.
- `ai-dotfiles completion uninstall [--shell bash|zsh]` — remove the completion block from the rc file and delete the cached script.

After installing completion, arguments themselves tab-complete too:

- `add <TAB>` / `add -g <TAB>` — catalog specifiers, fresh-first (not yet installed), installed last; scope follows `-g`.
- `remove <TAB>` / `remove -g <TAB>` — only specifiers already in the manifest for that scope.
- `domain delete|list <TAB>` — existing domain names; `domain remove <name> <type> <TAB>` — elements of that type in that domain.
- `delete skill|agent|rule <TAB>` — existing standalone elements of the preceding type.
- `vendor remove <TAB>` — names with `.source` sidecars in the catalog.

### Packages

- `ai-dotfiles install` — refresh packages from `ai-dotfiles.json` for its selected targets (default Claude).
- `ai-dotfiles install -g` — refresh `global.json` packages for its selected targets.
- `ai-dotfiles install -g --enable-target pi [--strict-deps]` — select Pi globally and install its owned resources.
- `ai-dotfiles install -g --disable-target pi` — drop the global Pi selector and retire its owned resources.
- `ai-dotfiles install --prune [-g]` — clean proven owned stale target outputs after refresh. Claude stale storage symlinks, Codex owned renders and DSH inventory/resource retirement have target-specific ownership checks; foreign/user content and protected local/shared contributions survive.
- `ai-dotfiles install --strict-deps [-g]` — refuse to install if the manifest is missing any transitive dependencies. An ordinary install adds missing dependencies to the manifest by default. The Pi enable flag preserves the package list.
- `ai-dotfiles install --strict [-g]` — refuse source/adaptation errors before activation instead of installing the supported subset. `add`, `remove`, DSH migration and `reconcile` also accept `--strict`.
- `ai-dotfiles add <spec>...` — add specifiers to the **project** manifest and refresh its selected targets. Transitive deps declared via `domain.json` (or frontmatter `depends:`) are prepended in topological order.
- `ai-dotfiles add -g <spec>...` — add to the **global** manifest and refresh its selected targets immediately.
- `ai-dotfiles remove <spec>...` — remove from project manifest and unlink. Refuses if other manifest entries declare a dependency on the target; pass `--force` to break the dependency anyway, or remove the dependents in the same call.
- `ai-dotfiles remove -g <spec>...` — remove from global manifest and unlink.
- `ai-dotfiles list` / `list -g` — show installed packages (project / global). Each entry is colour-coded: **green** for direct installs, **yellow** for entries pulled in transitively (the parent specifiers are appended in parens, space-separated). The project block additionally tags entries that also live in `global.json` with a trailing `(g)` suffix; the global block omits the suffix because every line is global by definition.
- `ai-dotfiles list --available` — list everything present in the catalog. Same colour scheme; `(g)` is shown on every globally-installed entry.
- `ai-dotfiles status` — report target health/drift, settings and **LOCAL (non-catalog)** migration classifications. Unsupported workflows/commands and native gaps are reported with their source context.
- `ai-dotfiles status -g` — same for the global scope. When `codex` is in `global.json`'s `targets`, a `Codex target (global)` section reports every `$CODEX_HOME` artefact as OK / STALE / NOT INSTALLED — including symlinked skills (flagged when the source description outgrows Codex's 1024-char cap), the `AGENTS.md` instructions bridge, and `config.toml` drift.

With global `dsh`, `status -g` also reports `$DSH_HOME` owned outputs,
source/generator/resource/contribution drift and precise native limitations.
For Pi, `status` checks native project resources on disk and `status -g`
checks the user profile.
`install`, `add`, `remove` accept `--no-gitignore`; `remove [-g] --force`
retains its dependency override, not an ownership or native-readiness bypass.

### Migration and reconciliation

Migration is project-only; `--to` accepts `codex|dsh` and defaults to Codex.
Reconciliation supports Codex, DSH and Pi in both scopes.

- `ai-dotfiles migrate [--to codex] [--dry-run]` — migrate **LOCAL** (hand-authored, non-catalog) `.claude/` skills/agents/rules to Codex. A skill is a relative symlink `.agents/skills/<name>` → `../../.claude/skills/<name>` when its raw `SKILL.md` is within Codex's 1024-char `description` cap and the name is valid hyphen-case (auto-fresh, no drift); otherwise it is rendered with the first-sentence trim. Agents render to `.codex/agents/<name>.toml`; rules dispatch like catalog rules (synthetic `rule-<name>` skill or `AGENTS.md` block). `CLAUDE.md` stays the canonical instruction file — migrate points Codex at it via `project_doc_fallback_filenames` in `.codex/config.toml` (no rendered copy, no symlink). User-authored `.mcp.json` servers (not domain-owned) are copied to `[mcp_servers]`. Provenance is recorded in `.codex/.ai-dotfiles-local.json` so `install --prune` keeps migrated artefacts. `--dry-run` plans and classifies (MECHANICAL / REFACTOR) and lists Claude-only surfaces, writing nothing.
- `ai-dotfiles migrate --to dsh [--dry-run] [--strict]` — classify local skills/agents/rules, compatible on-demand commands, raw settings/hooks and user MCP as MECHANICAL / REFACTOR / MANUAL. Preserves whole skills and originals, excludes catalog links/copies, and records `.dsh/ai-dotfiles/local.json`. Unsupported contributions are reported and skipped by default; `--strict` refuses them. Source-custody and uncertain original-ownership failures remain fatal. No `-g` migration.
- `ai-dotfiles reconcile [--check] [--strict]` — refresh Codex/DSH catalog and local-origin resources and Pi catalog resources, including owned retirement. `--check` writes nothing and exits nonzero on drift. `--strict` makes isolated source/adaptation errors fatal for Codex and DSH. Pi refuses invalid sources and ownership conflicts.
- `ai-dotfiles reconcile -g [--check] [--strict]` — refresh global Codex, DSH and Pi resources. Codex includes its instructions bridge and skill symlink/render cap transition. DSH scans explicit owned roots/blocks. Pi uses the configured user profile and retires owned resources after deselection.

> `migrate` works whether or not `codex` is in `targets` (it is a project-local action); `reconcile` refreshes catalog artefacts only when `codex` is in `targets`, and always refreshes migrate-origin local artefacts.

DSH catalog lifecycle/launch preserves registered locals without adopting newly
unregistered files; migration/full reconciliation handles discovery. Dry-run and
check change no source, registry, activation or profile bytes. After DSH output
updates, restart the managed process. See the DSH contract below.

### Elements

- `ai-dotfiles create skill|agent|rule <name>` — scaffold an element in the catalog.
- `ai-dotfiles delete skill|agent|rule <name>` — remove an element from the catalog.
- `ai-dotfiles domain create|delete|list <name>` — manage domains (a folder under `catalog/`).
- `ai-dotfiles domain add|remove <domain> <type> <name>` — manage domain members and refresh selected targets where the domain is installed globally or in the current project. Removal proves owned retirement before deleting the original and restores it on refusal. Other projects refresh on their next install; running DSH needs restart.

> Need an opinionated bundle? Create a meta-domain with `depends: [...]` in `domain.json` and `add @your-bundle` — see `### Dependencies between elements` below. The legacy `stack` command is gone.

### Vendors

Vendors import external skills/agents/rules into `catalog/` and write a `.source` sidecar (origin, fetch date, license). After install, the CLI prints the `ai-dotfiles add` line to wire the item into a manifest.

Meta commands (vendor-agnostic):

- `ai-dotfiles vendor list` — registered vendors and whether their host deps (git, npx, paks, ...) are on `PATH`; shows install URL for any missing dep (useful before running `deps install`).
- `ai-dotfiles vendor installed` — every catalog entry that came from a vendor (reads `.source`).
- `ai-dotfiles vendor search <query> [-v NAME ...] [--limit N]` — one shot across every vendor whose deps are installed; results grouped by vendor.
- `ai-dotfiles vendor remove <name> [--kind skill|agent|rule] [-y]` — delete a vendored entry.

Per-vendor subcommands follow the same shape — `install / list / search / deps check / refresh` (only the vendors that support caching expose `refresh`):

| Vendor | Source format | Extra | Host dep |
|--------|---------------|-------|----------|
| `github`          | repo URL or `/tree/<branch>/<subpath>` URL | — (no `search`) | `git` |
| `skills_sh`       | `<org>/<repo>` (npm `skills` CLI source) | `search`, `--select a,b` on install | `npx` (Node.js) |
| `paks`            | `<skill-name>` (one source = one skill) | `search` | `paks` binary (`brew tap stakpak/stakpak && brew install paks`) |
| `buildwithclaude` | `<skill-name>` from cached catalog | `search`, `refresh` (24h TTL) | `git` |
| `tonsofskills`    | `<skill-name>` from cached catalog | `search`, `refresh` (24h TTL, slow first fetch — 20k files) | `git` |
| `mattpocock`      | `<skill-name>` from cached catalog (mattpocock/skills) | `search`, `refresh` (24h TTL) | `git` |
| `printingpress`   | `<skill-name>` from cached catalog (mvanhorn/printing-press-library) | `search`, `refresh` (24h TTL) | `git` |

All `install` commands accept `-f/--force` (overwrite existing catalog entry). `skills_sh` additionally accepts `--select a,b,c` to install a subset.

#### Typical per-vendor flow

```bash
# GitHub (direct subtree clone)
ai-dotfiles vendor github install \
  https://github.com/anthropics/skills/tree/main/skills/pdf
ai-dotfiles add skill:pdf

# skills.sh (npm-backed marketplace)
ai-dotfiles vendor skills_sh deps check
ai-dotfiles vendor skills_sh search react
ai-dotfiles vendor skills_sh install vercel-labs/agent-skills --select deploy-to-vercel
ai-dotfiles add skill:deploy-to-vercel

# paks (stakpak registry, one-skill-per-source)
ai-dotfiles vendor paks deps check
ai-dotfiles vendor paks search kubernetes
ai-dotfiles vendor paks install kubernetes-deploy
ai-dotfiles add skill:kubernetes-deploy

# buildwithclaude (cached marketplace)
ai-dotfiles vendor buildwithclaude refresh          # prime cache (once)
ai-dotfiles vendor buildwithclaude search typescript
ai-dotfiles vendor buildwithclaude install mcp-builder
ai-dotfiles add skill:mcp-builder

# tonsofskills (cached marketplace; first refresh is slow)
ai-dotfiles vendor tonsofskills refresh
ai-dotfiles vendor tonsofskills search kubernetes
ai-dotfiles vendor tonsofskills install generating-database-seed-data
ai-dotfiles add skill:generating-database-seed-data

# mattpocock (cached marketplace; Matt Pocock's personal .claude/skills)
ai-dotfiles vendor mattpocock refresh
ai-dotfiles vendor mattpocock search tdd
ai-dotfiles vendor mattpocock install tdd
ai-dotfiles add skill:tdd

# printingpress (cached marketplace; printingpress.dev / mvanhorn library)
# Each skill bootstraps its own prebuilt CLI binary via npx on first use
# (Go install is the fallback if Node is unavailable). Vendor itself only
# needs `git`.
ai-dotfiles vendor printingpress refresh
ai-dotfiles vendor printingpress search openalex
ai-dotfiles vendor printingpress install pp-openalex
ai-dotfiles add skill:pp-openalex
```

Cache path for `refresh`-capable vendors: `~/.ai-dotfiles/.vendor-cache/`. `search` / `install` auto-refresh when the cache is older than 24h; pass `--force` to skip the TTL check.

`vendor <name> install` only fetches into `catalog/`. Use `ai-dotfiles add [-g]
<spec>` to activate the selected manifest targets; `install [-g]` refreshes an
existing manifest. DSH runtime activation additionally needs managed launch.
Vendor/update/pull never auto-install across all consuming projects.

### Specifier syntax

Specifiers are the strings that appear in `packages` arrays:

- `@domain` → `catalog/<domain>/` (whole domain directory).
- `skill:name` → `catalog/skills/<name>/` (directory with `SKILL.md`).
- `agent:name` → `catalog/agents/<name>.md`.
- `rule:name` → `catalog/rules/<name>.md`.

### `targets` — multi-target manifests

The `targets` array in `ai-dotfiles.json` or `global.json` selects the CLIs
for that manifest.

```json
{ "packages": ["@gitflow"], "targets": ["claude", "codex", "dsh", "pi"] }
```

| Value | Meaning |
|-------|---------|
| `"claude"` | Claude Code — the default; installs into `<project>/.claude/` as before |
| `"codex"` | OpenAI Codex CLI — installs into `<project>/.agents/skills/` and `<project>/.codex/agents/` |
| `"dsh"` | DeepSeek Harness — native `.dsh/skills/`, owned `.dsh/ai-dotfiles/` composition and shared/literal instructions |
| `"pi"` | Pi — native `skills/`, `extensions/` and `mcp.json` under project `.pi/` or the Pi user profile |

Absent `targets` field → `["claude"]`. Every existing manifest keeps working unchanged.

Codex catalog skill/agent source errors are isolated per artefact during
project/global `install`, `add` and `reconcile`: healthy siblings continue,
failed sources are `SKIPPED ERROR`, and the result is `PARTIAL`. A failed refresh
preserves a previously owned, still-requested artefact, including with `--prune`.
Repair the original and rerun the command. `--strict` refuses source errors
before target writes; `reconcile --check --strict` is the read-only CI gate.
Foreign destinations and write failures remain fatal. Each target validates its
own supported format; Claude does not use DSH's syntax validator.

### Pi global target

With global storage initialized and Pi installed, enable the target for the
packages already selected in `global.json`. This workflow was verified with
Pi 1.6.1.

```bash
ai-dotfiles install -g --enable-target pi
ai-dotfiles status -g
ai-dotfiles reconcile -g --check
```

With `cc-review` selected globally and GitHub CLI authenticated, run `pi`
from a checkout of the GitHub repository you want to review. Enter
`/skill:cc-review 123` in Pi. The numeric argument refers to PR #123 in that
repository. If the catalog contains the skill and you still need to select
it, run `ai-dotfiles add -g skill:cc-review`.

The enable and disable flags require `-g` and are mutually exclusive.
Enable adds `"pi"` once and retains Claude when `targets` was implicit.
It resolves dependencies for Pi while preserving the package list.
Add `--strict-deps` to refuse missing manifest dependencies before writing.
An ordinary `ai-dotfiles install -g` refreshes all selected targets and
records missing dependencies by default. Use `add -g` and `remove -g` to
change the package selection, and `reconcile -g` to repair drift. Changes to
members of installed domains also refresh the affected scopes.

The profile is `$PI_CODING_AGENT_DIR` when set, otherwise `~/.pi/agent`.
Use the same profile when installing and starting Pi.

| Profile path | What ai-dotfiles manages |
|--------------|--------------------------|
| `skills/<name>/` | Symlinks to complete catalog skill bundles |
| `extensions/ai-dotfiles-agents.js` and `ai-dotfiles/agents.json` | Agent tool and user role registry |
| `extensions/ai-dotfiles-hooks.js` | The bridge for supported `@gitflow` and `@taskmanager` hooks |
| `mcp.json` | Selected domains' stdio and Streamable HTTP server entries |
| `.ai-dotfiles-ownership.json` | The inventory used to refresh and retire these resources |

Run `ai-dotfiles install -g --disable-target pi` to remove the selector and
retire the owned entries in this profile. It also cleans up owned leftovers
if the selector is already absent. User resources and project resources are
preserved. Keep the profile separate from project `.pi/` directories.
If a late Pi write fails after another target committed the package
selection, correct the reported problem and rerun `ai-dotfiles install -g`.
If a domain member change fails after an earlier scope was refreshed, the
CLI restores the catalog source state and prints the repair commands for the
affected scopes.

Pi discovers the global skills and MCP without project trust. For skills,
Pi loads one copy when both scopes link to the same bundle. For equal names
pointing to different bundles, the trusted project skill wins and Pi reports
a collision. If a skill command or extension is missing after the disk
checks pass, check Pi's resource filters and `enableSkillCommands` setting.
[Pi profile paths](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/docs/configuration.md#agent-directory),
[skill discovery](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/src/core/skills.ts#L180-L245),
[resource settings](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/docs/settings.md#resources)

The managed hooks in both scopes run only in trusted project sessions.
When both current bridges load, an overlapping handler runs once per event,
with the project bridge taking precedence. If a filter excludes the current
project bridge, the global bridge runs the handler. For a v1 project bridge
verified against its generated code and ownership digest, the global bridge
defers its matching IDs even when Pi filters out that project extension.
Run project `ai-dotfiles install` to refresh an owned v1 bridge. Foreign or
modified project extensions follow Pi's native loading independently.
[Pi project trust](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/docs/security.md#understand-project-trust)

Global stdio servers use their catalog domain as the default working
directory. A relative `cwd` resolves inside that domain, and an explicit
absolute `cwd` selects that directory. A trusted project's full MCP entry
with the same name replaces the profile entry. An override-only entry
inherits the profile server and can
change settings such as `enabled`. If different names normalize to the same
namespace, Pi keeps the global entry and reports the conflict. With MCP
enabled, run `pi mcp list --json` to check the expected server's `scope`,
connection `state` and any reported `errors`.
[Pi MCP configuration](https://raw.githubusercontent.com/earendil-works/pi/v1.6.1/packages/coding-agent/docs/mcp.md)

### Pi catalog rules

Use `ai-dotfiles add rule:engineering-principles` to select one rule or
`ai-dotfiles add @gitflow` to include the domain's `rules/*.md`. Add `-g`
for the user profile. After upgrading, run `ai-dotfiles reconcile -g` for the
profile and `ai-dotfiles reconcile` in each Pi project. Start a fresh Pi session
with extensions enabled.

The extension reads `ai-dotfiles/rules.json` from the user profile and trusted
project. It adds each active rule body once per model request, preserving
`AGENTS.md` and `APPEND_SYSTEM.md`. Pi checks YAML frontmatter in this order.

1. Nonempty `paths` takes priority. Use project-relative files, directories
   or POSIX globs such as `paths: ['**/.env*', '**/*.sops.yaml']`. A successful
   matching `read` activates the rule for the next request. Pi blocks a matching
   `edit` or `write` until the rule extension sees each required section in
   the outgoing system instructions, then allows a retry.
2. Set `always_on: true` to include a baseline even when it has a description.
3. With only a `description`, Pi lists the scoped ID and description when
   `ai_dotfiles_rule` is enabled. The model can call it with
   `{"id":"user:rules/engineering-principles.md"}` to load the body on the
   next request. With `--no-tools` or an allowlist that omits this tool,
   Pi skips both the listing and lookup.
4. Plain Markdown and other rules without these selectors are always active.

Path and lookup selections last through the current user turn. Only built-in
file tools trigger path matching. Shell commands, prose and paths outside
the project bypass it. Rules guide the model and grant no permissions.

Load `ai-dotfiles-rules.js` **last among extensions that rewrite system
instructions**. Pi 1.6.1 runs `before_provider_request` handlers in load
order. The extension verifies each rule at its own handler. If a later handler
removes the rule, the model can miss it while the retry still goes through.
If the payload format is unrecognized, the matching write stays blocked.

Each isolated `ai_dotfiles_agent` child selects rules in its own scope.
For lookup, include `ai_dotfiles_rule` in the role and every caller's grants.

Run `/rules` to inspect the last request in this session without calling the
model. It lists active scoped sources, reasons and UTF-8 bytes per section,
including headers. The total includes the discovery list at context assembly,
before provider rewrites. Pending selections appear after the next request.
The snapshot starts empty, resets on session switch or reload and excludes
child requests. Disabling extensions with `--no-extensions` disables managed
rules and the command. Remove a rule or domain with `ai-dotfiles remove`
and restart Pi to drop its instructions.

### Calling catalog agents in Pi

For Pi 1.6.1, select roles directly or install a domain that contains them.
This example assumes standalone catalog entries with the names below and
`orchestrate` listed in the `skills` of `team-lead`. Select every declared
skill in the same scope as its agent.

```bash
# With the global Pi target enabled
ai-dotfiles add -g skill:orchestrate agent:team-lead agent:git-workflow-assistant
ai-dotfiles reconcile -g --check

# In a Pi project with the same roles
ai-dotfiles add skill:orchestrate agent:team-lead agent:git-workflow-assistant
ai-dotfiles reconcile --check
```

Start a fresh Pi session with extensions enabled and an active model.
Ask Pi to call the `ai_dotfiles_agent` tool with one of these argument objects.
Omitting `scope` selects the user profile. Review and trust the project before
selecting `project` explicitly from its root.

```json
{"name":"git-workflow-assistant","task":"Summarize the staged changes."}
```

```json
{"name":"team-lead","scope":"project","task":"Ask git-workflow-assistant in project scope to summarize the staged changes. Return its findings."}
```

Each child inherits the working directory and active provider/model. Pi
loads the role prompt and the full declared skills with their bundle paths.
It omits parent history, ambient instructions, MCP and unrelated extensions.
Children share the filesystem. Only a directly called `team-lead` can invoke
a same-scope worker. Each project call must include `"scope":"project"`.
The worker returns its answer to the lead, which replies to the caller.
Keep each task brief within 32,768 characters.

Pi accepts named roles with a description and a nonempty prompt.
`model` may be `inherit`, `opus`, `sonnet` or `haiku`. All inherit the active
model. Tool lists narrow the caller's grants to `read`, `bash`, `edit`,
`write`, `grep`, `find`, `ls` and `ai_dotfiles_rule`. Include `ai_dotfiles_agent` in the
lead's list and the parent allowlist for delegation. Unsupported fields,
unsupported tools, duplicate role names and missing skills block installation.

When the managed Taskmanager `tm-collision-check` hook is active in the user
profile or project of a trusted session, Pi withholds Bash from all delegated
agents, including their descendants. Isolated children cannot run the parent's
check. After removing the hook, run `/reload` in Pi to refresh tool access.

If the tool is missing, check extension discovery and `--tools`. For a changed
skill or missing registry, run `ai-dotfiles status` and `ai-dotfiles reconcile`
(add `-g` for the user profile). Inspect ownership conflicts before replacing
any files. Remove both standalone roles with
`ai-dotfiles remove agent:team-lead agent:git-workflow-assistant` or add
`-g` for global removal. For domain roles remove the enclosing domain.
Removing the last role retires the managed registry and extension in that scope.

### Pi project target

With Pi installed and `@gitflow` available in storage, run this from a new
project root. The integration was tested with Pi 1.6.1.

```bash
ai-dotfiles init --target pi
ai-dotfiles add @gitflow
ai-dotfiles install
ai-dotfiles status
ai-dotfiles reconcile --check --strict
```

`@gitflow` includes the `commit` skill. The project target symlinks whole
bundles into `.pi/skills/<name>/` with their scripts and references. It generates
`.pi/extensions/ai-dotfiles-hooks.js` for the supported `@gitflow` and
`@taskmanager` hooks and adds stdio or Streamable HTTP server entries from
installed domains to `.pi/mcp.json`. Project agents use
`.pi/extensions/ai-dotfiles-agents.js` and `.pi/ai-dotfiles/agents.json`.

`.pi/.ai-dotfiles-ownership.json` tracks agents, links, the bridge and server
entries. The CLI refuses collisions and replaced managed resources. Edit
catalog sources, then reinstall or reconcile. Use `ai-dotfiles remove @gitflow`
to retire that package's owned outputs. To disable Pi for a project, remove
`"pi"` from `targets` and run `ai-dotfiles reconcile`. Unrelated user-owned
resources are preserved.
The managed `.gitignore` block covers owned Pi links, generated hooks, agents and rules, the
ownership file and fully generated MCP configuration. User-authored skills
and shared MCP files remain visible to Git.

Claude settings, permission policies and arbitrary hooks are outside the adapter's scope. The bridge
runs the selected catalog scripts on model tool events in a trusted session.
It can remind the model to hand off a Gitflow mutation to Codex or DSH, block
a Taskmanager collision, add PR review context or mirror eligible task edits.
For managed `tm` and `pr-loop`, make
the storage `bin/` directory available on the `PATH` Pi inherits. If `uv`
chose an old interpreter, set `UV_PYTHON` to a supported interpreter, remove only
the affected domain's failed environment from storage `venvs/`, then rerun
`ai-dotfiles install`.

Run `pi` in the project root and grant project trust in Pi after reviewing the
resources. `/trust` saves the decision, `pi --approve` approves this run only,
and `pi --no-approve` ignores project-local resources for this run. Configure
and authenticate your model in Pi. The provider IDs `openai-codex`,
`deepseek`, `zai` and `kimi-coding` were checked with an isolated profile.

Use `status` and `reconcile --check --strict` to check installation and drift.
Then run `pi mcp list --json` from the same root with saved trust. It connects
to every enabled server. Compare expected server names with the response and
check each `state` and the reported `errors`. A disabled server or missing
project trust can leave a zero exit status without a connection. Use `/mcp`
to inspect runtime errors and verify an actual tool result through the
default `codemode` exposure in the trusted session.

For `@playwright-e2e`, pin `@playwright/mcp` in the project and provide a
working browser for the local pnpm command. For `@storybook`, install and
register `@storybook/addon-mcp` and keep Storybook running on port 6006 at
`http://localhost:6006/mcp`. Check a Playwright page snapshot and the result
of a Storybook tool in Pi.

### DeepSeek Harness commands and contract

Both project `ai-dotfiles.json` and global `global.json` accept `"dsh"`.
Project native skills live at `<manifest-root>/.dsh/skills`; global skills at
`$DSH_HOME/skills` (`DSH_HOME` defaults to `~/.dsh`). Owned config, patches,
combined hooks, helpers, resources and provenance are under `ai-dotfiles/`
inside that native root. Always-on marker blocks use project `AGENTS.md` or
`$DSH_HOME/AGENTS.md`; shared Codex/DSH catalog/local ownership protects them.

```bash
# After selecting "dsh" in the appropriate manifest
ai-dotfiles install
ai-dotfiles install -g --prune
ai-dotfiles status -g
ai-dotfiles migrate --to dsh --dry-run      # project only; default migrate is Codex
ai-dotfiles migrate --to dsh
ai-dotfiles reconcile --check --strict     # zero-write drift + adaptation gate
ai-dotfiles reconcile -g --check
ai-dotfiles dsh launch --profile headless "run the tests"
ai-dotfiles dsh launch headless "run the tests"   # equivalent shorthand
ai-dotfiles dsh launch --profile web --port 8080 --no-open
ai-dotfiles dsh launch --profile headless --patch ./review.json --patch ./local.json "review changes"
ai-dotfiles dsh launch --strict --profile web # managed flag before native flags
```

Launch requires **separately installed official `@deepseek-ai/dsh@0.2.0-rc.2`**,
`node`/`dsh` on PATH, an existing native profile and its required providers. It
never installs a runtime or creates/repairs profiles. Launch composition leaves
native home/profile patches intact; native Web volatile-settings edits persist
to the existing profile's `cordis.patch.yml`. Put managed `--strict` first,
before `--profile`, shorthand or native flags. Put repeatable `--patch` and
`--profile` before verbatim app argv; no
default profile, global launch switch or new permission preset exists.

Native order: bundles → profile → home → managed global → managed project →
explicit CLI patches. Native `config` overrides replace the whole object, not a
deep merge. CLI patches override UI-persisted settings. Project managed
agent/MCP names win over global; conflicting user ids/tools/server names refuse
activation. All global/project hooks remain in one combined contribution.

Fresh source-custody checks and the same host's settled selected-tree audit
precede Ready/surface/turn. Every required managed plugin/tool/service/provider
must load, including optional managed rows. Ordinary optional native warnings
do not prove readiness. RC2 headless must be preset-free; selected managed
preset profiles fail with `COMPOSITION_NOT_SELECTED`. Preset-aware Web was proved
with the native `standard` consumer. Native HMR is disabled; overlays are
immutable and require restart after updates or project changes. One process
retains its launching project's MCP/hooks/agents; Web switching is not hard
isolation.

Native Web forms can edit schema-declared volatile fields on unique
profile-owned entries, including Preview Notice acknowledgement, with native
revision checks and secret redaction. Values update live and survive refresh
and restart. Ordinary fields are retained; YAML comments and expressions
outside replaced values remain intact. Resetting to the inherited config removes
the matching native profile config override.
Managed/domain-owned entries and config overridden by a domain, home patch or
CLI overlay cannot be edited. Changed composition/source refuses persistence
until restart. Native dynamic directory-picker packages resolve from the
installed runtime while profile-relative resources retain their original base.

| Surface | DSH behavior and boundary |
|---|---|
| Skills | Full native directories and invocation schema, no Codex description cap/trim. Unsupported Claude execution fields are diagnosed. Project `link_mode` symlink/copy survives migration/launch; global CLI uses links. |
| Rules | Agreeing always-on blocks are shared; description-only unconditional rules are DSH-only literal prompt sections. Nonempty `paths` keeps source/provenance and reports activation gap: no glob broadening or skill demotion. A conflicting effective shared Codex path block can refuse launch. |
| Agents | Named `ai_dotfiles_agent_<name>` tools call stock in-process children with literal bodies/native and PTC descriptions, retained parent services/current session model. Omitted/inherit and Claude aliases inherit; aliases emit `MODEL_UNMAPPED` with original-model provenance. Explicit native routes stay native. No new agent engine. |
| Child tools | Known exact `tools`/`disallowedTools` name filters; unknown/constrained restrictions make the agent MANUAL. Filters are not a security boundary. |
| Permissions | Only exact known whole-tool deny/ask. `Read` maps to `read` plus `read_image`; Write/Edit/Glob/Grep/Bash/WebFetch/WebSearch map to write/edit/glob/grep/bash/web_fetch/web_search. Unknown Task/Agent/MCP/native names, wildcards, `Tool(...)`, compound Bash and argument restrictions are reported and skipped; `--strict` refuses gaps. Every supported deny/ask remains active. Allow grants nothing; no full-access fallback. Ask preserves native deny/cancel/sandbox; approval-never children reject it. |
| Env/settings | Supported string env merges global→project→process (even empty process values win), no dotenv writes. Reserved bootstrap names/prefixes such as HOME/PATH/NODE_OPTIONS/DSH_/XDG_ are rejected. Other Claude settings are diagnosed; native settings use a fragment. |
| MCP | Stdio argv/env/cwd and Streamable HTTP url/headers retain origins. No SSE, prompts/OAuth/helper approximation. Claude `${VAR}`/`${VAR:-default}` is `MCP_ENV_UNMAPPED`, not launcher interpolation. |
| Hooks | Exactly SessionStart/UserPromptSubmit/PreToolUse/PostToolUse/Stop/SubagentStart/SubagentStop command handlers. Exact known tool matchers/pipe alternatives; no unknown regex conversion, async/once/if or non-command handlers. Serial execution, no dedup, config loads once. |
| Local elements | Project-only migration, MECHANICAL/REFACTOR/MANUAL classification, catalog link/copy exclusion and `.dsh/ai-dotfiles/local.json`. Compatible on-demand commands can become skills; execution/import commands and workflows are manual. |

DSH adaptation continues with healthy individual contributions by default:
one rejected hook handler does not remove healthy handlers in its group, and
one bad skill does not prevent other skills from loading. Errors are listed as
`SKIPPED ERROR` with origin, field and reason; the result is explicitly
`PARTIAL`. Skipped hooks and permission restrictions are **not enforced**.
Managed launch is allowed with that warning and still audits every activated
plugin, tool, provider and supported restriction. Sources and original blocking
diagnostics are retained; no native permissions/presets are widened.
Use `--strict` with `install`, `add`, `remove`, `migrate --to dsh`, `reconcile`
or `dsh launch` to refuse adaptation gaps. For CI, use
`reconcile --check --strict`; `--check` alone checks supported-output drift.
Source-custody, foreign ownership, invalid manifests, unrecognized blocking
diagnostics and native runtime/audit failures remain fatal. Dry-run and refused
apply preserve existing bytes.
Native frontmatter parse errors are per file: a rejected file is skipped while
healthy metadata remains usable, without replacement metadata. A previously
active rejected DSH skill is retired from its verified owned native path before
Loader discovery, even without `--prune`; uncertain retirement refuses
activation. Repair original sources and rerun `install` or `reconcile` (`-g`
for user scope), then restart managed DSH. Rejected entries are checked again.

Both manifests accept top-level `"dsh_permission_mode": "strict" | "native"`.
Absent means `strict`; malformed choices fail. This translation setting differs
from the CLI `--strict` option that refuses partial activation. The manifest's
strict mode rejects Claude `permissions.defaultMode`, including `"auto"`.
An explicit `native` choice acknowledges **only** `defaultMode: "auto"` as a
nonblocking `DEFAULT_MODE_NATIVE`
translation limitation, keeping the exact raw value, hash and provenance.
Set it in each original source scope: global settings require
`$AI_DOTFILES_HOME/global.json` (default `~/.ai-dotfiles/global.json`); project
`ai-dotfiles.json` cannot acknowledge global sources. `skipAutoPermissionPrompt`
remains a nonblocking `SETTINGS_FIELD_UNMAPPED` diagnostic. Claude settings stay
unchanged; no DSH Auto/preset selection, sandbox/approval changes or allow grants
are generated. Other defaultMode values, unknown fields, invalid types and
deny/ask gaps remain explicit errors: skipped by default, fatal with `--strict`.
All lifecycle/migration/status/reconciliation and fresh launch paths use the
choice before merging. Reconcile the edited scope (`-g` for global)
and restart managed DSH.

For the exact reviewed stock `@gitflow` context-only PreToolUse pair, DSH reports
`HOOK_GITFLOW_POLICY_FALLBACK` and retires the redundant reminders. This requires
proved catalog origin, unchanged reviewed script/routing-rule/agent contents and
effective unconditional rule plus callable `ai_dotfiles_agent_git-workflow-assistant`
delivery, including project-over-global precedence and managed native audit.
The agent inherits the current session model. The per-command hook nudge is
absent: DSH ignores PreToolUse `additionalContext`; `if` is not translated.
Changed/missing sources, unproved local/custom hooks or unavailable rule/agent
retain one actionable `.if` blocker per stock reminder. Unrelated problems are
still reported. The same guard covers project/global catalog lifecycle and
project migration; other hooks and deny/ask blockers are retained. Allow grants
remain nonblocking `ALLOW_UNMAPPED` and do not alter native permissions/presets.

Hook scripts receive native names, empty `transcript_path`, flattened post-tool
output and constant `general-purpose` child type/child session id. Common
prompt_id/permission_mode/effort are absent. Event-keyed JSON `additionalContext`
works for SessionStart, accepted prompts, post-tool and live in-process child
start; plain stdout context for SessionStart/UserPromptSubmit does not. Detached
lifecycle context can miss the first request. PreToolUse deny/ask and applicable
exit-2 prompt/tool/Stop behavior work; allow does not pre-approve. Input/output
rewrites, PreToolUse context, defer, continue:false, systemMessage and run-level
halt fields are not applied. Stop steers another turn with stop_hook_active false
and no consecutive-block cap. SubagentStop is observation-only, including exit2,
and cannot add context/block. Missing titles/model/transcript/background-task
fields, native 600s default prompt timeout and unsupported handler options need
manual adaptation when required.

A domain-root `dsh.fragment.json` is a top-level **native patch array of JSON
data**, for example `[{"insert":[{"id":"review-notice","name":"./notice.mjs",
"config":{"message":"Review tools loaded"}}]}]` with that native plugin resource
in the domain. Known relative resources bind to the owned source copy. No
`!!js`/`__jsExpr`, guessed dynamic targets or source-escaping resources; actual
native schemas/selected composition are validated. User profile/home includes
keep their original bases and bytes. Removal retires only proved owned outputs.

Source SHA, renderer generator, resource inventories and copy/link provenance
drive status/check/reconcile. Foreign/modified files are preserved on refusal.
Supported fresh user permissions/hooks/MCP project from original ownership
ledgers. Project `install`/`add`/`remove` records the generated
`enabledMcpjsonServers` contribution and a hash of the written list; migration
checks that proof against the fresh source and preserves user entries. Before
the first local migration, run `ai-dotfiles install` to refresh a legacy ledger.
Legacy rebuilds retain the old MCP ownership fallback; they cannot recover
previously ambiguous user/domain name overlaps.
Edited lists, missing/mismatched proof and ambiguous aggregate env/scalars remain
`LOCAL_ORIGINAL_UNPROVEN` and block activation; malformed proof is also refused.
Registered-source preflight can
also refuse a rebuild; `install` is not a bypass for an edited registered source.
Never infer origin from
value equality, delete ledgers or use old config snapshots.
Catalog lifecycle/launch keeps registered locals; full
migration/reconciliation discovers new locals and retires missing sources.
Dry-run/check write nothing; clean drift is not runtime readiness. The repository
guide `docs/dsh-target.md` contains the complete payload/matcher/output matrix
and native fragment walkthrough. Current official preview facilities such as
sdk-minimal/peer exemptions are not promised by the pinned RC2 adapter.

### Global Codex scope

`global.json` accepts the same `targets` field; with `"targets": ["claude", "codex"]`, `install -g` / `add -g` / `remove -g` / `status -g` / `reconcile -g` also render the global packages into Codex's **user scope** (`$CODEX_HOME`, default `~/.codex` — the same env override Codex itself honours), making them available in every Codex session without per-project manifests. Without the field, behaviour stays Claude-only and byte-identical.

#### What `"codex"` produces at GLOBAL scope (`install -g`)

| Element | Output path | Strategy |
|---------|------------|----------|
| skill (within limits) | `$CODEX_HOME/skills/<name>` | **Absolute symlink** into the catalog — auto-fresh, no drift tracking. Gated: the frontmatter `description` must be ≤ 1024 chars and the name valid hyphen-case, else the whole skill would silently fail to load in Codex |
| skill (over cap / bad name) | `$CODEX_HOME/skills/<name>/` | Rendered with the first-sentence description trim + `.ai-dotfiles-meta` drift sidecar (same as project scope) |
| agent | `$CODEX_HOME/agents/<name>.toml` | Rendered TOML with the `# source-sha256` drift header |
| always-on rule | `$CODEX_HOME/AGENTS.md` managed block | Same marker + sha discipline as project blocks |
| path-scoped rule | `$CODEX_HOME/skills/rule-<name>/` | **Demoted** to a synthetic rule-skill (warned): there is no project tree, so no per-directory `AGENTS.md` surface — the path scoping is lost, the content stays available on demand |
| description-only rule | `$CODEX_HOME/skills/rule-<name>/` | Synthetic rule-skill, as in project scope |
| `~/.claude/CLAUDE.md` | `$CODEX_HOME/AGENTS.md` managed block `claude-global-instructions` | The global instructions bridge — drift-tracked via the block's sha marker; refreshed by `install -g` / `reconcile -g` |
| domain `settings.fragment.json` / `mcp.fragment.json` | `$CODEX_HOME/config.toml` | Managed `[ai_dotfiles]` region + `[mcp_servers]` with the ownership sidecar; the user's own keys/tables/servers are preserved |
| domain hooks | `$CODEX_HOME/hooks.json` | Translated hook groups with the per-group signature sidecar — user/other-tool hook groups (e.g. moshi's) survive every write |

`install -g` also adds `CLAUDE.md` to `project_doc_fallback_filenames` in `$CODEX_HOME/config.toml`, so any project that has only a `CLAUDE.md` is readable by Codex without a per-project `migrate`.

`$CODEX_HOME/config.toml`, `hooks.json` and `AGENTS.md` are **shared files the user already owns** — every write goes through the managed-region / signature-sidecar / marker-block discipline, and `remove -g` / `install -g --prune` strip only ai-dotfiles-owned entries (prune identifies our skill symlinks by "resolves into the catalog"). The rule name `claude-global-instructions` is reserved for the bridge.

**Duplication:** an element installed both globally and in a project renders twice (user scope + project scope). The global scope cannot know every project, so this is accepted by design. Verified on Codex CLI 0.143 (`codex debug prompt-input`): Codex does **not** de-duplicate by name — *both* entries appear in the session's skill list. Nothing breaks, but the prompt carries two same-named skills; prefer keeping an element in only one scope when that bothers you (`remove` it from the project manifest once it goes global).

### `link_mode` — symlink vs copy for the Claude target

The optional top-level `link_mode` field in `ai-dotfiles.json` controls how the **Claude target** materialises skills/agents/rules into `<project>/.claude/`:

```json
{ "packages": ["@gitflow"], "link_mode": "copy" }
```

| Value | Meaning |
|-------|---------|
| `"symlink"` | The default. `.claude/` entries are symlinks into `~/.ai-dotfiles/catalog/` — a live view of the catalog. Right choice on Linux / WSL. |
| `"copy"` | `.claude/` entries are **real copied files**. Use on a native-Windows host whose catalog lives in WSL: native Windows cannot resolve a symlink that points into the WSL filesystem, so every `.claude/` entry would appear broken / 0-byte. |

Absent `link_mode` field → `"symlink"`. Every existing manifest keeps byte-identical behaviour. An unknown value is rejected with an error.

**A copy is a snapshot, not a live view.** Unlike a symlink, a copied `.claude/` entry does not track the catalog — after a catalog change (a `pull`, an edit, a vendored update) re-run `ai-dotfiles install` to refresh the copies.

`install` / `add` copy instead of symlink; `remove` and `install --prune` delete stale copies (a `.ai-dotfiles-copies.json` sidecar under `.claude/` records which entries are ai-dotfiles-managed, so user-authored files are never touched); `status` reports copies as `OK (copied)` rather than flagging them as unmanaged. `link_mode` is a project concern only — the global scope (`-g` commands) always uses symlinks, since the global `~/.claude/` sits next to the catalog.

#### What `"codex"` produces

| Element | Output path | Format |
|---------|------------|--------|
| `skill:name` or domain skill | `.agents/skills/<name>/` | Real directory with a generated `SKILL.md` (first-sentence `description`) + copied support files (`scripts/`, `references/`, `assets/`, …) — the Codex target is fully self-contained, no symlinks into the catalog |
| `agent:name` or domain agent | `.codex/agents/<name>.toml` | Generated TOML (`name`, `description`, `developer_instructions`) — a committed project artefact. A frontmatter `model` is **not** carried over: see below |
| `rule:name` or domain `rules/` member | See rule classes below | Dispatched by rule frontmatter — three possible outputs |
| Domain `hooks/` members | `.codex/hooks.json` references them | Scripts stay in `.claude/hooks/`; the hook entries in `hooks.json` reference them (an info note reminds you to keep the Claude target installed so they resolve) |
| Domain `settings.fragment.json` | `.codex/config.toml` `[ai_dotfiles]` + `.codex/hooks.json` + `.codex/rules/ai-dotfiles.rules` | `permissions` → exec-policy `prefix_rule` entries (see below) and, as a record of the source lists, the `[ai_dotfiles]` table; `sandbox` → config.toml; `hooks` → hooks.json |
| Domain `mcp.fragment.json` | `.codex/config.toml` `[mcp_servers]` table | Each server entry written as a `[mcp_servers.<name>]` sub-table; ownership in `.codex/.ai-dotfiles-mcp-ownership.json` |

#### Permissions → the Codex exec policy

Claude gates shell commands with `permissions` entries (`Bash(git fetch:*)`). Codex gates them with an **exec policy**: Starlark `.rules` files scanned from a `rules/` directory — `<repo>/.codex/rules/` at project scope, `$CODEX_HOME/rules/` at global scope.

ai-dotfiles writes two files there and never touches a third:

| File | Written by | Contents |
|---|---|---|
| `ai-dotfiles.rules` | `install` / `add` / `remove` | catalog domain permission lists |
| `ai-dotfiles-local.rules` | `migrate` | the project's own entries (`settings.local.json`, plus anything hand-added to `settings.json`), minus what the catalog already covers |
| `default.rules` | **Codex itself** | the approvals you grant in the TUI — ai-dotfiles never writes it |

```python
prefix_rule(
    pattern = ["git", "fetch"],
    decision = "allow",
    justification = "ai-dotfiles: Bash(git fetch:*)",
)
```

`allow` → `allow`, `deny` → `forbidden`, `ask` → `prompt`. Layers merge by *most restrictive* (`forbidden` > `prompt` > `allow`). Codex echoes the `justification` verbatim when it blocks a command, so a block names the catalog entry that caused it.

**Entries that would grant more than you wrote are not translated.** `prefix_rule` matches a token prefix, so `Bash(pg_isready)` — an exact command — would become "`pg_isready` with any arguments". Rather than quietly widen a grant, these are reported and left out:

- an exact command with no trailing `*`;
- an argument list with shell syntax (quotes, pipes, redirects) — `Bash(curl … -d '{…}')`;
- a wildcard anywhere but the end;
- a non-`Bash` tool (`Read()`, `WebFetch()`, `mcp__*`) — the exec policy governs command execution only.

`status` reports the file as `STALE (permissions changed)` when the fragments no longer match it; `install` and `reconcile` regenerate.

Caveat inherited from Codex: the **project** layer loads only once the project is trusted, exactly like `.codex/config.toml`. Until then only the user-scope rules apply.

#### Agent `model` pins are dropped

A catalog agent may pin `model: sonnet` / `opus` / `haiku` in its frontmatter. That pin is **not** written to the generated Codex `.toml`, for both rendering paths (`install` and `migrate`).

Codex's model catalog (`codex debug models`) holds only `gpt-*` slugs, so a Claude alias is unknown to it — and Codex does not reject it. An unknown model is accepted silently, and the session is then assembled *without* the multi-agent instruction blocks, so the subagent quietly loses the collaboration machinery it exists to use. The same happens for a family alias like `gpt-5.6`, which the local catalog does not resolve.

With the key omitted, a Codex agent inherits the parent session's model and reasoning effort — the documented default, and the one that stays correct as OpenAI's catalog moves. If a specific model genuinely matters for an agent, set it in `.codex/config.toml` (`[agents.<name>]`) rather than in the catalog source, so it is not overwritten on regeneration.

#### Rule classes for the Codex target

A catalog rule has no single Codex equivalent. `install` classifies each rule by its frontmatter and dispatches to one of three surfaces:

| Frontmatter | Classification | Output |
|-------------|---------------|--------|
| `always_on: true` | Always-on | Managed block appended to the project-root `AGENTS.md` (Codex always reads the root `AGENTS.md`) |
| `paths:` — non-empty list of directory globs | Path-scoped | Managed block written to `<dir>/AGENTS.md` for each directory in the list; Codex activates it via its root→cwd walk. Glob `src/**` normalises to `src/` |
| Neither field (the default for un-migrated catalog rules) | Description-only | Synthetic Codex-only skill named `rule-<name>` under `.agents/skills/rule-<name>/` (ADR ai-1-2) |

**Classification priority**: a non-empty `paths:` list wins over `always_on: true` — a path-scoped rule is inherently conditional.

Managed `AGENTS.md` blocks are delimited by HTML-comment markers that ai-dotfiles owns:

```
<!-- ai-dotfiles:rule:<name> START -->
<!-- ai-dotfiles:rule:<name> sha256:<hex> -->
<rule body>
<!-- ai-dotfiles:rule:<name> END -->
```

`remove` strips only those markers; surrounding user-authored text in `AGENTS.md` is preserved. An `AGENTS.md` left whitespace-only after the strip is deleted. `install --prune` removes orphaned managed blocks and orphaned `rule-<name>` synthetic skills.

`status` reports:
- `rules/<name> -> AGENTS.md` (or `src/AGENTS.md` etc.) for always-on and path-scoped rules — OK when the managed block is present, NOT INSTALLED otherwise.
- `skills/rule-<name>` for description-only rules — OK / STALE / NOT INSTALLED like any other skill.

The synthetic `rule-<name>` skill is **Codex-only**: a description-only rule also symlinks into `.claude/rules/` for the Claude target as usual. The two are independent.

#### Rule-authoring note

Add `always_on:` or `paths:` to a rule's YAML frontmatter to control where it lands for the Codex target:

```yaml
---
# Rule is always active — lands in the project-root AGENTS.md
always_on: true
---
```

```yaml
---
# Rule applies only inside src/ and tests/ — lands in src/AGENTS.md and tests/AGENTS.md
paths:
  - src/**
  - tests/**
---
```

Without either field the rule becomes a `rule-<name>` skill, which Codex loads on demand via its description (progressive disclosure). This is a sensible default for rules that are not universally relevant.

#### Codex `config.toml` and MCP

Domain `settings.fragment.json` and `mcp.fragment.json` are translated into
`.codex/config.toml` on every `install`, `add`, and `remove`.

**Settings — `[ai_dotfiles]` table**

Keys with a Codex `config.toml` equivalent land in a managed `[ai_dotfiles]`
block, wrapped in marker comments:

```
# >>> ai-dotfiles managed (config) — do not edit by hand >>>
[ai_dotfiles.permissions]
allow = ["Bash(git:*)"]

[ai_dotfiles.sandbox]
network = false
# <<< ai-dotfiles managed (config) <<<
```

Translation rules:

| Fragment key | Codex table | Merge behaviour |
|---|---|---|
| `permissions.allow` / `.deny` / `.ask` | `[ai_dotfiles.permissions]` | Concat-deduped across all installed domains |
| `sandbox` | `[ai_dotfiles.sandbox]` | Last installed domain wins on conflict |
| `hooks` | `.codex/hooks.json` | **Emitted** to Codex's hook harness (a separate file, not config.toml). Twin events translate; events with no Codex twin are reported. Per-handler `if` is dropped; `$CLAUDE_PROJECT_DIR/...` becomes cwd-relative, with no invented env variable |

**MCP — `[mcp_servers]` table**

Each server in a domain's `mcp.fragment.json` lands in a `[mcp_servers.<name>]`
sub-table of `.codex/config.toml`. The Codex `[mcp_servers.<name>]` shape uses
the same keys as the Claude `.mcp.json` shape (`command`, `args`, `env`, `type`,
`url`); keys whose value is `null` are dropped (TOML has no null).

Domain-owned server names are tracked in `.codex/.ai-dotfiles-mcp-ownership.json`
so that `remove` drops only domain-contributed servers and preserves user-authored
entries. A name collision — a domain declaring a server the user already
hand-authored — keeps the user's version and prints a warning.

**Shared file**

The `[ai_dotfiles]` (settings) and `[mcp_servers]` (MCP) regions coexist in
`.codex/config.toml`. Each writer owns exactly one top-level table and leaves all
other content untouched. `remove` rebuilds both regions from the remaining domains
and deletes the file entirely if it would be left empty.

Every generated Codex file starts with:

```
# managed-by: ai-dotfiles
# source-sha256: <hex>
# generator: <n>
```

The hash is of the source catalog file (UTF-8). `ai-dotfiles status` compares it to the current catalog source and flags the artefact as `STALE (source changed)` when they differ.

`generator` is the version of the renderer that produced the file. When ai-dotfiles changes how an artefact is rendered, the *source* is untouched, so the hash alone would report every existing file as fresh forever. A file whose recorded version is behind the current one is flagged `STALE (generator changed)` instead. Either way, `ai-dotfiles install` (or `reconcile`) regenerates.

User-authored files in the same directories (no `# managed-by` header) are never touched by `add`, `remove`, or `--prune`.

`install --prune` also prunes managed Codex artefacts — skills directories and `.toml` files carrying the managed-by header — that are no longer backed by the manifest. Local-origin artefacts (created by `migrate`, recorded in `.codex/.ai-dotfiles-local.json`) are protected from prune.

#### Codex hooks — `.codex/hooks.json`

Domain hooks (from `settings.fragment.json` `hooks`) are translated to Codex's lifecycle-hook harness and written to `.codex/hooks.json` on `install` / `add`, rebuilt/stripped on `remove`, and refreshed by `reconcile` when they drift. Only events with a Codex twin are emitted; the rest (`Notification`, `SessionEnd`) are reported. Each group keeps its `matcher`; each handler keeps `type` / `command` / `timeout`. Claude's per-handler `if` command-glob guard has no Codex equivalent and is dropped (Codex matches on the tool name via `matcher` — the guard script should self-filter); handlers that collapse to the same command once the guard is gone are de-duplicated, so the script does not run twice per tool call.

**`$CLAUDE_PROJECT_DIR` becomes a relative path.** Codex injects *no* project-root variable into a hook's environment — it runs each hook with the session root as the working directory instead. So `$CLAUDE_PROJECT_DIR/.claude/hooks/x.sh` is emitted as `.claude/hooks/x.sh`. (Earlier versions substituted a guessed `$CODEX_PROJECT_DIR`; it expanded to the empty string and every hook died with exit 127. If you see that error, run `ai-dotfiles install` or `reconcile`.)

On Windows, Codex runs hooks through `COMSPEC` (`cmd.exe`), not a POSIX shell — a `.sh` script referenced by bare path will not execute there regardless of the path. Domain groups are ownership-tracked by signature in `.codex/.ai-dotfiles-hooks-ownership.json`, so user-authored project hooks in the same file survive; it coexists with the user-level `~/.codex/hooks.json` (Codex merges hooks additively).

#### Local (non-catalog) elements → Codex

`install` renders only **catalog** elements for Codex. A project's own hand-authored `.claude/` skills/agents/rules — real files, not catalog symlinks, not in the manifest — are carried to Codex by `ai-dotfiles migrate` (see the command reference above):

- **skill** → relative symlink `.agents/skills/<name>` → `../../.claude/skills/<name>` when the raw `SKILL.md` fits Codex's constraints (frontmatter `description` ≤ 1024 chars — a hard cap that fails the whole skill load; valid hyphen-case name); otherwise rendered with the first-sentence trim;
- **agent** → rendered `.codex/agents/<name>.toml`;
- **rule** → synthetic `rule-<name>` skill (description-only / glob) or managed `AGENTS.md` block (always-on / path-scoped);
- **`CLAUDE.md`** → Codex reads it directly via `project_doc_fallback_filenames = ["CLAUDE.md"]` in `.codex/config.toml` (canonical content stays in `CLAUDE.md`; no rendered copy). Codex honours a project-scoped config only once the project is *trusted*;
- **user-authored `.mcp.json` servers** (not domain-owned) → `[mcp_servers]`.

Provenance is recorded in `.codex/.ai-dotfiles-local.json` so `install --prune` keeps these artefacts. `ai-dotfiles reconcile` regenerates any that go stale (an edited local source); `reconcile --check` gates CI. `ai-dotfiles status` lists local elements and whether each has been migrated. Surfaces with no Codex home (`.claude/workflows/`, `.claude/commands/`) are reported by `migrate --dry-run` and `status`, not silently dropped.

### `domain.json`

Every domain has a `catalog/<domain>/domain.json` that declares its metadata:

```json
{
  "name": "python-backend",
  "description": "FastAPI + async SQLAlchemy backend domain",
  "depends": ["@python"],
  "requires": {
    "npm": ["@playwright/mcp"],
    "python": ["click>=8", "pyyaml>=6"],
    "cli": ["gh"]
  }
}
```

All fields are optional. `name` and `description` are informational. `depends` and `requires` are functional — see below. `domain.json` owns metadata; `settings.fragment.json` and `mcp.fragment.json` carry Claude/MCP source config. DSH consumes their supported subset plus native `dsh.fragment.json` patches (no underscored meta keys).

### Dependencies between elements

A domain declares dependencies via the `depends` field in `domain.json`. Standalone elements (`skill:`, `agent:`, `rule:`) declare them via `depends:` in the YAML frontmatter of the `.md` file:

```yaml
---
name: fastapi-endpoint
depends:
  - "@python-backend"
---
```

Both forms accept the same specifier syntax used in manifests — `@domain`, `skill:name`, `agent:name`, `rule:name`. Cycles are rejected at install time. A missing referenced element is also rejected.

When you `add @python-backend`, the CLI resolves the closure and writes `["@python", "@python-backend"]` to the manifest, in topological order (deps first). The fragment-merge order matches: base layer's permissions/hooks merge first, dependents layer on top.

When you `remove @python` while `@python-backend` is still in the manifest, the CLI refuses with a message listing the dependents. Pass `--force` to break the dependency without removing the dependents, or list the dependents in the same `remove` call.

### `requires` — host-tool packages

`requires` declares packages that must be installed *outside* the catalog (host tooling). Three ecosystems are recognised:

| Ecosystem | What the CLI does on `add` / `install` |
|-----------|----------------------------------------|
| `npm`     | Warns when a listed package is missing from the project's `package.json`. Install with `npm install -D <pkg>`. |
| `python`  | Creates a per-domain venv at `~/.ai-dotfiles/venvs/<domain>/` (via `uv venv` when available, fallback to `python -m venv`) and installs the listed packages into it. The venv is wired up to the domain's `bin/` shims (see below). |
| `cli`     | Probes each name with `which`. Prints a warning when a tool is not on `PATH` — install via your system package manager. |

### `bin/` — domain entry points

A domain may ship executables under `catalog/<domain>/bin/`. On install, the CLI generates one shim per file under `~/.ai-dotfiles/bin/<name>`:

* If `requires.python` is non-empty, the shim execs the per-domain venv's Python on the catalog entry point — so the script's `import click` etc. resolves against the venv, not the system Python.
* Otherwise the shim execs the file directly.
* User-owned files at the shim path are left untouched and a warning is printed.
* Add `~/.ai-dotfiles/bin` to `PATH` once (the CLI prints the export line on first install). After that every domain you install lights up its commands automatically.

`remove`-ing the domain (from the global manifest, or from a project when the domain is not also in `global.json`) drops the shim and the venv.

## Typical workflows

### 1a. New skill → project

```bash
ai-dotfiles create skill my-skill      # scaffold in ~/.ai-dotfiles/catalog/skills/my-skill/
ai-dotfiles add skill:my-skill         # add "skill:my-skill" to ai-dotfiles.json
ai-dotfiles install                    # symlink into <project>/.claude/skills/
```

### 1b. New skill → global (`~/.claude/`)

```bash
ai-dotfiles create skill my-skill      # scaffold in ~/.ai-dotfiles/catalog/skills/my-skill/
ai-dotfiles add -g skill:my-skill      # add "skill:my-skill" to ~/.ai-dotfiles/global.json
                                       # and symlink into ~/.claude/skills/my-skill/
```

To remove from the global manifest:

```bash
ai-dotfiles remove -g skill:my-skill   # drop from global.json + unlink from ~/.claude/
```

The same `-g` flag works for any specifier: `@domain`, `skill:name`, `agent:name`, `rule:name`.

### 1c. New project targeting Claude + Codex + DSH

```bash
ai-dotfiles init                           # creates ai-dotfiles.json
# Edit ai-dotfiles.json to add "targets": ["claude", "codex", "dsh"]
ai-dotfiles add @gitflow                   # includes the commit skill
ai-dotfiles install
# Claude:  <project>/.claude/skills/commit/        (symlink)
#          <project>/.claude/settings.json          (merged from settings.fragment.json)
#          <project>/.mcp.json                      (merged from mcp.fragment.json)
# Codex:   <project>/.agents/skills/commit/        (generated SKILL.md + copied support)
#          <project>/.codex/agents/...toml          (generated from any agent in @gitflow)
#          <project>/.codex/config.toml             (permissions/sandbox from settings.fragment.json;
#                                                    [mcp_servers] from mcp.fragment.json)
# DSH:     <project>/.dsh/skills/commit/           (whole native bundle)
#          <project>/.dsh/ai-dotfiles/              (owned composition/resources)

ai-dotfiles status                         # includes selected target health/drift
# With an existing configured official RC2 profile:
ai-dotfiles dsh launch --profile headless "run the tests"
```

### 2. Vendor an external pack

```bash
ai-dotfiles vendor <vendor> search <query>     # find candidates (where supported)
ai-dotfiles vendor <vendor> install <source>   # fetch into catalog/
ai-dotfiles add skill:<name>                   # or agent:/rule:/@domain; use -g for global
ai-dotfiles install                            # or ai-dotfiles install -g
ai-dotfiles status                             # verify selected target outputs
```

Use `ai-dotfiles vendor installed` to audit what vendors contributed, and `ai-dotfiles vendor remove <name>` to drop a vendored entry.

### 3. Bundle several elements as a meta-domain

```bash
ai-dotfiles domain create my-stack         # scaffolds catalog/my-stack/
# Edit catalog/my-stack/domain.json to add:
#   "depends": ["@python", "@gitflow", "skill:code-review"]
ai-dotfiles add @my-stack                  # pulls every dep transitively
```

### 4. Reconcile after a rename or a pull (`--prune`)

When a catalog element is renamed, removed, or restructured — either locally or by someone else whose changes you pulled via `ai-dotfiles pull` — the symlink under `~/.claude/` (or `<project>/.claude/`) keeps pointing at the old path and becomes dangling. Plain `install` creates the *new* symlink but does NOT clean up the old one.

```bash
# On the machine where you renamed / deleted something:
ai-dotfiles install --prune            # project scope
ai-dotfiles install -g --prune         # global scope

# On another machine after pulling:
ai-dotfiles pull
ai-dotfiles install -g --prune         # + install --prune in each project using @gitflow etc.
```

For Claude symlinks, `--prune` removes only links into storage whose targets no
longer exist; its copied entries use their ownership sidecar. Codex/DSH also
retire their recorded managed outputs according to target provenance and shared
protection. Foreign/user content survives. Restart managed DSH after refreshing
or retiring outputs; a running process retains its immutable composition.

After pruning, `ai-dotfiles status` should report `All OK`.

### 4. Diagnose broken config

```bash
ai-dotfiles status                     # broken symlinks + settings summary
ai-dotfiles list --available           # cross-check against catalog contents
```

## Notes

- Both manifests accept `"claude"`, `"codex"`, `"dsh"` and `"pi"`. Absent `targets` means `["claude"]`. Global outputs use `~/.claude/`, `$CODEX_HOME`, `$DSH_HOME` and the [Pi profile](#pi-global-target), respectively.
- The `link_mode` field in `ai-dotfiles.json` controls how the Claude target writes into `.claude/`. Valid values: `"symlink"` (default — live symlinks into the catalog), `"copy"` (real copied files, for native-Windows hosts whose catalog lives in WSL). Absent → `"symlink"`; an unknown value is rejected. A copy is a snapshot — re-run `ai-dotfiles install` after a catalog change. Project-scoped only; `-g` commands always symlink. See [`link_mode`](#link_mode--symlink-vs-copy-for-the-claude-target).
- The same project `link_mode` is preserved for DSH whole skills, migration and fresh launch; generated owned resources have separate inventories. DSH does not use Codex's description trim or path-rule skill demotion.
- Never edit `~/.claude/` directly for anything managed by ai-dotfiles — use `add` / `remove` so the manifest stays authoritative.
- The manifest file is `<project>/ai-dotfiles.json` (per-project) or `~/.ai-dotfiles/global.json` (global). Specifiers live under `"packages"`.
- `settings.fragment.json` inside a domain is deep-merged into `.claude/settings.json` on every `add` / `remove` / `install`. **User-authored keys are preserved**: existing settings are loaded as the merge base, then domain fragments are layered on top. `permissions.allow` / `permissions.deny` / `permissions.ask` are concat-deduped (user entries survive, domain entries are appended once). `hooks` keep per-event concat behaviour. Other top-level keys: overlay wins on conflict. Ownership for what ai-dotfiles wrote last time is tracked in `<project>/.claude/.ai-dotfiles-settings-ownership.json`, so `remove` cleans up only entries it added — user lines stay. Caveat: if a user line has the exact same value as a domain entry, the CLI cannot tell them apart and will treat it as managed (i.e. removed on uninstall). **For the Codex target**, the same fragments are also translated into `.codex/config.toml`: `permissions` and `sandbox` land in the managed `[ai_dotfiles]` table; `hooks` are emitted to `.codex/hooks.json` (Codex's hook harness — twin events translate, Claude's per-handler `if` guard is dropped). See [Codex config.toml and MCP](#codex-configtoml-and-mcp).
- `mcp.fragment.json` inside a domain declares `mcpServers` merged into `<project>/.mcp.json` on `add` / `install`. Permissions `mcp__<server>__*` are auto-added to `settings.json` and server names are appended to `enabledMcpjsonServers` (precise allowlist — user-added entries in `.mcp.json` keep Claude Code's default approval prompt). Env-var expansion uses Claude Code's native `${VAR}` / `${VAR:-default}` syntax. Ownership is tracked in `<project>/.claude/.ai-dotfiles-mcp-ownership.json`; user-authored entries in `.mcp.json` are preserved on remove. If you previously denied a server at Claude Code's approval prompt, run `claude mcp reset-project-choices` after `add`. The Claude MCP integration is project-scoped. **For the Codex target**, the same fragments are also translated into the `[mcp_servers]` table of `.codex/config.toml`; ownership is tracked in `.codex/.ai-dotfiles-mcp-ownership.json`. See [Codex config.toml and MCP](#codex-configtoml-and-mcp).
- Do not hand-edit a domain-owned MCP server's entry in `.mcp.json` (e.g. tweaking its `command` or `args`). The ownership file marks it as managed, so the next `add` / `remove` / `install` regenerates it from the domain's fragment and your edits are lost. To change behaviour, edit the catalog's `mcp.fragment.json` (or fork the domain). Only servers that are NOT in the ownership map are considered user-authored and preserved across rebuilds.
- `.gitignore` is auto-managed in a block delimited by `# >>> ai-dotfiles managed — do not edit manually <<<` markers. On every `add` / `remove` / `install` the block is regenerated to list every vendored symlink currently under `.claude/` (format: `/.claude/skills/<name>`). User-authored lines outside the block are never touched; a literal path already ignored by a user-authored line is not duplicated in the block. Opt out per-call with `--no-gitignore`, or globally by setting `"manage_gitignore": false` at the top level of `ai-dotfiles.json` (project) or `~/.ai-dotfiles/global.json` — both must be unset or `true` for the block to be written.
- On conflict or unexpected symlink state, run `ai-dotfiles status` first — do not resolve by deleting files manually.
