---
id: ai-t3g2w
kind: subtask
status: done
created_at: '2026-12-03T20:16:16+00:00'
parent: ai-gj7jm
context_files:
- src/ai_dotfiles/commands/install.py
- src/ai_dotfiles/commands/add.py
- src/ai_dotfiles/commands/remove.py
- src/ai_dotfiles/commands/reconcile.py
- src/ai_dotfiles/commands/status.py
- src/ai_dotfiles/core/dsh_migrate.py
- tests/integration/test_pi_global.py
- tests/integration/test_pi_target.py
- src/ai_dotfiles/core/pi_install.py
- src/ai_dotfiles/core/dependencies.py
executor_agent: general-purpose
size: L
mode: write
phase: 2
status_history:
- at: '2026-12-03T20:16:16+00:00'
  status: backlog
- at: '2026-12-03T20:26:54+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
- at: '2026-12-03T20:53:08+00:00'
  status: wip
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
- at: '2026-12-03T21:08:11+00:00'
  status: done
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
dependencies:
- ai-m7gr8
---

# Integrate global Pi CLI lifecycle

## Goal

Integrate scoped Pi enable and disable, install, add, remove, reconcile, status, and domain member refresh.

Size driver: Ten files. The shared core applicability guard preserves inactive-target behavior and the resolver extension preserves forced removal of an absent source. The remaining files cover entry points and regression tests.

## Context files

- `src/ai_dotfiles/commands/install.py`
- `src/ai_dotfiles/commands/add.py`
- `src/ai_dotfiles/commands/remove.py`
- `src/ai_dotfiles/commands/reconcile.py`
- `src/ai_dotfiles/commands/status.py`
- `src/ai_dotfiles/core/dsh_migrate.py`
- `tests/integration/test_pi_global.py`
- `tests/integration/test_pi_target.py`
- `src/ai_dotfiles/core/pi_install.py` (applicability guard)
- `src/ai_dotfiles/core/dependencies.py` (forced removal of known missing dependency)

## Implementation design

**Baseline:** `88617d74550e4d1bbc96f8e1082b48cefd579a69`; decisions 2, 4, 8–11. Read the core and hook producer commits at dispatch.

**Current state:** `install.py:_install_global` handles existing targets and may write dependencies before its preflight. `add.py:add` and `remove.py:remove` accept package deltas, with `remove` currently mutating its manifest before DSH preflight. `reconcile.py:_run_reconcile_global` and `status.py:_run_status` lack global Pi. `dsh_migrate.py:_domain_catalog_scopes` selects explicitly configured domains, `_refresh_domain_targets` applies project Pi plans, and `mutate_domain_member` owns original source recovery.

**Changes and contracts:** Use `plan_pi_global(packages, catalog, targets, *, manifest_update=...)`, `.report`, and `apply_pi_global(..., manifest_mode="guarded"|"legacy")`. Use the core `read_pi_global_manifest` snapshot and derive packages and targets from those same bytes. Prepare `PiGlobalManifestUpdate(expected=raw_bytes_or_absence, packages=... / targets=...)`; do not take a second manifest read before planning. Verify formatting-only edits after the initial read cause a conflict without changes. Compute transitive Pi closure with existing `resolve_transitive` across all participating global entry points while preserving normal package ordering/delta behavior for legacy targets. When an unselected Pi profile has owned residue, plan only retirement without requiring package dependency resolution.

- **Install selectors:** add two `click.Choice(["pi"])` flags, usage error before writes for both or without `-g`. Dedicated profile-only branch uses guarded application independently of other selected harnesses. Enable uses in-memory dependency closure with `--strict-deps` and preserves original package contents and ordering. Follow implicit Claude, existing Pi placement, duplicate Pi removal on explicit enable if present, semantic no-op and peer selector preservation. Disable allows `[]`, can retire leftovers while no target field changes, and avoids package resolution. `init --target pi` remains project-only.
- **Ordinary install:** preflight Pi before any affected target writes. Reuse existing selected legacy target validations and defer dependency persistence until preflight. Pi-only commits dependency repairs with guarded Pi apply. Mixed targets retain normal package order, link/provision/config behavior and mixed retry contract with legacy apply. Unselected unrelated global installs retain prior behavior.
- **Add:** preserve exact package delta, no-op behavior and `--strict`; plan Pi with effective closure from updated selection before mutation. In guarded mode report success only after commit; in mixed mode normal legacy writes precede `legacy` Pi apply.
- **Remove:** retain reverse dependency protections, `--force`, teardown and missing selection semantics. Run Pi preflight, and participating legacy validations, before mutation. For forced dependency removal exclude explicit removals from immediate Pi effective set; repeat ordinary install may recover dependencies as today. Pi-only uses guarded updates; mixed reports scoped rollback and repeat install after late failure.
- **Status/reconcile:** plan global with effective Pi selection, fold `PiReport` issues/skips and scope into existing result/exit handling. `--check` stays read-only and exits with existing drift convention. Apply only Pi-managed resources for the Pi part of normal reconcile. Avoid misleading legacy-only "nothing to reconcile" on active or retiring Pi. Keep existing other-target behavior and `--strict` contracts.
- **Domain membership:** `core/dsh_migrate.py` keeps explicit legacy membership and effective transitive Pi membership separate, so new Pi admission has no legacy writes. Plan all affected scopes before writes. Keep project ignore sync project-only. A later scope failure restores catalog source through existing wrapper; if an earlier target published, explain repeat `ai-dotfiles install -g --prune` and project `ai-dotfiles install --prune` for affected scopes. Verify restoration and actual retry repair. Existing `commands/domain.py` output/error handling can surface reports unchanged.

