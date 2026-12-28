---
id: ai-6xv8w
kind: task
status: done
created_at: '2026-12-28T06:48:15+00:00'
parent: ai-2qz78
pr_phases:
  epic/ai-2qz78:
  - 1
  - 2
  - 3
dependencies: []
status_history:
- at: '2026-12-28T06:48:15+00:00'
  status: backlog
- at: '2026-12-28T06:55:01+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a2ae94-9995-7c31-ad7a-9f14a04fddcf
- at: '2026-12-28T06:57:05+00:00'
  status: wip
  session:
    harness: codex
    id: 01a2b91c-c76f-7c41-a58b-405b89a694a2
- at: '2026-12-28T07:46:55+00:00'
  status: done
  session:
    harness: codex
    id: 01a2b91c-c76f-7c41-a58b-405b89a694a2
size: L
---

# Orchestrate selective Pi rules and reporting

## Context

Implement Q3-approved ai-2qz78 at 18a40f6. The current Pi adapter embeds all selected Markdown in every turn. Preserve the owner-approved decisions and trust boundaries. Follow the linked decisions in the parent epic.

## Phase order

1. Publish deterministic v2 entries through the existing transaction. Gate on install and target suites in both profiles.
2. Select rules before model requests, then wire child dispatch against the same engine. Gate on native provider observations of decisions 1–2 and bounded delegation.
3. Display and test the active snapshot, align docs and run final integration. Require Q3 decision 3 and the full local gates before handoff.

## Branches and PRs

| Branch | Phases | Cut reason |
|---|---|---|
| `epic/ai-2qz78` | 1–3 | Final PR at epic close |

## Integration points

Serialize all writers. Pass the v2 envelope and the isolated selection engine forward through the accepted predecessor commits. Capture the effective request at a local provider in disposable profiles. Verify Pi 1.6.1 and node before native tests. Run full pytest, mypy src/, Ruff and Black plus git diff --check. Preserve peer configuration and custom extensions. Only release the assembled PR after the complete v2 path passes.

## Shared vocabulary

Q1–Q3, impact tags, scope multipliers, size S / M / L as in the epic; subtasks use them verbatim.

## Coverage

- Tests: ai-nvxw0 installation, ai-d4bc1 native activation, ai-2cxdz role isolation, ai-9nzye RPC.
- Docs: ai-9nzye owns README and the packaged CLI skill.
- Process: existing CI provisions Pi 1.6.1. No workflow changes needed. Apply ai-2qz78-4 only for confirmed infrastructure failure.

## Subtask classification

| ID | Title | Size | Executor | Estimate | Context files |
|---|---|---|---|---|---|
| ai-nvxw0 | Publish structured Pi rule metadata | M | general-purpose | 1–1.5 d · 3 files · ~+175/−30 LOC | `src/ai_dotfiles/core/pi_install.py`, `tests/integration/test_pi_agent_install.py`, `tests/integration/test_pi_target.py` |
| ai-d4bc1 | Select Pi rules before model requests | L | general-purpose | 2–3 d · 3 files · ~+370/−35 LOC | `src/ai_dotfiles/scaffold/templates/pi_rules.js`, `tests/integration/test_pi_agents.py`, `tests/integration/test_pi_agent_runtime.py` |
| ai-2cxdz | Propagate selective rules to Pi workers | L | general-purpose | 1.5–2 d · 6 files · ~+220/−30 LOC | `src/ai_dotfiles/core/pi_agents.py`, `src/ai_dotfiles/scaffold/templates/pi_agents.js`, `src/ai_dotfiles/scaffold/templates/pi_rules.js`, `tests/unit/test_pi_agents.py`, `tests/integration/test_pi_agent_runtime.py`, `tests/integration/test_pi_agents.py` |
| ai-9nzye | Explain active Pi rules with /rules | M | general-purpose | 0.5–1 d · 4 files · ~+140/−15 LOC | `src/ai_dotfiles/scaffold/templates/pi_rules.js`, `tests/integration/test_pi_agents.py`, `README.md`, `src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md` |

## Acceptance criteria

- [x] Resolve all four subtasks in order and verify each definition of done against its commit.
- [x] Confirm the local provider receives matching bodies once and /rules reports their exact byte counts without a model call.
- [x] Pin native Pi 1.6.1 with zero skips, validate the full suite, static checks and both references before the final PR.

## Journal

Owner approval ai-2qz78-5 on 2026-12-28. Planning and cut live in the file-mode project.

## Execution notes

