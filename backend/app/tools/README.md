# Tool gateway

`backend/app/tools/`

Tool definitions, argument validation, request identifiers, dispatch and results.

## Responsibilities and boundaries

All real operations pass through host authorization and the isolated tool runner.

## Related modules

- [`workers/tool_runner/tools/`](../../../workers/tool_runner/tools/README.md)
- [`backend/app/security/authorization/`](../security/authorization/README.md)
- [`backend/app/security/sandbox/`](../security/sandbox/README.md)

gateway.py validates tool arguments, authorizes the host role and records the L2 decision before isolated dispatch. A denial prevents execution and isolation failure never falls back to the host.

A quota decision records the number of read permissions consumed at that point and the configured limit. Denials due to shared role or resource restrictions are identified separately. A successful read still requires a tool execution receipt.

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
