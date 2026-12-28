# ai-dotfiles

Package manager for Claude Code, OpenAI Codex CLI, DeepSeek Harness and Pi
configuration. Like `npm` for your AI coding setup.

Keep a small `ai-dotfiles.json` in each project, `install` on a new machine, and the
full `.claude/` tree (skills, agents, rules, hooks, settings) is restored from a
single catalog stored under `~/.ai-dotfiles/`.

Use one catalog for `"claude"`, `"codex"`, `"dsh"` and `"pi"` in either
manifest. See [Multi-target support](#multi-target-support).

## Install

### Homebrew (recommended)

Works on macOS and Linux (Linuxbrew):

```bash
brew install pavel-gorlov/tap/ai-dotfiles
```

The formula lives in
[pavel-gorlov/homebrew-tap](https://github.com/pavel-gorlov/homebrew-tap).

### pipx / uv

Not on PyPI yet — install straight from GitHub:

```bash
pipx install git+https://github.com/pavel-gorlov/ai-dotfiles.git
# or: uv tool install git+https://github.com/pavel-gorlov/ai-dotfiles.git
```

### From source

```bash
git clone https://github.com/pavel-gorlov/ai-dotfiles.git
cd ai-dotfiles
poetry install
poetry run ai-dotfiles --help
```

### Enable tab completion (bash / zsh)

```bash
ai-dotfiles completion install          # auto-detects $SHELL
# or: ai-dotfiles completion install --shell bash
# or: ai-dotfiles completion install --shell zsh
```

This writes a completion script to `~/.ai-dotfiles/completions/` and appends a
marker-guarded source block to `~/.bashrc` or `~/.zshrc` (idempotent — safe to
re-run). Restart your shell or `source` the rc file to activate. Use
`--print` to print the script to stdout without touching any files, or
`ai-dotfiles completion uninstall` to remove the block and cached script.

Once installed, **argument values** tab-complete too — package specifiers
for `add`/`remove`, domain names for `domain list/remove`, and so on. The
`-g` flag scopes `add`/`remove` completion to the global vs project
manifest.

## Quick Start

```bash
# 1. Create global storage (~/.ai-dotfiles/) and link ~/.claude/ files
ai-dotfiles init -g

# 2. Author content
ai-dotfiles domain create python           # new domain at catalog/python/
ai-dotfiles create skill code-review       # new standalone skill

# 3. Use it in a project
cd ~/projects/my-api
ai-dotfiles init
ai-dotfiles add @python skill:code-review
ai-dotfiles status                         # show what's linked

# 4. Restore on another machine
ai-dotfiles init -g --from git@github.com:you/my-ai-config.git
cd ~/projects/my-api
ai-dotfiles install
```

Use [Pi global installation](#pi-global-installation) for your user profile
or [Pi project installation](#pi-project-installation) for one project.

## How It Works

- **Manifest** — `ai-dotfiles.json` selects project packages and targets.
  `global.json` selects user-scope packages and targets.
- **Storage** — `~/.ai-dotfiles/` holds the shared `catalog/` (skills, agents,
  rules, hooks, domains) plus `global/` (files linked into `~/.claude/`).
- **Symlinks** — `install` / `add` create symlinks from the project's
  `.claude/` into the catalog. The project tree stays tiny; everything lives
  in one place and is versioned once.
- **Domain manifest** — each domain has a `domain.json` declaring its
  metadata: `name`, `description`, `depends` (other elements it requires)
  and `requires` (host packages, e.g. npm). `ai-dotfiles add @x` resolves
  the `depends` closure transitively and writes everything to the manifest
  in topological order; `remove` blocks if other entries still depend on
  the target (override with `--force`).
- **Multi-target rendering** — the optional `targets` array in `ai-dotfiles.json`
  declares which agent CLIs the manifest renders to; `global.json` accepts it too.
  Absent → `["claude"]`, so existing manifests keep their default. Adding `"codex"` makes
  `install` / `add` / `remove` also render elements for the OpenAI Codex CLI:
  skills land in `.agents/skills/<name>/` (generated `SKILL.md` with a
  first-sentence description, copied support files); agents land in
  `.codex/agents/<name>.toml` (generated TOML, committed to the repo). Rules
  dispatch to one of three Codex surfaces depending on their frontmatter (see
  [Codex rule support](#codex-rule-support) below). Domain hooks are translated
  to Codex's lifecycle-hook harness and emitted to `.codex/hooks.json`.
  Global Codex outputs use `$CODEX_HOME` (default `~/.codex`). Adding `"dsh"`
  produces native skills and owned configuration for managed DeepSeek Harness
  launch. Adding `"pi"` installs native Pi resources in the project or
  user profile. See the [DSH guide](docs/dsh-target.md),
  [Pi global installation](#pi-global-installation) and
  [Pi project installation](#pi-project-installation).
- **Local elements & migration** — a project's own hand-authored `.claude/`
  skills/agents/rules (not from the catalog) are carried to Codex by
  `ai-dotfiles migrate` (default Codex) or `migrate --to dsh`.
  `ai-dotfiles reconcile [-g] [--check]` refreshes Codex, DSH and Pi
  resources in either scope. Migration remains
  project-only. See [Migrating local elements](#migrating-local-elements-to-codex).
- **Drift detection** — every generated Codex file carries a
  `# managed-by: ai-dotfiles` + `# source-sha256: <hex>` header. The hash is
  of the catalog source file. `ai-dotfiles status` compares it to the current
  source and reports the artefact as `STALE (source changed)` when they
  differ. Run `ai-dotfiles install` to regenerate. User-authored files in the
  same directories (no header) are never touched.
- **Settings merge** — each domain may ship a `settings.fragment.json`
  (pure Claude Code config — no metadata); `ai-dotfiles` deep-merges
  active fragments into `.claude/settings.json` on every `add` / `remove`
  / `install`, in topological order so layered domains compose correctly.
  User-authored keys are preserved (`permissions.allow/deny/ask` are
  concat-deduped with domain entries; hooks concat per event); ownership
  of what ai-dotfiles wrote is tracked so `remove` cleans up only its
  own additions.
- **MCP servers** — domains may ship `mcp.fragment.json` to declare MCP
  servers. For Claude Code, the CLI merges them into `<project>/.mcp.json`
  and adds `mcp__<server>__*` permissions to `settings.json`. Codex, DSH
  and Pi use their native MCP configuration.
- **Gitignore sync** — the CLI keeps a managed block inside
  `<project>/.gitignore` listing every vendored symlink under `.claude/`,
  so per-machine paths never land in git history. Opt out with
  `--no-gitignore` or `"manage_gitignore": false` in the manifest.

## Multi-target support

Set `targets` in `ai-dotfiles.json` or `global.json` to render the catalog for
the selected CLIs (absent → `["claude"]`). All four targets are available
in both scopes.

```json
{
  "packages": ["@gitflow"],
  "targets": ["claude", "codex", "dsh", "pi"]
}
```

`ai-dotfiles install` uses these formats for the resources in selected packages:

| Catalog element | Claude Code | Codex CLI | DSH | Pi |
|-----------------|-------------|-----------|-----|----|
| `commit` skill from `@gitflow` | `.claude/skills/commit/` → symlink/copy | `.agents/skills/commit/` — generated `SKILL.md` + copied support | `.dsh/skills/commit/` — whole native bundle, link/copy | `skills/commit/` — whole bundle symlink |
| `agent:reviewer` | `.claude/agents/reviewer.md` → symlink/copy | `.codex/agents/reviewer.toml` | Named stock child tool `ai_dotfiles_agent_reviewer` | `ai_dotfiles_agent` with `name: reviewer` |
| Rules | `.claude/rules/<name>.md` | [Codex rule classes](#codex-rule-support) | Shared always-on blocks or DSH-only literal sections; path gaps reported | Managed system prompt extension |
| Command hooks | `.claude/settings.json` | `.codex/hooks.json` (twin events; `if` dropped) | Combined owned `hooks.json`, seven native events | `extensions/ai-dotfiles-hooks.js` for supported hooks |
| `settings.fragment.json` | Deep merge | Managed config, hooks and bounded exec rules | Supported env + exact whole-tool deny/ask; other fields reported | Supported hooks |
| `mcp.fragment.json` | Project `.mcp.json` | `[mcp_servers]` in `config.toml` | Native stdio/Streamable HTTP client rows | `mcp.json` with stdio or Streamable HTTP entries |
| `dsh.fragment.json` | Not consumed | Not consumed | Native JSON patch array; whole `config` replacement | Not consumed |

Every generated Codex file carries `# managed-by: ai-dotfiles` and
`# source-sha256: <hex>` (hash of the source catalog file). `ai-dotfiles status`
reports `STALE (source changed)` when the source changes; `ai-dotfiles install`
regenerates the file. User-authored files in the same directories are never
touched.

`install --prune` also removes managed Codex artefacts no longer in the manifest.

Catalog skill/agent source errors are isolated per Codex artefact during
`install`, `add` and `reconcile`, in project and global scope. Healthy siblings
continue; failed sources are reported as `SKIPPED ERROR` and the result as
`PARTIAL`. A failed refresh preserves a previously owned, still-requested Codex
artefact, including during `--prune`. Repair the original source and rerun the
command. `--strict` refuses these source errors before target writes;
`reconcile --check --strict` provides a read-only CI gate. Foreign destinations
and write failures remain fatal. Validation follows each target's supported
format; the Claude target does not use DSH's syntax validator.

`install -g`, `add -g`, `remove -g`, `status -g` and `reconcile -g` honour
`global.json` targets: Codex uses `$CODEX_HOME`, DSH uses `$DSH_HOME` (default
`~/.dsh`). Global native DSH skills live in `$DSH_HOME/skills`; owned composition
and resources live under `$DSH_HOME/ai-dotfiles`. Shared user instructions use
marker blocks in `$DSH_HOME/AGENTS.md`. Pi uses the native user profile
described in [Pi global installation](#pi-global-installation).

### DeepSeek Harness activation

Use a separately installed official **`@deepseek-ai/dsh@0.2.0-rc.2`** and an
existing configured native profile. The launcher does not install a runtime,
create/repair profiles or rewrite native user configuration:

```bash
ai-dotfiles install                         # manifest includes "dsh"
ai-dotfiles migrate --to dsh --dry-run        # optional project-local plan
ai-dotfiles migrate --to dsh                 # optional local adoption
ai-dotfiles reconcile --check                # read-only drift gate
ai-dotfiles dsh launch --profile headless "run the tests"
# Equivalent profile shorthand: ai-dotfiles dsh launch headless "run the tests"
ai-dotfiles dsh launch --profile web --port 8080 --no-open
```

Put managed `--strict` before `--profile NAME`, shorthand or native flags when
partial activation must be refused. Leading `--profile NAME` (or shorthand) and
repeatable `--patch PATH` precede verbatim native app argv. Layers are bundles →
profile → home → managed global → managed project → explicit CLI patches.
Native patches replace **whole configs**, and CLI overrides take precedence
over native UI-persisted settings.
Project managed names win over global; user collisions refuse activation.

The same native host audits all required managed rows/tools in the selected tree
before Ready or a turn. Stock children retain parent services/current model;
Claude aliases inherit with `MODEL_UNMAPPED` provenance. RC2 headless requires a
preset-free profile (`COMPOSITION_NOT_SELECTED` otherwise); preset-aware Web was
verified. Native HMR is disabled: restart after managed updates or changing
projects. One process retains its launching project's MCP/hooks/agents; Web
switching is not hard isolation.

Read the [DSH guide](docs/dsh-target.md) for paths, native fragment examples,
permissions, all hook/MCP/rule limits, source ownership and reconciliation.

### Pi global installation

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
| `extensions/ai-dotfiles-rules.js` and `ai-dotfiles/rules.json` | Catalog rules for the system prompt |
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

### Pi project installation

With `@gitflow` in your catalog and Pi installed separately, run these
commands from the root of a new project. The native integration was tested
with Pi 1.6.1.

```bash
ai-dotfiles init --target pi
ai-dotfiles add @gitflow
ai-dotfiles install
ai-dotfiles status
ai-dotfiles reconcile --check --strict
```

`init --target pi` creates a manifest with `"targets": ["pi"]`. In an existing
project, add `"pi"` to the project manifest's `targets` before running
`install`. Include `"claude"` explicitly if the project relied on the default
and you want both targets. `@gitflow` provides the `commit` skill.

| Project path | What ai-dotfiles installs |
|--------------|--------------------------|
| `.pi/skills/<name>/` | A symlink to the complete catalog skill bundle, including its references and scripts, regardless of `link_mode` |
| `.pi/extensions/ai-dotfiles-agents.js` and `.pi/ai-dotfiles/agents.json` | Agent tool and project role registry |
| `.pi/extensions/ai-dotfiles-rules.js` and `.pi/ai-dotfiles/rules.json` | Catalog rules for the system prompt |
| `.pi/extensions/ai-dotfiles-hooks.js` | A bridge for the supported `@gitflow` and `@taskmanager` hooks |
| `.pi/mcp.json` | Owned MCP server entries from installed domains for stdio or Streamable HTTP |

`.pi/.ai-dotfiles-ownership.json` records which resources the CLI can refresh
or retire. Replacing an owned symlink or generated extension, editing a
managed MCP entry, or colliding with a user-owned name causes a conflict.
For managed changes, edit the catalog source and run `ai-dotfiles reconcile`.
To disable the target, remove `"pi"` from `targets` and run the same command.
The managed `.gitignore` block covers owned Pi links, generated hooks, agents and rules, the
ownership file and fully generated MCP configuration. It keeps user-authored
skills and shared MCP files visible to Git.

Claude permissions, other settings, arbitrary hooks and local Claude migration are outside its scope.
The bridge runs on model tool events in a trusted Pi session. For example,
the Taskmanager collision check can block a model Bash call and the Gitflow
PR review hook can add context after successful PR creation.

Start `pi` from the project root and review the native trust prompt. Use
`/trust` inside Pi to save trust for this project. `pi --approve` trusts project
resources for one run; `pi --no-approve` skips them for one run. The provider IDs
`openai-codex`, `deepseek`, `zai` and `kimi-coding` were checked in an isolated
Pi profile. Configure and authenticate the model you intend to use in Pi.
[Pi project trust](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/docs/security.md#understand-project-trust)

If `tm` or `pr-loop` is missing inside Pi, add the storage `bin/` directory
(default `~/.ai-dotfiles/bin`) to the launching shell's `PATH` and restart Pi.
If `uv` chose an interpreter older than a domain supports, set `UV_PYTHON` to a
supported interpreter and rerun `ai-dotfiles install` after removing that
domain's failed virtual environment from the storage `venvs/` directory.

#### Verify Playwright and Storybook MCP

For Playwright, pin `@playwright/mcp` in the project's dev dependencies
(tested with `0.0.86`), install the project dependencies with pnpm, and ensure
the Chromium browser selected by Playwright MCP can launch. For Storybook,
install and register a compatible `@storybook/addon-mcp` in the project, then
start Storybook on port 6006 so `http://localhost:6006/mcp` is available.
[Playwright MCP 0.0.86 release](https://github.com/microsoft/playwright-mcp/releases/tag/v0.0.86),
[Storybook MCP setup](https://storybook.js.org/docs/11/ai/reference/mcp-server/)

```bash
ai-dotfiles add @playwright-e2e @storybook
ai-dotfiles install
ai-dotfiles status
ai-dotfiles reconcile --check --strict
pi mcp list --json
```

`status` and `reconcile --check --strict` inspect installed files and drift.
`pi mcp list --json` uses the saved trust decision and connects to every
enabled server. Check that both `playwright` and `storybook` appear with
`state: connected` and review `errors`. A zero exit code can also include
disabled servers or omit project servers if trust is pending.

In the trusted session, use Pi's default `codemode` exposure to call a tool
from each server. For example, have Pi navigate to a local page with
`mcp__playwright__browser_navigate` and check the page title and snapshot.
Find an available Storybook tool via `/mcp` or `searchTools()` in `codemode`
and check its result. The integration checks returned a Playwright snapshot
and Storybook instructions from `mcp__storybook__get_storybook_story_instructions`
using Storybook and its MCP addon at version `10.6.9`.

## Copy mode for the Claude target (`link_mode`)

By default the Claude target writes `.claude/skills/`, `.claude/agents/` and
`.claude/rules/` as **symlinks** into `~/.ai-dotfiles/catalog/` — a live view of
the catalog. On Linux and WSL that is the right choice.

It breaks on a **native-Windows host whose catalog lives in WSL**: native Windows
cannot resolve a symlink that points into the WSL filesystem, so every `.claude/`
entry appears broken / 0-byte to a native-Windows Claude Code.

Set `link_mode` in `ai-dotfiles.json` to opt into copying real files instead:

```json
{
  "packages": ["@gitflow"],
  "link_mode": "copy"
}
```

| `link_mode` | Behaviour |
|-------------|-----------|
| `"symlink"` | Default. `.claude/` entries are symlinks into the catalog. |
| `"copy"` | `.claude/` entries are real copied files — fully self-contained, resolvable by any host. |

An absent `link_mode` field resolves to `"symlink"`, so every existing manifest
keeps byte-identical behaviour; an unknown value is rejected.

A copy is a **snapshot**, not a live view — unlike a symlink it does not track the
catalog. After a catalog change (a `pull`, an edit, a vendored update) re-run
`ai-dotfiles install` to refresh the copies. `remove` and `install --prune` clean
up stale copies; a `.ai-dotfiles-copies.json` sidecar under `.claude/` records
which entries are ai-dotfiles-managed, so user-authored files are never deleted.
`ai-dotfiles status` reports copies as `OK (copied)`.

`link_mode` is **project-scoped only** — `-g` commands always symlink, since the
global `~/.claude/` sits next to the catalog.

The DSH project target also preserves this manifest mode for complete skill
bundles, local migration and fresh managed launch. Its provenance inventory
protects foreign/modified outputs; generated resources are owned separately.

### Codex rule support

A catalog rule has no single Codex equivalent. `install` reads two optional
frontmatter fields on each rule file and dispatches to one of three surfaces:

| Rule frontmatter | Classification | Codex output |
|-----------------|---------------|--------------|
| `always_on: true` | Always-on | Managed block in the project-root `AGENTS.md` |
| `paths: [src/**, tests/**]` | Path-scoped | Managed block in `src/AGENTS.md` and `tests/AGENTS.md`; Codex activates it via its root→cwd walk |
| Neither field (default) | Description-only | Synthetic Codex-only skill `rule-<name>` under `.agents/skills/rule-<name>/` |

**Classification priority**: `paths:` wins over `always_on:` when both are set.

`AGENTS.md` blocks are owned by ai-dotfiles via HTML-comment markers
(`<!-- ai-dotfiles:rule:<name> START/END -->`). `remove` strips only those
markers; user-authored text in `AGENTS.md` is preserved. An `AGENTS.md` left
empty after the strip is deleted. `install --prune` removes orphaned blocks and
orphaned `rule-<name>` skills.

`ai-dotfiles status` reports the block presence for always-on / path-scoped
rules (`rules/<name> -> AGENTS.md`) and drift for description-only rule skills
(`skills/rule-<name>`).

The synthetic `rule-<name>` skill is **Codex-only**: the same rule still
symlinks into `.claude/rules/` for the Claude target.

To control where a rule lands for Codex, add `always_on:` or `paths:` to its
YAML frontmatter:

```yaml
---
always_on: true   # always active — lands in the project-root AGENTS.md
---
```

```yaml
---
paths:            # conditional — lands in src/AGENTS.md and tests/AGENTS.md
  - src/**
  - tests/**
---
```

Without either field the rule becomes a `rule-<name>` skill (Codex loads it on
demand via its description). This is the default for any existing catalog rule
that has not yet been migrated.

### Codex config.toml and MCP support

Domain `settings.fragment.json` and `mcp.fragment.json` are translated into
`.codex/config.toml` by `install`, `add`, and `remove`.

**Settings — `[ai_dotfiles]` table**

Keys with a Codex `config.toml` equivalent land in the `[ai_dotfiles]` managed
table, wrapped in marker comments so the region is clearly owned:

```toml
# >>> ai-dotfiles managed (config) — do not edit by hand >>>
[ai_dotfiles.permissions]
allow = ["Bash(git:*)"]
deny = []

[ai_dotfiles.sandbox]
network = false
# <<< ai-dotfiles managed (config) <<<
```

- `permissions` — the `allow` / `deny` / `ask` lists from the fragment land
  under `[ai_dotfiles.permissions]`, concat-deduped across all installed domains.
- `sandbox` — the fragment's `sandbox` object lands under `[ai_dotfiles.sandbox]`
  (last installed domain wins on conflict).
- `hooks` — emitted to `.codex/hooks.json` (Codex's lifecycle-hook harness), a
  separate file from `config.toml`. Only events with a Codex twin are written;
  Claude's per-handler `if` command-glob guard is dropped (Codex matches on the
  tool name via `matcher`). `$CLAUDE_PROJECT_DIR/...` becomes a relative path:
  Codex runs hooks from the session root and supplies no project-root env variable.

**MCP — `[mcp_servers]` table**

Each server declared in a domain's `mcp.fragment.json` is written as a
`[mcp_servers.<name>]` sub-table in `.codex/config.toml`. The Codex
`[mcp_servers.<name>]` shape uses the same keys as the Claude `.mcp.json` shape
(`command`, `args`, `env`, `type`, `url`); the only difference is the container
format. Keys with a `null` value are dropped (TOML has no null).

Domain-owned server names are tracked in `.codex/.ai-dotfiles-mcp-ownership.json`
so that `remove` strips only domain-contributed servers. User-authored entries in
`[mcp_servers]` are preserved across every `add`, `remove`, and `install`. A name
collision — where a domain declares a server name the user already hand-authored —
keeps the user's version and prints a warning.

**Shared file**

The `[ai_dotfiles]` (settings) and `[mcp_servers]` (MCP) regions coexist in
`.codex/config.toml`. Each writer touches only its own top-level table; all other
tables, including user-authored ones, survive untouched.

`remove` rebuilds both regions from the remaining installed domains, and deletes
the file entirely if it would be left empty.

## Migrating local elements to Codex

`install` renders only **catalog** elements for Codex. A project's own
hand-authored `.claude/` skills/agents/rules — real files, not catalog
symlinks, not in the manifest — are invisible to it. `ai-dotfiles migrate`
carries them to Codex, following "symlink where the format is unchanged, render
where it changes":

- **skill** → relative symlink `.agents/skills/<name>` → `../../.claude/skills/<name>`
  (auto-fresh) when the raw `SKILL.md` is within Codex's 1024-char `description`
  cap and the name is valid hyphen-case; otherwise rendered with the
  first-sentence trim;
- **agent** → `.codex/agents/<name>.toml`; **rule** → synthetic `rule-<name>`
  skill or `AGENTS.md` block;
- **`CLAUDE.md`** stays canonical — Codex reads it via
  `project_doc_fallback_filenames = ["CLAUDE.md"]` (no rendered copy). Codex
  honours a project-scoped `.codex/config.toml` only once the project is
  *trusted*;
- user-authored `.mcp.json` servers → `[mcp_servers]`.

```bash
ai-dotfiles migrate --dry-run   # plan + classify (MECHANICAL/REFACTOR); list Claude-only surfaces
ai-dotfiles migrate             # apply
ai-dotfiles reconcile --check   # CI gate: exit non-zero on any stale/missing Codex artefact
ai-dotfiles reconcile           # regenerate stale/missing artefacts
```

Migrated artefacts are recorded in `.codex/.ai-dotfiles-local.json` so
`install --prune` keeps them; `ai-dotfiles status` lists local elements and
whether each is migrated. Surfaces with no Codex home (`.claude/workflows/`,
`.claude/commands/`) are reported, not silently dropped.

## Element Format

Packages in the manifest use these shapes:

| Format        | Resolves to                    |
|---------------|--------------------------------|
| `@domain`     | `catalog/<domain>/`            |
| `skill:name`  | `catalog/skills/<name>/`       |
| `agent:name`  | `catalog/agents/<name>.md`     |
| `rule:name`   | `catalog/rules/<name>.md`      |

A domain bundles any combination of skills, agents, rules and hooks under one
name. Standalone elements (`skill:`, `agent:`, `rule:`) live at the top level
of the catalog and can be added individually.

## Commands

Run `ai-dotfiles <command> --help` for full options.

### Project / global

| Command | Description |
|---------|-------------|
| `init [--target pi]`             | Create `ai-dotfiles.json` in the current project |
| `init -g`                        | Create global storage at `~/.ai-dotfiles/` and link `~/.claude/` |
| `init -g --from <git-url>`       | Clone an existing storage repo into `~/.ai-dotfiles/` |
| `add [-g] [--strict] PACKAGES...` | Add packages and refresh selected project/global targets |
| `remove [-g] [--force] [--strict] PACKAGES...` | Remove packages and retire their owned target outputs |
| `install [--prune] [--strict-deps] [--strict]` | Refresh selected project targets; prune proven owned stale outputs |
| `install -g [--prune] [--strict-deps] [--strict]` | Refresh selected global targets |
| `install -g --enable-target pi [--strict-deps]` | Select Pi globally and publish its owned profile resources |
| `install -g --disable-target pi` | Drop the global Pi selector and retire its owned profile resources |
| `list`                           | List installed packages (project) |
| `list -g`                        | List installed packages (global) |
| `list --available`               | List everything available in the catalog |
| `status [-g]`                    | Show target health/drift, settings and project-local classifications |
| `migrate [--to codex\|dsh] [--dry-run] [--strict]` | Carry project-local `.claude/` elements; default Codex, `--strict` requires DSH, no global mode |
| `reconcile [-g] [--check] [--strict]` | Refresh Codex, DSH and Pi resources in the selected scope, including retirement. `--check` writes nothing |
| `dsh launch [--strict] --profile NAME [--patch PATH ...] [APP_ARGS...]` | Audited launch of an existing official RC2 profile; NAME shorthand also accepted |
| `update`                         | Refresh CLI-managed files inside storage (today: the built-in `ai-dotfiles` skill) |
| `pull [--rebase]`                 | Update the catalog storage repo; run install afterwards |
| `completion install [--shell bash\|zsh] [--print]` | Install tab completion into `~/.bashrc` / `~/.zshrc` (auto-detects shell from `$SHELL`) |
| `completion uninstall [--shell bash\|zsh]` | Remove the completion block and delete the cached script |

### Elements

| Command | Description |
|---------|-------------|
| `create skill\|agent\|rule NAME` | Scaffold a standalone element in `catalog/` |
| `delete skill\|agent\|rule NAME` | Remove a standalone element from `catalog/` |

### Domains

| Command | Description |
|---------|-------------|
| `domain create NAME`                         | Create an empty domain at `catalog/<NAME>/` |
| `domain delete NAME`                         | Delete the domain directory |
| `domain list NAME`                           | List contents of a domain |
| `domain add NAME ELEMENT_TYPE ELEMENT_NAME`  | Scaffold and refresh selected global/current-project target outputs |
| `domain remove NAME ELEMENT_TYPE ELEMENT_NAME` | Retire owned outputs before deleting the original; restore it on refusal |

`ELEMENT_TYPE` is `skill`, `agent` or `rule`. Other projects refresh on their next
`install`. `update`, vendor installation and `pull` remain catalog-only workflows;
restart managed DSH after refreshing installed outputs.

> Need an opinionated bundle of several elements? Create a meta-domain:
> `ai-dotfiles domain create my-stack`, edit its `domain.json` to list
> `depends: ["@python", "@gitflow", "skill:code-review"]`, then
> `ai-dotfiles add @my-stack`. The transitive closure is pulled in for
> you. There is no separate `stack` command.

### Vendoring

Third-party skills, agents and rules are fetched through named vendor
plugins. Each vendor knows how to talk to one source (GitHub, the
`skills` npm CLI, ...) and drops the result into the shared
`catalog/`. The command tree is built dynamically from the vendor
registry, so `vendor --help` always lists every vendor currently
available.

#### Command tree

| Command | Description |
|---------|-------------|
| `vendor list`                                     | Registered vendors + dependency status (with install URL for any missing dep). |
| `vendor installed`                                | List every item in the catalog that was added by a vendor (reads `.source`) |
| `vendor remove <name>`                            | Delete a vendored catalog entry by name (no-op for bare `.claude/` symlinks) |
| `vendor search <query> [-v NAME ...] [--limit N]` | Aggregated search across every vendor whose deps are installed; results grouped by vendor. |
| `vendor github install <url> [--force]`           | Sparse-clone a GitHub subtree into the catalog |
| `vendor github list <url>`                        | List the top-level entries the URL exposes |
| `vendor github deps check`                        | Check that `git` is on `PATH` |
| `vendor skills_sh install <source> [--force] [--select a,b]` | Install skills via the upstream `skills` npm CLI |
| `vendor skills_sh list <source>`                  | List skills a source exposes |
| `vendor skills_sh search <query>`                 | Search the skills.sh marketplace by keyword |
| `vendor skills_sh deps check`                     | Check that `npx` / Node.js is on `PATH` |
| `vendor paks install <source> [--force]`          | Install a skill from the paks registry |
| `vendor paks list <source>`                       | Echo the source back (paks models one source as one skill) |
| `vendor paks search <query>`                      | Search the paks registry by keyword |
| `vendor paks deps check`                          | Check that the `paks` binary is on `PATH` |
| `vendor buildwithclaude install <name> [--force]` | Install a skill from the buildwithclaude catalog |
| `vendor buildwithclaude list <name>`              | Echo the skill name back |
| `vendor buildwithclaude search <query>`           | Search the cached buildwithclaude catalog by keyword |
| `vendor buildwithclaude refresh [--force]`        | Re-fetch the catalog cache (24h TTL) |
| `vendor buildwithclaude deps check`               | Check that `git` is on `PATH` |
| `vendor tonsofskills install <name> [--force]`    | Install a skill from the tonsofskills catalog |
| `vendor tonsofskills list <name>`                 | Echo the skill name back |
| `vendor tonsofskills search <query>`              | Search the cached tonsofskills catalog by keyword |
| `vendor tonsofskills refresh [--force]`           | Re-fetch the catalog cache (24h TTL) |
| `vendor tonsofskills deps check`                  | Check that `git` is on `PATH` |
| `vendor mattpocock install\|list <name>`            | Fetch or list Matt Pocock's catalog skill (`install` accepts `--force`) |
| `vendor mattpocock search <query>`                 | Search the cached catalog |
| `vendor mattpocock refresh [--force]`              | Re-fetch the catalog cache (24h TTL) |
| `vendor mattpocock deps check`                     | Check that `git` is on `PATH` |
| `vendor printingpress install\|list <name>`        | Fetch or list printingpress skills (`install` accepts `--force`) |
| `vendor printingpress search <query>`              | Search the cached catalog |
| `vendor printingpress refresh [--force]`           | Re-fetch the catalog cache (24h TTL) |
| `vendor printingpress deps check`                  | Check that `git` is on `PATH` |

After a successful `install`, the item is written to
`catalog/<kind>s/<name>/` alongside a `.source` file recording the
vendor, origin, fetch date and detected license. The CLI prints the
`ai-dotfiles add` command needed to link it into a project or global
manifest.

#### Example: GitHub

```bash
ai-dotfiles vendor github install \
  https://github.com/anthropics/skills/tree/main/skills/pdf
ai-dotfiles add skill:pdf
```

`vendor github` accepts either a repo root URL or a `/tree/<branch>/<subpath>`
URL; the element kind (skill/agent/rule) is auto-detected from the
fetched content.

#### Example: skills.sh

```bash
# One-time: install Node.js so `npx` is on PATH (https://nodejs.org/)
ai-dotfiles vendor skills_sh deps check

# Search the skills.sh marketplace
ai-dotfiles vendor skills_sh search react

# Enumerate what a specific source exposes
ai-dotfiles vendor skills_sh list vercel-labs/agent-skills

# Install a subset
ai-dotfiles vendor skills_sh install vercel-labs/agent-skills --select deploy-to-vercel
ai-dotfiles add skill:deploy-to-vercel
```

#### Example: paks

```bash
# One-time: install paks (https://paks.stakpak.dev)
brew tap stakpak/stakpak && brew install paks

# Check it's wired up
ai-dotfiles vendor paks deps check

# Search the paks registry
ai-dotfiles vendor paks search kubernetes

# Install one skill (paks = one source, one skill)
ai-dotfiles vendor paks install kubernetes-deploy
ai-dotfiles add skill:kubernetes-deploy
```

#### Example: buildwithclaude

```bash
# One-off: prime the catalog cache (git clone, ~1 min)
ai-dotfiles vendor buildwithclaude refresh

# Search the cached catalog
ai-dotfiles vendor buildwithclaude search typescript

# Install one skill
ai-dotfiles vendor buildwithclaude install mcp-builder
ai-dotfiles add skill:mcp-builder
```

The catalog is mirrored under `~/.ai-dotfiles/.vendor-cache/` with a
24h TTL; `search`/`install` auto-refresh when stale, or you can force
it with `vendor buildwithclaude refresh --force`.

#### Example: tonsofskills

```bash
ai-dotfiles vendor tonsofskills refresh   # slow first time: 20k files
ai-dotfiles vendor tonsofskills search kubernetes
ai-dotfiles vendor tonsofskills install generating-database-seed-data
ai-dotfiles add skill:generating-database-seed-data
```

The upstream repo keeps a large `backups/` tree of historical
snapshots; the vendor scans only the live `plugins/` subtree, so
search results map to the actual curated catalog.

#### Example: aggregated search

```bash
ai-dotfiles vendor list              # see which vendors are ready
ai-dotfiles vendor search git        # query every active vendor
ai-dotfiles vendor search git --limit 5
ai-dotfiles vendor search git -v buildwithclaude -v tonsofskills
```

Vendors with missing deps are shown as `skipped (deps missing: ...)`
with the install URL. Vendors without a `search` capability (e.g.
`github`) are omitted silently.

## Storage Structure

```
~/.ai-dotfiles/
├── catalog/
│   ├── <domain>/           # e.g. python/, frontend/
│   │   ├── domain.json              # name, description, depends, requires
│   │   ├── settings.fragment.json   # Claude Code config (optional)
│   │   ├── mcp.fragment.json        # MCP servers (optional)
│   │   ├── skills/
│   │   ├── agents/
│   │   ├── rules/
│   │   └── hooks/
│   ├── skills/<name>/      # standalone skills
│   ├── agents/<name>.md    # standalone agents
│   └── rules/<name>.md     # standalone rules
├── global/                 # files symlinked into ~/.claude/
└── global.json             # manifest for selected user-scope targets
```

## Configuration

| Setting          | Value              |
|------------------|--------------------|
| Storage path     | `~/.ai-dotfiles/`  |
| Override         | `AI_DOTFILES_HOME` |
| Project manifest | `ai-dotfiles.json` |
| Global manifest  | `~/.ai-dotfiles/global.json` |
| Project config   | `<project>/.claude/` |
| Global config    | `~/.claude/` |
| Codex user root  | `$CODEX_HOME` (default `~/.codex`) |
| DSH user root    | `$DSH_HOME` (default `~/.dsh`) |
| DSH project root | `<manifest-root>/.dsh/` |
| Pi user root     | `$PI_CODING_AGENT_DIR` (default `~/.pi/agent`) |
| Pi project root  | `<manifest-root>/.pi/` |

Set `AI_DOTFILES_HOME` to relocate the storage root (useful for testing or
isolating multiple configurations).

## Development

```bash
poetry install
poetry run pytest                       # full test suite
poetry run pytest --cov                 # with coverage (>= 80% required)
poetry run mypy src/                    # type check (strict)
poetry run ruff check src/ tests/       # lint
poetry run black src/ tests/            # format
poetry run pre-commit run --all-files   # everything at once
```

### Install the dev version on `PATH`

Expose the working tree as a global `ai-dotfiles` command — edits under `src/`
are picked up without reinstalling.

With `uv`:

```bash
uv tool install --editable .
# uninstall: uv tool uninstall ai-dotfiles
```

With `pipx`:

```bash
pipx install --editable .
# uninstall: pipx uninstall ai-dotfiles
```

Both place the entry point in `~/.local/bin/ai-dotfiles`; make sure that
directory is on your `PATH`.

Conventional commits (`feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `chore:`)
are enforced via `commitizen`.

## Known limitations

- `init -g --from` clones the storage repo but does not verify its layout; an
  unrelated repo will be accepted and may produce confusing errors on first
  `install`.
- Vendor plugins have opt-in runtime dependencies: `vendor github`,
  `vendor buildwithclaude`, `vendor tonsofskills` need `git` on `PATH`;
  `vendor skills_sh` needs Node.js / `npx`; `vendor paks` needs the
  `paks` binary. Install them manually following the URL printed by
  `ai-dotfiles vendor <vendor> deps check`; the core CLI itself has no
  external runtime dependencies.
- Marketplace-backed vendors (`buildwithclaude`, `tonsofskills`) keep a
  local catalog mirror under `~/.ai-dotfiles/.vendor-cache/` (24h TTL).
  `rm -rf ~/.ai-dotfiles/.vendor-cache/` is safe to free disk.
- Offline mode works against the last successful `refresh`; if the
  cache is empty and the machine is offline, `search`/`install` fail
  with a git-error.
- Plugin-level extras (hooks, agents bundled in plugins) are not
  imported by the marketplace vendors — we extract `SKILL.md`
  directories only.
- No auto-update for vendored items yet — re-run `vendor <v> install --force`
  to refresh a catalog entry in place.
- `vendor remove <name>` only deletes the catalog entry; if the item is
  already symlinked from an active project or global manifest, first run
  `ai-dotfiles remove <kind>:<name>` to detach the symlinks, then
  `vendor remove`.
- `vendor skills_sh` does not propagate the upstream CLI's rich
  interactive UI to stdout — only the parsed list of skills (for `list`)
  and final placement path (for `install`) are shown.
- `init -g` is not safe to run under `poetry run` with a `HOME` override
  (Poetry itself stores its virtualenvs under the real `$HOME`). To isolate
  the command for testing, either invoke the installed entry point directly
  (e.g. `HOME=$TMP/home ai-dotfiles init -g`) or set `$AI_DOTFILES_HOME`
  only and let `~/.claude/` be re-linked.
- The Claude target uses symlinks by default. On a native-Windows host whose
  catalog lives in WSL, set `"link_mode": "copy"` in `ai-dotfiles.json` so
  `.claude/` holds real copied files instead — see
  [Copy mode for the Claude target](#copy-mode-for-the-claude-target-link_mode).
- Codex hooks translate only supported twin events; commands are cwd-relative,
  and domain scripts still need their referenced Claude resource paths available.
- DSH is a bounded RC2 adapter. Path-rule activation, constrained/unknown
  permissions, SSE/MCP prompts and incompatible hook behavior are reported rather
  than approximated. Whole-tool deny/ask never selects full access; allow entries
  grant nothing. Child tool filters are not a security boundary. Unproven local
  aggregate env/scalar origin remains `LOCAL_ORIGINAL_UNPROVEN`. See the complete
  [DSH compatibility matrix](docs/dsh-target.md#compatibility-matrix).
- DSH source/adaptation errors are isolated by default: healthy contributions
  install and launch, while rejected entries are listed as `SKIPPED ERROR` and
  activation is `PARTIAL`. Skipped hooks and permission restrictions are not
  enforced. Use `--strict` to refuse partial activation, or
  `reconcile --check --strict` for CI. Foreign ownership, source-custody and
  native runtime/audit failures remain fatal; no extra permissions are granted.

## License

MIT
