---
id: ai-da8nc
kind: epic
status: backlog
created_at: '2026-12-03T19:37:53+00:00'
success_metrics:
- Global Pi installation registers catalog skills, supported hooks, and MCP.
- Enabling or disabling Pi changes only that target and its owned resources.
- Project Pi behavior and existing global targets pass regression checks.
out_of_scope:
- Adding native Pi adapters for catalog agents and rules.
- Migrating unmanaged credentials, settings, or resources.
- Extending the existing catalog hook allowlist or MCP translation contract.
status_history:
- at: '2026-12-03T19:37:53+00:00'
  status: backlog
---

# Global Pi catalog installation

## Intake

давай запланируем и реализуем поддержку pi для глобального скоупа и добавь pi в global.json

## Why

Pi discovers user skills without a per-project install or a launch flag. The CLI
currently supports Pi only as a project target, even though `skill:cc-review`
is already in the global manifest. Adding the target must publish the selected
bundles to the native profile and keep subsequent global operations consistent.
Pi also discovers user extensions and user MCP entries from that profile.
The global installation must deliver the same supported catalog hook handlers
and MCP translations that the CLI already provides per project.

## Goal and success metrics

- In a disposable catalog and profile, one CLI command sets `pi` in the
  existing global manifest exactly once. It preserves all existing keys and
  target/package order, and installs the selected Pi resources.
- Pi 1.6.1 RPC in an unrelated untrusted directory registers the global
  `cc-review` bundle without `--skill`. The same check works with the native
  `PI_CODING_AGENT_DIR` profile override and a catalog path containing spaces.
  When both scopes link the same bundle, Pi deduplicates its real path. When
  their bundles have equal names and different paths, Pi selects the trusted
  project bundle and reports its native name collision. Test the precedence.
- Pi 1.6.1 loads the generated global hook extension without `--extension`.
  A local fixture exercises the supported handlers in a trusted directory and
  verifies the trust guard in an untrusted directory. With both managed scopes
  installed, a matching handler runs once per event and handlers available in
  only one scope still run there. User-modified or foreign project code
  remains under native Pi loading and outside managed deduplication.
- Native `pi mcp list` in a clean unrelated directory lists a fixture MCP
  server from the global installation. A local stdio fixture proves it can
  connect in a Pi session. With both scopes, test Pi's same-name precedence,
  normalized-name collisions and preservation of foreign profile entries.
  Run discovery with a temporary HOME using the default profile and with
  `PI_CODING_AGENT_DIR` overridden. Inspect the live Pi discovery result for
  enabled resources because the profile can use native filters.
- `install -g`, package `add -g` and `remove -g`, `status -g` and
  `reconcile -g [--check]` agree on owned files, drift and removal. Repeat runs
  are idempotent. `domain add` and `domain remove` refresh an installed global
  domain's resources. Local Pi resources, directory/file collisions and
  concurrent user edits are covered by tests. Existing projects and other
  targets retain their lifecycle and paths.
- At the live step, the installed CLI applies the global opt-in and Pi
  registers `cc-review` in the user's profile. Compare the before/after global
  manifest semantically; the only intended value change is adding `pi`.

## Out of scope

Native Pi adapters for catalog agents and rules, adoption of foreign resources,
changes to Pi credentials or unmanaged configuration, arbitrary Claude hook
translation, additional MCP transports or credential mappings, and project
manifest migration.

## Pre-decided decisions

1. User-scope resources for this delivery — time — **Скиллы, хуки и MCP**,
   answered by owner at Q2 [ai-da8nc-1](../decisions/ai-da8nc-1_owner-decision.md).
   User skills and MCP are available without project trust. The installed hook
   adapter keeps the existing runtime trust check for repository operations.
   The same managed hook ID executes once per event. A trusted managed
   project adapter takes precedence for IDs available in both scopes, and
   the global adapter supplies the remaining selected IDs.
2. Global target controls for an existing manifest — ux — **Флаг установки**,
   applied recommendation; `answer.by: agent`; veto until `q3:ai-da8nc`;
   [ai-da8nc-3](../decisions/ai-da8nc-3_owner-decision.md).
   Use `install -g --enable-target pi` and the paired
   `--disable-target pi` for one-target changes. Preserve ordinary `install -g`
   behavior for the selected targets, including honoring an already present
   `pi` selector. `init --target pi` remains the project scaffold option.
   A manifest without `targets` retains implicit Claude when Pi is added, so
   the written targets become `["claude", "pi"]`. For one-target opt-in,
   expand dependencies in memory while preserving the original packages
   array. Respect `--strict-deps` by failing before any writes when requested
   and dependencies are missing.
   The existing empty target list is valid, so disabling Pi from `["pi"]`
   writes `[]`. Disabling an absent Pi selector leaves manifest bytes intact
   and cleans up any Pi-owned leftovers. Simultaneous enable and disable or
   use outside global scope is a CLI usage error before writes.
