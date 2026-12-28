---
id: ai-d4bc1
kind: subtask
status: done
created_at: '2026-12-28T06:48:20+00:00'
parent: ai-6xv8w
context_files:
- src/ai_dotfiles/scaffold/templates/pi_rules.js
- tests/integration/test_pi_agents.py
- tests/integration/test_pi_agent_runtime.py
executor_agent: general-purpose
size: L
mode: write
phase: 2
status_history:
- at: '2026-12-28T06:48:20+00:00'
  status: backlog
- at: '2026-12-28T07:06:50+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a2b91c-c76f-7c41-a58b-405b89a694a2
- at: '2026-12-28T07:06:51+00:00'
  status: wip
  session:
    harness: codex
    id: 01a2b91c-c76f-7c41-a58b-405b89a694a2
- at: '2026-12-28T07:14:12+00:00'
  status: done
  session:
    harness: codex
    id: 01a2b91c-c76f-7c41-a58b-405b89a694a2
---

# Select Pi rules before model requests

## Goal

Select applicable rules in parent sessions without widening tool grants.

Size driver: L — Request lifecycle, trust, matching and pre-write retry timing.

## Context files

- `src/ai_dotfiles/scaffold/templates/pi_rules.js`
- `tests/integration/test_pi_agents.py`
- `tests/integration/test_pi_agent_runtime.py`

## Implementation design

Baseline: 18a40f6fd39e9ce1e89d96eaf32549a2464cb4b4

Current state: pi_rules.js appends one flat prompt at before_agent_start in each profile.

Changes: expose a standalone engine accepting verified records and effective tools. Synchronize trusted project and profile registration through pi.events. Use context_with_system per request, preserving tool declarations, user context and system prefix. Reset per user turn/session; keep a report of what was actually delivered.

Contracts and data: v2 scope/source IDs with paths before always_on before description before ambient. Validate digest and shape. Emit only discoverable descriptions when ai_dotfiles_rule is active; a lookup by exact scoped ID schedules its body once per turn. Reject arbitrary filesystem lookups. A v1 registry requires scope-specific reconcile guidance.

Affected surface: pi_rules.js and native test provider in test_pi_agent_runtime.py plus test_pi_agents.py. Use Node built-ins only, expose a portable activation function for the child guard.

Pin test_untrusted_project_rules_stay_out_of_context. In test_pi_agent_runtime.py capture actual active tool schemas for a rules-only profile without flags (read, bash, edit, write, ai_dotfiles_rule), --tools read (read), --no-tools (empty) and --tools read,ai_dotfiles_rule (read, ai_dotfiles_rule). Verify the system context event still fires each time.

Edge cases: project trust per request, normalize absolute and relative read/edit/write paths inside real cwd with nearest existing ancestor. Literal directory boundaries, POSIX matchesGlob, synthetic .env and SOPS. On tool_result activate successful reads. Block each matching edit/write with pending IDs until a subsequent model request includes them; never treat queued IDs as delivered, even for repeated calls in one response.

Test plan: item 1 → test_pi_agents.py captures provider payloads before/after reset and untrusted profiles, missing grants, old registries. Item 2 → test_pi_agent_runtime.py scripts batched tool calls, denied writes, successful retry, failed reads, symlink escape and filesystem snapshots.

Environment facts: Pi 1.6.1 local provider probe reported context_with_system with and without tools. Node 24 supports path.posix.matchesGlob.

Open points: use the native provider requests to pin the exact context event shape. Agent transport belongs to the next contract.

## Definition of done

- [x] Capture only selected rules once per request with a pinned local provider. Test both scopes, description lookup, no tools, untrusted projects, reset and ambient instructions.
- [x] Test matching and unrelated secrets paths, symlink escapes, successful reads, two writes before delivery and an allowed subsequent retry.

## Execution notes

**to_do → wip.** Isolated writer, epic/ai-2qz78, no overlaps.

**wip → done.** Pi 1.6.1 local provider verified per-request context, trust, data validation and read/write retry isolation in 10 targeted tests. Ruff, Black, git diff --check passed. Child integration follows in ai-2cxdz using validateRegistry and activateRules.
