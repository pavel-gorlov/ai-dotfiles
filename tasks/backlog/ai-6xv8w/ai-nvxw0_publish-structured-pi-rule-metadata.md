---
id: ai-nvxw0
kind: subtask
status: backlog
created_at: '2026-12-28T06:48:20+00:00'
parent: ai-6xv8w
context_files:
- src/ai_dotfiles/core/pi_install.py
- tests/integration/test_pi_agent_install.py
- tests/integration/test_pi_target.py
executor_agent: general-purpose
size: M
mode: write
phase: 1
status_history:
- at: '2026-12-28T06:48:20+00:00'
  status: backlog
---

# Publish structured Pi rule metadata

## Goal

Persist structured Markdown rule metadata and retire v1 through reconciliation.

Size driver: M — Two-scope transaction, registry schema and refusal paths.

## Context files

- `src/ai_dotfiles/core/pi_install.py`
- `tests/integration/test_pi_agent_install.py`
- `tests/integration/test_pi_target.py`

## Implementation design

Baseline: 18a40f6fd39e9ce1e89d96eaf32549a2464cb4b4

Current state: pi_install.py:_rule_context joins selected rule text into a flat v1 prompt.

Changes: make _collect_generated read each _markdown_sources record once via _read_catalog_file, parse YAML frontmatter using safe nodes, preserve exact body bytes after UTF-8 BOM handling and use _json_bytes. Use PI_RULE_VERSION = 2.

Contracts and data: {version:2,scope,rules:[{scope,source,paths,always_on,description,body}]}. Key by scope and catalog-relative POSIX path. Preserve manifest and sorted domain order. Defaults [], false, empty description. Reject invalid types, duplicate selectors, invalid UTF-8, NUL, empty bodies, traversal, absolute and malformed paths. Use POSIX literal directory prefixes or Node-compatible *, ** and ? patterns.

Affected surface: _plan_pi_resources, _plan_generated, _revalidate_pi_sources and _publish_transaction; retain registry ownership, paired extension and scope alias checks.

Pin the previous test_rule_lifecycle and test_rule_refusal_is_atomic cases in tests/integration/test_pi_agent_install.py.

Edge cases: preflight both scopes, foreign leaves, symlinks, v1 owned regeneration via reconcile, release v2 consumer only with phase 2.

Test plan: item 1 → test_pi_target.py asserts manifest order, standalone/domain, exact body and invalid metadata. Item 2 → test_pi_agent_install.py covers profile overrides, v1 replacement, stale sources, aliases and foreign edits at _move_leaf and _publish_new, including rollback.

Environment facts: PyYAML already declared. Pi 1.6.1. Use temporary profiles only.

Open points: scope/ID contract fixed by epic decisions 1 and 4. Share the glob fixtures with the selector.

## Definition of done

- [ ] Publish ordered scoped v2 records with stable relative IDs and intact Markdown. Cover domain and standalone inputs, malformed selectors and globs.
- [ ] Verify idempotent install, missing or old registry refresh, safe retirement, peer aliases and publication races in both scopes.
