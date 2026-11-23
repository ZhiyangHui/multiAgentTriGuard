# Provider adapters

`backend/app/providers/`

Provider integrations, timeouts, metering, bounded retry policies and deterministic test doubles.

## Responsibilities and boundaries

Credentials stay on the trusted backend. Validate provider output and limit the experiment data sent externally.

## Related modules

- [`configs/app/`](../../../configs/app/README.md)
- [`backend/app/agents/`](../agents/README.md)
- [`tests/fixtures/`](../../../tests/fixtures/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
