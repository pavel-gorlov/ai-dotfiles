---
id: ai-m7gr8
kind: subtask
status: done
created_at: '2026-12-03T20:16:16+00:00'
parent: ai-gj7jm
context_files:
- src/ai_dotfiles/core/pi_hooks.py
- src/ai_dotfiles/core/pi_install.py
- src/ai_dotfiles/scaffold/templates/pi_hooks.js
- tests/integration/test_pi_hooks.py
- tests/fixtures/pi_hook_bridge_v1.js
executor_agent: general-purpose
size: M
mode: write
phase: 1
status_history:
- at: '2026-12-03T20:16:16+00:00'
  status: backlog
- at: '2026-12-03T20:26:54+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
- at: '2026-12-03T20:41:58+00:00'
  status: wip
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
- at: '2026-12-03T20:49:12+00:00'
  status: done
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
dependencies:
- ai-nvk5x
---

# Coordinate managed Pi hooks across scopes

## Goal

Run managed Pi hooks exactly once per event across the global and trusted project scopes, including verified v1 project bridges.

Size driver: Generated hook runtime coordination, lifecycle and pinned native SDK verification.

## Context files

- `src/ai_dotfiles/core/pi_hooks.py`
- `src/ai_dotfiles/core/pi_install.py`
- `src/ai_dotfiles/scaffold/templates/pi_hooks.js`
- `tests/integration/test_pi_hooks.py`
- `tests/fixtures/pi_hook_bridge_v1.js`

## Implementation design

**Baseline:** `88617d74550e4d1bbc96f8e1082b48cefd579a69`; epic decisions 1, 8, 12.

**Current state and affected surface:** `core/pi_hooks.py:collect_pi_hooks` emits v1 with known ordered catalog handlers. `scaffold/templates/pi_hooks.js:default` registers `tool_call` and `tool_result`, both gated by `ctx.isProjectTrusted()`. Pi 1.6.1 dispatches native project callbacks before user callbacks with the same per-event context. The result runner carries content changes forward and the call runner stops on denial. `core/pi_install.py:_collect_hooks` receives layout scope from the preceding subtask; pass that to the generator in both planning and revalidation through this helper.

**Changes:**

- Extend `collect_pi_hooks(storage_root, domains, *, scope: Literal["project", "user"] = "project") -> PiHookPlan | None`. Emit the scope and bump the bridge generator to 2. Derive v1 validation metadata from existing `_HANDLERS`. Retain the source validation/fingerprint and existing project hooks registry shape. The old generator is reported stale and refreshes through project installation.
- In the template, use a namespaced `Symbol.for` and an ID set scoped to Pi's per-dispatch `ctx`. Keep the trust and event guards. Claim each selected, matching ID immediately before execution. Preserve deny, steer, structured content and result chaining. The user adapter skips an ID claimed by the project callback or reserved by a verified managed v1 project bridge.
- In the user bridge, find the old `.pi/extensions/ai-dotfiles-hooks.js` and `.pi/.ai-dotfiles-ownership.json` only for a trusted project. Inspect bounded regular files in real directories. Require registry version 1 and hook generator 1, a valid registry digest, exact SHA-256 of the current original and the generated v1 header. Parse only the generated `const handlers` JSON. Require ordered unique known IDs with matching phase, tools, family and absolute script suffix.
- Confirm the known v1 template suffix SHA-256 `a24fb265ec5e7bed5c4f9eb91ec2adb1a3940536b86f8c932bf266c363a0b607`, using LF normalization only after verifying the exact file digest. Missing, unreadable, modified, unsupported or invalid files yield no reserved IDs. Snapshot verified project IDs for the current trusted session and refresh on Pi reload. A verified v1 file reserves its IDs even when Pi filters it. A current bridge claims its IDs through its callbacks.

**Edge cases:** Native filters can exclude a current project bridge while leaving the user bridge active. Project distrust causes zero managed executions. Project handlers may deny before the global callback receives the event. Invalid or foreign leaves cannot alter ownership or suppress user hooks. A runnable modified adapter executes under native Pi behavior independently.

**Test plan:**

- Capture the real baseline v1 bridge in `tests/fixtures/pi_hook_bridge_v1.js` using a disposable fixture catalog with a fixed fixture-only script root, with the original capture digest/ownership recorded in the test. Verify the fixture digest before relocating its JSON paths, then derive the relocated registry SHA. Keep the original registry for the modified-file scenario.
- In `tests/integration/test_pi_hooks.py`, use `PI_BIN` pinned to 1.6.1 and the installed SDK `dist/index.js`, isolated profiles and settings, explicit trust, `SessionManager.inMemory(cwd)`, and injected events via `session.extensionRunner`. Distinct scratch fixture catalogs and stub logs identify scopes. Assert managed overlap counts for active and filtered v1 (1 and 0), active and filtered current bridges (1 and 1), invalid project JS (global 1 with native load diagnostic), untrusted (0), modified and foreign valid project JS (one managed global execution, independent native project marker). Exercise a global-only handler and repeat events to catch stale event claims. Fixtures do not run actual Git, contact GitHub or start model turns.
- Keep existing hook event/install and source revalidation checks, and cover stale v1 status, project repair, updated registry, and idempotent subsequent install. Run hook tests with the native scenarios enabled and zero skips. See the epic's native experiment for concrete observations.

**Open points:** Collector scope values are `project` and `user`. Existing handler IDs and source restrictions settle the compatibility boundary. No new owner choice.

## Definition of done

- [x] Preserve the project trust guard and the native v1/current/filtered behavior from approved decision 12.
- [x] Run real Pi 1.6.1 SDK fixture event checks for mixed scopes, untrusted projects, filtered, invalid and foreign project bridges.
- [x] Preserve existing supported handlers and project installation behavior.

## Evidence

- Python 3.12 and pinned Pi 1.6.1: 144 Pi tests passed with zero skips, including 24 hook tests and 14 native hook cases.
- Verified trusted and untrusted execution, current and v1 overlap, native filtering, and invalid or changed adapters. Ruff, Black, mypy and Git whitespace checks passed.
