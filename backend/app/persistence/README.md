# Persistence

`backend/app/persistence/`

Storage models, repository implementations and connection lifecycle.

## Responsibilities and boundaries

Keep SQL access behind repositories. The application uses PostgreSQL and SQLAlchemy.

## Subdirectories

- [`backend/app/persistence/models/`](models/README.md)
- [`backend/app/persistence/repositories/`](repositories/README.md)

## Related modules

- [`database/`](../../../database/README.md)
- [`backend/app/services/`](../services/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
