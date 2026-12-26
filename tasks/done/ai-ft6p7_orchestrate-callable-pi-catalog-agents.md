---
id: ai-ft6p7
kind: task
status: done
created_at: '2026-12-26T20:15:00+00:00'
parent: ai-y6sc8
dependencies: []
status_history:
- at: '2026-12-26T20:15:00+00:00'
  status: to_do
- at: '2026-12-26T20:24:59+00:00'
  status: wip
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
- at: '2026-12-26T22:13:43+00:00'
  status: done
  session:
    harness: codex
    id: 01a2b404-f066-79a3-bc2a-00544c4e491b
size: L
pr_phases:
  epic/ai-y6sc8:
  - 1
  - 2
  - 3
---

# Orchestrate callable Pi catalog agents

## Context

Execute approved ai-y6sc8 with ADR ai-y6sc8-1. Q1–Q3, impact tags, scope multipliers, size S / M / L as in the epic; subtasks use them verbatim.

## Phase order

1. Resolve roles then stage owned resources. Gate on unit and lifecycle tests.
2. Connect extension dispatch and bounded delegation. Gate on isolated child tests.
3. Exercise real Pi and publish documentation. Gate on full suite and pinned smoke.

## Branches and PRs

| Branch | Phases | Cut reason |
|---|---|---|
| epic/ai-y6sc8 | 1–3 | Final PR at epic close |

## Integration points

Use a v1 registry with roles indexed by scope and name. Replace fixture extension
with the packaged runtime before native smoke. Keep existing hooks and MCP intact.

## Coverage

Tests: ai-gc0yb owns native integration, earlier subtasks own focused tests.
Docs: ai-gc0yb owns README and builtin skill.
Process: existing pytest and quality checks suffice.

## Subtask classification

| ID | Title | Size | Executor | Estimate | Context files |
|---|---|---|---|---|---|
| ai-w1g7e | Resolve catalog roles and declared Pi skills | L | claude | 1–2 d · 4 files · ~+220/−10 LOC | src/ai_dotfiles/core/targets.py, src/ai_dotfiles/core/pi_agents.py, tests/unit/test_targets.py, tests/unit/test_pi_agents.py |
| ai-139eg | Publish owned Pi agent resources across scopes | L | claude | 1–2 d · 4 files · ~+390/−10 LOC | src/ai_dotfiles/core/pi_install.py, src/ai_dotfiles/core/dsh_migrate.py, tests/integration/test_pi_agent_install.py, tests/integration/test_pi_target.py |
| ai-wtvxv | Dispatch isolated Pi agents by name | L | claude | 1–2 d · 2 files · ~+350/−10 LOC | src/ai_dotfiles/scaffold/templates/pi_agents.js, tests/integration/test_pi_agent_runtime.py |
| ai-tmfh1 | Bound team-lead delegation to one worker level | M | claude | 0.5–1 d · 2 files · ~+120/−10 LOC | src/ai_dotfiles/scaffold/templates/pi_agents.js, tests/integration/test_pi_agent_runtime.py |
| ai-gc0yb | Verify callable Pi roles and document installation | L | claude | 1–2 d · 3 files · ~+280/−10 LOC | tests/integration/test_pi_agents.py, README.md, src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md |

## Acceptance criteria

- [x] All subtasks accepted in dependency order with one commit each.
- [x] Both agents and bounded delegation pass on Pi 1.6.1 with zero native skips.
- [x] Full regression suite and docs pass review before final PR.

## Journal

- Startup: ai-y6sc8 approved under ai-y6sc8-2, ai-y6sc8-1 fixed bounded delegation.
  Global inbox empty. File mode, ai-ft6p7 WIP with one prior orchestrator,
  branch epic/ai-y6sc8 at 638cbe8 in a linked worktree. Contract adapter
  startup no-proven-cycle. Container review provenance unknown, retain all gates.
- Phase 1 fresh sweep at 638cbe8, epic and both accepted ADRs, full bodies
  under tasks/backlog/ai-ft6p7 for ai-w1g7e and ai-139eg with all context_files.
  tm precedent list: ai-da8nc-2 ci-infra-retry, accepted one verified infra retry.
  git diff --stat 638cbe8..HEAD scoped to each context plus pi_install.py
  exited 0 twice with no output. No changed facts, no questions.
- Local test environment uses main checkout Poetry Python 3.12 dependencies
  plus isolated ada_url and PyYAML with worktree src first. No profile writes.

- ai-139eg and ai-w1g7e backlog → to_do after phase 1 sweep; ready returned
  only ai-w1g7e. Selected contract passed, ai-w1g7e to_do → wip.
  Prior session and linked worktree are this launch; no competing PR or holder.
  ai-w1g7e dispatch owns only targets.py, pi_agents.py, test_targets.py and
  test_pi_agents.py from its context. Baseline 638cbe8 diff empty, overlaps [].
  Native pi --help on an isolated profile confirms --no-session, --no-context-files,
  --no-skills and --no-prompt-templates.

