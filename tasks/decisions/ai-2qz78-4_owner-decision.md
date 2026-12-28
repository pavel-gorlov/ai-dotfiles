---
epic: ai-2qz78
kind: decision
status: accepted
asked_by: q2
impact:
- time
class: ci-infra-retry
blocks:
- ai-2qz78
context: Решение 6. В PR ai-2qz78 при подтверждённом логами инфраструктурном сбое
  CI можно один раз перезапустить проверку после проверки очереди либо дождаться владельца.
  Выбор определяет действия при сбое инфраструктуры.
options:
- label: Один повтор после проверки очереди
  cost: Один повтор и ожидание по очереди CI, если логи подтвердят сбой инфраструктуры.
- label: Ждать владельца
  cost: При таком сбое продолжение PR ждёт вашего решения.
recommended: Один повтор после проверки очереди
route: precedent
veto_until: q3:ai-2qz78
id: ai-2qz78-4
created_at: '2026-12-27T20:11:52+00:00'
answer:
  option: Один повтор после проверки очереди
  note: Applied standing precedent for class ci-infra-retry with a veto window.
  by: agent
  at: '2026-12-27T20:11:52+00:00'
status_history:
- at: '2026-12-27T20:11:52+00:00'
  status: accepted
---
# Owner decision (q2)

## Context

Решение 6. В PR ai-2qz78 при подтверждённом логами инфраструктурном сбое CI можно один раз перезапустить проверку после проверки очереди либо дождаться владельца. Выбор определяет действия при сбое инфраструктуры.

## Decision

Один повтор после проверки очереди

Answered by agent at 2026-12-27T20:11:52+00:00.

Applied standing precedent for class ci-infra-retry with a veto window.

## Alternatives considered

- Ждать владельца — Cost: При таком сбое продолжение PR ждёт вашего решения.

## Consequences

Cost of the chosen option: Один повтор и ожидание по очереди CI, если логи подтвердят сбой инфраструктуры..

Unblocks: ai-2qz78.

Applied with a veto window until q3:ai-2qz78; after it closes, open a new task.
