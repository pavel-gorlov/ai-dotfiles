---
id: ai-gc0yb
kind: subtask
status: backlog
created_at: '2026-12-26T20:15:06+00:00'
parent: ai-ft6p7
context_files:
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
dependencies:
- ai-tmfh1
---

# Verify callable Pi roles and document installation

## Goal

Verify callable Pi roles and document installation.

Size driver: L — real provider harness and documentation.

## Context files

tests/integration/test_pi_agents.py
README.md
src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md

## Implementation design

Baseline: 638cbe8. Current state: pi_install.py:_skill_skips omits agents and Pi has no managed role tool.

Changes: Build temporary catalog, profile, trusted project and deterministic provider fixtures. Run real pinned Pi against installed resources. Cover both profiles and document usage, limitations, diagnostics and cleanup in both references.

Contracts and data: share the phase-one v1 registry; key by scope and name. Fail closed on unknown versions.

Affected surface: tests/integration/test_pi_agents.py, README.md, src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md. Preserve existing skill, hook and MCP behavior.

Edge cases: use isolated roots, reject ambiguous names and preserve user files.

Test plan: Require Pi 1.6.1 zero skips, both named roles, skill sentinel, worker result, denied recursion, no profile leakage and repeatable removal. Run project quality checks.

Environment facts: pi --version returned 1.6.1. Use temporary profiles only.

Open points: settled by ai-y6sc8 decisions 1–4. Report unsupported definitions explicitly.

## Definition of done

- [ ] Run PI_BIN=pi poetry run pytest -q tests/integration/test_pi_agents.py. Use a temporary models.json targeting a loopback OpenAI-compatible stub. Assert actual model ID on every request without provider extensions.

- [ ] Require Pi 1.6.1 zero skips, both named roles, skill sentinel, worker result, denied recursion, no profile leakage and repeatable removal. Run project quality checks.
- [ ] Verify verify callable pi roles and document installation against the epic acceptance criteria and record test evidence.