- **ai-w1g7e → ai-139eg.** Accepted ai-w1g7e after 44 unit checks, lint,
  formatting, source typing and catalog verification. Roles v1 are produced
  by resolve_roles(elements, catalog, {name: Path(skills[path].link) for
  name, path in names.items()}) then render_registry(layout.scope, roles).
  Native baseline 19 passed with PI_BIN absolute because tests isolate PATH.
  Pre-existing, do not fix in this branch: bootstrap stopped on a permissions
  change in an external hook, leaving two untracked .claude/skills links.
  Keep them out of source commits. No external profile edits.

- **ai-139eg → ai-wtvxv.** Phase 1 gate passed on Pi 1.6.1 (279 tests,
  including isolated native and loopback MCP). Project and user install own
  ai-dotfiles/agents.json and extensions/ai-dotfiles-agents.js. Resources
  match .ai-dotfiles-ownership.json agents.{registry,extension}.sha256.
  No DSH edit needed because catalog_managed_paths reads iter_pi_local_paths.
  Phase 1 exercises fixture JS. Phase 2 must supply the actual pi_agents.js.

- **Phase 1 → Phase 2.** Verified 1343855. Fresh sweep at 1343855 for
  ai-wtvxv and ai-tmfh1 under tasks/backlog/ai-ft6p7, approved plan and
  ai-y6sc8-1/2, tm precedent list only ai-da8nc-2. Each git diff --stat
  638cbe8..HEAD scoped to the two runtime paths plus pi_install.py exited 0,
  +197/−58 in pi_install.py. DESIGN-GAP: publication exists now. Corrected
  current state and added read-only pi_install.py to both cards. No new fork.

- **ai-wtvxv → ai-tmfh1.** Named preflight no proven cycle, no overlaps.
  Accepted isolated runtime dispatcher and tests. Real Pi 1.6.1 loopback gate
  10 passed without skips, including both scopes and trust, skill preload,
  cancellation, pinned model and tool checks. Ruff/Black and mypy src passed.
  AI_DOTFILES_PI_CHILD points to private JSON used by guardChild. Keep both
  owned runtime files together and intersect tool grants at the next depth.

- **ai-tmfh1 → phase 3.** Phase-two baseline diff 1343855..96fae71 showed
  new dispatch and runtime tests (459 added lines). Updated design to use
  guardChild and existing fixtures. Named guard passed and overlaps empty.
  Native 1.6.1 loopback test_pi_agent_runtime.py: 14 passed without skips.
  Delegation constrained to depth-one team-lead and a same-scope worker,
  including missing preload and denied coordinator recursion. POSIX abort
  cleanup verified. Windows tree cleanup not exercised. Next native owner
  fixture must use a pinned provider, both named roles and live resources.

- **Phase 2 → Phase 3.** Fresh sweep on aa4027f. Phase-three direct task
  under tasks/backlog/ai-ft6p7, parent, epic, both accepted decisions and
  standing ci-infra-retry rule. git diff --stat 638cbe8..HEAD scoped to
  README, builtin skill, native agent test, pi_install.py and pi_agents.js
  exited 0 (400 additions, 58 deletions across install and dispatch).
  Updated the stale baseline and attached read-only implementation paths.
  No missing design or open decision.

- **ai-gc0yb native hold → scoped correction.** Pinned native project
  team-lead → git-workflow-assistant failed before worker launch. The local
  provider captured Project is not trusted on request 3 of 4 instead of 5.
  --no-approve is required for child isolation, so no change to approvals.
  The same trusted project grant may travel only within the managed launch
  contract as already approved by decisions 2 and 3. Added the runtime path
  to write scope after the earlier writer released it. Re-run both gates.

- **ai-gc0yb → local source gate.** Role and runtime gate 20 passed on
  Pi 1.6.1 with zero skips, including current model IDs, profile sentinel
  absence and trusted project delegation. Pinned named-role run separately
  6 passed. Local review confirmed docs and isolated trust behavior.
  Full suite covered in disjoint groups: 396 e2e through vendor_mattpocock,
  31 vendor_meta (unique real catalog clone, fsck verified, test-local
  insteadOf for printingpress), 71 remaining e2e and 2364 integration/unit.
  Total 2862 individual passes. Isolated Python environment includes ada_url
  and PyYAML for env-clearing subprocesses. Coverage run separately pending
  due to repeated upstream downloads. Ruff, Black, mypy src, node --check,
  diff check and wheel resource verification clean. No live install or push.

- **Local gate → source cut.** Five ordered implementation commits through 507ae0c. Both pinned runtime and acceptance suites passed, zero skips. Disjoint regression evidence 2862 passed, static docs peer review clean. Keep WIP until delivery is verified.

- **wip → done.** Source gate PR #34 passed on eb73274. Accepted 2867 tests, 92.06% coverage. Pinned Pi gate 304 passed. Closed all three review findings. Delivery gate pending on accounting head.
