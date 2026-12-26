---
id: ai-wtvxv
kind: subtask
status: done
created_at: '2026-12-26T20:15:05+00:00'
parent: ai-ft6p7
context_files:
- src/ai_dotfiles/core/pi_install.py
- src/ai_dotfiles/scaffold/templates/pi_agents.js
- tests/integration/test_pi_agent_runtime.py
executor_agent: claude
size: L
mode: write
phase: 2
status_history:
- at: '2026-12-26T20:15:05+00:00'
  status: to_do
- at: '2026-12-26T20:16:14+00:00'
  status: backlog
  session:
    harness: codex
    id: 01a2ae94-9995-7c31-ad7a-9f14a04fddcf
- at: '2026-12-26T20:39:43+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
- at: '2026-12-26T20:40:15+00:00'
  status: wip
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
- at: '2026-12-26T20:45:32+00:00'
  status: done
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
dependencies:
- ai-139eg
---

# Dispatch isolated Pi agents by name

## Goal

Dispatch isolated Pi agents by name.

Size driver: L — native process lifecycle and trust.

## Context files

src/ai_dotfiles/core/pi_install.py (read only)

src/ai_dotfiles/scaffold/templates/pi_agents.js
tests/integration/test_pi_agent_runtime.py

## Implementation design

Baseline: 1343855. Current state: Pi installation owns the v1 registry and extension in each scope. pi_install.py:_skill_skips skips rules only. Phase 1 used a fixture extension. Supply the packaged runtime in src/ai_dotfiles/scaffold/templates/pi_agents.js.

Changes: Register ai_dotfiles_agent({name,task,scope}) once, default user, explicit trusted project only. Read the owned registry, verify selected role and skills. Spawn Pi JSON via argv with pinned parent provider/model and tool subset. Suppress ambient context, extensions, templates, skills and sessions. Append role and declared skill contents with resolved relative references.

Contracts and data: share the phase-one v1 registry; key by scope and name. Fail closed on unknown versions.

Affected surface: src/ai_dotfiles/scaffold/templates/pi_agents.js, tests/integration/test_pi_agent_runtime.py. Preserve existing skill, hook and MCP behavior.

Edge cases: use isolated roots, reject ambiguous names and preserve user files.

Test plan: Check duplicate discovery, trust refusal, missing skills before spawn, model fallback refusal, cancellation cleanup and error propagation.

Environment facts: pi --version returned 1.6.1. Use temporary profiles only.

Open points: settled by ai-y6sc8 decisions 1–4. Report unsupported definitions explicitly.

## Definition of done

- [x] Inspect real child tool lists and provider requests for leaked project/profile markers. Test disabled extensions, previously trusted roots and untrusted headless runs using native settings.

- [x] Check duplicate discovery, trust refusal, missing skills before spawn, model fallback refusal, cancellation cleanup and error propagation.
- [x] Verify dispatch isolated pi agents by name against the epic acceptance criteria and record test evidence.

## Journal

- **backlog → to_do.** Phase 2 sweep verified. Dependency and contract checks at named selection.

- **to_do → wip.** Named writer guard no proven cycle. Existing worktree
  and current session belong to this cut. No concurrent holder, commits for
  this subtask or competing PR. Follow the approved scope.

- **wip → done.** Pinned native dispatch gate 10 passed, zero skips. User and trusted project requests included role and skill marker but no parent/profile/project markers. Missing skills, changed registry, absent roles, disabled extension and headless trust refused. Fallback, abort and process errors cleaned up. Ruff, Black, mypy src clean.
