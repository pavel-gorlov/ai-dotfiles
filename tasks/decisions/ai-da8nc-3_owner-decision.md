---
impact:
- ux
options:
- label: Флаг установки
  cost: Команда install -g --enable-target pi включает Pi и устанавливает его ресурсы
    за один шаг. Парный флаг отключает цель.
- label: Отдельная команда цели
  cost: Потребуется отдельная команда изменения манифеста, затем глобальная установка.
context: Решение 2 плана ai-da8nc. Обычный install -g читает существующий манифест,
  а CLI пока не умеет менять цели в существующем global.json. Выбираем интерфейс включения
  Pi, чтобы использовать штатный CLI.
class: global-pi-enable-command
epic: ai-da8nc
kind: decision
status: accepted
asked_by: q2
recommended: Флаг установки
blocks:
- ai-da8nc
veto_until: q3:ai-da8nc
route: veto
id: ai-da8nc-3
created_at: '2026-12-03T19:39:27+00:00'
answer:
  option: Флаг установки
  note: Applied recommended option with a veto window.
  by: agent
  at: '2026-12-03T19:39:27+00:00'
status_history:
- at: '2026-12-03T19:39:27+00:00'
  status: accepted
---
# Owner decision (q2)

## Context

Решение 2 плана ai-da8nc. Обычный install -g читает существующий манифест, а CLI пока не умеет менять цели в существующем global.json. Выбираем интерфейс включения Pi, чтобы использовать штатный CLI.

## Decision

Флаг установки

Answered by agent at 2026-12-03T19:39:27+00:00.

Applied recommended option with a veto window.

## Alternatives considered

- Отдельная команда цели — Cost: Потребуется отдельная команда изменения манифеста, затем глобальная установка.

## Consequences

Cost of the chosen option: Команда install -g --enable-target pi включает Pi и устанавливает его ресурсы за один шаг. Парный флаг отключает цель..

Unblocks: ai-da8nc.

Applied with a veto window until q3:ai-da8nc; after it closes, open a new task.
