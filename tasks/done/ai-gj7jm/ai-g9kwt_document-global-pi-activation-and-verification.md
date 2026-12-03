---
id: ai-g9kwt
kind: subtask
status: done
created_at: '2026-12-03T20:16:28+00:00'
parent: ai-gj7jm
context_files:
- README.md
- src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md
executor_agent: general-purpose
size: S
mode: write
phase: 2
status_history:
- at: '2026-12-03T20:16:28+00:00'
  status: backlog
- at: '2026-12-03T20:26:54+00:00'
  status: to_do
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
- at: '2026-12-03T21:09:23+00:00'
  status: wip
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
- at: '2026-12-03T21:13:48+00:00'
  status: done
  session:
    harness: codex
    id: 01a23b6c-d083-7b50-9b2b-fa9a64630d64
dependencies:
- ai-t3g2w
---

# Document global Pi activation and verification

## Goal

Document global Pi selectors, native discovery, ownership and recovery in both user-facing CLI references.

Size driver: Two documentation paths and verification against the implemented command help and fixtures.

## Context files

- `README.md`
- `src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md`

## Implementation design

**Baseline:** `88617d74550e4d1bbc96f8e1082b48cefd579a69`. Both references currently describe Pi as project-only.

**Changes:** Align README quick start, how it works, configuration/multi-target, command table, and a Pi global installation section beside the project section. Update the built-in skill's target frontmatter/intro, packages, migration/reconciliation, and command/help notes. Scope any Claude-only MCP limitation to Claude. Preserve project examples and anchors.

Document the explicit global `--enable-target pi` and `--disable-target pi` commands, mutual exclusion, implicit Claude, preserved packages, `--strict-deps`, ordinary global lifecycle and owning `.ai-dotfiles-ownership.json`. Cover native profile paths, scoped retirement and recovery after mixed/domain writes, resource filters, trust, and configured MCP behavior. Document project/user name precedence, v1 compatibility and current hook filtering as approved in epic decision 12. Show `status -g`, `reconcile -g --check`, then `pi` and `/skill:cc-review 123` without a launch flag.

**Affected surface:** `README.md` and the packaged built-in skill only. Use the epic's pinned Pi profile/skill/trust/MCP sources and the producer's implemented paths and command help.

**Test plan:** Check actual option help and isolated 1.6.1 proofs for scope/paths, trust, overlap, and recovery. Confirm examples match CLI behavior and run `git diff --check`.

## Definition of done

- [x] README and builtin CLI reference describe the shipped global commands and Pi native paths, project trust, overlap and recovery behavior.
- [x] Document how to run cc-review in Pi without an explicit skill flag and verify the examples against approved behavior and CLI help.

## Evidence

- Compared actual CLI help and native profile behavior with both documents. Internal anchors, pinned references and Git whitespace checks passed.
- Pi 1.6.1: 90 focused tests passed with zero skips. A disposable global lifecycle rehearsal confirmed RPC discovers exactly one catalog-backed cc-review command.
