---
id: ai-gj7jm
kind: task
status: wip
created_at: '2026-12-03T20:16:11+00:00'
parent: ai-da8nc
dependencies: []
status_history:
- at: '2026-12-03T20:16:11+00:00'
  status: backlog
- at: '2026-12-03T20:26:53+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
- at: '2026-12-03T20:26:53+00:00'
  status: wip
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
pr_phases:
  epic/ai-da8nc:
  - 1
  - 2
---

# Orchestrate global Pi catalog installation

## Intake

давай запланируем и реализуем поддержку pi для глобального скоупа и добавь pi в global.json

## Context

Epic ai-da8nc was approved at Q3 in ai-da8nc-5. The resources are skills,
supported catalog hooks and MCP. The supervisor executes one write task at a
time, verifies tests and owns publication, and applies the merged CLI in the
owner's existing storage. The approved decisions are carried into every brief.

## Phase order

1. Establish native user profile ownership and transactional publication.
   Verify the legacy and current Pi hook coexistence matrix and Pi MCP behavior.
2. Integrate and document CLI lifecycle. Gate the PR on Python 3.12 lint,
   types and coverage with non-skipped Pi 1.6.1 smoke on the PR revision. Set `PI_BIN` to the verified Pi 1.6.1 executable and run `pytest -q tests/integration/test_pi_global_core.py tests/integration/test_pi_global.py tests/integration/test_pi_hooks.py tests/integration/test_pi_mcp.py::test_installed_mcp_in_pinned_pi` with zero native skips.
3. Following acceptance and authoritative merge, install the pinned revision
   and verify live activation with the approved profile and manifest checks.
   This is the coordinator's acceptance step rather than source work.

## Branches and PRs

| Branch | Phases | Cut reason |
| --- | --- | --- |
| `epic/ai-da8nc` | 1–2 | Single shippable source PR preceding the live activation. |

## Integration points

- The core contract publishes all three resource types and exposes the scoped
  planner/apply APIs. Hook coordination consumes the scope-aware generator.
- The CLI calls the shared API, including its scope-collision and recovery
  guarantees. Documentation follows the actual CLI and profile contract.
- The supervisor records source CI, native fixtures and immutable merge
  provenance before live activation. Recovery follows the approved plan.

## Shared vocabulary

Q1–Q3, impact tags, scope multipliers, size S / M / L as in the epic;
subtasks use them verbatim.

## Coverage

- Profile, project regressions and native skill/MCP proofs: ai-nvk5x.
- Managed hook runtime and native compatibility: ai-m7gr8.
- CLI fixtures, regression checks and CI acceptance: ai-t3g2w.
- User-facing documentation and examples: ai-g9kwt.
- Live verification and recorded CI/review evidence: coordinator.
- Existing CI, release automation and templates outside the CLI skill do not
  require process changes for this delivery.

## Subtask classification

| ID | Title | Size | Executor | Estimate | Context files |
| --- | --- | --- | --- | --- | --- |
| ai-g9kwt | Document global Pi activation and verification | S | general-purpose | 0.25 d · 2 files | `README.md`, `src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md` |
| ai-m7gr8 | Coordinate managed Pi hooks across scopes | M | general-purpose | 0.5–1 d · 5 files | `src/ai_dotfiles/core/pi_hooks.py`, `src/ai_dotfiles/core/pi_install.py`, `src/ai_dotfiles/scaffold/templates/pi_hooks.js`, `tests/integration/test_pi_hooks.py`, `tests/fixtures/pi_hook_bridge_v1.js` |
| ai-nvk5x | Plan and publish native Pi profile resources | L | general-purpose | 1–2 d · 4 files | `src/ai_dotfiles/core/pi_install.py`, `src/ai_dotfiles/core/pi_mcp.py`, `src/ai_dotfiles/core/paths.py`, `tests/integration/test_pi_global_core.py` |
| ai-t3g2w | Integrate global Pi CLI lifecycle | L | general-purpose | 1–2 d · 10 files | `src/ai_dotfiles/commands/install.py`, `src/ai_dotfiles/commands/add.py`, `src/ai_dotfiles/commands/remove.py`, `src/ai_dotfiles/commands/reconcile.py`, `src/ai_dotfiles/commands/status.py`, `src/ai_dotfiles/core/dsh_migrate.py`, `tests/integration/test_pi_global.py`, `tests/integration/test_pi_target.py`, `src/ai_dotfiles/core/pi_install.py`, `src/ai_dotfiles/core/dependencies.py` |

