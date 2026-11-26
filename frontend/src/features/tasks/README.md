# Task setup

`frontend/src/features/tasks/`

Import, validation, preview, launch and recent tasks.

## Responsibilities and boundaries

Client validation improves usability. The backend confirms resource ownership and cancellation.

The case entry supports direct example preview, an editable form for published-output checks, and JSON import for existing manifests and tool-execution criteria. Each path validates the full manifest before enabling a run.

The downloadable JSONC template contains one editable task with Simplified Chinese,
Traditional Chinese and English comments immediately above each field. Import accepts
both JSON and commented JSONC. The browser sends standard JSON to the validation API.
The built-in preview loads the normal and risk pair for comparison.

## Related modules

- [`backend/app/services/`](../../../../backend/app/services/README.md)
- [`frontend/src/features/runs/`](../runs/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).
