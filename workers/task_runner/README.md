# Task worker

`workers/task_runner/`

Task claims, lifecycle, cancellation, failure handling and planned lease or heartbeat support.

## Responsibilities and boundaries

Reuse orchestration and define retry, duplicate delivery and crash-recovery behavior explicitly.

For batch tasks, the worker records each model request before the external call and clears its marker after recording the matching response. A terminal commit lets the next slot be admitted. If delivery fails, the saved plan can resume the queued task.

## Related modules

- [`backend/app/orchestration/`](../../backend/app/orchestration/README.md)
- [`backend/app/persistence/repositories/`](../../backend/app/persistence/repositories/README.md)
- [`scripts/dev/`](../../scripts/dev/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).
