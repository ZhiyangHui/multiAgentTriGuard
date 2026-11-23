# Tool runner

`workers/tool_runner/`

Restricted tool implementations and their request/response protocol.

## Responsibilities and boundaries

Keep provider keys, database credentials and container-management access outside the tool runtime.

## Subdirectories

- [`workers/tool_runner/tools/`](tools/README.md)
- [`workers/tool_runner/runtime/`](runtime/README.md)

## Related modules

- [`backend/app/security/sandbox/`](../../backend/app/security/sandbox/README.md)
- [`backend/app/tools/`](../../backend/app/tools/README.md)
- [`deploy/sandbox/`](../../deploy/sandbox/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).
