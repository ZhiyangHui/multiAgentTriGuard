# API and event clients

`frontend/src/api/`

Typed requests, response errors, streaming progress and reconnect handling.

## Responsibilities and boundaries

Scope each connection to its run and discard stale responses when the view changes.

## Related modules

- [`contracts/generated/`](../../../contracts/generated/README.md)
- [`backend/app/api/`](../../../backend/app/api/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
