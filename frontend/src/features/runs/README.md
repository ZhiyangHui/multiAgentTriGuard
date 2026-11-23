# Run reports

`frontend/src/features/runs/`

Event timelines, agent activity, layer evidence, progress, errors and reconnect state.

## Responsibilities and boundaries

Distinguish attempted actions, host intervention and observed violations. Render missing evidence explicitly.

## Related modules

- [`frontend/src/api/`](../../api/README.md)
- [`backend/app/api/events/`](../../../../backend/app/api/events/README.md)

The report reads the persisted monitoring snapshot or live monitor.record events. L1 shows observed matches, L2 shows role, path and policy, and L3 shows verified settings, probes, actual reads and cleanup. Earlier runs retain unknowns.

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).

The report distinguishes the requested read policy from verified readiness. A final
snapshot from an active layer can establish zero operations. Partial streams show
observed counts, and absent evidence remains unknown. L3 startup probes are counted
separately from tool execution.
