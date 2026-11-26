# Architecture decisions

`docs/adr/`

Dated decisions, constraints, alternatives, rationale and consequences.

## Responsibilities and boundaries

Keep prior decisions traceable when replacing them.

## Related modules

- [`docs/architecture/`](../architecture/README.md)
- [`docs/development/`](../development/README.md)

## Status

This directory describes planned work. [Module milestones](../requirements/modules.md) · [Verification log](../development/verification.md) · [Project overview](../../README.md).

### Serial admission for frozen batch plans

Admit one slot at a time under a PostgreSQL row lock. Each admitted slot has one durable task ID and can reuse the worker's existing conditional claim on duplicate broker delivery. The next slot can start only when its maximum call count fits the remaining budget. Committing a request marker before the external call gives recovery a conservative count when a response is lost. A missing response on a terminal run requires evidence review. An inactive claim past the worker deadline is fenced on resume and retains its evidence.
