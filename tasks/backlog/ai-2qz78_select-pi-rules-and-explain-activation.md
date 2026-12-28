---
id: ai-2qz78
kind: epic
status: backlog
created_at: '2026-12-27T19:16:08+00:00'
success_metrics:
- Matching Pi requests receive each active rule once and omit unrelated bodies.
- /rules reports the measured activation set without a provider call.
out_of_scope:
- Claude migration, permission prompts and Homebrew publication.
status_history:
- at: '2026-12-27T19:16:08+00:00'
  status: backlog
---

# Select Pi rules and explain activation

## Intake

> Что ещё из того что реализовано для codex и claude code мы можем добавить в Pi
>
> 1

The owner selected “Выборочная загрузка правил и /rules” as one epic.
Keep always-on instructions in context, select path-scoped rules for matching
files and make description-based rules available on demand. Show the sources,
activation reasons and context size in `/rules` for the actual model request.
Use the catalog's `secrets.md` as a concrete case for matching and unrelated
files. Exclude Claude migration and tool permission prompts from this epic.

## Why

Pi 0.8.0 appends every selected rule in full, including the paths metadata.
The six-rule profile costs about 64 KB even on unrelated work. Owners cannot
inspect whether instructions reached the latest model request. A secrets rule
first seen after writing a file is too late to guide that edit.

## Goal and success metrics

- A local provider sees each eligible body once per request in the managed
  section, zero inactive bodies and zero untrusted project rules. Cover both
  roots together, standalone and domain sources, direct and delegated sessions.
