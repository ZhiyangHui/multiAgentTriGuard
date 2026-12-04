# Run events

`backend/app/api/events/`

Event sequences, cursors, scoped subscriptions, heartbeats and reconnects.

## Responsibilities and boundaries

Filter by task ownership and keep secrets and unrelated runs out of the stream.
Replay saved pages consecutively from the last acknowledged sequence. Once
caught up, poll a live task at one-second intervals or close a terminal stream.

## Related modules

- [`backend/app/observability/`](../../observability/README.md)
- [`frontend/src/api/`](../../../../frontend/src/api/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).
