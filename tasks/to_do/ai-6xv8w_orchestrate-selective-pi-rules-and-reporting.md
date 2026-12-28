---
id: ai-6xv8w
kind: task
status: to_do
created_at: '2026-12-28T06:48:15+00:00'
parent: ai-2qz78
dependencies: []
status_history:
- at: '2026-12-28T06:48:15+00:00'
  status: backlog
- at: '2026-12-28T06:55:01+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a2ae94-9995-7c31-ad7a-9f14a04fddcf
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

- [ ] Resolve all four subtasks in order and verify each definition of done against its commit.
- [ ] Confirm the local provider receives matching bodies once and /rules reports their exact byte counts without a model call.
- [ ] Pin native Pi 1.6.1 with zero skips, validate the full suite, static checks and both references before the final PR.

## Journal

Owner approval ai-2qz78-5 on 2026-12-28. Planning and cut live in the file-mode project.