3. Use Pi's native agent directory and original catalog bundles — none —
   decided by agent. Resolve `PI_CODING_AGENT_DIR` first, default to the platform
   home Pi agent directory, and place owned bundle links under `skills/`.
4. Keep ownership and path validation per scope — none — decided by agent.
   Reuse Pi's catalog validation, ownership checks and guarded publication.
   Write outputs through Pi's existing guarded rollback. Stage the manifest
   replacement beside the manifest and publish it last while its own original
   and the Pi rollback journal are held. Apply the same descriptor-pinned
   capture, captured snapshot verification and exclusive publication used by
   `_move_leaf`, `_matches_captured` and `_publish_new`. Fault-inject a late
   manifest failure and a competing creator at the publication boundary.
   A failed manifest replace restores prior Pi resources. A concurrent
   manifest change stays intact and fails the opt-in. If recovery encounters
   an independently replaced destination, preserve custody and report the
   existing transaction recovery path. Stage files on their destination's
   filesystem.
5. On substantiated PR CI infrastructure failures — time — **Один повтор после
   проверки очереди**, answered by owner at Q2
   [ai-da8nc-2](../decisions/ai-da8nc-2_owner-decision.md). Confirmed as a standing
   rule for future `ci-infra-retry` questions in the CLI project.
6. One CLI PR, cut before the live install rehearsal — none — decided by agent.
   Use the merged CLI revision, verify its version/source, then activate the
   target in the existing global storage through the CLI. Keep storage's
   unrelated pre-existing working changes out of the PR and live opt-in.
7. Test and document the new global workflow alongside the change — none —
   decided by agent. Use isolated profiles for automated tests. Update the CLI
   README and its built-in skill in the same PR.
8. Use native extension discovery and MCP loading — none — decided by agent.
   Put the supported handler bridge in `extensions/` and merge compiled catalog
   server entries into native `mcp.json` with signature ownership. Use Pi's
   project override semantics, including runtime trust for the project file.
   An exact-name full project entry wins. An override-only entry inherits
   the global server. When distinct names normalize to one namespace, Pi
   retains the global entry and reports the trusted project file's conflict
   in native MCP output. Installation validates collisions within its scope.
   Keep the shared handler IDs as identity across both scopes. Use Pi's
   shared event context to coordinate current generated adapters. Avoid
   a new loader or a generated update to profile `settings.json`.
9. Keep live activation scoped — none — decided by agent. The selected storage
   domains have no MCP fragments in the current global catalog selection. Use
   an offline stdio server fixture for connection coverage and check only the
   resources the real selection produces when activating the owner profile.
10. Preserve the existing mixed-target package contract — none — decided by
    agent. Preflight every selected target before mutation. For Pi-only
    manifest changes, publish the package list in the guarded Pi transaction,
    including dependency repair from an ordinary `install -g`. When legacy
    targets also write, a late failed Pi publish rolls back its own outputs,
    returns an error, and leaves the already committed package selection for
    a repeat `install -g`. This applies to plain install, add and remove.
    For domain member mutation, the existing wrapper restores a removed
    source or deletes a failed new source. If an earlier profile already
    published before a late failure of another scope, the CLI reports both
    the error and the explicit install commands for the affected scopes.
    Test repair to the restored catalog state after an injected late
    second-scope failure.
11. Refuse a global/profile destination collision with a managed project
    `.pi` — none — decided by agent. Compare the resolved paths. A project
    `.pi` with its manifest or ownership cannot be used as the user profile.
    A project operation also refuses to treat the configured user profile
    as a project destination. Refuse before publication or retirement and
    keep both scopes' previous resources intact, including disable and check.
    Verify the collision with an override path and its canonical alias.
