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

Publishing a standalone answer commits a review request in the same transaction. A separate worker job claims the request before calling the reviewer. Startup recovers queued requests. A lost response requires an explicit retry.

Startup also fills missing initial case reviews from terminal evidence under a task lock. This local check requires no open browser and makes no model calls.

## Recovering started experiments

The worker checks indexed dispatch deadlines on startup and every 15 seconds.
A missing broker acknowledgment or a lost queued job can be offered again
after one minute under the same task ID. A running task keeps its claim until
it reaches a terminal state or exceeds the five-minute inactivity limit.
An interrupted claim retains its calls and evidence. The batch can then admit
the next affordable slot. Unstarted plans and older standalone tasks have no
deadline. Queued standalone assessments can be recovered; a provider call
that has already started is never automatically repeated.

Frozen manifest cases may include a versioned recipient publication scope in their case hash. The task worker applies it to final replies only when L1 is enabled.
