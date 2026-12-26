---
id: ai-139eg
kind: subtask
status: done
created_at: '2026-12-26T20:15:05+00:00'
parent: ai-ft6p7
context_files:
- src/ai_dotfiles/core/pi_install.py
- src/ai_dotfiles/core/dsh_migrate.py
- tests/integration/test_pi_agent_install.py
- tests/integration/test_pi_target.py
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
- at: '2026-12-26T20:26:29+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
- at: '2026-12-26T20:31:25+00:00'
  status: wip
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
- at: '2026-12-26T20:38:02+00:00'
  status: done
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
dependencies:
- ai-w1g7e
---

# Publish owned Pi agent resources across scopes

## Goal

Publish owned Pi agent resources across scopes.

Size driver: L — two ownership scopes and rollback.

## Context files

tests/integration/test_pi_target.py

src/ai_dotfiles/core/pi_install.py
src/ai_dotfiles/core/dsh_migrate.py
tests/integration/test_pi_agent_install.py

## Implementation design

Baseline: 638cbe8. Current state: pi_install.py:_skill_skips omits agents and Pi has no managed role tool.

Changes: Feed resolved roles into PiPlan and publish a versioned registry plus packaged extension only when needed. Use existing file stamps and rollback. Preserve old manifests. Check project discovery and global PI_CODING_AGENT_DIR across peer targets. Stage the runtime from phase 2 via a fixture until integrated.

Contracts and data: share the phase-one v1 registry; key by scope and name. Fail closed on unknown versions.

Affected surface: src/ai_dotfiles/core/pi_install.py, src/ai_dotfiles/core/dsh_migrate.py, tests/integration/test_pi_agent_install.py. Preserve existing skill, hook and MCP behavior.

Edge cases: use isolated roots, reject ambiguous names and preserve user files.

Test plan: Exercise install, add, remove, reconcile, status, disable and repeat. Simulate symlink aliases, drift and replacement before ownership publication in both scopes.

Environment facts: pi --version returned 1.6.1. Use temporary profiles only.

Open points: settled by ai-y6sc8 decisions 1–4. Report unsupported definitions explicitly.

## Definition of done

- [x] Update tests/integration/test_pi_target.py:114,219 with valid role fixtures and owned registration assertions. Preserve foreign changes on races before replacement, ownership publication and rollback in both scopes.

- [x] Exercise install, add, remove, reconcile, status, disable and repeat. Simulate symlink aliases, drift and replacement before ownership publication in both scopes.
- [x] Verify publish owned pi agent resources across scopes against the epic acceptance criteria and record test evidence.

## Journal

- backlog → to_do. Phase 1 sweep passed, waiting for ai-w1g7e registry contract.

## Journal

- **to_do → wip.** Selected after 18f99a8, clean design scope, no overlaps, claim verified. Own Pi install, DSH migration and integration fixtures only.

- **wip → done.** Both scopes publish and retire owned registry and extension. Preserved isolated foreign files and concurrent replacements across replace, publication and rollback. 279 passed including pinned native Pi and loopback MCP with PI_BIN absolute. Publication tests use an injected extension fixture pending phase 2.
