---
epic: ai-2qz78
kind: decision
status: accepted
asked_by: q2
impact:
- ux
class: pi-rule-metadata-defaults
blocks:
- ai-2qz78
context: 'Решение 1. Как выбирать правила без путей в Pi? У трёх персональных правил
  есть описание без явного признака постоянной загрузки. Рекомендую подгружать такие
  правила по запросу, чтобы сократить контекст. Для обязательных правил можно указать
  always_on: true. Решение определит формат каталога и выбор правил.'
options:
- label: По описанию — по запросу
  cost: 'Правила только с описанием потребуют вызова по имени. Обязательные нужно
    пометить always_on: true. Markdown без метаданных остаётся постоянным.'
- label: Все правила без путей — постоянно
  cost: Сохранится контекст личных инструкций, но большие правила с описанием останутся
    в каждом запросе.
recommended: По описанию — по запросу
veto_until: q3:ai-2qz78
route: veto
id: ai-2qz78-1
created_at: '2026-12-27T20:11:17+00:00'
answer:
  option: По описанию — по запросу
  note: Applied recommended option with a veto window.
  by: agent
  at: '2026-12-27T20:11:17+00:00'
status_history:
- at: '2026-12-27T20:11:17+00:00'
  status: accepted
---
# Owner decision (q2)

## Context

Решение 1. Как выбирать правила без путей в Pi? У трёх персональных правил есть описание без явного признака постоянной загрузки. Рекомендую подгружать такие правила по запросу, чтобы сократить контекст. Для обязательных правил можно указать always_on: true. Решение определит формат каталога и выбор правил.

## Decision

По описанию — по запросу

Answered by agent at 2026-12-27T20:11:17+00:00.

Applied recommended option with a veto window.

## Alternatives considered

- Все правила без путей — постоянно — Cost: Сохранится контекст личных инструкций, но большие правила с описанием останутся в каждом запросе.

## Consequences

Cost of the chosen option: Правила только с описанием потребуют вызова по имени. Обязательные нужно пометить always_on: true. Markdown без метаданных остаётся постоянным..

Unblocks: ai-2qz78.

Applied with a veto window until q3:ai-2qz78; after it closes, open a new task.
