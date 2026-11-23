# Deployment

`deploy/`

Local service definitions and isolated runtime image configuration.

## Responsibilities and boundaries

Keep host configuration separate from agent-controlled requests and never commit deployment secrets.

## Subdirectories

- [`deploy/local/`](local/README.md)
- [`deploy/sandbox/`](sandbox/README.md)

## Related modules

- [`docs/operations/`](../docs/operations/README.md)
- [`scripts/dev/`](../scripts/dev/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../docs/requirements/modules.md) · [Verification log](../docs/development/verification.md) · [Project overview](../README.md).
