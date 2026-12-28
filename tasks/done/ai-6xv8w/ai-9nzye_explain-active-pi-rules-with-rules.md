---
id: ai-9nzye
kind: subtask
status: done
created_at: '2026-12-28T06:48:20+00:00'
parent: ai-6xv8w
context_files:
- src/ai_dotfiles/scaffold/templates/pi_rules.js
- tests/integration/test_pi_agents.py
- README.md
- src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md
executor_agent: general-purpose
size: M
mode: write
phase: 3
status_history:
- at: '2026-12-28T06:48:20+00:00'
  status: backlog
- at: '2026-12-28T07:27:43+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a2b91c-c76f-7c41-a58b-405b89a694a2
- at: '2026-12-28T07:27:44+00:00'
  status: wip
  session:
    harness: codex
    id: 01a2b91c-c76f-7c41-a58b-405b89a694a2
- at: '2026-12-28T07:32:45+00:00'
  status: done
  session:
    harness: codex
    id: 01a2b91c-c76f-7c41-a58b-405b89a694a2
---

# Explain active Pi rules with /rules

## Goal

Expose the latest assembled selection via one /rules command and document the new behavior.

Size driver: M — One report and native RPC verification across scopes plus public CLI references.

## Context files

- `src/ai_dotfiles/scaffold/templates/pi_rules.js`
- `tests/integration/test_pi_agents.py`
- `README.md`
- `src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md`

## Implementation design

Baseline: 18a40f6fd39e9ce1e89d96eaf32549a2464cb4b4

Current state: no /rules command. Native test provider captures model requests.

Changes: use the shared Pi engine to register /rules once. At context_with_system replace an in-memory snapshot of the managed fragments with IDs, scope, reasons and Buffer.byteLength counts. Use ctx.ui.notify. Do not retain prompts, bodies, absolute paths or history.

Contracts and data: measure exact UTF-8 bytes including discovery and framing in totals. Before any request display an empty state; clear on session switch and reload. Show the previous request until the next one is assembled.

Affected surface: pi_rules.js, test_pi_agents.py, README.md, builtin_ai_dotfiles_skill.md. Document activation and reconcile -g or reconcile, restart and limitations.

Edge cases: no active rules, identical IDs across roots, inactive project, pending mutations, no child snapshot, non-ASCII and no extensions.

Test plan: item 1 → drive RPC get_commands, prompt and /rules via local provider in test_pi_agents.py, assert notifications and provider request counts across session switch. Item 2 → confirm examples and limitations in both references against the native suite.

Environment facts: Pi 1.6.1, disposable profiles and local HTTP provider.

Open points: count only the managed contribution at context assembly, before any provider rewriting.

## Definition of done

- [x] Compare /rules against real Pi provider requests for empty, active, reset, two-scope and inactive cases with byte-accurate counts and no additional model call.
- [x] Document activation modes, always_on, paths, isolated roles, command semantics, old registry refresh and usage limits in both references.

## Execution notes

**to_do → wip.** Isolated writer, epic/ai-2qz78, no overlaps.

**wip → done.** Pi 1.6.1 provider RPC checked all three report modes and exact byte totals (21 passed, targeted 3 rechecks). Updated README.md and bundled skill. Ruff, Black, mypy src/ and git diff --check passed. Combined regression and local provider gate tracked in ai-6xv8w.