**to_do → wip.** epic/ai-2qz78, phases 1–3, single cut. Startup and selected
pr_contract checks returned no-proven-cycle, unproven []. Work-check clear.
Phase 1 sweep at e67f631: tasks/backlog/ai-6xv8w/ai-nvxw0*, full tm context,
tasks/backlog/ai-2qz78*, ADRs ai-2qz78-1 through -5. Standing records:
[{"impact":["time"],"options":[{"label":"Один повтор после проверки очереди","cost":"Один повтор и ожидание по очереди CI, если логи подтвердят сбой инфраструктуры."},{"label":"Ждать владельца","cost":"При таком сбое продолжение PR ждёт вашего решения."}],"context":"Решение 5 плана ai-da8nc. В репозитории CLI есть GitHub Actions для PR. Если проверка упадёт из-за инфраструктуры, допускаем один повтор после проверки очереди и логов или ждём владельца.","class":"ci-infra-retry","epic":"ai-da8nc","kind":"decision","status":"accepted","asked_by":"q2","recommended":"Один повтор после проверки очереди","blocks":["ai-da8nc"],"route":"block","id":"ai-da8nc-2","created_at":"2026-12-03T19:39:27+00:00","answer":{"option":"Один повтор после проверки очереди","note":"","by":"owner","at":"2026-12-03T19:42:42+00:00"},"status_history":[{"at":"2026-12-03T19:42:42+00:00","status":"accepted"}],"standing":true}]
git diff --stat 18a40f6..HEAD -- src/ai_dotfiles/core/pi_install.py tests/integration/test_pi_agent_install.py tests/integration/test_pi_target.py
exited 0, empty. No changed facts, no forks. ai-nvxw0 claimed, overlaps [].

**ai-nvxw0 → ai-d4bc1.** 9a5fa75 v2 publication, 127 tests green. Phase 2 epic/ai-2qz78 @ 9a5fa75. Read tasks/backlog/ai-6xv8w/ai-d4bc1*, ai-2cxdz* with tm context, pre-decided rows tasks/backlog/ai-2qz78* plus ADRs ai-2qz78-1..5 and unchanged Phase 1 standing JSON above. For each task git diff --stat 18a40f6..9a5fa75 -- <context_files> exited 0, empty. No forks. work-check review matched this isolated copy and tracker metadata alone. Contract preflight clear, overlaps []. Gate: PI_BIN=$(command -v pi) pytest -q tests/integration/test_pi_agents.py tests/integration/test_pi_agent_runtime.py.

**ai-d4bc1 → ai-2cxdz.** At 818ae21 only expected Phase 2 files changed: git diff --stat 18a40f6..HEAD -- src/ai_dotfiles/core/pi_agents.py src/ai_dotfiles/scaffold/templates/pi_{rules,agents}.js tests/unit/test_pi_agents.py tests/integration/test_pi_{agent_runtime,agents}.py exited 0 with pi_rules.js +197, test_pi_agent_runtime.py +186, test_pi_agents.py +75 lines of diff. Existing gate and decisions apply. Exported activateRules(pi, records, effectiveTools) and validateRegistry(registry, scope) match the intended handoff. tm work-check found only this tree and our metadata. Preflight selected ai-2cxdz, no overlaps. Pi 1.6.1 and node v24.13.1 with the isolated provider remain mandatory.

**ai-2cxdz → ai-9nzye.** Phase 3 epic/ai-2qz78 @ 260c7c2. Read tasks/backlog/ai-6xv8w/ai-9*, full tm context including README.md, packaged skill, pi_rules.js, test_pi_agents.py, tasks/backlog/ai-2qz78* Pre-decided decisions and accepted ADRs 1–5. Standing JSON unchanged as retained above. git diff --stat 18a40f6..HEAD -- src/ai_dotfiles/scaffold/templates/pi_rules.js tests/integration/test_pi_agents.py README.md src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md exited 0, pi_rules.js 200 and test_pi_agents.py 146 lines of diff. Existing snapshot and tests match design. No corrections, forks or additional questions. Prior-work check found only our planning commit e67f631 and own branch. Pre-flight clear. Full local gates and RPC /rules checks required.

**Phase 3 → final gate.** Verified 2/2 on all four direct items against publication, parent selector, child isolation and report commits in order. The RPC fixture verified reports against actual managed UTF-8 fragments with no additional request. The Pi mock needed registerCommand after /rules, corrected in bd739d4 and verified in 12 cleanup cases. Pi 1.6.1 and Node 24, 382/382 Pi and target tests, zero skips. Full pytest: 2921 passed; the 24 DSH runtime setups required canonical local RC2 fixture path (normalise with pwd -P). All 24 passed on rerun, 2945/2945 total across both invocations. Ruff check src/ tests/, Black --check src/ tests/, mypy src/, git diff --check origin/main...HEAD and tm validate --all passed. README.md and bundled skill aligned. Final PR gate ready.

**Review → delivery decision.** PR #35 at d418dd8 passed CI. Reconciled all
14 findings in the first two batches. On delta review, four independent items
cover symlink resolution and provider payload formats. Technical scope
correction: the prior guard pins its engine in core/pi_install.py at generation.

FORK: PR #35 JhGHx. The Pi 1.6.1 extension runner chains before_provider_request
handlers and only reports response status and headers afterwards. The owner
gate ai-2qz78-6 blocks the parent delivery under ADR 2. Option one limits the
receipt boundary to the managed extension and requires it to run last. Option
two adds transport-specific verification and blocks retries without evidence.
The owner selected **Подтверждать на этапе нашего расширения** under
[ai-2qz78-6](../decisions/ai-2qz78-6_owner-decision.md), answered by owner at execution.
The managed before_provider_request handler checks each required section.
Load it last among system instruction rewriters. Later replacements cannot
be verified by that handler. Native tests exercise both orders with a local
provider. README and the packaged skill describe the boundary and retry risk.

Planning lesson: test actual provider payload replacement after selection in
both extension orders before promising that matching writes wait for verified
delivery. The reporting boundary in ADR 3 does not settle mutation policy.
