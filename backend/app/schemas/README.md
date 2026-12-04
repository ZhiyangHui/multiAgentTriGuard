# Data contracts

`backend/app/schemas/`

Versioned requests, responses, events, source fields, tool arguments and serialization.

## Responsibilities and boundaries

Validate unknown and malformed fields. Authorization is a separate decision. Generate shared descriptions from these contracts.

## Related modules

- [`contracts/generated/`](../../../contracts/generated/README.md)
- [`backend/app/domain/`](../domain/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).

Task detail includes `event_sequence`, the latest event committed with that
task row. Clients can check how far a replay has reached, including events
saved after cancellation. The task list keeps its compact response.
