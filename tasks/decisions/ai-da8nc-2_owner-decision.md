---
impact:
- time
options:
- label: Один повтор после проверки очереди
  cost: Один повтор и ожидание по очереди CI, если логи подтвердят сбой инфраструктуры.
- label: Ждать владельца
  cost: При таком сбое продолжение PR ждёт вашего решения.
context: Решение 5 плана ai-da8nc. В репозитории CLI есть GitHub Actions для PR. Если
  проверка упадёт из-за инфраструктуры, допускаем один повтор после проверки очереди
  и логов или ждём владельца.
class: ci-infra-retry
epic: ai-da8nc
kind: decision
status: accepted
asked_by: q2
recommended: Один повтор после проверки очереди
blocks:
- ai-da8nc
route: block
id: ai-da8nc-2
created_at: '2026-12-03T19:39:27+00:00'
answer:
  option: Один повтор после проверки очереди
  note: ''
  by: owner
  at: '2026-12-03T19:42:42+00:00'
status_history:
- at: '2026-12-03T19:42:42+00:00'
  status: accepted
standing: true
---
# Owner decision (q2)

## Context

Решение 5 плана ai-da8nc. В репозитории CLI есть GitHub Actions для PR. Если проверка упадёт из-за инфраструктуры, допускаем один повтор после проверки очереди и логов или ждём владельца.

## Decision

Один повтор после проверки очереди

Answered by owner at 2026-12-03T19:42:42+00:00.

## Alternatives considered

- Ждать владельца — Cost: При таком сбое продолжение PR ждёт вашего решения.

## Consequences

Cost of the chosen option: Один повтор и ожидание по очереди CI, если логи подтвердят сбой инфраструктуры..

Unblocks: ai-da8nc.
