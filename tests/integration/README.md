# Integration tests

`tests/integration/`

Transactions, migrations, competing claims, delivery and component failures.

## Responsibilities and boundaries

Use isolated test resources and clean up test-owned state without touching operational records.

## Related modules

- [`database/`](../../database/README.md)
- [`backend/app/services/`](../../backend/app/services/README.md)
- [`workers/task_runner/`](../../workers/task_runner/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).
