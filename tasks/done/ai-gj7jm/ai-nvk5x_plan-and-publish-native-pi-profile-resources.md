---
id: ai-nvk5x
kind: subtask
status: done
created_at: '2026-12-03T20:16:16+00:00'
parent: ai-gj7jm
context_files:
- src/ai_dotfiles/core/pi_install.py
- src/ai_dotfiles/core/pi_mcp.py
- src/ai_dotfiles/core/paths.py
- tests/integration/test_pi_global_core.py
executor_agent: general-purpose
size: L
mode: write
phase: 1
status_history:
- at: '2026-12-03T20:16:16+00:00'
  status: backlog
- at: '2026-12-03T20:26:53+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
- at: '2026-12-03T20:27:10+00:00'
  status: wip
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
- at: '2026-12-03T20:40:30+00:00'
  status: done
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
---

# Plan and publish native Pi profile resources

## Goal

Publish reversible user-scope Pi skills, hook and MCP resources through a reusable global planning API.

Size driver: Profile path ownership and guarded publication across the resource and manifest directories.

## Context files

- `src/ai_dotfiles/core/pi_install.py`
- `src/ai_dotfiles/core/pi_mcp.py`
- `src/ai_dotfiles/core/paths.py`
- `tests/integration/test_pi_global_core.py`

## Implementation design

**Baseline:** `88617d74550e4d1bbc96f8e1082b48cefd579a69`; decisions 3, 4, 8–11.

**Current state:** `pi_install.py:_plan_pi_project` combines layout, manifest and planning. `_collect_skills`, `_check_unmanaged_skill_names`, `_load_ownership`, `_plan_hooks` and `_plan_mcp` implement validation and ownership. `_commit_plan`, `_apply_changes`, `_destination_parent`, `_move_leaf`, `_matches_captured`, `_publish_new` and `_undo_publication` are the guarded project primitives. `pi_mcp.py:collect_pi_mcp` and `plan_mcp_update` implement strict translation and owned-entry reconciliation.

**Changes and contracts:**

1. `paths.py:pi_agent_dir() -> Path` resolves Pi's native nonempty `PI_CODING_AGENT_DIR` override, preserving space and honoring supported `~`/relative path behavior, or defaults to `Path.home() / ".pi" / "agent"`. Keep lexical and canonical paths for alias preflight. Follow pinned native `config.ts:getAgentDir` and `utils/paths.ts` where they apply to each resource.
2. Add scope/layout data for `skills/`, `extensions/ai-dotfiles-hooks.js`, `mcp.json` and the registry under the user profile. Reuse shared project resource planning. Preserve `.pi/` paths, project registry version and format, `PiReport` paths and current project API. Strictly identify a generated user registry by scope, including registries with zero skill entries. Pass the new plan scope into `_collect_hooks` in plan and revalidation; its current collector invocation remains callable until the hook subtask adds `scope=scope`. Scope `plan_mcp_update(..., *, path: Path = PI_MCP_PATH)` diagnostics without changing the existing compiler rules.
3. Reject an override aliasing a managed project `.pi` before writes or retirement, by lexical and canonical parent manifest/ownership and resolved current project path when available. Project planning also rejects its `.pi` resolving to the configured native agent profile, with collision validation in both apply paths. Keep `iter_pi_local_paths` project-only.
4. Provide `read_pi_global_manifest()` returning the exact current bytes or absence plus the packages and effective targets parsed from that same snapshot. Define `PiGlobalManifestUpdate(expected: bytes | None, *, packages: Sequence[str] | None = None, targets: Sequence[str] | None = None)`. `plan_pi_global(packages, catalog, targets, *, manifest_update=None) -> PiPlan | None` receives the effective closure/targets independently of the physical manifest update. Validate the full expected byte preimage from the first CLI read, including missing file and semantically equivalent edits before planning. Preserve its exact captured bytes, order, unknown keys, and missing raw keys. Compute a field delta and leave bytes unchanged for semantic no-op, including implicit Claude on disable. Read mode produces `.report` without mkdir. Return `None` for unrelated manifests with no Pi target, explicit target update or owned residue.
5. `apply_pi_global(plan, *, manifest_mode: Literal["guarded", "legacy"] = "guarded") -> PiReport`. Guarded mode publishes the manifest delta last, including explicit target changes with legacy selectors. Legacy mode validates the expected already-written manifest snapshot and applies Pi only. Do not list the manifest as a managed Pi resource. On late Pi failure in mixed mode report the repeat install command and preserve the already committed package state.
6. Reuse guarded publication and rollback. Hold pinned roots/parents and ordered or deduplicated locks. Allocate separate temporary staging on the resource and manifest destination filesystems before publication. Use `_move_leaf`, `_matches_captured`, `_publish_new` and rollback for each destination. Hold original bytes until final validation, publish manifest last, reverse publication on error, retaining competing contents and original custody when recovery cannot restore. No blind `replace` over concurrent user writes. Create missing directories on write only and clean up empty transaction-created directories. Preserve project staging behavior and relevant test seams.