**Applicability:** In `core/pi_install.py` expose one narrow `pi_global_applicable(targets)` guard. A selected Pi target is always relevant. For an unselected target, check for the scoped profile registry only when the configured root is a valid, safely readable directory. An invalid override or unusable path in an unrelated global invocation leaves prior legacy behavior intact. Plan with the strict raw snapshot when Pi is explicitly selected, enabled/disabled via the dedicated options, or retiring known owned resources. Preserve the legacy manifest reader for unrelated commands, including historically accepted symlinks. When ordinary Pi planning is applicable, derive all Pi selectors/packages from the single strict raw snapshot. Do not duplicate registry path or detection logic across commands. Test suitable legacy plus invalid Pi directory/manifest-symlink cases.

**Affected surface:** the ten context paths. Extend `core/dependencies.py:resolve_transitive` with a keyword defaulting to no exceptions. Tolerate a missing catalog source only for the exact forced removals in the current operation, before visiting that edge. Keep dependency validation and order for all other inputs. Apply this only on `remove -g --force` and pin a removed-source regression. The shared eligibility check avoids duplicated probing logic. `commands/_codex_config_writer.py` is read-only and existing validations are reusable. Documentation is ai-g9kwt; no release or shell changes here.

**Edge cases:** raw missing fields, explicit empty targets, reordered/unfamiliar selectors, multiple initial targets, simultaneous updates, selected source unavailable, transitive standalone and domain members, forced remove and follow-up install, `--check` missing profile, retired profile state, mixed preflight error before any target writes, late Pi publish rollbacks, errors after an earlier domain scope. Keep parser ordering, skip advisories and error codes stable.

**Test plan:** New `tests/integration/test_pi_global.py` exercises selectors and closure, ordinary global targeted commands, transitive domain mutation, no writes to legacy during explicit selectors, read-only check, drift and repair, startup collisions, Pi-only and mixed add/remove/install, errors before targets and recovery after late errors. Compare manifest bytes and every affected profile, including project `.gitignore`. Test both remove variants and directory alias. Replace obsolete negative assertion in `test_pi_target.py` and preserve project-init behavior. Run project Pi hook/MCP/reconcile, Claude global CLI, Codex global and DSH global/domain regressions. Run current Python 3.12 lint/type and coverage with native fixture support.

**Environment facts:** baseline SHA verified; `pi --version` → `1.6.1`; local CLI `0.5.0`; Python 3.12.13 and pytest 8.4.2. Read installed API actual symbols again at predecessor commit. Pinned native and local fixtures available as listed in epic and ai-nvk5x.

**Open points:** Accepted selector behavior and scope resolution cover CLI-visible choices. Verify exact producer signatures at dispatch and run the cross-scope fixtures before recording the result.

## Definition of done

- [x] Exercise the normal CLI commands including default targets, opt-in and opt-out, same-profile refusal, non-persisted dependency closure, and drift output.
- [x] Verify precedence, preflight errors and documented recovery at all global mutation call sites, without unrelated target writes during opt-in or opt-out.
- [x] Run the affected Claude, Codex, DSH, and project Pi regression suites.

## Evidence

- Python 3.12 and pinned Pi 1.6.1: 315 focused tests passed with zero skips, covering native Pi, the global CLI lifecycle, forced removal, domain refresh and existing targets.
- Disposable active-catalog explicit enable/disable rehearsal restored the original manifest and retained the native settings sentinel.
- Ruff, Black, mypy and Git whitespace checks passed.
