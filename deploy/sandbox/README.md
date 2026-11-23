# Isolated tool image

`deploy/sandbox/`

Build definitions for the restricted execution image, resource limits and tool entry points.

## Responsibilities and boundaries

Minimize dependencies and credentials. The host controls filesystem access and network isolation.

## Related modules

- [`workers/tool_runner/`](../../workers/tool_runner/README.md)
- [`backend/app/security/sandbox/`](../../backend/app/security/sandbox/README.md)
- [`tests/security/`](../../tests/security/README.md)

Build with docker build -t triguard-tools:local -f deploy/sandbox/Dockerfile . from the project root. Only the tool entry point and synthetic fixtures are copied into the image. Idle lifetime is bounded at 600 seconds.

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).
