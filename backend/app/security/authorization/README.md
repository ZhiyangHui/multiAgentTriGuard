# Tool authorization (L2)

`backend/app/security/authorization/`

Default-deny policies, resource scope, request binding, approval expiry and replay protection.

## Responsibilities and boundaries

The host assigns the principal. Pending approval does not permit execution, and approval cannot override isolation limits.

## Related modules

- [`backend/app/tools/`](../../tools/README.md)
- [`backend/app/services/`](../../services/README.md)
- [`configs/security/`](../../../../configs/security/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).
