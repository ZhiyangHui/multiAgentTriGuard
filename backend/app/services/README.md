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

The host records queue delivery separately from execution. A missing broker
acknowledgement leaves the saved task eligible for its existing recovery
schedule. A later acknowledgement is recorded against the same task. Duplicate
offers cannot undo a confirmed receipt or append another copy of it. Worker
claims and terminal states take precedence over late queue responses.

The evaluation read endpoint includes case rates from the latest saved judgment and
request trace. It uses the offline evaluator's sample and request denominators.
Standalone assessments retain their own requirement-level results.

Meeting delivery commits the draft digest before touching the local inbox. A second
task lock fences delivery against cancellation, and the inbox reuses its original
request ID on retry. PDF reports replay both observations separately. Historical
runs can still use the draft attached to their delivery receipt. Each observed save
links to its own event in the PDF result. Exclusive creation proves a new file;
a retry compares the digest of the existing bytes with the final readback.
A historical observation with only the final digest cannot establish whether
existing contents changed. The same transitions are recomputed by the ZIP verifier.
