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

The event client delivers only complete UTF-8 frames with a valid sequence.
A response that ends inside a data frame leaves that frame unacknowledged.
The run view owns reconnection and the cursor for the next request.

A pending start stores only the launch ID and an input fingerprint in tab-scoped
session storage. The three start routes have separate keys. Reloading does not
submit a request. A retry with the same inputs reuses the ID until the API
returns a valid receipt. With storage disabled, retries can reuse the ID for the
lifetime of the current document.
