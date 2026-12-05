# Development scripts and launcher

`scripts/dev/`

Environment checks, initialization and local service startup.

## Responsibilities and boundaries

Preserve existing settings and provide repeatable setup steps without silent global changes.

## Related modules

- [`deploy/local/`](../../deploy/local/README.md)
- [`workers/task_runner/`](../../workers/task_runner/README.md)
- [`docs/development/`](../../docs/development/README.md)

run_local.py starts the local services. Experiments require a configured cloud model. On exit the launcher cleans up its application processes and leaves database storage intact.

smoke.py runs the two versioned delivery cases under one four-call budget and checks the saved judgments against both offline downloads. The two exports must also match the exact report revision displayed by the API. [Run the delivery check](../../docs/development/getting-started.md#check-the-full-workflow)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).