12. Previously installed hook adapter compatibility — time, ux —
    **Учесть старые хуки автоматически**, answered by owner at Q2
    (review escalation) [ai-da8nc-4](../decisions/ai-da8nc-4_owner-decision.md).
    Under project trust, a v1 bridge whose generated header and exact digest
    match project ownership takes precedence for the hook IDs in its validated
    generated configuration. The global adapter skips those IDs. A native
    filter on that verified v1 bridge suppresses those same IDs in the project.
    A foreign, modified, or invalid bridge does not gain precedence from an
    unverified file. A project `install` refreshes the bridge to native event
    coordination. Pin the runtime counts for active and filtered v1 (1 and
    0 for overlapping IDs), active and filtered current bridges (1 and 1),
    an invalid project bridge (total 1 via global), and untrusted contexts
    (0). For runnable user-modified or foreign project code, check one
    invocation of the managed global handler. The other code executes under
    native Pi behavior and does not participate in managed deduplication.
    Test the global-only subset separately. The v1 fixture contains output
    and ownership from baseline `88617d74550e4d1bbc96f8e1082b48cefd579a69`,
    captured independently of the new generator.

## Scope multipliers

The scope increase from skills to all three Pi resource types adds supported
hook publication, native MCP merge, and a coexistence matrix for user and
project resources. The owner selected **Скиллы, хуки и MCP** in
[ai-da8nc-1](../decisions/ai-da8nc-1_owner-decision.md). Target selection uses
the existing manifest field. Atomic writes and overlap checks are acceptance
criteria for these resources on supported configurations.

The compatibility path for already installed v1 project hooks adds validation
of the old generated header and ownership digest plus native fixtures for
enabled, filtered and failed load states. The owner selected **Учесть старые
хуки автоматически**, answered by owner at Q2 (review escalation)
[ai-da8nc-4](../decisions/ai-da8nc-4_owner-decision.md).

## Phases

Size: L — driver: native user-scope ownership across three resource types,
scope coexistence, several CLI lifecycle entry points, and verified activation
against the owner's existing global manifest.

Use a single implementation branch and PR before live activation, with one
commit per subtask and up to five subtasks per phase.

### Phase 1 — Global Pi resources

Build the user-scope planner around the existing Pi bundle, hook, MCP and
ownership primitives. Use a scope-specific profile layout and recheck all
three resource types before publication. Test retained foreign data and
server entries, collisions, rollback, retirement and repeated reconciliation.
The profile write set is its managed skill links, the hook extension, owned
server entries in `mcp.json`, the ownership registry, and staging beside
destinations. Compare untouched neighboring files, including project
`.gitignore`, in the isolated global lifecycle tests.
Add `tests/integration/test_pi_global.py` and cover the shared behavior via
`tests/integration/test_pi_target.py`, `test_pi_hooks.py`, `test_pi_mcp.py` and
`test_pi_reconcile.py`. Use the Node hook fixture in the existing hook suite
for trusted/untrusted events and overlapping handlers. Use isolated Pi and
local stdio for the native discovery rehearsal. Run
`PI_BIN=$(command -v pi) pytest -q tests/integration/test_pi_global.py tests/integration/test_pi_mcp.py::test_installed_mcp_in_pinned_pi`
with `pi --version` reporting `1.6.1` before the PR. The RPC, hook discovery and
MCP fixture scenarios must run with zero skips. They use an isolated profile
and no external model or MCP endpoint. Use native `createAgentSession` with
the managed adapter and inject a fixture event through its extension runner,
using the native SDK smoke detailed below.
Use the pinned installed Pi executable for the smoke and allow loopback for
the existing pinned MCP test. Capture zero skipped native scenarios and the
Python 3.12 CI suite with its 80% coverage floor on the same PR revision.

### Phase 2 — Global CLI lifecycle

Wire the selected scope through activation, installation, package add/remove,
domain member changes, status and reconciliation. Cover opt-in and opt-out
flags, manifest defaults, package mutation, domain mutation and competing
writes in `tests/integration/test_pi_global.py`. Replace the former
`test_pi_target.py:test_pi_global_manifest_does_not_enable_native_global_writes`
assertion with global behavior coverage. Keep the existing
`tests/integration/test_pi_reconcile.py` project cases for regression.
Compute the same transitive Pi selection in install, status, reconcile, and
domain scope discovery even when the opt-in preserved the base package
array. Check dependent resources immediately after opt-in and during domain
changes. Inject a preflight failure through ordinary install and remove and
compare pre/post bytes, then exercise the documented repeat-install recovery
for a late mutation failure.
Run `ruff check src/ tests/`, `black --check src/ tests/`, `mypy src/` and
`pytest --cov --cov-report=xml` as in CI. Update `README.md` and
`src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md`. Open the CLI
PR at the end of this phase, before activating the installed CLI.
Complete code review and the normal PR acceptance workflow. The live phase
uses the authoritative merged revision.

### Phase 3 — Activate and verify