**Affected surface:** `commands/{install,add,remove,reconcile,status}.py`, `dsh_migrate.py:_refresh_domain_targets` and `iter_pi_skill_pairs` / `iter_pi_local_paths`. Later subtasks wire CLI, domain selection, and hook runtime coordination. Do not modify other target files, user settings or profile credentials.

**Edge cases:** Empty/missing profile and raw `targets`, no resources, broken owned symlink, new/colliding/foreign directories, profile=storage aliases, retirement with other selectors, unauthored MCP keys and top-level options, terminal race before capture or exclusive publication, interrupted safe rollback and malicious symlink targets. Existing unsupported MCP sources keep their current outcome. A generated `mcp.json` is deleted only according to existing ownership and only with no remaining user data.

**Test plan:** `tests/integration/test_pi_global_core.py` owns the core contract fixtures. Cover default/override with spaces, read-only planning, exact bound paths/links, both alias directions including a hook/MCP-only registry, profile creation, trust-independent native discovery, install/idempotence/owned retirement, preserving foreign data and MCP keys/name collisions. Exercise late manifest write failure, a competing creator, formatting-only modification between the first CLI read and plan, and a source race with failure hooks in the guarded publisher, staging under independent roots (simulate EXDEV prevention), a shared storage/profile root and legacy apply. Verify project regression `test_pi_target.py`, `test_pi_hooks.py`, `test_pi_mcp.py` and `test_pi_reconcile.py`. Pin native `PI_BIN` to 1.6.1 and exercise temporary HOME and override RPC without `--skill`, identical and distinct project/user bundles, `pi mcp list --json` stdio connection, trusted MCP exact-name replacement, override-only inheritance and normalized namespace collisions, with no native skips. Existing pinned HTTP fixture needs loopback.

**Environment facts:** `git rev-parse HEAD` → baseline; `pi --version` → `1.6.1`; Python 3.12.13 and Node v24.13.1. Baseline project Pi tests gave 102 passes and one skip, with the separate pinned MCP scenario passing when local bind was available. Use the isolated test Python 3.12 environment configured for executable subprocesses to import this worktree and its dependencies.

**Open points:** Scope values `project` and `user` and the global API are coordinated with hooks/CLI. Separate native settings and live profile credentials are outside the write set. No additional product decision.

## Definition of done

- [x] Resolve default and explicit profile roots, publish only managed resource paths, and diagnose shared project/profile destinations before any writes.
- [x] Support idempotent install, read-only drift, managed retirement, preservation of foreign files and MCP entries, and failed or contested manifest publication recovery.
- [x] Keep the existing project Pi regression suites green and verify native global skill and MCP discovery with Pi 1.6.1.

## Evidence

- Pi 1.6.1 and Python 3.12: 129 passed, including native MCP stdio and HTTP, RPC skill discovery, alias refusal, guarded manifest rollback and recovery.
- Ruff, Black, mypy and Git whitespace checks passed.
