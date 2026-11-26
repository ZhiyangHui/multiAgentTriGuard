# Execution isolation (L3)

`backend/app/security/sandbox/`

Isolation adapters, launch arguments, mounts, quotas, timeouts and cleanup.

## Responsibilities and boundaries

The host controls mounts and runtime arguments. A failed isolation backend must never execute the request on the host.

## Related modules

- [`workers/tool_runner/`](../../../../workers/tool_runner/README.md)
- [`deploy/sandbox/`](../../../../deploy/sandbox/README.md)
- [`tests/security/`](../../../../tests/security/README.md)

session.py verifies effective Docker settings on every run. Selecting L3 also tests network, write and path boundaries before dispatch. It reclaims the per-run container on exit, with a 600-second maximum idle lifetime. docker.py retains the earlier one-shot adapter.

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).
