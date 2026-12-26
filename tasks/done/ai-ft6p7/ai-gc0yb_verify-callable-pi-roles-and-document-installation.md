---
id: ai-gc0yb
kind: subtask
status: done
created_at: '2026-12-26T20:15:06+00:00'
parent: ai-ft6p7
context_files:
- src/ai_dotfiles/core/pi_install.py
- src/ai_dotfiles/scaffold/templates/pi_agents.js
- tests/integration/test_pi_agents.py
- README.md
- src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md
executor_agent: claude
size: L
mode: write
phase: 3
status_history:
- at: '2026-12-26T20:15:06+00:00'
  status: to_do
- at: '2026-12-26T20:16:16+00:00'
  status: backlog
  session:
    harness: codex
    id: 01a2ae94-9995-7c31-ad7a-9f14a04fddcf
- at: '2026-12-26T20:50:45+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
- at: '2026-12-26T20:51:04+00:00'
  status: wip
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
- at: '2026-12-26T21:21:54+00:00'
  status: done
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
dependencies:
- ai-tmfh1
---

# Verify callable Pi roles and document installation

## Goal

Verify callable Pi roles and document installation.

Size driver: L — real provider harness and documentation.

## Context files

src/ai_dotfiles/core/pi_install.py (read only)
src/ai_dotfiles/scaffold/templates/pi_agents.js (read only)

tests/integration/test_pi_agents.py
README.md
src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md

## Implementation design

Native acceptance correction: dispatch currently requires ctx.isProjectTrusted()
even in the guarded child launched with --no-approve. The fixture proves this
prevents an approved same-project delegation. Carry only the trusted parent
dispatch grant, bound to project scope, exact canonical cwd, verified registry
and allowed coordinator depth. Keep child context discovery disabled. Never
pass --approve to a child or authorize a different scope. Retain the refusing
test for untrusted direct calls. Source ownership extends only to the listed
dispatcher for this correction; ai-tmfh1 already released it.

Baseline: aa4027f. Current state: both scopes publish ai-dotfiles/agents.json and extensions/ai-dotfiles-agents.js. Test the installed ai_dotfiles_agent tool with default user scope and explicit trusted project scope. Only depth-one team-lead may delegate to a same-scope worker. Verify worker results and recursion denial.

Changes: Build temporary catalog, profile, trusted project and deterministic provider fixtures. Run real pinned Pi against installed resources. Cover both profiles and document usage, limitations, diagnostics and cleanup in both references.

Contracts and data: share the phase-one v1 registry; key by scope and name. Fail closed on unknown versions.

Affected surface: src/ai_dotfiles/scaffold/templates/pi_agents.js (project trust propagation only), tests/integration/test_pi_agents.py, README.md, src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md. Preserve existing skill, hook and MCP behavior.

Edge cases: use isolated roots, reject ambiguous names and preserve user files.

Test plan: Require Pi 1.6.1 zero skips, both named roles, skill sentinel, worker result, denied recursion, no profile leakage and repeatable removal. Run project quality checks.

Environment facts: pi --version returned 1.6.1. Use temporary profiles only.

Open points: settled by ai-y6sc8 decisions 1–4. Report unsupported definitions explicitly.

## Definition of done

- [x] Run PI_BIN=pi poetry run pytest -q tests/integration/test_pi_agents.py. Use a temporary models.json targeting a loopback OpenAI-compatible stub. Assert actual model ID on every request without provider extensions.

- [x] Require Pi 1.6.1 zero skips, both named roles, skill sentinel, worker result, denied recursion, no profile leakage and repeatable removal. Run project quality checks.
- [x] Verify verify callable pi roles and document installation against the epic acceptance criteria and record test evidence.

## Journal

- **backlog → to_do.** Phase 3 sweep verified. Dependency and contract checks at named selection.

- **to_do → wip.** Named writer guard no proven cycle. Existing worktree
  and current session belong to this cut. No concurrent holder, commits for
  this subtask or competing PR. Follow the approved scope.

- **wip → done.** Pinned Pi 1.6.1 loopback native role gate 6 passed without skips, paired runtime and named roles 20 passed. Real provider payloads proved orchestrate, active model and worker response. Direct untrusted and recursive calls denied. Regression union 2862 unique passed: 396 E2E prefix, 31 vendor meta using a verified local mirror of the fetched public catalog, 71 remaining E2E and 2364 integration/unit. Ruff, Black, mypy src, node --check and git diff --check clean. Wheel contains JS dispatcher, Python registry and builtin guide. Independent docs review reported no blockers.
