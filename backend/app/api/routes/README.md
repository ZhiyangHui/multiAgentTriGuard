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
on retries. Reusing it with different inputs returns HTTP 409. Batches use
their plan ID and confirmed fingerprint as the retry key.
