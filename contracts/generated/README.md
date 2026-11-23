# Generated contracts

`contracts/generated/`

Generated interface snapshots and schema versions.

## Responsibilities and boundaries

Regenerate from source after a contract change. Keep handwritten documentation separate.

## Related modules

- [`backend/app/schemas/`](../../backend/app/schemas/README.md)
- [`frontend/src/types/`](../../frontend/src/types/README.md)
- [`scripts/quality/`](../../scripts/quality/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).

## File notes

- [openapi.json](openapi.json) — Generated API contract. Re-export from FastAPI after changes to routes or public schemas.
