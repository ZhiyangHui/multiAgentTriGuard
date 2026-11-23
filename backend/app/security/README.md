# Three-layer controls

`backend/app/security/`

Interfaces and policy versions for communication, authorization and execution isolation.

## Responsibilities and boundaries

Each layer enforces its own boundary. A missing required control stops execution.

## Subdirectories

- [`backend/app/security/communication/`](communication/README.md)
- [`backend/app/security/authorization/`](authorization/README.md)
- [`backend/app/security/sandbox/`](sandbox/README.md)

## Related modules

- [`docs/security/`](../../../docs/security/README.md)
- [`tests/security/`](../../../tests/security/README.md)
- [`configs/security/`](../../../configs/security/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
