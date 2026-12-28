---
epic: ai-2qz78
kind: decision
status: accepted
asked_by: q2
impact:
- ux
class: pi-rule-report-scope
blocks:
- ai-2qz78
context: Решение 3. Что показывать в /rules? Рекомендую снимок последнего запроса
  текущей сессии Pi с источниками, причинами и объёмом. Выбор определяет вывод команды
  и проверку данных на локальном провайдере.
options:
- label: Последний запрос текущей сессии
  cost: Видны активные правила и объём в байтах UTF-8. У дочерних агентов свой контекст.
- label: Последний запрос и список неактивных правил
  cost: Вывод длиннее, зато сразу видно, какие правила в запрос не попали.
recommended: Последний запрос текущей сессии
veto_until: q3:ai-2qz78
route: veto
id: ai-2qz78-3
created_at: '2026-12-27T20:11:47+00:00'
answer:
  option: Последний запрос текущей сессии
  note: Applied recommended option with a veto window.
  by: agent
  at: '2026-12-27T20:11:48+00:00'
status_history:
- at: '2026-12-27T20:11:48+00:00'
  status: accepted
---
# Owner decision (q2)

## Context

Решение 3. Что показывать в /rules? Рекомендую снимок последнего запроса текущей сессии Pi с источниками, причинами и объёмом. Выбор определяет вывод команды и проверку данных на локальном провайдере.

## Decision

Последний запрос текущей сессии

Answered by agent at 2026-12-27T20:11:48+00:00.

Applied recommended option with a veto window.

## Alternatives considered

- Последний запрос и список неактивных правил — Cost: Вывод длиннее, зато сразу видно, какие правила в запрос не попали.

## Consequences

Cost of the chosen option: Видны активные правила и объём в байтах UTF-8. У дочерних агентов свой контекст..

Unblocks: ai-2qz78.

Applied with a veto window until q3:ai-2qz78; after it closes, open a new task.
