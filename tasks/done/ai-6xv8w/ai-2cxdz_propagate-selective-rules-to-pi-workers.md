---
id: ai-2cxdz
kind: subtask
status: done
created_at: '2026-12-28T06:48:20+00:00'
parent: ai-6xv8w
context_files:
- src/ai_dotfiles/core/pi_agents.py
- src/ai_dotfiles/scaffold/templates/pi_agents.js
- src/ai_dotfiles/scaffold/templates/pi_rules.js
- tests/unit/test_pi_agents.py
- tests/integration/test_pi_agent_runtime.py
- tests/integration/test_pi_agents.py
executor_agent: general-purpose
size: L
mode: write
phase: 2
status_history:
- at: '2026-12-28T06:48:20+00:00'
  status: backlog
- at: '2026-12-28T07:15:17+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a2b91c-c76f-7c41-a58b-405b89a694a2
- at: '2026-12-28T07:15:18+00:00'
  status: wip
  session:
    harness: codex
    id: 01a2b91c-c76f-7c41-a58b-405b89a694a2
- at: '2026-12-28T07:25:49+00:00'
  status: done
  session:
    harness: codex
    id: 01a2b91c-c76f-7c41-a58b-405b89a694a2
dependencies:
- ai-d4bc1
---

# Propagate selective rules to Pi workers

## Goal

Carry verified scope-specific rules into child role contexts including workers.

Size driver: L — Private process handoff, coordinator policy and digest pinning across scopes.

## Context files

- `src/ai_dotfiles/core/pi_agents.py`
- `src/ai_dotfiles/scaffold/templates/pi_agents.js`
- `src/ai_dotfiles/scaffold/templates/pi_rules.js`
- `tests/unit/test_pi_agents.py`
- `tests/integration/test_pi_agent_runtime.py`
- `tests/integration/test_pi_agents.py`

## Implementation design

Baseline: 18a40f6fd39e9ce1e89d96eaf32549a2464cb4b4

Current state: pi_agents.js:readRole flattens prompt and dispatch isolates the guard. Worker early returns prevent normal discovery.

Changes: admit ai_dotfiles_rule in core/pi_agents.py:_TOOLS and the JS validator. Intersect active caller grants with role tools and the inherited ceiling; preserve Bash restriction, trust and depth. Pass verified engine bytes via the existing isolated guard directory, using one entry and no ambient imports. Activate the shared engine after guard setup before worker returns.

Contracts and data: validate scope, ownership and digests before staging v2 rows in private config. Pin engine and registry hashes including absence for both scopes on delegation. Pass only matching scope and independent activation state. Preserve the role, root, tools and preloaded skills.

Affected surface: pi_agents.js, pi_rules.js shared activation entry point, core/pi_agents.py and role/runtime tests. Keep no-extension discovery and private child cleanup.

Pin test_named_roles, test_native_dispatch and test_bounded_dispatch to preserve accepted delegation while exercising role-specific rule selection.

Edge cases: missing, replaced or newly added rule pair during dispatch; detached tools, team-lead without delegation, read-only worker, empty toolset, inherited bans and name collisions. Reject unverified data before spawning.

Test plan: item 1 → test_pi_agents.py and tests/unit/test_pi_agents.py cover explicit and inherited grants, missing parent grants and prompt isolation. Item 2 → test_pi_agent_runtime.py captures worker requests, checks peer edits, missing digests, guard in isolation and cancellation.

Environment facts: Pi 1.6.1 with --no-extensions -e managed.js --no-tools exposes no tools; --tools read exposes read only. Use temporary profiles and local provider.

Open points: use the engine contract from ai-d4bc1. A changed digest stops delegation.

## Definition of done

- [x] Test explicit ai_dotfiles_rule grants, absent parent grant, read-only and empty allowlists, independent selection in both scopes and no prompt leakage.
- [x] Prove registry changes or removal during delegation fail closed and guard activation works for worker and coordinator without sibling files.

## Execution notes

**to_do → wip.** Isolated writer, epic/ai-2qz78, no overlaps.

**wip → done.** Verified scoped activation, grant intersection and refusal on registry tamper/removal. 63 native and unit checks passed, 12 cleanup rechecks passed, Ruff Black mypy and git diff --check clean. Phase 2 gates met.