## Acceptance criteria

- [x] All source subtasks pass their named tests and are accepted with their corresponding commits.
- [ ] Source PR passes review and CI, and its merge revision is recorded.
- [ ] The actual global manifest adds Pi, the remaining values match the snapshot, and Pi global reconciliation is clean.
- [ ] Pi 1.6.1 discovers the global cc-review bundle and the global hook bridge in the owner's effective profile.

## Journal

- Q3 approval ai-da8nc-5 recorded for the reviewed plan. The four scope and
  execution decisions remain in the epic and its linked records.
- The breakdown critic and `tm cut-check ai-gj7jm` accepted the source cut.
- Phase 1 — `epic/ai-da8nc`, baseline `88617d74550e4d1bbc96f8e1082b48cefd579a69`.
  Sweep read ai-nvk5x, ai-m7gr8 and decisions ai-da8nc-1 through -5.
  Both scoped baseline diffs and source status returned no changes.
  `tm precedent list` confirmed ai-da8nc-2 as the standing CI retry rule.
  Initial work-check found the prepared branch and worktree, with no prior
  child commit, PR, conflicting worktree or execution claim. Reuse this cut.
- ai-nvk5x verified on the scoped diff: 129 Pi tests passed, including all pinned native cases. Ruff, Black, mypy and Git whitespace checks passed.
- ai-m7gr8 verified on the scoped diff: 144 Pi tests passed with zero skips and 14 native hook cases. The producer scope seam matched the approved design. Full lint and type checks passed.
- Phase 2 — `epic/ai-da8nc`, producer head `02b3b9e6a91cb0c3652f5a63e5446605e0e99430`.
  The sweep read ai-t3g2w, ai-g9kwt and accepted decisions ai-da8nc-1 through -5.
  Scoped source diffs were empty. The exported profile API matched the design.
  Reproduction showed that an unrelated legacy invocation must avoid strict Pi
  resolution when none of its targets or owned resources uses Pi. Added the
  shared applicability guard and regression to the existing cut; no product fork.
  Standing retry rule ai-da8nc-2 matched and work-check showed only the prepared
  branch, its worktree and this session.
- Disposable rehearsal against a copy of the active package selection: explicit enable selected 25 skills and the hook extension, native Pi RPC registered cc-review, and explicit disable restored the original manifest selections while preserving native settings.
- ai-t3g2w compatibility check found that an exact forced removal may already lack its catalog source. Preserve existing removal through the shared dependency traversal and test the absent-source case. No product fork.
- ai-t3g2w verified on the scoped diff: 315 focused tests passed with zero skips. Global commands and domain mutations covered native Pi and existing targets. Ruff, Black, mypy and Git whitespace checks passed.
- ai-g9kwt verified both CLI references, actual command help and the disposable native discovery example. Ninety targeted checks passed without skips.
- PR #33 round one found gaps in forced dependency removal, scope selection,
  Codex preflight, global MCP working directories and concurrent manifest edits.
  Planning lesson: verify peer-target configuration and native process defaults
  before publication, and exercise races at the file replacement boundary.
- PR #33 round two checked shared skill directories, Claude ownership,
  unavailable filesystem roots, concurrent edits to retained profile files,
  and malformed selectors in unaffected manifests.
