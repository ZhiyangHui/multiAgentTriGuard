# HTTP routes

`backend/app/api/routes/`

Endpoint inputs, stable errors and status codes.

## Responsibilities and boundaries

Return a traceable task ID for long runs and release the request handler.

## Related modules

- [`backend/app/services/`](../../services/README.md)
- [`backend/app/schemas/`](../../schemas/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).

The task, case-run and batch-save endpoints accept an optional `start=true`.
The default keeps save-only callers compatible. A start commits the execution
intent before queue I/O. Task and case-run clients may pass a UUID `launch_id`
on retries. Reusing it with different inputs returns HTTP 409. The read-only
`POST /api/cases/preview-example` checks that an explicitly selected case, model,
read policy and layer set can be used on this host before a live rerun. Batches use
their plan ID and confirmed fingerprint as the retry key.

Task and case starts return the saved ID and a nullable `queue_delivery`.
While the task is queued, its detail endpoint exposes the same value. Saving or reopening a batch returns the receipt for its currently
queued slot. The progress endpoint updates this value as the batch advances.
`confirmed` means the broker acknowledged at least one offer. `unconfirmed`
means the host tried delivery without receiving an acknowledgement. A null
value means no current receipt is available. None of these values is a worker
claim, a model request, or a research outcome.
