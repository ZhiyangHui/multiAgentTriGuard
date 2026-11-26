# Application services

`backend/app/services/`

Transactions, state transitions, resource scope and application errors.

## Responsibilities and boundaries

Coordinate through domain rules and repositories. Detectors and low-level container operations belong to their respective modules.

## Related modules

- [`backend/app/domain/`](../domain/README.md)
- [`backend/app/persistence/repositories/`](../persistence/repositories/README.md)
- [`workers/task_runner/`](../../../workers/task_runner/README.md)

## Status

Case binding and serial batch admission share the task repository. Saved plans can be resumed after queue or worker interruptions. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
