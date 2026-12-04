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

Case and batch request validation returns HTTP 422 with a readable `detail`
and an `issues` array. Each issue contains a stable error code, the JSON path
(including zero-based list indices), and the case ID when valid. The response
omits the submitted field values. Previewing a corrected file creates no tasks.
