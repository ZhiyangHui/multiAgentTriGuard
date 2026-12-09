# Local environment

`deploy/local/`

Local frontend, API, task worker, PostgreSQL and Redis startup configuration.

## Responsibilities and boundaries

Bind development services to the intended interface. Preserve data volumes across ordinary restarts.

If the host PostgreSQL port is occupied, set `TRIGUARD_POSTGRES_PORT` in the root `.env` and use the same port in `TRIGUARD_DATABASE_URL`. The default host port is 5432. The container uses port 5432 and the existing Compose volume in either configuration.

## Related modules

- [`scripts/dev/`](../../scripts/dev/README.md)
- [`configs/app/`](../../configs/app/README.md)
- [`workers/task_runner/`](../../workers/task_runner/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).
