---
id: ai-w1g7e
kind: subtask
status: done
created_at: '2026-12-26T20:15:05+00:00'
parent: ai-ft6p7
context_files:
- src/ai_dotfiles/core/targets.py
- src/ai_dotfiles/core/pi_agents.py
- tests/unit/test_targets.py
- tests/unit/test_pi_agents.py
executor_agent: claude
size: L
mode: write
phase: 1
status_history:
- at: '2026-12-26T20:15:05+00:00'
  status: to_do
- at: '2026-12-26T20:16:12+00:00'
  status: backlog
  session:
    harness: codex
    id: 01a2ae94-9995-7c31-ad7a-9f14a04fddcf
- at: '2026-12-26T20:26:24+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
- at: '2026-12-26T20:26:45+00:00'
  status: wip
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
- at: '2026-12-26T20:30:24+00:00'
  status: done
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
---

# Resolve catalog roles and declared Pi skills

## Goal

Resolve catalog roles and declared Pi skills.

Size driver: L — catalog translation and cross-target policy.

## Context files

src/ai_dotfiles/core/targets.py
src/ai_dotfiles/core/pi_agents.py
tests/unit/test_targets.py
tests/unit/test_pi_agents.py

## Implementation design

Baseline: 638cbe8. Current state: pi_install.py:_skill_skips omits agents and Pi has no managed role tool.

Changes: Replace Pi AGENT skip with managed rendering. Define resolve_roles(elements, catalog, skills) returning sorted validated name, description, prompt, source hash, tool restrictions and ordered skill texts with source roots. Parse YAML safely, reject collisions and escaping references. Keep rules skipped.

Contracts and data: share the phase-one v1 registry; key by scope and name. Fail closed on unknown versions.

Affected surface: src/ai_dotfiles/core/targets.py, src/ai_dotfiles/core/pi_agents.py, tests/unit/test_targets.py, tests/unit/test_pi_agents.py. Preserve existing skill, hook and MCP behavior.

Edge cases: use isolated roots, reject ambiguous names and preserve user files.

Test plan: Compare explicit and domain selections, reject missing orchestrate, verify Claude aliases inherit the parent model.

Environment facts: pi --version returned 1.6.1. Use temporary profiles only.

Open points: settled by ai-y6sc8 decisions 1–4. Report unsupported definitions explicitly.

## Definition of done

- [x] Update test_targets.py:test_pi_policy to assert AGENT RENDER under ai-dotfiles, keeping RULE SKIP.

- [x] Compare explicit and domain selections, reject missing orchestrate, verify Claude aliases inherit the parent model.
- [x] Verify resolve catalog roles and declared pi skills against the epic acceptance criteria and record test evidence.

## Journal

- backlog → to_do → wip. Phase 1 gate passed and ai-w1g7e was the sole eligible writer. Dispatch on epic/ai-y6sc8 with no overlap at 638cbe8.

- **wip → done.** Unit gate 44 passed including Pi AGENT render plus RULE skip, explicit/domain role resolution, alias inheritance, missing skills and tool constraints. Real catalog selected git-workflow-assistant and team-lead with orchestrate. Ruff and Black clean for all four paths. Mypy passed 94 source files. Registry v1 ready for publication.
