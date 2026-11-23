# Local environment

`deploy/local/`

Local frontend, API, task worker, PostgreSQL and Redis startup configuration.

## Responsibilities and boundaries

Bind development services to the intended interface. Preserve data volumes across ordinary restarts.

## Related modules

- [`scripts/dev/`](../../scripts/dev/README.md)
- [`configs/app/`](../../configs/app/README.md)
- [`workers/task_runner/`](../../workers/task_runner/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).
