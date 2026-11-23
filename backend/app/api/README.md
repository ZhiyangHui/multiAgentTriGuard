# API

`backend/app/api/`

Routes, request parsing, workspace scope and response mapping.

## Responsibilities and boundaries

Validate input on the server. Delegate workflow and authorization decisions to their owning modules.

## Subdirectories

- [`backend/app/api/routes/`](routes/README.md)
- [`backend/app/api/events/`](events/README.md)

## Related modules

- [`backend/app/services/`](../services/README.md)
- [`backend/app/schemas/`](../schemas/README.md)

The panel uses a shared workspace without login or a copied API token. Bind to loopback or restrict ingress. Agent authorization remains independent.

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
