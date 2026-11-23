# Tool runtime

`workers/tool_runner/runtime/`

Bounded request parsing, output limits, exit handling, cleanup and errors.

## Responsibilities and boundaries

The host authorizes requests before dispatch. The container enforces operating-system resource limits.

## Related modules

- [`workers/tool_runner/tools/`](../tools/README.md)
- [`backend/app/security/sandbox/`](../../../backend/app/security/sandbox/README.md)

main.py exposes the fixed read_file protocol, bounded idle mode, host-controlled input staging and startup checks. The image contains only synthetic fixtures and a fictional marker for checking path confinement.

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
