# Schema migrations

`database/migrations/`

Ordered, versioned changes to tables, constraints, indexes and extensions.

## Responsibilities and boundaries

Review upgrades and rollback behavior. Avoid changing migration history already applied to another environment.

## Related modules

- [`backend/app/persistence/models/`](../../backend/app/persistence/models/README.md)
- [`scripts/db/`](../../scripts/db/README.md)
- [`tests/integration/`](../../tests/integration/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).

Revision 0007 introduces nullable dispatch deadlines for tasks and batches,
and workspace-scoped launch keys. Existing rows receive no deadline.