- With a fixture secrets.md scoped to **/.env* and **/*.sops.yaml, unrelated
  file operations add zero bytes of its body. A first matching edit activates
  the instructions before mutation. Verify the file bytes at each request.
- /rules shows the most recent request in this session, with source, scope,
  activation reason and UTF-8 bytes. Compare against captured provider data.
  Running the command causes zero additional model requests.

## Out of scope

Claude migration, execution permissions, shell command parsing, arbitrary
third-party tool paths, scanning project files, cross-process history reports,
provider billing, publishing a release and changing the owner's catalog.
No feature flag, dual code path, compatibility shim, legacy-data support,
configurability, speculative generalisation or new abstraction.

## Pre-decided decisions

1. По описанию — по запросу — ux — applied recommendation by agent; veto until Q3 —
   [ai-2qz78-1](../decisions/ai-2qz78-1_owner-decision.md). Nonempty paths
   take precedence, then always_on: true, then nonempty description. Other
   rules stay ambient. Explicit selection of description-only rules lasts
   one user turn. Mark a personal baseline always_on: true to keep it ambient.
   Expose ai_dotfiles_rule only when active; intersect the role and parent
   tool grants. With --no-tools or read-only grants keep ambient instructions
   and omit the unavailable lookup tool and its discovery index. Never expand
   a tool grant. Test both parent and child requests.
2. Сначала показать правило, затем повторить запись — ux — applied recommendation by agent; veto until Q3 —
   [ai-2qz78-2](../decisions/ai-2qz78-2_owner-decision.md). On a new matching
   edit/write block before mutation, queue all matching rules, return their IDs
   and a retry instruction. Permit retry only after a model request carrying
   those bodies. Reads activate on success for the next request.
3. Последний запрос текущей сессии — ux — applied recommendation by agent; veto until Q3 —
   [ai-2qz78-3](../decisions/ai-2qz78-3_owner-decision.md). Show active rules
   only. Report managed UTF-8 bytes at Pi context assembly, before any subsequent
   provider-specific rewrites. No extra storage for child sessions.
4. Use the existing managed publication, explicit profile/project scope and
   isolated worker contract — none — decided by agent. Retain the verified
   data-only handoff. No new dependency or extra writes at runtime.
5. One branch and one PR after isolated verification — none — decided by agent.
   No live step needs merged code.
6. Один повтор после проверки очереди — time — applied standing rule ci-infra-retry by agent; veto until Q3 —
   [ai-2qz78-4](../decisions/ai-2qz78-4_owner-decision.md). Only retry once
   after logs prove a runner infrastructure failure and the queue is checked.

## Scope multipliers

None identified. Regenerate the registry from catalog sources with reconcile.
If an older registry remains, give a scope-specific reconcile diagnostic.

## Phases

Size: L — driver: file operations and model requests occur at different times,
with separate trust and session state in parent and delegated Pi processes.

### Phase 1 — Preserve rule applicability

Replace the flattened prompt in core/pi_install.py:_rule_context and
_collect_generated with deterministic versioned records (scope, relative
source, paths, always_on, description, body). Parse once from verified bytes,
preserve manifest order and reject malformed selectors before writes.
Use tests/integration/test_pi_agent_install.py and test_pi_target.py to gate
ownership, rollback, profile overrides, alias refusal, concurrent edits at
publication, idempotency, removal and unchanged Claude/Codex/DSH outputs.

### Phase 2 — Select rules in each request

Include ai_dotfiles_rule in core/pi_agents.py:_TOOLS as an eligible capability.
Intersect parent active tools and the role grant. Cover positive and negative
grants in tests/unit/test_pi_agents.py and the native runtime suite. Register
selection inside the child guard before the worker or non-delegating lead
returns early. Carry the verified rule code in the existing explicit guard
bundle, with no sibling import from a temporary directory. Verify the bundled
bytes against ownership before copying. Pin the rules digest (including absence)
in both scopes for each delegation chain and refuse mid-chain replacement.
Keep pending and delivered IDs distinct, including two writes to the same file
in one response. Both must wait until the following request includes the rule.

Use the packaged pi_rules.js in scaffold/templates and pi_agents.js. Use
Pi 1.6.1 context_with_system per request, keeping the existing system prefix,
tool declarations, history and role/skill context intact. Supply short discovery
metadata for on-demand rules. Explicitly load by scoped source ID through a Pi
tool with no arbitrary file access. Keep activation per user turn, including
follow-up requests. Deduplicate within each scope. Clear on session changes.
Resolve literal directories and project-relative POSIX globs against normalized
built-in read/edit/write targets with Node path.posix.matchesGlob. Reject
outside-root and escaping symlink matches. Do not infer paths from prose.
Keep profile and trusted project inputs separate. Carry verified records into
isolated children with the guarded extension, preserving allowlists, ownership
digests, parent rulesHash validation and delegation depth. Do not discover
ambient extensions in children. Gate with native tests in test_pi_agents.py
and test_pi_agent_runtime.py, including first write, mixed batches and denial.

### Phase 3 — Explain the last request

Register a single /rules across both roots using the synchronous Pi event
claim pattern. Derive a per-session snapshot from the same selected sections.
List each active source, scope, reason and byte count, total including framing
and discovery overhead. Show an empty state before the first request. Avoid
logging prompts, file contents, absolute paths and model history. Reset on
reload and session switch. Verify via Pi RPC and local provider captures for
matched/unmatched paths, role isolation, repeated turns and disabled extensions.
Update README.md and src/ai_dotfiles/scaffold/templates/builtin_ai_dotfiles_skill.md.
Require the pinned Pi suite without skips, pytest, Ruff, Black and mypy.

## Decisions

[ai-2qz78-6](../decisions/ai-2qz78-6_owner-decision.md) — answered by owner during PR review.
ADR 2 checks each required section at the managed before_provider_request
handler. Load it last among extensions that rewrite the system instructions.
Later third-party rewrites are beyond the visibility of that handler.

[ai-2qz78-5](../decisions/ai-2qz78-5_owner-decision.md) — approved by owner
after two critic rounds and pre-mortem. Reviewed SHA-256
`b5aaf97cd6aa96b7cebe2e909c146febfc771d72cdd967d6b48c4f07a29f9a64`.

[ai-2qz78-1](../decisions/ai-2qz78-1_owner-decision.md) — description rules on demand.
[ai-2qz78-2](../decisions/ai-2qz78-2_owner-decision.md) — defer the first matching mutation.
[ai-2qz78-3](../decisions/ai-2qz78-3_owner-decision.md) — session report.
[ai-2qz78-4](../decisions/ai-2qz78-4_owner-decision.md) — ci-infra-retry, one verified infrastructure retry.
All four accepted by agent (answer.by: agent), subject to veto until Q3.

Local provider probe with Pi 1.6.1 and a disposable registered lookup tool:
pi --offline --no-session --no-approve --no-mcp --mode json --model local/fixture
--no-extensions -e managed.js <flags> -p ping → --tools read yielded [read],
--no-tools yielded [], --tools read,ai_dotfiles_rule yielded [read,ai_dotfiles_rule].
Default tools included read, bash, edit, write and ai_dotfiles_rule. All four
ran context_with_system with system at index zero. Assert these in runtime tests.
Exercise pi_install.py:_publish_transaction, _check_agent_aliases and peer homes
with a symlink alias and an intervening registry edit between displacement and
publication. Require rollback to preserve the external edit and adjacent files.

Research baseline: git rev-parse --short HEAD → 18a40f6. pi --version → 1.6.1.
node -v → v24.13.1. Node path.posix.matchesGlob matched **/.env* against .env,
.env.local and a/.env. Pi event.prompt follows file expansion. No structured
attachment list in before_agent_start. Test provider messages, since other
extensions can modify a request after context assembly. Use synthetic secrets
and a local provider in temporary profiles only.

[Pi events](https://raw.githubusercontent.com/earendil-works/pi/v1.6.1/packages/coding-agent/docs/extensions.md)
cover tool_call and context_with_system. [Trust](https://raw.githubusercontent.com/earendil-works/pi/v1.6.1/packages/coding-agent/docs/security.md)
gates project participation. [RPC](https://raw.githubusercontent.com/earendil-works/pi/v1.6.1/packages/coding-agent/docs/rpc.md)
supports command checks. [Node glob matching](https://nodejs.org/api/path.html#pathmatchesglobpath-pattern)
supports the installed runtime. Per-turn prompt replacement alone misses later
tool requests. Provider-specific rewriting would constrain model choice.

Review evidence: two critic rounds, two blocking findings closed. Pre-mortem
covered child extension packaging, early worker return, profile changes during
delegation and multiple mutations before the next request.

## Approval

Approved by owner at Q3 on 2026-12-28.

## Execution notes

**Pre-flight → planning.** The owner selected selective Pi rules and `/rules`
as one epic. The intake has no approved plan or orchestrator contract.
`tm work-check ai-2qz78` returned clear and the global blocking group was empty.
The owning thread takes the existing intake through plan-feature, review-plan
and breakdown-feature. Resume orchestration after the reviewed plan has
applicable Q3 approval and a validated cut. The epic stays in backlog.