Install the merged CLI build and opt the global manifest into Pi with the new
command. Verify the manifest diff, zero Pi resource drift, and native skill and
hook discovery. Record the actual commit and test outcomes. Source changes
require no change to the CI workflow, deployed services, or server images.
Build and install an exact merged CLI revision via the documented uv route.
Record the installed entry point, revision and flag help before using it.
Require the native `get_commands` RPC result to include `skill:cc-review`
from the expected managed bundle and the native SDK resource result to
include the expected absolute hook extension without diagnostics for it.
Run outside a configured project to verify the user scope. A filtered or
failed resource, or `enableSkillCommands: false`, is a failed live proof.
Identify the blocking setting and return the evidence. Leave existing
native settings and exclusions under the owner's control. Compare the native
settings bytes across activation. The requested Pi manifest selection remains
in place if discovery is blocked by a native filter.

### Alternatives considered

Per-profile explicit settings entries would add intermediate config writes
for resource forms Pi already discovers by directory. A fake project install
would combine two distinct ownership scopes, apply project-only effects, and
require a common transaction directory for paths that may cross filesystems.
An independent MCP extension would duplicate Pi's native connection, trust
and precedence rules.

### Tooling and observed baseline

| Tool or source | Observed |
| --- | --- |
| CLI baseline | `git rev-parse HEAD` → `88617d74550e4d1bbc96f8e1082b48cefd579a69` |
| Current CLI gap | `ai-dotfiles --version` → `0.5.0`; `init -g --target pi` → `--target pi requires project scope` |
| Native consumer | `pi --version` → `1.6.1`; isolated RPC registered a symlinked global `cc-review` with `--no-approve` |
| Local test tools | `python3 --version` → `3.14.8`; `git --version` → `2.54.0`; `uv --version` → `0.10.4`; `node --version` → `v24.13.1` |
| CLI options | `rg -A2 '^name = "click"' poetry.lock` → Click `8.3.2`. Reuse the already installed Click option validation and usage messages for the scoped selectors. |
| Project Pi baseline tests | Python 3.12.13 with project dependencies → `pytest -q tests/integration/test_pi_target.py tests/integration/test_pi_hooks.py tests/integration/test_pi_mcp.py tests/integration/test_pi_reconcile.py`: 102 passed, 1 skipped |
| Native Pi MCP baseline | `PI_BIN=$(command -v pi) pytest -q tests/integration/test_pi_mcp.py::test_installed_mcp_in_pinned_pi` with an allowed localhost bind → 1 passed |
| Selected live fragments | `resolve_transitive(catalog, parse_elements(get_packages(global_manifest)))` → domains `@gitflow`, `@taskmanager`, `@secrets-sops`. `collect_mcp_fragments(packages, catalog, follow_symlinks=False)` → `[]`. |
| PR gates | `.github/workflows/ci.yml` runs Python 3.12, Ruff, Black, mypy and pytest coverage on PRs into `main` |
| Current Pi lifecycle | `src/ai_dotfiles/core/pi_install.py:_plan_pi_project` collects project resources, `_apply_changes` publishes them with guarded rollback and `_load_ownership` validates the registry. `src/ai_dotfiles/commands/install.py:_install_global` has no Pi call. |
| Current hook and MCP adapters | `src/ai_dotfiles/core/pi_hooks.py:collect_pi_hooks` validates and generates the supported bridge. `src/ai_dotfiles/scaffold/templates/pi_hooks.js:default` checks `ctx.isProjectTrusted()` in both registered handlers, `tool_call` and `tool_result`. `src/ai_dotfiles/core/pi_mcp.py:collect_pi_mcp` and `plan_mcp_update` compile and reconcile source entries. |
| Domain member refresh | `src/ai_dotfiles/core/dsh_migrate.py:_refresh_domain_targets` plans and applies Pi only with a project root. Scoped post-install handling also needs to keep the global profile out of project gitignore synchronization. |
| Runtime sources | [Pi profile config](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/docs/configuration.md#agent-directory), [skill discovery implementation](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/src/core/skills.ts#L180-L245), [Pi trust model](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/docs/security.md#project-trust), [Pi settings resources](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/docs/settings.md#resources) |
| Native extensions | [Extension discovery](https://raw.githubusercontent.com/earendil-works/pi/v1.6.1/packages/coding-agent/docs/extensions.md), [loader](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/src/core/resource-loader.ts), [dispatch](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/src/core/extensions/runner.ts) |
| Native MCP | [MCP guide](https://raw.githubusercontent.com/earendil-works/pi/v1.6.1/packages/coding-agent/docs/mcp.md), [configuration loading and precedence](https://raw.githubusercontent.com/earendil-works/pi/v1.6.1/packages/coding-agent/src/extensions/mcp/config.ts), [MCP runtime](https://raw.githubusercontent.com/earendil-works/pi/v1.6.1/packages/coding-agent/src/extensions/mcp/index.ts) |
| CLI scope and controls | [Click option declarations](https://click.palletsprojects.com/en/stable/options/), [Git user-scoped configuration](https://git-scm.com/docs/git-config#Documentation/git-config.txt---global), [pre-commit install management](https://pre-commit.com/#pre-commit-install) |
| CLI install provenance | [uv tool install](https://docs.astral.sh/uv/guides/tools/), [Git revisions](https://git-scm.com/docs/gitrevisions), [Python direct URL metadata](https://packaging.python.org/en/latest/specifications/direct-url-data-structure/) |
| Publish and rollback primitives | [Python 3.12 os filesystem API](https://docs.python.org/3.12/library/os.html#os.rename), [POSIX rename](https://pubs.opengroup.org/onlinepubs/9699919799/functions/rename.html), [exclusive hard-link publication](https://man7.org/linux/man-pages/man2/link.2.html) |

The native RPC baseline used a temporary HOME and `PI_CODING_AGENT_DIR`, an
ordinary absolute symlink to the catalog bundle in the profile's `skills/`,
and a placeholder model `fixture/fixture` defined in the profile's
`models.json` with test credentials and a non-listening loopback URL. From
the fixture project, run:

```sh
printf '%s\n' '{"type":"get_commands","id":"audit"}' |
  pi --offline --no-session --no-prompt-templates --mode rpc --no-approve \
    --no-mcp --model fixture/fixture
```

With a temporary HOME the RPC returned exactly one `skill:cc-review`
under both the default `~/.pi/agent` profile and an override containing
a space. In the extension discovery experiment it also exposed a user
fixture extension command.
An approved fixture also loaded its same-named project extension. With an
isolated file-based stdio MCP fixture, `pi mcp list --json` returned a
connected server of scope `global` from the profile's `mcp.json`.

The actual hook smoke uses `collect_pi_hooks(storage, ["gitflow"]).content`
in the fixture profile's `extensions/ai-dotfiles-hooks.js`. Import
`SettingsManager`, `createAgentSession` and `SessionManager` from the installed
Pi 1.6.1 `dist/index.js`. Explicitly set project trust in temporary settings,
create the session with that profile and `SessionManager.inMemory(cwd)`,
then call `session.bindExtensions({})`. Inject a `tool_result` through the
active session extension runner with `toolName: "bash"`, `command: "gh pr create"`,
fixture output `https://example.test/local/fixture/pull/17`, exit code 0,
and `truncated: false`. Count resulting `pr-loop next 17` context blocks.
The existing global bridge emitted 0 when untrusted and 1 when trusted.
An identical project and global bridge emitted 2 on the old generator.
For the mixed old-generator fixture, changing project settings to
`extensions: ["-extensions/ai-dotfiles-hooks.js"]` loaded one bridge, emitted
one context block and reported zero loader errors. Replacing the project
extension with invalid JavaScript loaded one bridge, emitted one block and
reported one loader error. This pins observable native behavior before any
compatibility code and gives separate filtered and invalid fixtures.
The fix must produce 1 when both are installed and trusted, and 0 without
trust. The test only sends a fixture event and has no GitHub interaction.

## Decisions

- [ai-da8nc-1](../decisions/ai-da8nc-1_owner-decision.md) records the owner
  selecting global skills, hooks and MCP.
- [ai-da8nc-2](../decisions/ai-da8nc-2_owner-decision.md) records the owner
  selecting one checked CI retry and confirming it as a project standing rule.
- [ai-da8nc-3](../decisions/ai-da8nc-3_owner-decision.md) records the applied
  activation command recommendation, with its veto window through Q3.
- [ai-da8nc-4](../decisions/ai-da8nc-4_owner-decision.md) records the owner
  selecting automatic compatibility for previously installed hook adapters.

## Approval

Approved by owner at Q3 on 2026-12-03.

[ai-da8nc-5](../decisions/ai-da8nc-5_owner-decision.md) records the accepted
`Approve` for reviewed plan SHA-256
`66ac93551a3458dd97101a9f1d6766943a5fd49c5bdb6d114c2ef8255284cd4c`.
Three critic rounds, the focused verification after the accepted escalation,
and the pre-mortem closed the findings under this scope.
