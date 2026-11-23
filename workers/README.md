# Worker processes

`workers/`

Task execution and isolated tool runtime entry points.

## Responsibilities and boundaries

Reuse backend orchestration in the task worker and keep tool dependencies and privileges minimal.

## Subdirectories

- [`workers/task_runner/`](task_runner/README.md)
- [`workers/tool_runner/`](tool_runner/README.md)

## Related modules

- [`backend/app/orchestration/`](../backend/app/orchestration/README.md)
- [`scripts/dev/`](../scripts/dev/README.md)
- [`deploy/`](../deploy/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../docs/requirements/modules.md) · [Verification log](../docs/development/verification.md) · [Project overview](../README.md).
