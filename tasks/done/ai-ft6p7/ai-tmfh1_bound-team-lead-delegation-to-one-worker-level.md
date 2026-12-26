---
id: ai-tmfh1
kind: subtask
status: done
created_at: '2026-12-26T20:15:06+00:00'
parent: ai-ft6p7
context_files:
- src/ai_dotfiles/core/pi_install.py
- src/ai_dotfiles/scaffold/templates/pi_agents.js
- tests/integration/test_pi_agent_runtime.py
executor_agent: claude
size: M
mode: write
phase: 2
status_history:
- at: '2026-12-26T20:15:06+00:00'
  status: to_do
- at: '2026-12-26T20:16:15+00:00'
  status: backlog
  session:
    harness: codex
    id: 01a2ae94-9995-7c31-ad7a-9f14a04fddcf
- at: '2026-12-26T20:39:42+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
- at: '2026-12-26T20:46:39+00:00'
  status: wip
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
- at: '2026-12-26T20:49:12+00:00'
  status: done
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
dependencies:
- ai-wtvxv
---

# Bound team-lead delegation to one worker level

## Goal

Bound team-lead delegation to one worker level.

Size driver: M — bounded dispatch on an existing tool.

## Context files

src/ai_dotfiles/core/pi_install.py (read only)

src/ai_dotfiles/scaffold/templates/pi_agents.js
tests/integration/test_pi_agent_runtime.py

## Implementation design

Baseline: 96fae71. Current state: ai-wtvxv now publishes a working single-role dispatcher. Extend guardChild, childArgs and dispatch; reuse runtime, provider and run_pi fixtures. ai_dotfiles_agent tool receives name/task/scope. Keep source fields in pi_agents.py read-only.

Changes: Implement ai-y6sc8-1. Carry depth and role via managed child launch metadata. Load only the managed dispatcher for depth-one team-lead. Forward a bounded brief, cwd and active model. Deny coordinator recursion and all depth-two dispatch before starting a process.

Contracts and data: share the phase-one v1 registry; key by scope and name. Fail closed on unknown versions.

Affected surface: src/ai_dotfiles/scaffold/templates/pi_agents.js, tests/integration/test_pi_agent_runtime.py. Preserve existing skill, hook and MCP behavior.

Edge cases: use isolated roots, reject ambiguous names and preserve user files.

Test plan: Check team-lead to worker result and errors. Verify direct workers cannot delegate, depth three is denied and parent history is absent.

Environment facts: pi --version returned 1.6.1. Use temporary profiles only.

Open points: settled by ai-y6sc8 decisions 1–4. Report unsupported definitions explicitly.

## Definition of done

- [x] Use --no-extensions plus an explicit -e pointing to the verified managed dispatcher only for an authorized coordinator. Intersect parent tools. Assert team-lead to team-lead fails before spawn.

- [x] Check team-lead to worker result and errors. Verify direct workers cannot delegate, depth three is denied and parent history is absent.
- [x] Verify bound team-lead delegation to one worker level against the epic acceptance criteria and record test evidence.

## Journal

- **backlog → to_do.** Phase 2 sweep verified. Dependency and contract checks at named selection.

- **to_do → wip.** Named writer guard no proven cycle. Existing worktree
  and current session belong to this cut. No concurrent holder, commits for
  this subtask or competing PR. Follow the approved scope.

- **wip → done.** Native dispatcher regression gate 14 passed without skips on Pi 1.6.1. Coordinator to worker returns real text with bounded brief and parent tool subset, blocked coordinator recursion, missing workers and skills, denied worker dispatch, POSIX abort cleanup and model guard covered. Ruff, Black, mypy src and diff-check passed.
