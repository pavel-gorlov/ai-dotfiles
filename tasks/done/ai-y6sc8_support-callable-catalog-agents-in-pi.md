---
id: ai-y6sc8
kind: epic
status: done
created_at: '2026-12-26T20:09:25+00:00'
success_metrics:
- Pi 1.6.1 invokes both catalog roles by name and returns their results.
- Repeat installation is idempotent and removal preserves foreign resources.
out_of_scope:
- Rule adapters and changes to other targets.
- Arbitrary model alias mappings and third-party extension management.
status_history:
- at: '2026-12-26T20:09:25+00:00'
  status: backlog
- at: '2026-12-27T14:18:01+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a2ae94-9995-7c31-ad7a-9f14a04fddcf
- at: '2026-12-27T14:18:03+00:00'
  status: wip
  session:
    harness: codex
    id: 01a2ae94-9995-7c31-ad7a-9f14a04fddcf
- at: '2026-12-27T14:18:05+00:00'
  status: done
  session:
    harness: codex
    id: 01a2ae94-9995-7c31-ad7a-9f14a04fddcf
---

# Support callable catalog agents in Pi

## Intake

Давай реализуем поддержку агентов в Pi $intake

## Why

Pi users see catalog agents skipped in 0.6.0. Installed skills alone cannot
dispatch the roles they reference. The prior global epic ai-da8nc excluded agents.

## Goal and success metrics

After installation and a fresh trusted Pi session, invoke git-workflow-assistant
and team-lead by name in isolated contexts. Verify result propagation, active
model inheritance and actual orchestrate preload for team-lead. Exercise both
explicit agents and domains. Repeat install produces no drift. Removing one
scope preserves the other and user files. Unsupported definitions explain why.

## Out of scope

Rules, other targets, automatic conversion of arbitrary harness instructions,
provider setup, third-party extension management and live owner profile changes.

## Pre-decided decisions

1. Reuse Pi planning and ownership for the extension and role data — none —
   decided by agent. Keep rules skipped in pi_install.py:_skill_skips.
2. Use a uniquely named managed Pi tool and a closed registry of installed
   roles. Inherit the active model for Claude aliases. Resolve declared skills
   in the same scope before launch and fail clearly on missing dependencies.
   Preserve tool restrictions or refuse unsupported roles — none — decided by agent.
3. Allow only team-lead at depth one to call a non-coordinator worker at
   depth two. Reject recursive and deeper calls before spawn. Pass a bounded
   task brief, working directory and inherited model. Never forward the full
   session. Verify team-lead → worker → result and denied recursion in Pi.
   — ux / time — answered by owner at Q2 — [ai-y6sc8-1](../decisions/ai-y6sc8-1_owner-decision.md).
4. One PR after isolated verification — none — decided by agent. No live step
   requires merged code.

## Scope multipliers

None identified. Use a single Pi runtime and the existing ownership format.

## Phases

Size: L — driver: Python catalog handling, managed Pi extension and real
cross-scope invocation checks.

### Phase 1 — Resolve and install roles

Update core/targets.py AGENT routing and tests/unit/test_targets.py.
Check dsh_migrate.py iter_pi_local_paths and mixed Claude, Codex, DSH, Pi
manifests. Recheck ownership at replacement under simulated concurrent edits.
Reject sibling target aliases including symlinked agent destinations. Recheck
both scopes before ownership publication and preserve intervening foreign edits.

Extend pi_install.py collection, planning and reversible publication for
project and global scopes including PI_CODING_AGENT_DIR. Validate name,
description, skills, prompt and restrictions. Refuse collisions, foreign files,
unsafe paths and changed inputs before writing. Cover install, status,
reconcile, removal, rollback and old manifests in tests/integration/test_pi*.py.

### Phase 2 — Dispatch in Pi

Expose ai_dotfiles_agent({name, task, scope}) with explicit project selection
and user default. Pin provider/model, verify the effective model, refuse
fallback. Use --no-session, disable ambient extensions and explicitly load only
approved managed resources within parent restrictions. Never add tools to the
parent grant. Test disabled extensions and previously trusted directories.
Disable ambient context, skills and prompt templates with --no-context-files,
--no-skills and --no-prompt-templates. Verify project and profile sentinels
are absent from the child request. Explicitly supply the selected skill text.

Use a packaged extension under scaffold/templates. Register one tool across
profiles, default to user roles and require explicit trust and selection for
project roles. Refuse unapproved project execution in headless mode. Launch
Pi with an argument vector, isolated session and role instructions. Propagate
errors, cancellation and result. Enforce depth in the child before dispatch.
Test with a local deterministic provider and temporary profiles.

### Phase 3 — Verify the user workflow

Use synthetic catalog fixtures for both named roles and a worker, with
relative skill references. Require PI_BIN=pi poetry run pytest -q
tests/integration/test_pi_agents.py with exact version 1.6.1 and zero skips.
Inspect provider input for the skill sentinel and absence of parent history.
Missing skills must prevent process creation.

Run pinned Pi 1.6.1 smoke tests without skips for both roles, skill preload,
failure cases and profile coexistence. Run pytest, mypy, Ruff and Black.
Update README.md and src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md
with install, invocation, limitations and cleanup examples.

## Decisions

[ai-y6sc8-2](../decisions/ai-y6sc8-2_owner-decision.md) — owner approved after
one critic round, three corrections and a pre-mortem. Reviewed SHA-256
19c0ad94057cc171541f0b6b072577ecefbe1d068793388c4c96514da4cc2d40.

### Assumptions verified

Pi 1.6.1 installed locally. The upstream [example](https://github.com/earendil-works/pi/tree/v1.6.1/packages/coding-agent/examples/extensions/subagent)
launches a JSON child, but agents.ts omits skills. Use the same CLI boundary
with explicit preload. Follow [extension discovery](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/docs/extensions.md),
[trust](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/docs/security.md)
and [skills](https://github.com/earendil-works/pi/blob/v1.6.1/packages/coding-agent/docs/skills.md).
Test with an overridden profile and run child processes with the same trusted
extension policy as the parent. Depth limits bound managed dispatch only.

### Alternatives lost

Installing Markdown alone leaves no invocation tool. Linking the npm example
assumes a fixed package layout and misses declared skill preload.

[ai-y6sc8-1](../decisions/ai-y6sc8-1_owner-decision.md) — bounded team-lead delegation, 1–2 extra days.

## Approval

Approved by owner at Q3 on 2026-12-26.
