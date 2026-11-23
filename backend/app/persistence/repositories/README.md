# Repositories

`backend/app/persistence/repositories/`

Scoped queries, writes, transactions and atomic task claims.

## Responsibilities and boundaries

Enforce ownership on reads and use database constraints for concurrent claims and deduplication.

## Related modules

- [`backend/app/persistence/models/`](../models/README.md)
- [`backend/app/services/`](../../services/README.md)
- [`tests/integration/`](../../../../tests/integration/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).
