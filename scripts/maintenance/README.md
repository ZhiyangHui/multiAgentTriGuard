# Maintenance scripts

`scripts/maintenance/`

Backup, diagnostics, resource inspection and scoped cleanup.

## Responsibilities and boundaries

Preview cleanup and restrict it to known generated resources. Protect source, licenses and user data.

## Related modules

- [`docs/operations/`](../../docs/operations/README.md)
- [`deploy/`](../../deploy/README.md)

## Status

The database CLI creates private PostgreSQL backups and restores trusted dumps to a new database. [Commands and recovery procedure](../../docs/operations/README.md). [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).
